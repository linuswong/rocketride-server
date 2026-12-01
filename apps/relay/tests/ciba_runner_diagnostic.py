"""Run the existing live runner with allowlisted, token-free HTTP diagnostics."""

import runpy
import sys
from pathlib import Path
from urllib.parse import urlsplit

import requests

ROOT = Path(__file__).resolve().parents[3]
original_post = requests.post
safe_errors = {
    'invalid_request',
    'invalid_client',
    'unauthorized_client',
    'unsupported_grant_type',
    'invalid_grant',
    'invalid_scope',
    'access_denied',
    'authorization_pending',
    'slow_down',
    'expired_token',
    'server_error',
    'temporarily_unavailable',
    'login_required',
    'mfa_required',
    'insufficient_scope',
}


def diagnostic_post(url, *args, **kwargs):
    path = urlsplit(url).path
    try:
        response = original_post(url, *args, **kwargs)
    except requests.RequestException:
        if path in ('/bc-authorize', '/oauth/token'):
            print(f'Auth0 diagnostic: {path}: network or TLS failure.', flush=True)
        raise
    if path in ('/bc-authorize', '/oauth/token'):
        if path == '/bc-authorize' and response.status_code == 200:
            print('Auth0 diagnostic: backchannel request accepted.', flush=True)
        elif response.status_code != 200:
            try:
                error = response.json().get('error')
            except (ValueError, AttributeError):
                error = None
            if error not in ('authorization_pending', 'slow_down'):
                category = error if isinstance(error, str) and error in safe_errors else 'other_or_missing'
                print(f'Auth0 diagnostic: {path}: HTTP {response.status_code}; error={category}.', flush=True)
    return response


requests.post = diagnostic_post
sys.argv = [str(ROOT / 'nodes/test/tool_auth0/live_trusted.py'), 'ciba']
runpy.run_path(sys.argv[0], run_name='__main__')
