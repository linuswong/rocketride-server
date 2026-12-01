"""Ephemeral interactive Relay and My Account authentication for an operator.

This is a local diagnostic helper, not a deployed Relay session boundary.
Tokens are returned only to trusted caller code and never printed or saved.
"""

import base64
import hashlib
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import requests

CALLBACK = 'http://localhost:3701/?appid=local.relay&rrdev=1'
RELAY_AUDIENCE = 'https://relay-api.example.com'
ACCOUNT_SCOPES = 'openid create:me:connected_accounts read:me:connected_accounts'


def _authorization_params(client_id, audience, scope, state, challenge):
    params = {
        'response_type': 'code',
        'client_id': client_id,
        'redirect_uri': CALLBACK,
        'audience': audience,
        'scope': scope,
        'state': state,
        'code_challenge': challenge,
        'code_challenge_method': 'S256',
    }
    if audience == RELAY_AUDIENCE:
        params['prompt'] = 'login'
    return params


def _sign_in(domain, client_id, audience, scope):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            if url.path != '/' or query.get('state') != [state] or len(query.get('code', [])) != 1:
                self.send_error(400)
                return
            result['code'] = query['code'][0]
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(b'Sign-in received. Return to the private operator terminal.')
            threading.Thread(target=self.server.shutdown, daemon=True).start()

    server = HTTPServer(('127.0.0.1', 3701), Callback)
    timer = threading.Timer(180, server.shutdown)
    url = (
        'https://'
        + domain
        + '/authorize?'
        + urlencode(_authorization_params(client_id, audience, scope, state, challenge))
    )
    try:
        timer.start()
        if not webbrowser.open(url):
            raise RuntimeError('Could not open sign-in.')
        server.serve_forever()
    finally:
        timer.cancel()
        server.server_close()
    if not result.get('code'):
        raise RuntimeError('Sign-in did not complete.')
    response = requests.post(
        'https://' + domain + '/oauth/token',
        json={
            'grant_type': 'authorization_code',
            'client_id': client_id,
            'code_verifier': verifier,
            'code': result['code'],
            'redirect_uri': CALLBACK,
        },
        timeout=20,
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise RuntimeError('Sign-in token exchange failed.')
    data = response.json()
    token = data.get('access_token') if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise RuntimeError('Sign-in token missing.')
    return token


def acquire_same_user_tokens(domain, client_id, validator_factory, *, sign_in=_sign_in):
    """Authenticate twice and verify both audiences, issuer and same subject."""
    parsed = urlsplit('https://' + domain) if isinstance(domain, str) else None
    if (
        not parsed
        or parsed.scheme != 'https'
        or parsed.netloc != parsed.hostname
        or not parsed.hostname
        or not parsed.hostname.endswith('.auth0.com')
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError('An Auth0-managed tenant domain is required.')
    if not isinstance(client_id, str) or not client_id.strip() or not callable(validator_factory):
        raise ValueError('A Relay SPA client and validator are required.')
    issuer = 'https://' + domain + '/'
    account_audience = issuer + 'me/'
    print('Sign in as the test employee for Relay API access.', flush=True)
    api_token = sign_in(domain, client_id, RELAY_AUDIENCE, 'openid profile')
    api_identity = validator_factory(issuer, RELAY_AUDIENCE).verify(api_token)
    print('Requesting My Account access; use the same employee if prompted.', flush=True)
    account_token = sign_in(domain, client_id, account_audience, ACCOUNT_SCOPES)
    account_identity = validator_factory(issuer, account_audience).verify(account_token)
    if (
        not api_identity.subject
        or api_identity.subject != account_identity.subject
        or api_identity.issuer != issuer
        or account_identity.issuer != issuer
    ):
        raise ValueError('Authenticated identities do not match.')
    return api_token, account_token
