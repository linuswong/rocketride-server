"""Test the local linking host with synthetic identities and callbacks."""

import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from relay_connections import (
    DRIVE_SCOPE,
    MECHANICAL_MARKER,
    PreparedRules,
    PreviewConnections,
    SlackAcceptance,
    _check_slack_history,
    mechanical_marker_answer,
    selected_project_sources,
)
from relay_organizations_preview import PreviewOrganizations
from slack_operator import load
from slack_operator_callback import CALLBACK, PreviewAuthenticationError, PreviewUnavailableError
from test_memberships import relay as relay


def test_slack_history_crosses_the_token_vault_json_boundary():
    vault = load('relay_fixture_vault', 'token_vault/client.py')
    retained = {('https://app.slack.com/archives/C123/p1795500000000001', 'a' * 64)}
    index = Mock()
    index.history_access.return_value = retained
    selected = Mock(return_value={'C123'})

    def exchange(api, account, operation):
        assert (api, account) == ('fixture-api', 'fixture-account')
        return vault._safe_result(operation('fixture-provider'), ('fixture-api', 'fixture-provider'))

    assert (
        _check_slack_history(exchange, index, 'fixture-api', 'fixture-account', retained, selected=selected) == retained
    )
    index.history_access.assert_called_once_with(retained, 'fixture-provider', selected=selected)
    index.history_access.return_value = set()
    assert _check_slack_history(exchange, index, 'fixture-api', 'fixture-account', retained) == set()
    assert _check_slack_history(Mock(return_value=None), index, 'fixture-api', 'fixture-account', retained) is None


@pytest.fixture
def linking():
    accounts = Mock()
    accounts._identity.return_value = SimpleNamespace(subject='synthetic-employee')
    accounts.list_accounts.return_value = []
    workflow = Mock()
    workflow.begin.return_value = ('https://demo.auth0.com/connect?ticket=synthetic', 'synthetic-state')
    return PreviewConnections(accounts, workflow, validator=Mock()), accounts, workflow


def test_completion_requires_original_subject_tokens_and_callback_and_is_single_use(linking):
    host, accounts, workflow = linking
    tokens = ('synthetic-api', 'synthetic-account')
    state = host.operation({'action': 'start', 'provider': 'slack'}, *tokens)['state']
    finish = {'action': 'finish', 'state': state}
    assert host.operation(finish, *tokens) == {'status': 'authorizing'}
    assert not host.receive('unknown-state', 'test-code')
    assert host.receive(state, 'test-code')
    assert not host.receive(state, 'replayed-code')
    with pytest.raises(ValueError):
        host.operation(finish, 'other-employee', tokens[1])
    workflow.complete.assert_not_called()
    accounts.list_accounts.return_value = [{'scopes': ['identity.basic']}]
    assert host.operation(finish, *tokens) == {'status': 'connected'}
    workflow.begin.assert_called_once_with(*tokens, 'sign-in-with-slack', ['identity.basic'])
    workflow.complete.assert_called_once_with(*tokens, state, 'test-code')
    with pytest.raises(ValueError):
        host.operation(finish, *tokens)


def test_google_drive_requests_only_readonly(linking):
    host, _, workflow = linking
    tokens = ('synthetic-api', 'synthetic-account')
    host.operation({'action': 'start', 'provider': 'drive'}, *tokens)
    workflow.begin.assert_called_once_with(*tokens, 'google-oauth2', [DRIVE_SCOPE])


def test_organization_preview_links_slack_without_enabling_live_chat(linking):
    _, accounts, workflow = linking
    chat = Mock()
    host = PreviewConnections(accounts, workflow, validator=Mock(), chat=chat, organizations=Mock())
    tokens = ('synthetic-api', 'synthetic-account')
    assert host.operation({'action': 'status'}, *tokens) == {'slack': 'not_connected'}
    accounts.list_accounts.assert_called_once_with(*tokens, 'sign-in-with-slack')

    with pytest.raises(ValueError):
        host.operation({'action': 'start', 'provider': 'drive'}, *tokens)
    with pytest.raises(PreviewUnavailableError):
        host.operation({'action': 'ask', 'question': 'Preview Slack question'}, *tokens)
    chat.answer.assert_not_called()
    workflow.begin.assert_not_called()

    state = host.operation({'action': 'start', 'provider': 'slack'}, *tokens)['state']
    assert host.receive(state, 'test-code')
    accounts.list_accounts.return_value = [{'scopes': ['identity.basic']}]
    assert host.operation({'action': 'finish', 'state': state}, *tokens) == {'status': 'connected'}
    workflow.complete.assert_called_once_with(*tokens, state, 'test-code')


def test_organization_preview_can_opt_in_to_google_linking_and_read_consent(linking):
    _, accounts, workflow = linking
    chat = Mock()
    host = PreviewConnections(accounts, workflow, validator=Mock(), chat=chat, organizations=Mock(), link_drive=True)
    tokens = ('synthetic-api', 'synthetic-account')
    accounts.list_accounts.side_effect = lambda _, __, connection=None: (
        [{'connection': 'google-oauth2', 'scopes': ['openid']}] if connection in (None, 'google-oauth2') else []
    )
    assert host.operation({'action': 'status'}, *tokens)['drive'] == 'permission_required'
    assert host.operation({'action': 'start', 'provider': 'drive'}, *tokens) == {'status': 'permission_required'}
    workflow.begin.assert_not_called()
    state = host.operation({'action': 'start_drive_read', 'provider': 'drive'}, *tokens)['state']
    workflow.begin.assert_called_once_with(*tokens, 'google-oauth2', [DRIVE_SCOPE])
    assert host.receive(state, 'drive-read-code')
    accounts.list_accounts.side_effect = None
    accounts.list_accounts.return_value = [{'scopes': [DRIVE_SCOPE]}]
    assert host.operation({'action': 'finish', 'state': state}, *tokens) == {'status': 'connected'}
    assert host.operation({'action': 'start_drive_read', 'provider': 'drive'}, *tokens) == {'status': 'connected'}
    workflow.begin.assert_called_once()
    with pytest.raises(PreviewUnavailableError):
        host.operation({'action': 'ask', 'question': 'Drive fixture question'}, *tokens)
    chat.answer.assert_not_called()


def test_slack_marker_check_requires_opt_in_and_same_user(linking):
    default_host, accounts, workflow = linking
    tokens = ('synthetic-api', 'synthetic-account')
    action = {'action': 'verify_slack_test'}
    with pytest.raises(PreviewUnavailableError):
        default_host.operation(action, *tokens)
    check = Mock(return_value={'answer': 'Synthetic verification.'})
    test = SlackAcceptance('synthetic-employee', ('channels:history',), check)
    host = PreviewConnections(accounts, workflow, validator=Mock(), organizations=Mock(), slack_test=test)
    accounts._identity.side_effect = ValueError('Mismatched users.')
    with pytest.raises(PreviewAuthenticationError):
        host.operation(action, *tokens)
    check.assert_not_called()
    accounts._identity.side_effect = None
    assert host.operation(action, *tokens) == {'answer': 'Synthetic verification.'}
    check.assert_called_once_with(*tokens)


def test_slack_read_consent_is_separate_and_limited_to_test_identity(linking):
    _, accounts, workflow = linking
    tokens = ('synthetic-api', 'synthetic-account')
    test = SlackAcceptance('synthetic-employee', ('channels:history',), Mock())
    host = PreviewConnections(accounts, workflow, validator=Mock(), organizations=Mock(), slack_test=test)
    accounts.list_accounts.return_value = [{'scopes': ['identity.basic']}]
    action = {'action': 'start_slack_read', 'provider': 'slack'}
    assert host.operation({'action': 'status'}, *tokens) == {'slack': 'scope_required', 'slack_test': True}
    accounts._identity.return_value = SimpleNamespace(subject='other-employee')
    with pytest.raises(PermissionError):
        host.operation(action, *tokens)
    workflow.begin.assert_not_called()
    accounts._identity.return_value = SimpleNamespace(subject=test.subject)
    state = host.operation(action, *tokens)['state']
    workflow.begin.assert_called_once_with(*tokens, 'sign-in-with-slack', ['channels:history'])
    assert host.receive(state, 'read-code')
    accounts.list_accounts.return_value = [{'scopes': ['channels:history']}]
    assert host.operation({'action': 'finish', 'state': state}, *tokens) == {'status': 'connected'}


def test_slack_chat_advertises_and_checks_only_the_approved_organization(linking):
    _, accounts, workflow = linking
    organization = 'a' * 32
    tokens = ('synthetic-api', 'synthetic-account')
    verify = Mock(return_value={'answer': 'Fictional marker [1].', 'citations': []})
    organizations, validator = Mock(), Mock()
    validator.verify.return_value = SimpleNamespace(subject='synthetic-employee')
    ask = Mock(return_value={'answer': 'A live channel update [1].', 'citations': []})
    test = SlackAcceptance('synthetic-employee', ('channels:history',), verify, organization, ask)
    host = PreviewConnections(accounts, workflow, validator=validator, organizations=organizations, slack_test=test)

    organizations.request.return_value = {'result': [{'id': organization, 'name': 'Test organization'}]}
    listing = {'action': 'organizations', 'operation': 'list_organizations'}
    assert host.organization_request(listing, tokens[0])['slack_test_organization'] == organization
    organizations.request.return_value = {'result': [{'id': organization}]}
    validator.verify.return_value = SimpleNamespace(subject='other-employee')
    assert 'slack_test_organization' not in host.organization_request(listing, tokens[0])

    action = {
        'action': 'ask_slack_test',
        'organization_id': organization,
        'question': 'What’s going on in the engineering channel?',
    }
    with pytest.raises(PermissionError):
        host.operation({**action, 'organization_id': 'b' * 32}, *tokens)
    organizations.request.side_effect = PermissionError('Membership required.')
    with pytest.raises(PermissionError):
        host.operation(action, *tokens)
    ask.assert_not_called()

    organizations.request.side_effect = [{'result': {'id': 'member'}}, {'result': {'id': 'new-member'}}]
    with pytest.raises(PermissionError):
        host.operation(action, *tokens)
    ask.assert_called_once_with(*tokens, action['question'])
    organizations.request.side_effect = None
    organizations.request.return_value = {'result': {'id': 'member'}}
    assert host.operation(action, *tokens) == ask.return_value
    verify.assert_not_called()


def test_history_checks_member_and_only_uses_slack_under_the_pinned_user_and_organization(linking):
    _, accounts, workflow = linking
    organization = 'a' * 32
    local = ['uploads', 'b' * 32, 'c' * 32, 0]
    reference = ('https://app.slack.com/archives/C123/p1795500000000001', 'd' * 64)
    slack = ['slack', *reference, 0]
    organizations, validator = Mock(), Mock()
    organizations.request.return_value = {'result': {'id': 'member'}}
    organizations.history.return_value = [True, True, False]
    read = Mock(return_value={reference})
    test = SlackAcceptance('synthetic-employee', (), Mock(), organization, history=read)
    host = PreviewConnections(accounts, workflow, validator=validator, organizations=organizations, slack_test=test)
    data = {'action': 'check_history', 'organization_id': organization, 'turns': [[local], [slack], [local, slack]]}

    assert host.history_request(data, 'api', None) == {'result': [True, None, False]}
    assert host.history_request({**data, 'organization_id': 'e' * 32}, 'api', 'account')['result'][1] is None
    accounts._identity.side_effect = ValueError('Token belonged to a different subject.')
    assert host.history_request(data, 'api', 'wrong-account') == {'result': [True, None, False]}
    read.assert_not_called()
    accounts._identity.side_effect = None
    assert host.history_request(data, 'api', 'account') == {'result': [True, True, False]}
    read.assert_called_once_with('api', 'account', {reference})
    organizations.history.assert_called_with('api', organization, 'member', [[local], [], [local]])
    read.return_value = set()
    assert host.history_request(data, 'api', 'account') == {'result': [True, False, False]}
    organizations.request.side_effect = PermissionError('Organization membership required.')
    with pytest.raises(PermissionError):
        host.history_request(data, 'api', 'account')
    assert read.call_count == 2


def test_drive_pilot_accepts_only_the_verified_designated_account_and_organization(linking):
    _, accounts, workflow = linking
    organization, other = 'a' * 32, 'b' * 32
    validator, organizations, drive = Mock(), Mock(), Mock()
    validator.verify.return_value = SimpleNamespace(subject='synthetic-employee')
    organizations.request.return_value = {'result': [{'id': organization, 'role': 'owner'}]}
    pilot = SlackAcceptance('synthetic-employee', (), Mock(), organization)
    host = PreviewConnections(
        accounts, workflow, validator=validator, organizations=organizations, slack_test=pilot, drive=drive
    )
    listing = {'action': 'organizations', 'operation': 'list_organizations'}
    assert host.organization_request(listing, 'api')['drive_test_organization'] == organization
    action = {'action': 'ask_drive_test', 'organization_id': organization, 'question': 'What changed in Drive?'}
    with pytest.raises(PermissionError):
        host.operation({**action, 'organization_id': other}, 'api', 'account')
    accounts._identity.return_value = SimpleNamespace(subject='other')
    with pytest.raises(PermissionError):
        host.operation(action, 'api', 'account')
    drive.ask.assert_not_called()

    accounts._identity.return_value = SimpleNamespace(subject='synthetic-employee')
    assert host.operation(action, 'api', 'account') == {'result': drive.ask.return_value}
    drive.ask.assert_called_once_with('api', 'account', organization, action['question'])
    reference = ['drive', 'https://drive.google.com/open?id=allowed-file', 'c' * 64, 0]
    history = {'action': 'check_history', 'organization_id': organization, 'turns': [[reference]]}
    organizations.request.return_value = {'result': {'id': 'member'}}
    organizations.history.return_value = [True]
    assert host.history_request(history, 'api', None) == {'result': [None]}
    drive.history.return_value = {tuple(reference[1:]): True}
    assert host.history_request(history, 'api', 'account') == {'result': [True]}
    drive.history.return_value = {tuple(reference[1:]): False}
    assert host.history_request(history, 'api', 'account') == {'result': [False]}


def test_project_source_config_fails_closed_for_invalid_identifiers(tmp_path):
    path = tmp_path / 'project-sources.json'
    settings = {
        'organization_id': 'a' * 32,
        'slack_channels': ['C123', 'G456'],
        'drive_folders': {'EveryoneFolder': None, 'LeadershipFolder': 'b' * 32},
    }
    path.write_text(json.dumps(settings), encoding='utf-8')
    assert selected_project_sources(path) == settings
    for overrides in (
        {'drive_folders': {'root': None}},
        {'drive_folders': {'Project': 'unverified'}},
        {'slack_channels': ['C123', 'C123']},
        {'organization_id': 'branch'},
    ):
        path.write_text(json.dumps(settings | overrides), encoding='utf-8')
        with pytest.raises(ValueError):
            selected_project_sources(path)


def test_selected_mode_viewer_gets_only_their_own_live_drive_operation(linking):
    _, accounts, workflow = linking
    organization = 'a' * 32
    accounts._identity.return_value = SimpleNamespace(subject='viewer')
    validator = Mock()
    validator.verify.return_value = SimpleNamespace(subject='viewer')
    organizations = Mock()
    organizations.request.return_value = {'result': [{'id': organization, 'role': 'member'}]}
    drive = Mock(selected_mode=True)
    notion = Mock(chat_enabled=True)
    slack = SlackAcceptance('owner', (), Mock(), organization, retrieve=Mock())
    host = PreviewConnections(
        accounts,
        workflow,
        validator=validator,
        organizations=organizations,
        slack_test=slack,
        drive=drive,
        notion=notion,
    )

    assert (
        host.organization_request({'operation': 'list_organizations'}, 'viewer-api')['drive_test_organization']
        == organization
    )
    viewer_sources = host._live_organization_sources('viewer-api', 'viewer-account', organization, {'role': 'member'})
    assert list(viewer_sources) == ['drive']
    viewer_sources['drive']('Harbor plan')
    drive.retrieve.assert_called_once_with('viewer-api', 'viewer-account', organization, 'Harbor plan')
    assert not host._live_organization_sources('viewer-api', 'viewer-account', 'b' * 32, {'role': 'member'})


def test_drive_pilot_pins_approved_folder_and_rejects_unissued_citations(tmp_path):
    from relay_drive_preview import PreviewDrive

    path = tmp_path / 'drive-folder-id.txt'
    path.write_text('ApprovedFolder', encoding='utf-8')
    memberships = Mock()
    memberships.membership.return_value = {'id': 'member', 'role': 'owner'}
    check = Mock(return_value=True)
    pilot = PreviewDrive(memberships, path, 'organization', Mock(), Mock(), check)
    assert pilot.drive_folders('api', 'organization')[1] == [{'id': 'ApprovedFolder', 'folder_id': 'ApprovedFolder'}]
    assert pilot.check(subject='user:member', relation='can_view', resource='document:ApprovedFolder') is True
    assert pilot.check(subject='user:member', relation='can_view', resource='document:OtherFolder') is False
    with pytest.raises(PermissionError):
        pilot.citation('api', 'account', 'organization', 'https://drive.google.com/open?id=outside', 'a' * 64, 0)
    path.write_text('root', encoding='utf-8')
    assert pilot.drive_folders('api', 'organization')[1] == []
    memberships.membership.return_value['role'] = 'member'
    with pytest.raises(PermissionError):
        pilot.drive_folders('api', 'organization')
    check.assert_called_once_with('user:member', 'document:ApprovedFolder')


def test_drive_pilot_issues_numbered_citations_for_reopened_evidence(tmp_path):
    from knowledge_answer import Evidence
    from relay_drive_preview import PreviewDrive

    pilot = PreviewDrive(Mock(), tmp_path / 'folder', 'organization', Mock(), Mock(), Mock())
    url, version = 'https://drive.google.com/open?id=approved', 'b' * 64
    record = {
        'resource': 'document:folder/approved',
        'chunk_id': 0,
        'title': 'Test rules',
        'source_id': url,
        'version': version,
        'content': 'Test signoff is on Friday.',
    }
    pilot._knowledge.retrieve = AsyncMock(return_value=Evidence([record], lambda: True, AsyncMock(return_value=True)))
    pilot._knowledge.read_citation = AsyncMock(return_value={'text': record['content']})
    response = pilot.ask('api', 'account', 'organization', 'What is the test signoff?')
    assert response['citations'] == [
        {'provider': 'drive', 'number': 1, 'chunk_id': 0, 'title': 'Test rules', 'source_id': url, 'version': version}
    ]
    assert pilot.citation('api', 'account', 'organization', url, version, 0) == {'text': record['content']}
    pilot._knowledge.read_citation.assert_awaited_once_with('api', 'account', 'organization', url, version, 0)
    pilot._knowledge.read_citation.reset_mock()
    first, second = (url, version, 0), (url, version, 1)
    pilot._issued.append(second)
    assert pilot.history('api', 'account', 'organization', [first, second]) == {first: True, second: True}
    pilot._knowledge.read_citation.assert_awaited_once()


def test_slack_source_picker_checks_live_discovery_admin_and_project_grants(relay, linking):
    _, accounts, _ = linking
    owner, member = relay.token('owner'), relay.token('member')
    organization = relay.store.create_organization(owner, 'Slack test')['id']
    other = relay.store.create_organization(owner, 'Other')['id']
    project = relay.store.create_project(owner, organization, 'Launch')['id']
    invite = relay.store.invite(owner, organization, 'member@example.test')
    relay.store.accept_invitation(member, invite['code'])
    owner_id = relay.store.membership(owner, organization)['id']
    accounts._identity.return_value = SimpleNamespace(subject='owner')
    channels = Mock(return_value=([('C123', 'engineering'), ('G123', 'private')], False))
    verify = Mock()

    def ask(_api, _account, _question, *, selected):
        return {'result': sorted(selected())}

    test = SlackAcceptance('owner', (), verify, organization, ask, workspace_id='T123', channels=channels)
    host = PreviewConnections(
        accounts,
        None,
        validator=relay.verifier,
        slack_test=test,
        organizations=PreviewOrganizations(relay.store, relay.path.with_name('uploads.sqlite')),
        select_slack_sources=True,
    )

    def setup(operation, *, caller=owner, org=organization, **fields):
        return host.operation(
            {'action': 'slack_sources', 'organization_id': org, 'operation': operation, **fields}, caller, 'account'
        )['result']

    with pytest.raises(PermissionError):
        setup('list', caller=member)
    with pytest.raises(PermissionError):
        setup('list', org=other)
    channels.assert_not_called()
    assert [row['title'] for row in setup('list')['channels']] == ['#engineering', '#private']
    with pytest.raises(PermissionError):
        setup('add', channel_id='C999', project_id=None)
    with pytest.raises(ValueError):
        setup('add', channel_id='C123', project_id=None, workspace_id='T999')
    assert setup('add', channel_id='C123', project_id=project) is True
    selection = setup('list')['channels'][0]
    assert selection['project_id'] == project and selection['selection_id']

    search = {'action': 'ask_slack_test', 'organization_id': organization, 'question': 'Engineering update'}
    assert host.operation(search, owner, 'account')['result'] == []
    relay.store.set_project_member(owner, organization, project, owner_id, present=True)
    assert host.operation(search, owner, 'account')['result'] == ['C123']
    assert setup('update', selection_id=selection['selection_id'], expected_project_id=project, project_id=None) is True
    relay.store.set_project_member(owner, organization, project, owner_id, present=False)
    assert host.operation(search, owner, 'account')['result'] == ['C123']
    channels.return_value = ([('G123', 'private')], False)
    unavailable = setup('list')['channels'][-1]
    assert unavailable == {**selection, 'channel_id': None, 'title': 'Unavailable Slack channel', 'project_id': None}
    assert setup('remove', selection_id=selection['selection_id']) is True
    assert host.operation(search, owner, 'account')['result'] == []
    with pytest.raises(PreviewUnavailableError):
        host.operation({'action': 'verify_slack_test'}, owner, 'account')
    verify.assert_not_called()


def test_mechanical_marker_answer_cites_only_the_exact_marker():
    records = [{'content': MECHANICAL_MARKER + '-other'}, {'content': 'Fictional test. ' + MECHANICAL_MARKER}]
    assert (
        mechanical_marker_answer('', records)
        == f'Found the fictional test marker {MECHANICAL_MARKER} in #mechanical. [2]'
    )
    assert mechanical_marker_answer('', records[:1]) == 'The fictional test marker was not found.'


def test_status_does_not_return_account_identifiers_and_rejects_ambiguous_links(linking):
    host, accounts, _ = linking
    accounts.list_accounts.return_value = [
        {'id': 'slack-1', 'connection': 'sign-in-with-slack'},
        {'id': 'slack-2', 'connection': 'sign-in-with-slack'},
        {'id': 'drive-1', 'connection': 'google-oauth2', 'scopes': ['openid']},
    ]
    assert host.operation({'action': 'status'}, 'synthetic-api', 'synthetic-account') == {
        'slack': 'multiple_accounts',
        'drive': 'permission_required',
    }
    accounts.list_accounts.assert_called_once_with('synthetic-api', 'synthetic-account')


def test_regular_chat_preloads_rules_for_verified_demo_employee(tmp_path):
    snapshot = tmp_path / 'rules.json'
    snapshot.write_text(
        json.dumps(
            {
                'format': 'relay-rules-demo-v1',
                'title': 'Rules Change.docx',
                'chunks': [{'id': 'sample', 'title': 'Status indicators', 'text': 'EV 6 is a new section.'}],
                'overview': {'answer': 'EV 6 is a new section. [1]', 'citations': ['sample']},
            }
        ),
        encoding='utf-8',
    )
    verifier = Mock()
    verifier.verify.side_effect = [
        SimpleNamespace(subject='demo-employee'),
        SimpleNamespace(subject='other-employee'),
        SimpleNamespace(subject='demo-employee'),
    ]
    host = PreviewConnections(Mock(), Mock(), validator=verifier, document=PreparedRules(snapshot, 'demo-employee'))
    question = 'WHAT ARE THE RULE CHANGES?'
    assert host.answer_document(question, 'demo-api-token') == {
        'answer': 'EV 6 is a new section. [1]',
        'document': 'Rules Change.docx',
        'citations': [{'title': 'Status indicators', 'text': 'EV 6 is a new section.'}],
    }
    assert set(host.answer_document(question, 'other-api-token')) == {'error'}
    assert set(host.answer_document('What else?', 'demo-api-token')) == {'error'}
    assert verifier.verify.call_count == 3


def test_signed_credentials_gate_every_preview_operation(monkeypatch):
    issuer = 'https://relay-test.auth0.com/'
    audience = 'https://relay-test.example/api'
    account_audience = issuer + 'me/'
    identity = load('relay_preview_test_identity', 'authentication/token_validator.py')
    connections = load('relay_preview_test_accounts', 'token_vault/connected_accounts.py')
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update({'kid': 'test-key', 'use': 'sig'})
    jwks = Mock(status_code=200)
    jwks.json.return_value = {'keys': [jwk]}
    get_keys = Mock(return_value=jwks)
    monkeypatch.setattr(identity.requests, 'get', get_keys)

    def sign(token_audience, subject='auth0|employee', *, lifetime=300):
        return jwt.encode(
            {'iss': issuer, 'aud': token_audience, 'sub': subject, 'exp': int(time.time()) + lifetime},
            key,
            algorithm='RS256',
            headers={'kid': 'test-key'},
        )

    validator = identity.AccessTokenValidator(issuer, audience)
    accounts = connections.ConnectedAccounts(
        issuer, validator, identity.AccessTokenValidator(issuer, account_audience), CALLBACK
    )
    provider = Mock(return_value={'accounts': []})
    monkeypatch.setattr(accounts, '_request', provider)
    workflow, chat = Mock(), Mock()
    host = PreviewConnections(accounts, workflow, validator=validator, chat=chat)
    api, my_account = sign(audience), sign(account_audience)
    mismatched = sign(account_audience, 'auth0|other')
    for data in (
        {'action': 'status'},
        {'action': 'start', 'provider': 'slack'},
        {'action': 'finish', 'state': 'synthetic-state'},
        {'action': 'ask', 'question': 'Synthetic question'},
    ):
        with pytest.raises(PreviewAuthenticationError):
            host.operation(data, api, mismatched)
    for invalid in ('invalid', sign('spa-client-id'), sign(audience, lifetime=-1)):
        with pytest.raises(PreviewAuthenticationError):
            host.operation({'action': 'status'}, invalid, my_account)
        with pytest.raises(PreviewAuthenticationError):
            host.answer_document('Synthetic question', invalid)
    get_keys.side_effect = identity.requests.Timeout('synthetic verification outage')
    with pytest.raises(PreviewAuthenticationError, match='^Relay could not verify the employee session\\.$'):
        host.operation({'action': 'status'}, api, my_account)
    get_keys.side_effect = None
    provider.assert_not_called()
    assert workflow.mock_calls == []
    assert chat.mock_calls == []
    assert host.operation({'action': 'status'}, api, my_account) == {
        'slack': 'not_connected',
        'drive': 'not_connected',
    }
    provider.assert_called_once_with('GET', 'accounts', my_account, params=None)
