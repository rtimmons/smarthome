"""Exercise the recovery fetcher over an in-process HTTPS handler."""

from email.message import Message
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import HTTPSHandler, build_opener

from bootstrap_fetch import (
    CHUNK_BYTES,
    MAX_CIPHERTEXT_BYTES,
    MAX_LOCATOR_BYTES,
    READ_TIMEOUT_SECONDS,
    FetchError,
    fetch_ciphertext,
    load_locator,
)


URL = 'https://archive.example.test/bundle.age?ref=synthetic-revision'
PAYLOAD = b'a' * CHUNK_BYTES + b'second block'
AUTHORIZATION = 'Bearer synthetic-fixture'


class Response(io.BytesIO):
    def __init__(self, payload, status=200, headers=()):
        super().__init__(payload)
        self.status = self.code = status
        self.msg = 'sensitive response message fixture'
        self.headers = Message()
        for name, value in headers:
            self.headers[name] = value
        self.read_sizes = []

    def info(self):
        return self.headers

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)


class InProcessHTTPS(HTTPSHandler):
    def __init__(self, response):
        super().__init__()
        self.response = response
        self.requests = []

    def https_open(self, request):
        self.requests.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class BootstrapFetchTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.destination = self.root / 'bundle.age'
        self.locator = self.root / 'locator.json'
        self.write_locator()

    def write_locator(self, **overrides):
        fields = {'version': 1, 'url': URL, 'sha256': hashlib.sha256(PAYLOAD).hexdigest(),
                  'size': len(PAYLOAD)}
        self.locator.write_text(json.dumps({**fields, **overrides}), encoding='utf-8')

    def fetch(self, response, *, locator=None, authorization=None):
        transport = InProcessHTTPS(response)
        with patch('bootstrap_fetch.build_opener', side_effect=lambda *handlers: (
            build_opener(*handlers, transport)
        )):
            fetch_ciphertext(locator or self.locator, self.destination, authorization=authorization)
        return transport.requests

    def assert_no_download(self):
        self.assertCountEqual(self.root.iterdir(), [self.locator])

    def test_download_is_bounded_pinned_and_private(self):
        response = Response(PAYLOAD, headers=[('Content-Length', str(len(PAYLOAD)))])
        locator = load_locator(self.locator)
        self.write_locator(url='https://other.example.test/should-not-be-read')
        with patch.dict(os.environ, {'https_proxy': 'http://proxy.example.test:3128'}):
            [request] = self.fetch(response, locator=locator, authorization=AUTHORIZATION)
        self.assertEqual(request.full_url, URL)
        self.assertFalse(request.has_proxy())
        self.assertEqual(request.get_header('Authorization'), AUTHORIZATION)
        self.assertEqual(request.get_header('Accept-encoding'), 'identity')
        self.assertEqual(request.timeout, READ_TIMEOUT_SECONDS)
        self.assertEqual(response.read_sizes[-1], 1)
        self.assertTrue(all(1 <= size <= CHUNK_BYTES for size in response.read_sizes))
        self.assertTrue(response.closed)
        self.assertEqual(self.destination.read_bytes(), PAYLOAD)
        self.assertEqual(stat.S_IMODE(self.destination.stat().st_mode), 0o600)
        self.assertCountEqual(self.root.iterdir(), [self.locator, self.destination])

    def test_url_and_locator_schema_fail_before_network(self):
        invalid_urls = (
            'http://archive.example.test/a', 'file:///tmp/a', 'https:///a',
            'https://user:password@archive.example.test/a', 'https://archive.example.test:99999/a',
            'https://archive.example.test/%2f#fragment', 'https://archive.example.test/a\nb',
            'https://archive.example.test\\unexpected/a', 'https://archive%2eexample.test/a',
        )
        invalid_fields = [{'url': url} for url in invalid_urls] + [
            {'version': 2}, {'version': True}, {'size': True}, {'size': 0},
            {'size': MAX_CIPHERTEXT_BYTES + 1}, {'sha256': ['a']}, {'sha256': 'g' * 64},
            {'unexpected': 'value'},
        ]
        with patch('bootstrap_fetch.build_opener') as build:
            for fields in invalid_fields:
                with self.subTest(fields=fields):
                    self.write_locator(**fields)
                    with self.assertRaises(FetchError):
                        fetch_ciphertext(self.locator, self.destination)
            build.assert_not_called()
        self.assert_no_download()

    def test_bad_locator_document_fails_before_network(self):
        documents = (b'{"version": 1, "version": 1}', b'\xff', b'x' * (MAX_LOCATOR_BYTES + 1))
        with patch('bootstrap_fetch.build_opener') as build:
            for document in documents:
                self.locator.write_bytes(document)
                with self.assertRaises(FetchError):
                    fetch_ciphertext(self.locator, self.destination)
            self.locator.unlink()
            with self.assertRaises(FetchError):
                fetch_ciphertext(self.locator, self.destination)
            build.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_corrupt_or_incomplete_artifacts_leave_no_file(self):
        for response, message in (
            (Response(PAYLOAD[:-1]), 'ended before'),
            (Response(PAYLOAD + b'x'), 'exceeds the expected size'),
            (Response(b'x' + PAYLOAD[1:]), 'SHA-256'),
            (Response(PAYLOAD, status=206), 'HTTP 200'),
            (Response(PAYLOAD, headers=[('Content-Length', '1')]), 'Content-Length'),
            (Response(PAYLOAD, headers=[('Content-Length', str(len(PAYLOAD)))] * 2),
             'Content-Length'),
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(FetchError, message):
                    self.fetch(response)
                self.assertTrue(response.closed)
                self.assert_no_download()

    def test_redirect_does_not_send_a_second_request(self):
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code):
                response = Response(b'sensitive redirect body', status=code, headers=[
                    ('Location', 'https://other.example.test/unreviewed-target'),
                ])
                transport = InProcessHTTPS(response)
                with patch('bootstrap_fetch.build_opener', side_effect=lambda *handlers: (
                    build_opener(*handlers, transport)
                )):
                    with self.assertRaisesRegex(FetchError, 'redirected'):
                        fetch_ciphertext(self.locator, self.destination, authorization=AUTHORIZATION)
                self.assertEqual([request.full_url for request in transport.requests], [URL])
                self.assertEqual(response.read_sizes, [])
                self.assertTrue(response.closed)
                self.assert_no_download()

    def test_transport_failures_leave_no_file_or_secrets(self):
        def interrupted_read(_size):
            raise OSError('sensitive network diagnostics')

        interrupted = Response(PAYLOAD)
        interrupted.read = interrupted_read
        for response, message in (
            (URLError('sensitive authorization fixture'), 'Could not fetch'),
            (interrupted, 'Could not fetch'),
            (Response(b'sensitive HTTP body', status=401), 'failed with HTTP 401'),
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(FetchError, message) as caught:
                    self.fetch(response, authorization=AUTHORIZATION)
                self.assertNotIn('sensitive', str(caught.exception))
                self.assertNotIn(AUTHORIZATION, str(caught.exception))
                self.assert_no_download()

    def test_invalid_header_and_destination_fail_before_network(self):
        with patch('bootstrap_fetch.build_opener') as build:
            with self.assertRaisesRegex(FetchError, 'authorization header'):
                fetch_ciphertext(self.locator, self.destination, authorization='a\r\nInjected: b')
            self.destination.symlink_to(self.root / 'absent')
            with self.assertRaisesRegex(FetchError, 'already exists'):
                fetch_ciphertext(self.locator, self.destination)
            self.assertTrue(self.destination.is_symlink())
            self.destination.unlink()
            self.root.chmod(0o755)
            with self.assertRaisesRegex(FetchError, 'owner-only'):
                fetch_ciphertext(self.locator, self.destination)
            build.assert_not_called()

    def test_concurrent_create_is_preserved(self):
        response = Response(PAYLOAD)
        original_read = response.read

        def read(size):
            if not self.destination.exists():
                self.destination.write_bytes(b'other process')
            return original_read(size)

        response.read = read
        with self.assertRaisesRegex(FetchError, 'already exists'):
            self.fetch(response)
        self.assertEqual(self.destination.read_bytes(), b'other process')
        self.assertCountEqual(self.root.iterdir(), [self.locator, self.destination])


if __name__ == '__main__':
    unittest.main()
