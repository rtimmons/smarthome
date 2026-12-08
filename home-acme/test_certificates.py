"""Protect the last working certificate when a renewal is invalid."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from run import production_candidate, publish, sanitized, seed


def openssl(*args):
    subprocess.run(['openssl', *map(str, args)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


class CertificatePublicationTest(unittest.TestCase):
    def test_invalid_renewals_preserve_working_pair(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ('ca', 'leaf', 'wrong'):
                openssl('genpkey', '-algorithm', 'EC', '-pkeyopt',
                        'ec_paramgen_curve:P-256', '-out', root/(name+'.key'))
            openssl('req', '-x509', '-new', '-key', root/'ca.key', '-days', '3',
                    '-subj', '/CN=Synthetic test CA', '-out', root/'ca.crt',
                    '-addext', 'basicConstraints=critical,CA:TRUE',
                    '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
            openssl('req', '-new', '-key', root/'leaf.key', '-subj',
                    '/CN=Synthetic service', '-out', root/'leaf.csr')
            extension = root/'extensions'
            extension.write_text('basicConstraints=critical,CA:FALSE\n'
                                 'extendedKeyUsage=serverAuth\n'
                                 'subjectAltName=DNS:*.home.rytim.com\n')
            openssl('x509', '-req', '-in', root/'leaf.csr', '-CA', root/'ca.crt',
                    '-CAkey', root/'ca.key', '-set_serial', '2', '-days', '3',
                    '-extfile', extension, '-out', root/'leaf.crt')
            destination = root/'published'
            expected = publish(root/'leaf.crt', root/'leaf.key', destination, root/'ca.crt')
            with self.assertRaises(ValueError):
                publish(root/'leaf.crt', root/'wrong.key', destination, root/'ca.crt')
            self.assertEqual((destination/'current').readlink().name, expected)
            self.assertEqual((destination/'current/key.pem').read_bytes(), (root/'leaf.key').read_bytes())
            # A certificate valid for an unrelated name cannot replace this one.
            extension.write_text('subjectAltName=DNS:unrelated.example\n')
            openssl('x509', '-req', '-in', root/'leaf.csr', '-CA', root/'ca.crt',
                    '-CAkey', root/'ca.key', '-set_serial', '3', '-days', '3',
                    '-extfile', extension, '-out', root/'unrelated.crt')
            with self.assertRaises(subprocess.CalledProcessError):
                publish(root/'unrelated.crt', root/'leaf.key', destination, root/'ca.crt')
            self.assertEqual((destination/'current').readlink().name, expected)
            # A certificate for just auth must never replace the household wildcard.
            extension.write_text('subjectAltName=DNS:auth.home.rytim.com\n')
            openssl('x509', '-req', '-in', root/'leaf.csr', '-CA', root/'ca.crt',
                    '-CAkey', root/'ca.key', '-set_serial', '3', '-days', '3',
                    '-extfile', extension, '-out', root/'auth-only.crt')
            with self.assertRaisesRegex(ValueError, 'required wildcard SAN'):
                publish(root/'auth-only.crt', root/'leaf.key', destination, root/'ca.crt')
            self.assertEqual((destination/'current').readlink().name, expected)
            # Idempotent publication does not rotate an existing key or version.
            self.assertEqual(publish(root/'leaf.crt', root/'leaf.key', destination, root/'ca.crt'), expected)

    def test_provider_error_log_redacts_credentials(self):
        secret = 'synthetic-test-token'
        result = sanitized('GET https://api.dreamhost.com/?key='+secret+'&cmd=dns-list_records '+secret, secret)
        self.assertNotIn(secret, result)
        self.assertIn('cmd=dns-list_records', result)

    def test_v1_seed_persists_and_consumes_the_transfer_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            transport = root/'transfer'
            config = root/'config'
            config.mkdir()
            legacy = config/'dreamhost-api-key'
            legacy.write_text('synthetic-old-credential\n')
            key = config/'dreamhost-v1-api-key'
            transport.write_text('synthetic-v1-credential\n')
            with patch('run.KEY', key), patch('run.SEED', transport):
                self.assertEqual(seed(), 'synthetic-v1-credential')
                self.assertFalse(transport.exists())
                self.assertEqual(seed(), 'synthetic-v1-credential')
            self.assertEqual(legacy.read_text(), 'synthetic-old-credential\n')
            self.assertEqual(key.stat().st_mode & 0o777, 0o600)

    def test_migration_forces_only_the_first_fresh_production_certificate(self):
        with tempfile.TemporaryDirectory() as temporary:
            certificate = Path(temporary)/'certificate'
            key = Path(temporary)/'key'
            certificate.write_bytes(b'original certificate')
            baseline = hashlib.sha256(certificate.read_bytes()).hexdigest()
            with patch('run.certificate_paths', return_value=(certificate, key)), \
                    patch('run.issue', return_value=(certificate, key)) as issue:
                with self.assertRaisesRegex(RuntimeError, 'fresh production certificate'):
                    production_candidate('synthetic', baseline, migrated=False)
                issue.assert_called_once_with('letsencrypt', 'synthetic', force=True)
                issue.reset_mock()
                certificate.write_bytes(b'fresh certificate')
                self.assertEqual(production_candidate('synthetic', baseline, migrated=False),
                                 (certificate, key))
                issue.assert_not_called()
                production_candidate('synthetic', baseline, migrated=True)
                issue.assert_called_once_with('letsencrypt', 'synthetic')


if __name__ == '__main__':
    unittest.main()
