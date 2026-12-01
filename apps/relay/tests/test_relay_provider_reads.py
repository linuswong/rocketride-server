"""The silent path uses only the old link's exact provider account."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from relay_connections import PROVIDERS, PreviewConnections, SlackAcceptance, _diagnostic_slack_vault
from relay_provider_reads import PreviewProviderReads, ProviderBindingUnavailable, ProviderRead
from slack_operator import load
from slack_operator_callback import PreviewAuthenticationError, PreviewVerificationRequired

ISSUER = 'https://demo.auth0.com/'
SUBJECT = 'demo-owner'
ORG = 'demo-pilot'


@pytest.fixture
def delegated(tmp_path, monkeypatch):
    module = load('relay_test_background_vault', 'token_vault/client.py')
    authorizer = Mock(issuer=ISSUER)
    authorizer.verify.side_effect = lambda api: SimpleNamespace(issuer=ISSUER, subject=api.removeprefix('api:'))
    accounts = Mock()
    provider = ProviderRead('fixture', ('read',), Mock(return_value='provider-account-a'))
    body = Mock(status_code=200)
    body.json.return_value = {'access_token': 'fixture-provider-token', 'scope': 'openid read'}
    post = Mock(return_value=body)
    monkeypatch.setattr(module.requests, 'post', post)
    vault = module.TokenVault(ISSUER, 'test-client', 'test-secret', authorizer)

    def reopen(organization=ORG, *, slack_single_account=False):
        return PreviewProviderReads(
            tmp_path / 'state.sqlite',
            ISSUER,
            SUBJECT,
            organization,
            accounts,
            vault,
            {'drive': provider, 'slack': replace(provider, use_login_hint=not slack_single_account)},
        )

    return SimpleNamespace(
        reopen=reopen,
        accounts=accounts,
        post=post,
        body=body,
        provider=provider,
        error=module.VaultError,
    )


def test_enrollment_and_reopen_use_exact_account_and_current_token(delegated):
    delegated.reopen().observe('drive', 'api:' + SUBJECT, 'fixture-account-api', 'linked-a')
    assert delegated.accounts.select_unique.call_count == 2
    assert 'login_hint' not in delegated.post.call_args_list[0].kwargs['json']
    assert delegated.post.call_args.kwargs['json']['login_hint'] == 'provider-account-a'
    delegated.accounts.reset_mock()
    read = Mock(return_value={'result': True})
    restored = delegated.reopen()
    assert restored.execute('drive', 'api:' + SUBJECT, read) == ('linked-a', {'result': True})
    assert delegated.post.call_args.kwargs['json']['subject_token'] == 'api:' + SUBJECT
    delegated.accounts.select_unique.assert_not_called()
    assert not delegated.reopen('other-org').is_bound('drive')
    read.assert_called_once()


def test_slack_connection_level_binding_requires_offline_grant_and_rechecks_provider(delegated):
    hinted = delegated.reopen()
    api = 'api:' + SUBJECT
    hinted.observe('slack', api, 'my-account', 'linked-a')
    unhinted = delegated.reopen(slack_single_account=True)
    assert not unhinted.is_bound('slack')
    delegated.accounts.select_unique.return_value = {'access_type': 'online'}
    with pytest.raises(ProviderBindingUnavailable, match='connected-account verification'):
        unhinted.observe('slack', api, 'my-account', 'linked-a')
    delegated.accounts.select_unique.return_value = {'access_type': 'offline'}
    unhinted.observe('slack', api, 'my-account', 'linked-a')
    delegated.accounts.select_unique.reset_mock()
    read = Mock(return_value={'answer': 'verified'})
    assert unhinted.execute('slack', api, read) == ('linked-a', {'answer': 'verified'})
    assert 'login_hint' not in delegated.post.call_args.kwargs['json']
    delegated.accounts.select_unique.assert_not_called()
    assert not hinted.is_bound('slack')
    read.reset_mock()
    delegated.provider.identify.return_value = 'different-provider-account'
    with pytest.raises(delegated.error):
        unhinted.execute('slack', api, read)
    read.assert_not_called()


def test_slack_probe_checks_the_returned_identity_without_enrolling(delegated):
    service = delegated.reopen()
    assert service.probe_slack('api:' + SUBJECT) is True
    assert 'login_hint' not in delegated.post.call_args.kwargs['json']
    delegated.provider.identify.assert_called_once_with('fixture-provider-token')
    delegated.accounts.select_unique.assert_not_called()
    assert not service.is_bound('slack')
    delegated.provider.identify.side_effect = PermissionError('Linked workspace or member does not match.')
    with pytest.raises(delegated.error):
        service.probe_slack('api:' + SUBJECT)
    with pytest.raises(delegated.error):
        service.probe_slack('api:other-employee')
    delegated.provider.identify.reset_mock()
    delegated.body.status_code = 401
    with pytest.raises(delegated.error):
        service.probe_slack('api:' + SUBJECT)
    delegated.provider.identify.assert_not_called()
    assert not service.is_bound('slack')


def test_slack_probe_is_one_shot_and_keeps_normal_status_gates():
    validator = Mock()
    validator.verify.return_value = SimpleNamespace(subject='other-employee')
    organizations = Mock()
    organizations.request.return_value = {'result': {'id': 'owner-id', 'role': 'owner'}}
    background = Mock(providers={'slack': object()})
    background.execute.side_effect = PermissionError('No enrollment')
    host = PreviewConnections(
        Mock(),
        Mock(),
        validator=validator,
        organizations=organizations,
        slack_test=SlackAcceptance(SUBJECT, ('read',), Mock(), ORG),
        background=background,
        probe_slack=True,
    )
    request = {'action': 'background_status'}
    with pytest.raises(PermissionError):
        host.operation(request, 'api', None)
    background.probe_slack.assert_not_called()
    validator.verify.return_value = SimpleNamespace(subject=SUBJECT)
    for _ in range(2):
        assert host.operation(request, 'api', None)['slack'] == 'verification_required'
    background.probe_slack.assert_called_once_with('api')


def test_disconnect_probe_targets_the_single_verified_slack_link_once():
    validator = Mock()
    principal = SimpleNamespace(subject=SUBJECT)
    validator.verify.return_value = principal
    organizations = Mock()
    organizations.request.return_value = {'result': {'role': 'owner'}}
    accounts = Mock()
    accounts._identity.return_value = principal
    link = {'id': 'slack-test-link', 'scopes': ['read']}
    accounts.list_accounts.side_effect = [[link], []]
    background = Mock()
    background.probe_slack.side_effect = [True, PermissionError('Vault denied')]
    host = PreviewConnections(
        accounts,
        Mock(),
        validator=validator,
        organizations=organizations,
        slack_test=SlackAcceptance(SUBJECT, ('read',), Mock(), ORG),
        background=background,
        test_slack_disconnect=True,
    )
    request = {'action': 'disconnect_slack_test'}
    with pytest.raises(PreviewAuthenticationError):
        host.operation(request, 'api', None)
    accounts.delete_account.assert_not_called()
    assert host.operation(request, 'api', 'my-account') == {'status': 'not_connected'}
    with pytest.raises(PermissionError):
        host.operation(request, 'api', 'my-account')
    accounts.delete_account.assert_called_once_with('api', 'my-account', link['id'])
    background.forget.assert_called_once_with('slack')


@pytest.mark.parametrize('provider', ['slack', 'drive'])
def test_pilot_diagnostics_preserve_exact_exchange_and_scope_options(provider):
    original = Mock(side_effect=lambda _api, _connection, use, **_options: use('employee', 'provider-token'))
    vault = _diagnostic_slack_vault(SimpleNamespace(execute=original))
    authorize = Mock(return_value=True)
    result = vault.execute(
        'api-token',
        PROVIDERS[provider][0],
        lambda _principal, _credential: {'answer': 'verified'},
        authorize=authorize,
        login_hint='linked-account',
        required_scopes=('read',),
    )
    assert result == {'answer': 'verified'}
    assert original.call_args.kwargs == {
        'authorize': authorize,
        'login_hint': 'linked-account',
        'required_scopes': ('read',),
    }


@pytest.mark.parametrize(
    'failure', ['wrong_user', 'wrong_provider', 'revoked', 'missing_scope', 'ambiguous', 'different_link']
)
def test_denials_withhold_the_provider_operation(delegated, failure):
    service = delegated.reopen()
    api = 'api:' + SUBJECT
    if failure == 'ambiguous':
        delegated.accounts.select_unique.side_effect = PermissionError('multiple accounts')
        with pytest.raises(ProviderBindingUnavailable, match='connected-account verification'):
            service.observe('drive', api, 'fixture-account-api', 'linked-a')
        assert not service.is_bound('drive')
        delegated.post.assert_not_called()
        return
    service.observe('drive', api, 'fixture-account-api', 'linked-a')

    read = Mock()
    if failure == 'wrong_user':
        api = 'api:other-employee'
    elif failure == 'wrong_provider':
        delegated.provider.identify.return_value = 'provider-account-b'
    elif failure == 'revoked':
        delegated.body.status_code = 401
    elif failure == 'missing_scope':
        delegated.body.json.return_value = {'access_token': 'fixture-provider-token', 'scope': 'openid'}
    elif failure == 'different_link':
        service.forget('drive')
    with pytest.raises((delegated.error, PermissionError)):
        service.execute('drive', api, read, expected_account='linked-a')
    read.assert_not_called()


def test_api_only_route_requires_pilot_owner_organization_and_binding():
    validator = Mock()
    validator.verify.return_value = SimpleNamespace(subject=SUBJECT)
    accounts = Mock()
    org = Mock()
    org.request.return_value = {'result': {'id': 'owner-id', 'role': 'owner'}}
    background = Mock()
    background.is_bound.return_value = False
    slack = SlackAcceptance(SUBJECT, ('read',), Mock(), ORG, ask=Mock(return_value={'answer': 'fixture'}))
    host = PreviewConnections(
        accounts, Mock(), validator=validator, organizations=org, slack_test=slack, background=background
    )
    payload = {'action': 'ask_slack_test', 'organization_id': ORG, 'question': 'test'}
    with pytest.raises(PreviewVerificationRequired):
        host.operation(payload, 'api', None)
    with pytest.raises(PermissionError):
        host.operation({**payload, 'organization_id': 'different-org'}, 'api', None)
    with pytest.raises(PreviewAuthenticationError):
        host.operation({'action': 'start', 'provider': 'slack'}, 'api', None)
    background.is_bound.return_value = True
    assert host.operation(payload, 'api', None) == {'answer': 'fixture'}
    slack.ask.assert_called_once_with('api', None, 'test', background=background)
    org.request.return_value = {'result': {'id': 'owner-id', 'role': 'employee'}}
    with pytest.raises(PermissionError):
        host.operation(payload, 'api', None)
    accounts._identity.assert_not_called()
