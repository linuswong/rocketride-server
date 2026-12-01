"""Interactive, operator-only Connected Accounts and Slack read diagnostic."""

import getpass
import importlib.util
import json
import logging
import re
import sys
import tempfile
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

from slack_operator_auth import RELAY_AUDIENCE, acquire_same_user_tokens
from slack_operator_callback import CALLBACK, LocalConsentCallback

ROOT = Path(__file__).resolve().parents[3]
NODE = ROOT / 'nodes/src/nodes/tool_auth0'
DEFAULTS_FILE = ROOT / 'build/relay-slack-operator.json'
# Slack requires the legacy Sign in with Slack identity scope to be requested
# separately from channel scopes. The subsequent account check still requires
# all four channel scopes; never treat identity-only consent as read access.
CONNECT_SCOPES = ('identity.basic',)
sys.path.insert(0, str(ROOT / 'nodes/src'))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, NODE / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def ask(label):
    if DEFAULTS_FILE.is_file():
        defaults = json.loads(DEFAULTS_FILE.read_text(encoding='utf-8'))
        value = defaults.get(label) if isinstance(defaults, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    value = input(label + ': ').strip()
    if not value:
        raise ValueError('Required operator configuration missing.')
    return value


def install_account_diagnostics(requests_module):
    """Emit only an allowlisted route, status and response-shape classification."""
    original = requests_module.request

    def wrapped(method, url, **kwargs):
        path = urlsplit(url).path
        allowed = {
            '/me/v1/connected-accounts/accounts',
            '/me/v1/connected-accounts/connect',
            '/me/v1/connected-accounts/complete',
        }
        response = original(method, url, **kwargs)
        if path in allowed:
            print(f'My Account diagnostic: {method} {path.rsplit("/", 1)[-1]} HTTP {response.status_code}.', flush=True)
            if path.endswith('/accounts') and response.status_code == 200:
                try:
                    body = response.json()
                    entries = body.get('accounts') if isinstance(body, dict) else None
                    valid = isinstance(entries, list) and all(
                        isinstance(item, dict)
                        and isinstance(item.get('id'), str)
                        and isinstance(item.get('connection'), str)
                        and isinstance(item.get('scopes'), list)
                        and all(isinstance(scope, str) for scope in item['scopes'])
                        for item in entries
                    )
                    print(f'My Account account response shape: {"valid" if valid else "unexpected"}.', flush=True)
                    if valid:
                        for item in entries:
                            if item['connection'] == 'sign-in-with-slack':
                                access = item.get('access_type')
                                access = access if access in ('online', 'offline') else 'unspecified'
                                selector = isinstance(item.get('user_id'), str) and bool(item['user_id'])
                                print(
                                    f'Slack connected-account grant: {access}; provider user ID present={selector}.',
                                    flush=True,
                                )
                except (ValueError, TypeError):
                    print('My Account account response shape: invalid JSON.', flush=True)
        return response

    requests_module.request = wrapped


def install_vault_diagnostics(requests_module):
    """Report only allowlisted Vault OAuth failure categories, never response bodies."""
    original = requests_module.post
    errors = {
        'invalid_request',
        'invalid_client',
        'unauthorized_client',
        'invalid_grant',
        'invalid_scope',
        'access_denied',
        'mfa_required',
        'federated_connection_refresh_token_not_found',
        'federated_connection_access_token_not_found',
        'federated_connection_not_found',
        'server_error',
        'temporarily_unavailable',
        'unsupported_grant_type',
    }
    grant = 'urn:auth0:params:oauth:grant-type:token-exchange:federated-connection-access-token'

    def wrapped(url, **kwargs):
        response = original(url, **kwargs)
        payload = kwargs.get('json')
        if urlsplit(url).path == '/oauth/token' and isinstance(payload, dict) and payload.get('grant_type') == grant:
            if response.status_code == 200:
                print('Token Vault diagnostic: HTTP 200.', flush=True)
            else:
                try:
                    body = response.json()
                    error = body.get('error') if isinstance(body, dict) else None
                except ValueError:
                    error = None
                error = error if isinstance(error, str) and error in errors else 'other_or_missing'
                print(f'Token Vault diagnostic: HTTP {response.status_code}; error={error}.', flush=True)
        return response

    requests_module.post = wrapped


def main():
    logging.getLogger('slack_sdk').setLevel(logging.CRITICAL)
    if DEFAULTS_FILE.is_file():
        print('Using saved local administrator test settings; credentials are still entered privately.', flush=True)
    edge = Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
    if sys.platform == 'win32' and edge.is_file():
        webbrowser.register('relay-local-edge', None, webbrowser.BackgroundBrowser(str(edge)), preferred=True)
    domain = ask('Auth0 tenant domain')
    spa_id = ask('Relay SPA client ID')
    vault_id = ask('Custom API Client ID')
    vault_secret = getpass.getpass('Custom API Client secret (hidden): ')
    if not vault_secret:
        raise ValueError('Client secret missing.')
    identity = load('slack_operator_identity', 'authentication/token_validator.py')
    accounts_module = load('slack_operator_accounts', 'token_vault/connected_accounts.py')
    vault_module = load('slack_operator_vault', 'token_vault/client.py')
    slack = load('slack_operator_adapter', 'token_vault/slack.py')
    fga_module = load('slack_operator_fga', 'fga/client.py')
    install_account_diagnostics(accounts_module.requests)
    install_vault_diagnostics(vault_module.requests)

    api_token, account_token = acquire_same_user_tokens(domain, spa_id, identity.AccessTokenValidator)
    issuer = 'https://' + domain + '/'
    api_validator = identity.AccessTokenValidator(issuer, RELAY_AUDIENCE)
    account_validator = identity.AccessTokenValidator(issuer, issuer + 'me/')
    principal = api_validator.verify(api_token)
    print('Relay and My Account identity match: PASS.', flush=True)
    expected_sub = ask('Trusted Auth0 subject for this employee')
    if principal.subject != expected_sub:
        raise ValueError('Employee identity does not match trusted mapping.')
    expected_team = ask('Expected Slack workspace ID')
    expected_user = ask('Expected Slack member ID')
    channel = ask('Approved Slack channel ID')
    if (
        not re.fullmatch(r'T[A-Z0-9]{1,31}', expected_team)
        or not re.fullmatch(r'[UW][A-Z0-9]{1,31}', expected_user)
        or not re.fullmatch(r'[CG][A-Z0-9]{1,31}', channel)
    ):
        raise ValueError('Invalid Slack workspace, member or channel ID.')
    expected_marker = ask('Expected synthetic message marker')
    if expected_marker not in ('RELAY-MECH-4821', 'RELAY-SPON-8264', 'RELAY-LEAD-9153'):
        raise ValueError('Unrecognized synthetic marker.')

    accounts = accounts_module.ConnectedAccounts(issuer, api_validator, account_validator, CALLBACK)
    cert = ROOT / 'build/relay-slack-tls/localhost.pem'
    key = ROOT / 'build/relay-slack-tls/localhost-key.pem'
    existing = accounts.list_accounts(api_token, account_token, 'sign-in-with-slack')
    if len(existing) > 1:
        raise ValueError('Multiple Slack accounts are ambiguous.')
    if existing:
        account_id = existing[0]['id']
        print('Existing unique connected account found.', flush=True)
    else:
        with tempfile.TemporaryDirectory(prefix='relay-slack-') as temp:
            workflow = accounts_module.ConnectionWorkflow(accounts, Path(temp) / 'connection.sqlite')
            with LocalConsentCallback(cert, key) as callback:
                consent_url = workflow.initiate(api_token, account_token, 'sign-in-with-slack', list(CONNECT_SCOPES))
                print('Complete Slack authorization in your browser.', flush=True)
                if not webbrowser.open(consent_url):
                    raise RuntimeError('Could not open consent browser.')
                state, code = callback.wait()
                result = workflow.complete(api_token, account_token, state, code)
        account_id = result['id']
        print('Connected Accounts consent and single-use state: PASS.', flush=True)
    selected = accounts.select_unique(api_token, account_token, 'sign-in-with-slack', account_id)
    granted_scopes = set(selected['scopes'])
    missing_scopes = [scope for scope in slack.SLACK_SCOPES if scope not in granted_scopes]
    print('Connected account ownership: PASS.', flush=True)
    print(
        'Connected account channel scopes: ' + (', '.join(missing_scopes) + ' missing' if missing_scopes else 'PASS'),
        flush=True,
    )
    vault = vault_module.TokenVault(issuer, vault_id, vault_secret, api_validator)

    def preflight(user, provider_token):
        print('Checking delegated Slack token and identity.', flush=True)
        if user.subject != expected_sub or not provider_token.startswith(('xoxp-', 'xoxe.xoxp-')):
            print('Slack diagnostic: token family or user mismatch.', flush=True)
            raise ValueError('Unrecognized Slack user-token family.')
        try:
            info = slack._client_type()('tool_slack', {'token': provider_token}, {}).check_connection()
        except Exception as exc:
            allowed = {
                'SlackAuthenticationError',
                'SlackMissingScopeError',
                'SlackBadRequestError',
                'SlackServerError',
                'SlackRateLimitError',
            }
            category = type(exc).__name__ if type(exc).__name__ in allowed else 'other'
            print(f'Slack diagnostic: auth.test failed ({category}).', flush=True)
            raise
        return not info.get('bot_id') and info.get('team_id') == expected_team and info.get('user_id') == expected_user

    if vault.execute(api_token, 'sign-in-with-slack', preflight) is not True:
        raise ValueError('Slack identity does not match the trusted mapping.')
    print('Token Vault exchange and Slack auth.test identity: PASS.', flush=True)
    if missing_scopes:
        print('Channel read stopped: connected account lacks required scope evidence.', flush=True)
        return 2

    print('Enter the trusted FGA mapping and read-only client for this employee and channel.', flush=True)
    fga_url = ask('FGA regional API URL')
    store_id = ask('FGA store ID')
    model_id = ask('FGA model ID')
    fga_client_id = ask('FGA read-only client ID')
    fga_secret = getpass.getpass('FGA read-only client secret (hidden): ')
    fga_subject = ask('Trusted FGA subject for this employee')
    fga_relation = ask('Trusted FGA relation for this channel')
    fga_resource = ask('Trusted FGA resource for this channel')
    if not fga_secret:
        raise ValueError('FGA client secret missing.')

    supplier = fga_module.ClientCredentials(fga_client_id, fga_secret, fga_url.rstrip('/') + '/')
    try:
        fga = fga_module.FgaClient(fga_url, store_id, model_id, supplier)
        decision = fga.check(subject=fga_subject, relation=fga_relation, resource=fga_resource)
        print(f'FGA decision: {"allowed" if decision else "denied"}.', flush=True)
        if not decision:
            return 2

        class UserCredentialVault:
            def execute(self, token, connection, operation, *, authorize):
                def guarded(user, provider_token):
                    if not provider_token.startswith(('xoxp-', 'xoxe.xoxp-')):
                        raise ValueError('Provider token is not a recognized Slack user-token family.')
                    print('Token Vault exchange and user-token family check: PASS.', flush=True)
                    return operation(user, provider_token)

                return vault.execute(token, connection, guarded, authorize=authorize)

        def authorize(user, requested_channel):
            return (
                user.subject == expected_sub
                and requested_channel == channel
                and fga.check(subject=fga_subject, relation=fga_relation, resource=fga_resource) is True
            )

        def verify_identity(user, selected_account, info):
            ok = (
                user.subject == expected_sub
                and selected_account == account_id
                and info.get('team_id') == expected_team
                and info.get('user_id') == expected_user
            )
            print(f'Slack auth.test identity mapping: {"PASS" if ok else "FAIL"}.', flush=True)
            return ok

        data = slack.read_connected(
            UserCredentialVault(),
            accounts,
            api_token,
            account_token,
            account_id,
            channel,
            authorize=authorize,
            verify_identity=verify_identity,
        )
        matches = [m for m in data['messages'] if isinstance(m, dict) and expected_marker in str(m.get('text') or '')]
        print('Slack channel history: PASS.', flush=True)
        print(
            f'Synthetic marker {expected_marker}: {"FOUND" if matches else "NOT FOUND in returned history"}.',
            flush=True,
        )
        return 0 if matches else 1
    finally:
        supplier.close()


if __name__ == '__main__':
    try:
        status = main()
    except Exception as exc:
        print(f'Operator test stopped ({type(exc).__name__}); sensitive details withheld.', flush=True)
        status = 1
    input('Press Enter to close this private terminal.')
    sys.exit(status)
