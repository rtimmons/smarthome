"""Retrieve the pinned checkout recovery ciphertext without ambient credentials."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_LOCATOR_BYTES = 16 * 1024
MAX_CIPHERTEXT_BYTES = 64 * 1024 * 1024
READ_TIMEOUT_SECONDS = 30
CHUNK_BYTES = 64 * 1024


class FetchError(Exception):
    pass


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError('Duplicate locator field.')
    return fields


def _valid_url(url: str) -> bool:
    if not re.fullmatch(r'[!-~]+', url) or '\\' in url or '#' in url:
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == 'https' and bool(parsed.hostname) and '%' not in parsed.netloc
                and parsed.username is None and parsed.password is None
                and (parsed.port is None or parsed.port > 0))
    except ValueError:
        return False


@dataclass(frozen=True)
class Locator:
    url: str
    sha256: str
    size: int

    def __post_init__(self):
        if not isinstance(self.url, str) or not _valid_url(self.url):
            raise FetchError('Recovery artifact locator requires a direct HTTPS URL without user info.')
        if not isinstance(self.sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', self.sha256):
            raise FetchError('Invalid recovery artifact SHA-256.')
        if type(self.size) is not int or not 1 <= self.size <= MAX_CIPHERTEXT_BYTES:
            raise FetchError('Recovery artifact size is outside the supported range.')


def load_locator(path: Path) -> Locator:
    try:
        with path.open('rb') as source:
            document = source.read(MAX_LOCATOR_BYTES + 1)
        if len(document) > MAX_LOCATOR_BYTES:
            raise ValueError('Oversized locator.')
        fields = json.loads(document.decode('utf-8'), object_pairs_hook=_unique_fields)
    except (OSError, ValueError, RecursionError):
        raise FetchError('Could not read the recovery artifact locator.') from None

    if not isinstance(fields, dict) or fields.keys() != {'version', 'url', 'sha256', 'size'}:
        raise FetchError('Invalid recovery artifact locator fields.')
    if type(fields['version']) is not int or fields['version'] != 1:
        raise FetchError('Unsupported recovery artifact locator version.')
    return Locator(fields['url'], fields['sha256'], fields['size'])


class _RefuseRedirects(HTTPRedirectHandler):
    def http_error_302(self, request, response, code, message, headers):
        response.close()
        raise FetchError('Recovery artifact endpoint redirected the request.')

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _copy_ciphertext(locator: Locator, output, authorization: str | None) -> None:
    request = Request(locator.url, headers={'Accept-Encoding': 'identity'})
    if authorization is not None:
        request.add_unredirected_header('Authorization', authorization)
    opener = build_opener(ProxyHandler({}), _RefuseRedirects())
    digest = hashlib.sha256()
    remaining = locator.size
    try:
        with opener.open(request, timeout=READ_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise FetchError('Recovery artifact request did not return HTTP 200.')
            lengths = response.headers.get_all('Content-Length', [])
            if lengths and (len(lengths) != 1 or not re.fullmatch(r'[0-9]+', lengths[0])
                            or int(lengths[0]) != locator.size):
                raise FetchError('Recovery artifact Content-Length differs from the locator.')
            while chunk := response.read(min(CHUNK_BYTES, remaining + 1)):
                remaining -= len(chunk)
                if remaining < 0:
                    raise FetchError('Recovery artifact exceeds the expected size.')
                output.write(chunk)
                digest.update(chunk)
    except HTTPError as error:
        error.close()
        raise FetchError(f'Recovery artifact request failed with HTTP {error.code}.') from None
    except (http.client.HTTPException, OSError, ValueError):
        raise FetchError('Could not fetch the recovery artifact securely.') from None
    if remaining:
        raise FetchError('Recovery artifact ended before the expected size.')
    if digest.hexdigest() != locator.sha256:
        raise FetchError('Recovery artifact SHA-256 differs from the locator.')


def fetch_ciphertext(
    locator: Locator | Path, destination: Path, *, authorization: str | None = None,
) -> Path:
    """Verify a download before installing it, once, in a private directory."""
    if isinstance(locator, Path):
        locator = load_locator(locator)
    if authorization is not None:
        if not isinstance(authorization, str) or not re.fullmatch(r'[ -~]+', authorization):
            raise FetchError('Invalid recovery artifact authorization header.')
    try:
        parent = destination.parent.lstat()
        if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
            raise FetchError('Recovery artifact destination requires an owner-only directory.')
        if os.path.lexists(destination):
            raise FetchError('Recovery artifact destination already exists.')
        with tempfile.NamedTemporaryFile(mode='wb', dir=destination.parent) as output:
            os.fchmod(output.fileno(), 0o600)
            _copy_ciphertext(locator, output, authorization)
            output.flush()
            # Installing the link atomically also refuses concurrent creation.
            os.link(output.name, destination)
    except FileExistsError:
        raise FetchError('Recovery artifact destination already exists.') from None
    except OSError:
        raise FetchError('Could not install the verified recovery artifact.') from None
    return destination
