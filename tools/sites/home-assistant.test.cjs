const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function fixture({site = 'newark', commissioned = true, keyExists = true, env = {}} = {}) {
  const ctx = {site, ha_commissioned: commissioned, ha_host: `root@ha.${site}.example`,
    ha_server: `http://ha.${site}.example:8123`, ha_ssh_identity: `/private/${site}/key`};
  const calls = [];
  const sandbox = {module: {exports: {}}, __dirname, process: {env: {SITE: site, ...env}}, require(name) {
    if (name === 'node:path') return path;
    if (name === 'node:fs') return {existsSync: () => keyExists, realpathSync: p => p};
    if (name === 'node:child_process') return {execFileSync(_command, args) {
      calls.push(args[1]);
      return args[1] === 'show' ? JSON.stringify(ctx) : '';
    }};
    throw new Error('Unexpected dependency');
  }};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'home-assistant.cjs'), 'utf8'), sandbox);
  return {client: sandbox.module.exports, options: {host: ctx.ha_host, server: ctx.ha_server}, calls};
}

test('a valid site verifies DNS once across repeated API operations', () => {
  const f = fixture();
  f.client.verify(f.options);
  f.client.verify(f.options);
  assert.deepEqual(f.calls, ['show', 'verify-ha-dns']);
});

test('uncommissioned sites, endpoint overrides and identity overrides fail before DNS', () => {
  const pending = fixture({site: 'lehigh', commissioned: false});
  assert.throws(() => pending.client.verify(pending.options), /uncommissioned/);
  const target = fixture();
  assert.throws(() => target.client.verify({...target.options, server: 'http://other.example:8123'}), /connection override/);
  const key = fixture({env: {HASS_SSH_IDENTITY: '/private/other/key'}});
  assert.throws(() => key.client.verify(key.options), /identity override/);
  for (const f of [pending, target, key]) assert.deepEqual(f.calls, ['show']);
});

test('a missing key cannot fall back to an ambient token or SSH agent', () => {
  const f = fixture({keyExists: false, env: {HASS_TOKEN: 'synthetic-token'}});
  assert.throws(() => f.client.verify(f.options), /dedicated HA key missing/);
  assert.deepEqual(f.calls, ['show']);
});

test('a commissioned cabin still rejects a Newark token and device catalog', () => {
  const f = fixture({site: 'lehigh', env: {HASS_TOKEN: 'synthetic-token'}});
  assert.throws(() => f.client.verify(f.options), /Ambient HASS_TOKEN/);
  assert.throws(() => f.client.requireNewark(), /catalog belongs to SITE=newark/);
  assert.deepEqual(f.calls, ['show']);
});
