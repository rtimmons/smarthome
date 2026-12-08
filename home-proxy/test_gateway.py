"""Run the pinned Caddy image with synthetic TLS, client peers and upstreams."""
from itertools import product
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import NamedTuple
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
IMAGE = (ROOT / 'home-proxy/Dockerfile').read_text().splitlines()[0].split()[1]
ADDITIONAL_LAN = 'SMARTHOME_PROXY_ADDITIONAL_LAN'
NEWARK = '127.0.0.2'
LEHIGH = '127.0.0.3'
EXCLUDED = '127.0.0.4'
NEWARK_CIDR = '192.168.1.0/24'
LEHIGH_CIDR = '192.168.8.0/24'
HTTPS = '.home.rytim.com'
HTTP = '.home.arpa'
GATED = {
    'radarr': '/radarr', 'sonarr': '/sonarr', 'prowlarr': '', 'sabnzbd': '',
    'catalog': '', 'grid-dashboard': '', 'printer': '', 'tinyurl': '', 'wiki': '',
}
HTTPS_HOSTS = tuple(app + HTTPS for app in (*GATED, 'auth', 'git', 'jellyfin'))
HTTP_REDIRECTS = ('auth', 'git', 'radarr', 'sonarr', 'prowlarr', 'sabnzbd', 'catalog')
NEWARK_HTTP_HOSTS = ('grid-dashboard' + HTTP, 'printer' + HTTP, 'tinyurl' + HTTP,
                     'go', 'go.localdomain')
NATIVE_HTTP_HOSTS = tuple(app + HTTP for app in ('jellyfin', 'moonfin', 'plex', 'seerr'))

UPSTREAM_SCRIPT = '''
import http.server
import json
import threading
import time

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        h = self.headers
        if self.server.server_port == 9091 and self.path.partition('?')[0] == '/api/authz/forward-auth':
            status = {'fixture=mfa': 200, 'fixture=denied': 403, 'fixture=down': 503}.get(h.get('Cookie'), 302)
            if (h.get('Authorization') or h.get('Proxy-Authorization') or h.get('Forwarded') or 'spoofed' in h.get('X-Forwarded-For', '')
                    or h.get('X-Real-IP') or h.get('Remote-User') or h.get('X-Auth-Request-User')):
                status = 500
            self.send_response(status)
            if status == 302:
                self.send_header('Location', 'https://auth.home.rytim.com/fixture-login')
            self.end_headers()
            return
        response = {
            'gateway_authenticated': h.get('Authorization') == 'Basic synthetic-gateway',
            'identity_spoofed': bool(h.get('Remote-User') or h.get('X-Auth-Request-User')),
            'path': self.path,
            'host': h.get('Host'),
        }
        status = 200
        if self.path == '/api/native-fixture':
            status = 200 if h.get('Authorization') == 'Bearer synthetic-native' else 401
        data = json.dumps(response).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass

for port in (9091, 18080, 19696, 1337, 3000, 8099, 4100, 18082, 8096, 32400, 15055, 3003):
    threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever,
                     daemon=True).start()
print('ready', flush=True)
while True:
    time.sleep(60)
'''

CLIENT_SCRIPT = '''
import http.client
import json
import socket
import ssl
import sys

context = ssl.create_default_context(cafile='/fixture-cert.pem')
results = []
for host, peer, scheme, path, cookie, authorization in json.load(sys.stdin):
    port = 18443 if scheme == 'https' else 18081
    with socket.create_connection(('127.0.0.1', port), timeout=3, source_address=(peer, 0)) as sock:
        conn = http.client.HTTPConnection(host, port, timeout=3)
        conn.sock = context.wrap_socket(sock, server_hostname=host) if scheme == 'https' else sock
        try:
            conn.request('GET', path, headers={
                'Host': host, 'Cookie': cookie, 'Authorization': authorization,
                'Proxy-Authorization': 'Basic synthetic-spoof',
                'Forwarded': 'for=127.0.0.2;host=spoofed.invalid;proto=https',
                'X-Forwarded-For': '127.0.0.2, 127.0.0.3, spoofed',
                'X-Forwarded-Host': 'spoofed.invalid', 'X-Real-IP': '127.0.0.2',
                'Remote-User': 'admin', 'X-Auth-Request-User': 'admin',
            })
            response = conn.getresponse()
            results.append({'status': response.status, 'body': response.read().decode(),
                            'location': response.getheader('Location')})
        finally:
            conn.close()
print(json.dumps(results))
'''


class Request(NamedTuple):
    host: str
    peer: str = NEWARK
    scheme: str = 'https'
    path: str = '/'
    cookie: str = ''
    authorization: str = 'Basic synthetic-attacker'


@unittest.skipUnless(os.environ.get('HOME_PROXY_RUNTIME_TEST') == '1', 'opt-in isolated proxy runtime')
class GatewayTests(unittest.TestCase):
    @classmethod
    def podman(cls, args, *, data=None):
        result = subprocess.run(['podman', *args], input=data, text=True,
                                capture_output=True, timeout=45, check=False)
        if result.returncode:
            raise AssertionError(result.stderr.strip())
        return result.stdout

    @classmethod
    def adapt(cls, config, additional_lan):
        return json.loads(cls.podman(['run', '--rm', '--pull=never', '-i', '--network', 'none',
                                      '--env', f'{ADDITIONAL_LAN}={additional_lan}', IMAGE, 'caddy',
                                      'adapt', '--config', '-', '--adapter', 'caddyfile'], data=config))

    @classmethod
    def setUpClass(cls):
        cls.config = (ROOT / 'home-proxy/Caddyfile').read_text()
        build = ROOT / 'build'
        build.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix='home-proxy-fixture-', dir=build)
        cls.addClassCleanup(temporary.cleanup)
        fixture = Path(temporary.name)
        cls.proxy = 'home-proxy-fixture-' + uuid.uuid4().hex[:10]
        cls.upstream = cls.proxy + '-upstream'
        cls.addClassCleanup(lambda: subprocess.run(['podman', 'rm', '-f', '--time', '1', cls.upstream, cls.proxy],
                                                   capture_output=True, timeout=30, check=False))
        certificate = fixture / 'cert.pem'
        key = fixture / 'key.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                        '-subj', '/CN=*.home.rytim.com', '-addext', 'subjectAltName=DNS:*.home.rytim.com',
                        '-out', str(certificate), '-keyout', str(key)], check=True, capture_output=True)
        config = cls.config.replace('admin unix//run/caddy-private/admin.sock', 'admin off')
        config = config.replace('http://:80 {', 'http://:18081 {')
        config = config.replace('https://:443 {', 'https://:18443 {')
        config = re.sub(r'(?m)^https://([a-z.-]+) \{', r'https://\1:18443 {', config)
        config = config.replace('/ssl/smarthome/acme/current/fullchain.pem', '/fixture/cert.pem')
        config = config.replace('/ssl/smarthome/acme/current/key.pem', '/fixture/key.pem')
        config = config.replace('192.168.1.163', '127.0.0.1').replace(NEWARK_CIDR, NEWARK + '/32')
        config = re.sub(r'http://(?:10\.77\.0\.1|192\.168\.1\.66|hass\.home\.arpa):',
                        'http://127.0.0.1:', config)
        config = config.replace('http://127.0.0.1:80 {', 'http://127.0.0.1:18082 {')
        (fixture / 'Caddyfile').write_text(config)
        # Podman on macOS mounts the checkout through the VM. Fixture-only
        # credentials must be readable by the mapped container user.
        fixture.chmod(0o755)
        key.chmod(0o644)
        cls.podman(['run', '-d', '--pull=never', '--network', 'none', '--name', cls.proxy,
                    '--read-only', '--cap-drop', 'ALL', '--cap-add', 'NET_BIND_SERVICE',
                    '--security-opt', 'no-new-privileges',
                    '--env', 'SMARTHOME_ARR_AUTH=Basic synthetic-gateway',
                    '--env', f'{ADDITIONAL_LAN}={LEHIGH}/32',
                    '--mount', f'type=bind,src={fixture},dst=/fixture,ro',
                    '--tmpfs', '/data:rw,noexec,nosuid,nodev', '--tmpfs', '/config:rw,noexec,nosuid,nodev',
                    IMAGE, 'caddy', 'run', '--config', '/fixture/Caddyfile', '--adapter', 'caddyfile'])
        cls.run_fixture_container(['run', '-d', '--pull=never', '--name', cls.upstream,
                    '--network', 'container:' + cls.proxy, '--read-only', '--cap-drop', 'ALL',
                    '--mount', f'type=bind,src={certificate},dst=/fixture-cert.pem,ro',
                    'docker.io/library/python:3.14.7-alpine3.24', 'python3', '-c', UPSTREAM_SCRIPT])
        cls.run_fixture_container(['exec', cls.upstream, 'python3', '-c', '''
import socket
import time
for _ in range(100):
    try:
        for port in (18081, 18443, 9091, 8096):
            socket.create_connection(('127.0.0.1', port), timeout=.1).close()
        break
    except OSError:
        time.sleep(.1)
else:
    raise SystemExit('Proxy or upstream fixture did not start')
'''])

    @classmethod
    def run_fixture_container(cls, args, **kwargs):
        try:
            return cls.podman(args, **kwargs)
        except AssertionError as error:
            logs = subprocess.run(['podman', 'logs', cls.proxy], capture_output=True, text=True,
                                  timeout=10, check=False)
            raise AssertionError(str(error) + '\n' + (logs.stdout + logs.stderr)[-2500:]) from error

    def request_all(self, requests):
        return json.loads(self.run_fixture_container(['exec', '-i', self.upstream, 'python3', '-c',
                                                      CLIENT_SCRIPT], data=json.dumps(requests)))

    def assert_statuses(self, cases):
        requests, expected = zip(*cases)
        for request, result, status in zip(requests, self.request_all(requests), expected, strict=True):
            with self.subTest(request=request):
                self.assertEqual(result['status'], status)

    def test_production_adaptation_defaults_to_newark_and_uses_the_configured_direct_peers(self):
        for additional in ('', LEHIGH_CIDR):
            adapted = self.adapt(self.config, additional)
            http = adapted['apps']['http']['servers']
            by_listener = {server['listen'][0]: server for server in http.values()}
            self.assertEqual(set(by_listener), {'192.168.1.163:80', '192.168.1.163:443'})
            self.assertTrue(all('trusted_proxies' not in server for server in http.values()))
            expected_ranges = [NEWARK_CIDR, additional] if additional else [NEWARK_CIDR]
            secure_routes = by_listener['192.168.1.163:443']['routes']
            self.assertNotIn('match', secure_routes[-1])
            self.assertEqual({host for route in secure_routes[:-1] for host in route['match'][0]['host']},
                             set(HTTPS_HOSTS))
            for route in secure_routes:
                gate_match = route['handle'][0]['routes'][0]['match'][0]
                self.assertEqual(gate_match, {'not': [{'remote_ip': {'ranges': expected_ranges}}]})
            http_routes = by_listener['192.168.1.163:80']['routes'][0]['handle'][0]['routes']
            self.assertEqual(http_routes[0]['match'][0], {'not': [{'remote_ip': {'ranges': expected_ranges}}]})
            compatibility = http_routes[1]['match'][0]
            self.assertEqual(set(compatibility['host']), set(NEWARK_HTTP_HOSTS))
            self.assertEqual(compatibility['not'], [{'remote_ip': {'ranges': [NEWARK_CIDR]}}])
            certificates = adapted['apps']['tls']['certificates']['load_files']
            self.assertEqual([(item['certificate'], item['key']) for item in certificates],
                             [('/ssl/smarthome/acme/current/fullchain.pem', '/ssl/smarthome/acme/current/key.pem')])

    def test_excluded_peer_is_denied_even_with_spoofed_forwarding_and_mfa_cookie(self):
        http_hosts = (*NEWARK_HTTP_HOSTS, *NATIVE_HTTP_HOSTS,
                      *(app + HTTP for app in HTTP_REDIRECTS), 'unknown-proxy-check' + HTTP)
        cases = [(Request(host, EXCLUDED, cookie='fixture=mfa'), 403) for host in HTTPS_HOSTS]
        cases += [(Request(host, EXCLUDED, 'http', cookie='fixture=mfa'), 403) for host in http_hosts]
        self.assert_statuses(cases)

    def test_legacy_http_remains_newark_only(self):
        cases = []
        for host, peer in product(NEWARK_HTTP_HOSTS, (NEWARK, LEHIGH)):
            status = 403 if peer == LEHIGH else 302 if host.startswith('go') else 200
            cases.append((Request(host, peer, 'http', '/fixture?value=a%2Fb'), status))
        self.assert_statuses(cases)
        path = '/fixture?value=a%2Fb'
        shortcuts = [Request(host, scheme='http', path=path) for host in ('go', 'go.localdomain')]
        for result in self.request_all(shortcuts):
            self.assertEqual(result['location'], 'http://tinyurl.home.arpa' + path)
        self.assert_statuses([(Request('tinyurl' + HTTP, LEHIGH, 'http', '/api/urls'), 403)])

    def test_shared_http_redirects_preserve_origin_path_and_query(self):
        path = '/fixture?value=a%2Fb'
        apps = [(app, Request(app + suffix, peer, 'http', path))
                for app, peer, suffix in product(HTTP_REDIRECTS, (NEWARK, LEHIGH), (HTTP, HTTPS))]
        apps.append(('auth', Request('auth.apps.home.arpa', LEHIGH, 'http', path)))
        for (app, request), result in zip(apps, self.request_all([req for _, req in apps]), strict=True):
            with self.subTest(request=request):
                self.assertEqual(result['status'], 308)
                self.assertEqual(result['location'], 'https://' + app + HTTPS + path)
        self.assert_statuses([(Request('unknown-proxy-check' + HTTP, peer, 'http'), 404)
                              for peer in (NEWARK, LEHIGH)])

    def test_unknown_https_host_does_not_reach_an_application(self):
        unknown = 'unknown-proxy-check' + HTTPS
        self.assert_statuses([(Request(unknown, peer), status)
                              for peer, status in ((NEWARK, 404), (LEHIGH, 404), (EXCLUDED, 403))])

    def test_native_and_sign_in_routes_preserve_login_and_origin(self):
        routes = [(host, 'http') for host in NATIVE_HTTP_HOSTS] + [('jellyfin' + HTTPS, 'https'),
                                                                 ('git' + HTTPS, 'https')]
        cases = [(Request(host, peer, scheme, '/api/native-fixture', authorization=credential), status)
                 for (host, scheme), peer, (credential, status) in product(
                     routes, (NEWARK, LEHIGH), (('', 401), ('Bearer synthetic-native', 200)))]
        for (request, status), result in zip(cases, self.request_all([req for req, _ in cases]), strict=True):
            with self.subTest(request=request):
                expected_host = '10.77.0.1:15055' if request.host == 'seerr' + HTTP else request.host
                self.assertEqual(result['status'], status)
                self.assertEqual(json.loads(result['body'])['host'], expected_host)
        self.assert_statuses([(Request('auth' + HTTPS, peer, path='/api/health'), 200)
                              for peer in (NEWARK, LEHIGH)])
        paths = {'moonfin': '/Moonfin/Web/', 'plex': '/web/'}
        requests = [Request(app + HTTP, peer, 'http') for app, peer in product(paths, (NEWARK, LEHIGH))]
        for request, result in zip(requests, self.request_all(requests), strict=True):
            self.assertEqual(result['status'], 302)
            self.assertEqual(result['location'], paths[request.host.removesuffix(HTTP)])

    def test_all_browser_and_api_paths_require_authorization(self):
        requests = [(Request(app + HTTPS, peer, path=base + suffix, cookie=cookie), status)
                    for (app, base), peer, suffix, (cookie, status) in product(
                        GATED.items(), (NEWARK, LEHIGH), ('/', '/api/v3/status?apikey=synthetic', '/signalr'),
                        (('', 302), ('fixture=denied', 403), ('fixture=down', 503)))]
        for (request, status), response in zip(requests, self.request_all([req for req, _ in requests]), strict=True):
            with self.subTest(request=request):
                self.assertEqual(response['status'], status)
                if status == 302:
                    self.assertEqual(response['location'], 'https://auth.home.rytim.com/fixture-login')

    def test_authorized_requests_gain_only_the_expected_gateway_credential(self):
        gateway_apps = {'radarr', 'sonarr', 'prowlarr', 'sabnzbd'}
        legacy_hosts = {'printer' + HTTPS: 'printer' + HTTP, 'wiki' + HTTPS: 'wiki' + HTTP}
        requests = [Request(app + HTTPS, peer, path=base + '/api/fixture', cookie='fixture=mfa')
                    for (app, base), peer in product(GATED.items(), (NEWARK, LEHIGH))]
        for request, result in zip(requests, self.request_all(requests), strict=True):
            with self.subTest(request=request):
                self.assertEqual(result['status'], 200)
                self.assertEqual(json.loads(result['body']), {
                    'gateway_authenticated': request.host.removesuffix(HTTPS) in gateway_apps,
                    'identity_spoofed': False,
                    'path': request.path,
                    'host': legacy_hosts.get(request.host, request.host),
                })

    def test_sibling_paths_remain_unreachable_after_authorization(self):
        siblings = (('radarr', '/sonarr/'), ('sonarr', '/radarr/'), ('prowlarr', '/radarr/'))
        self.assert_statuses([(Request(app + HTTPS, peer, path=path, cookie='fixture=mfa'), 404)
                              for (app, path), peer in product(siblings, (NEWARK, LEHIGH))])


if __name__ == '__main__':
    unittest.main()
