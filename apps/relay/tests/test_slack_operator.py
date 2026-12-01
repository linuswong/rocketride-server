"""Operator flow guards using synthetic identities and providers."""

from types import SimpleNamespace

import slack_operator as operator


def test_operator_checks_ownership_identity_and_fga_before_read(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(operator, 'DEFAULTS_FILE', tmp_path / 'missing.json')
    subject = 'auth0|admin'
    principal = SimpleNamespace(subject=subject, issuer='https://tenant.us.auth0.com/')
    prompts = iter(
        [
            'tenant.us.auth0.com',
            'spa',
            'vault-client',
            subject,
            'T123',
            'U123',
            'C123',
            'RELAY-MECH-4821',
            'https://api.us1.fga.dev',
            'STORE1',
            'MODEL1',
            'fga-client',
            'user:admin',
            'can_view',
            'channel:mech',
        ]
    )
    monkeypatch.setattr(operator, 'ask', lambda label: next(prompts))
    monkeypatch.setattr(operator.getpass, 'getpass', lambda label: 'synthetic-secret')
    monkeypatch.setattr(operator, 'acquire_same_user_tokens', lambda *args: ('api-token', 'account-token'))
    checks = []

    class Validator:
        def __init__(self, *_args):
            pass

        def verify(self, token):
            return principal

    class Accounts:
        def __init__(self, *_args):
            pass

        def list_accounts(self, *_args):
            return [{'id': 'account'}]

        def select_unique(self, *args):
            checks.append('ownership')
            return {'id': 'account', 'scopes': ['channels:read', 'channels:history', 'groups:read', 'groups:history']}

    class Vault:
        def __init__(self, *_args):
            pass

        def execute(self, token, connection, operation, *, authorize=None):
            if authorize is not None:
                assert authorize(principal) is True
            return operation(principal, 'xoxp-synthetic')

    class Supplier:
        def __init__(self, *_args):
            pass

        def close(self):
            checks.append('closed')

    class Fga:
        def __init__(self, *_args):
            pass

        def check(self, **kwargs):
            checks.append('fga')
            return True

    class SlackClient:
        def __init__(self, *_args):
            pass

        def check_connection(self):
            return {'team_id': 'T123', 'user_id': 'U123', 'bot_id': None}

    def read(vault, accounts, api, account, account_id, channel, *, authorize, verify_identity):
        assert authorize(principal, channel) is True
        assert verify_identity(principal, account_id, SlackClient().check_connection()) is True
        checks.append('read')
        return {'messages': [{'text': 'RELAY-MECH-4821'}]}

    modules = {
        'authentication/token_validator.py': SimpleNamespace(AccessTokenValidator=Validator),
        'token_vault/connected_accounts.py': SimpleNamespace(ConnectedAccounts=Accounts, requests=SimpleNamespace()),
        'token_vault/client.py': SimpleNamespace(TokenVault=Vault, requests=SimpleNamespace()),
        'token_vault/slack.py': SimpleNamespace(
            SLACK_SCOPES=('channels:read', 'channels:history', 'groups:read', 'groups:history'),
            _client_type=lambda: SlackClient,
            read_connected=read,
        ),
        'fga/client.py': SimpleNamespace(ClientCredentials=Supplier, FgaClient=Fga),
    }
    monkeypatch.setattr(operator, 'load', lambda name, path: modules[path])
    monkeypatch.setattr(operator, 'install_account_diagnostics', lambda requests: None)
    monkeypatch.setattr(operator, 'install_vault_diagnostics', lambda requests: None)
    assert operator.main() == 0
    assert checks == ['ownership', 'fga', 'fga', 'read', 'closed']
    assert 'Synthetic marker RELAY-MECH-4821: FOUND.' in capsys.readouterr().out


def test_identity_consent_is_separate_from_channel_scopes():
    assert operator.CONNECT_SCOPES == ('identity.basic',)


def test_diagnostics_do_not_print_provider_response_or_headers(capsys):
    response = SimpleNamespace(status_code=400, json=lambda: {'error': 'synthetic-secret'})
    requests = SimpleNamespace(request=lambda *args, **kwargs: response)
    operator.install_account_diagnostics(requests)
    requests.request(
        'GET',
        'https://tenant.auth0.com/me/v1/connected-accounts/accounts',
        headers={'Authorization': 'synthetic-secret'},
    )
    output = capsys.readouterr().out
    assert 'HTTP 400' in output
    assert 'synthetic-secret' not in output


def test_vault_diagnostics_only_print_allowlisted_errors(capsys):
    response = SimpleNamespace(status_code=401, json=lambda: {'error': 'synthetic-secret'})
    requests = SimpleNamespace(post=lambda *args, **kwargs: response)
    operator.install_vault_diagnostics(requests)
    requests.post(
        'https://tenant.auth0.com/oauth/token',
        json={
            'grant_type': 'urn:auth0:params:oauth:grant-type:token-exchange:federated-connection-access-token',
            'client_secret': 'synthetic-secret',
        },
    )
    output = capsys.readouterr().out
    assert 'HTTP 401; error=other_or_missing' in output
    assert 'synthetic-secret' not in output
