"""Exercise the real HA package with the NAS sender in a network-disabled Core container."""

import asyncio
import http.client
import importlib.util
import json
import logging
import os
from pathlib import Path
import shutil
import tempfile
import time
from unittest.mock import patch

from homeassistant import loader
from homeassistant.auth import auth_manager_from_config
from homeassistant.bootstrap import async_load_base_functionality
from homeassistant.components.persistent_notification import async_create, async_dismiss
from homeassistant.components.persistent_notification.helpers import _async_get_or_create_notifications
from homeassistant.config import async_hass_config_yaml
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

spec = importlib.util.spec_from_file_location('nas_backup_health', '/source/nas-backup-health.py')
sender = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sender)

NOTIFICATION = 'nas_backup_health'
LAST_REPORT = 'input_text.nas_backup_health_last_report'
TOKEN = 'a' * 64


async def start(config_dir, *, enabled=True):
    hass = HomeAssistant(str(config_dir))
    hass.config.skip_pip = True
    loader.async_setup(hass)
    config = await async_hass_config_yaml(hass)
    hass.config_entries = ConfigEntries(hass, config)
    assert await async_load_base_functionality(hass)
    hass.auth = await auth_manager_from_config(hass, [{'type': 'homeassistant'}], [])
    for component in ('homeassistant', 'http', 'webhook', 'persistent_notification',
                      'input_text', 'automation'):
        assert await async_setup_component(hass, component, config), component
    await hass.async_start()
    await hass.async_block_till_done()
    automation = hass.states.get('automation.nas_backup_health_receive')
    if enabled:
        assert automation.state == 'on'
    else:
        assert automation is None
        assert hass.states.get(LAST_REPORT) is None
        assert hass.states.get('input_text.existing_fixture').state == 'synthetic existing value'
    return hass


async def exercise(root):
    (root / 'packages').mkdir()
    (root / 'configuration.yaml').write_text(
        'homeassistant:\n  packages: !include_dir_named packages\n'
        'http:\n  server_host: 127.0.0.1\n  server_port: 18123\n')
    (root / 'packages/existing.yaml').write_text(
        'input_text:\n  existing_fixture:\n    initial: !secret existing_key\n')
    secrets = root / 'secrets.yaml'
    secrets.write_text('existing_key: synthetic existing value\n')
    unprovisioned = await start(root, enabled=False)
    await unprovisioned.async_stop()

    shutil.copyfile('/source/nas_backup_health.yaml', root / 'packages/nas_backup_health.yaml')
    with secrets.open('a') as stream:
        stream.write(f'nas_backup_health_webhook_id: "{TOKEN}"\n')
    credential = root / 'credential'
    credential.write_text(TOKEN + '\n')
    credential.chmod(0o600)

    sender.HA_HOST = '127.0.0.1'
    sender.HA_PORT = 18123
    sender.WEBHOOK_ID = credential
    sender.backup.OUTPUT = root
    sender.backup.QTS_BACKUP_SOURCE = root / 'qts'
    sender.backup.QTS_BACKUP_SOURCE.mkdir()
    qts_export = sender.backup.QTS_BACKUP_SOURCE / '0_20261014_0304.bak'
    qts_export.write_bytes(b'Synthetic QTS export')
    statuses = root / 'nas-status.json'
    os.environ['NAS_OFFHOST_REQUIRED'] = 'true'
    now = int(time.time()) - 20

    async def report(tick, archive='ok', archive_age=1, qts_age=1):
        timestamp = now + tick
        statuses.write_text(json.dumps({
            'status': archive, 'last_success': timestamp - archive_age,
            'archives': [{'scope': scope, 'remote_ciphertext_verified': True}
                         for scope in sender.backup.NAS_SCOPES],
            'error_type': 'synthetic_detail_must_not_leave_nas',
        }))
        os.utime(qts_export, (timestamp - qts_age,) * 2)
        # Set a deterministic observation time only in the sender fixture.
        with patch.object(sender, 'time', type('SenderClock', (), {'time': lambda: timestamp})):
            assert await asyncio.to_thread(sender.main) == 0
        await hass.async_block_till_done()

    async def send(report=None, method='POST'):
        def request():
            connection = http.client.HTTPConnection(sender.HA_HOST, sender.HA_PORT, timeout=5)
            try:
                connection.request(method, '/api/webhook/' + TOKEN, json.dumps(report),
                                   {'Content-Type': 'application/json'})
                return connection.getresponse().status
            finally:
                connection.close()
        status = await asyncio.to_thread(request)
        await hass.async_block_till_done()
        return status

    hass = await start(root)
    try:
        async_create(hass, 'Retained synthetic notice', notification_id='unrelated')
        panel = _async_get_or_create_notifications(hass)
        await report(1)
        assert NOTIFICATION not in panel and hass.states.get(LAST_REPORT).state.endswith('/ok/ok')

        await report(2, archive='failed')
        assert panel[NOTIFICATION]['title'] == 'NAS backup health needs attention'
        assert 'failed or off-host verification is incomplete' in panel[NOTIFICATION]['message']
        assert 'synthetic_detail' not in panel[NOTIFICATION]['message']

        async_dismiss(hass, NOTIFICATION)
        await report(3, archive='failed')
        assert NOTIFICATION not in panel, 'A repeated status recreated a dismissed notification'

        await report(4, archive_age=36 * 3600)
        assert panel[NOTIFICATION]['title'] == 'NAS backup health is stale'
        assert '36 hours' in panel[NOTIFICATION]['message']
        assert 'weekly qts settings export is current' in panel[NOTIFICATION]['message'].lower()

        await report(5, qts_age=8 * 86400)
        assert 'eight days' in panel[NOTIFICATION]['message']
        assert 'daily settings archive is current' in panel[NOTIFICATION]['message'].lower()
        previous = hass.states.get(LAST_REPORT).state

        good = {'observed_at': now + 6, 'archive': 'ok', 'qts': 'ok'}
        with patch.object(logging.getLogger('homeassistant.components.webhook'), 'warning'):
            assert await send(good, method='PUT') == 405
        await send(dict(good, message='untrusted private content'))
        await send(dict(good, archive='bogus'))
        await send(dict(good, observed_at=now + 3600))
        await send(dict(good, observed_at=now - 3600))
        await send(dict(good, observed_at=now + 4))
        assert hass.states.get(LAST_REPORT).state == previous
        assert 'eight days' in panel[NOTIFICATION]['message']

        await hass.async_stop()
        hass = await start(root)
        panel = _async_get_or_create_notifications(hass)
        async_create(hass, 'Retained synthetic notice', notification_id='unrelated')
        assert hass.states.get(LAST_REPORT).state == previous
        await report(6)
        assert panel[NOTIFICATION]['title'] == 'NAS backup health recovered'
        assert set(panel) == {NOTIFICATION, 'unrelated'}
        async_dismiss(hass, NOTIFICATION)
        await report(7)
        assert set(panel) == {'unrelated'}
    finally:
        await hass.async_stop()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(exercise(Path(directory)))
    print('Unprovisioned configuration and enabled backup health transitions passed in isolated Home Assistant')
