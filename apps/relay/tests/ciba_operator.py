"""Interactive, local-only PKCE sign-in and existing CIBA live runner.

Run in a private terminal. Credentials and tokens stay in process memory.
The existing Relay SPA must allow the exact localhost callback below.
"""

import base64
import getpass
import hashlib
import os
import secrets
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import requests

ROOT = Path(__file__).resolve().parents[3]
CALLBACK = 'http://localhost:3701/?appid=local.relay&rrdev=1'
AUDIENCE = 'https://relay-api.example.com'


def main():
    domain = input('Auth0 tenant domain (e.g. tenant.us.auth0.com): ').strip().lower()
    parts = urlsplit('https://' + domain)
    if not parts.hostname or parts.netloc != parts.hostname or not domain.endswith('.auth0.com') or parts.path:
        raise ValueError('Invalid Auth0 tenant domain.')
    spa_id = input('Relay SPA client ID: ').strip()
    ciba_id = input('Relay CIBA client ID: ').strip()
    ciba_secret = getpass.getpass('Relay CIBA client secret (hidden): ')
    if not all((spa_id, ciba_id, ciba_secret)):
        raise ValueError('All client credentials are required.')
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            query = parse_qs(urlsplit(self.path).query)
            if query.get('state') != [state] or not query.get('code') or len(query['code']) != 1:
                self.send_error(400)
                return
            result['code'] = query['code'][0]
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(b'Sign-in received. Return to your private terminal.')
            threading.Thread(target=self.server.shutdown, daemon=True).start()

    server = HTTPServer(('127.0.0.1', 3701), Callback)
    server.timeout = 1
    timer = threading.Timer(180, server.shutdown)
    timer.start()
    url = (
        'https://'
        + domain
        + '/authorize?'
        + urlencode(
            {
                'response_type': 'code',
                'client_id': spa_id,
                'redirect_uri': CALLBACK,
                'audience': AUDIENCE,
                'scope': 'openid profile',
                'state': state,
                'code_challenge': challenge,
                'code_challenge_method': 'S256',
                'prompt': 'login',
            }
        )
    )
    try:
        print('Opening Auth0 sign-in. Sign in as the enrolled administrator.', flush=True)
        if not webbrowser.open(url):
            raise RuntimeError('Could not open the sign-in browser.')
        server.serve_forever()
    finally:
        timer.cancel()
        server.server_close()
    if 'code' not in result:
        raise RuntimeError('Sign-in did not complete in time.')
    response = requests.post(
        'https://' + domain + '/oauth/token',
        json={
            'grant_type': 'authorization_code',
            'client_id': spa_id,
            'code_verifier': verifier,
            'code': result['code'],
            'redirect_uri': CALLBACK,
        },
        timeout=20,
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise RuntimeError('Auth0 could not exchange the sign-in code.')
    token = response.json().get('access_token')
    if not isinstance(token, str) or not token:
        raise RuntimeError('Auth0 did not return an API access token.')
    env = os.environ.copy()
    env.update(
        {
            'AUTH0_TEST_ISSUER': 'https://' + domain + '/',
            'AUTH0_TEST_API_AUDIENCE': AUDIENCE,
            'AUTH0_TEST_API_TOKEN': token,
            'AUTH0_TEST_CLIENT_ID': ciba_id,
            'AUTH0_TEST_CLIENT_SECRET': ciba_secret,
            'AUTH0_LIVE_TEST': 'I_ACCEPT_LIVE_READS',
            'AUTH0_LIVE_MUTATION': 'ciba',
            'AUTH0_TEST_CIBA_EXPECTED': 'token_received',
            'PYTHONPATH': str(ROOT / 'dist/server/Lib/site-packages'),
        }
    )
    print('Starting one CIBA request. Approve the Guardian notification.', flush=True)
    return subprocess.run(
        [sys.executable, str(ROOT / 'apps/relay/tests/ciba_runner_diagnostic.py')], env=env
    ).returncode


if __name__ == '__main__':
    try:
        code = main()
    except Exception as exc:
        print('CIBA setup failed:', type(exc).__name__, flush=True)
        code = 1
    input('Press Enter to close this private terminal.')
    sys.exit(code)
