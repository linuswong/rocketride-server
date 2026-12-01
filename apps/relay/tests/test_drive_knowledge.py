"""Exercise Drive retrieval with signed callers and a simulated Google MCP endpoint."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx2
import pytest
import requests

from drive_knowledge import DRIVE_CONNECTION, DRIVE_MCP, DRIVE_SCOPE, DriveKnowledge, DriveUnavailable
from memberships import RelayMemberships
from relay_drive_preview import PreviewDrive
from relay_provider_reads import PreviewProviderReads, ProviderRead
from slack_operator import load
from test_memberships import ISSUER, relay as relay

_MY_ACCOUNT = ISSUER + 'me/'
_PROVIDER_TOKEN = 'fixture-google-access-token'
_QUESTION = 'What is the battery schedule?'
_ANSWER = 'The battery test is Friday [1].'
_DOC = {'id': 'TestFile', 'parentId': 'TestFolder', 'title': 'Battery schedule', 'mimeType': 'text/plain'}


@pytest.fixture
def drive(relay, monkeypatch):
    owner, employee = relay.token('owner'), relay.token('employee')
    org = relay.store.create_organization(owner, 'Synthetic Drive team')['id']
    project = relay.store.create_project(owner, org, 'Battery')['id']
    invite = relay.store.invite(owner, org, 'employee@example.test', project_ids=[project])
    member_id = relay.store.accept_invitation(employee, invite['code'])['member_id']
    source = relay.store.add_drive_folder(owner, org, 'TestFolder', project_id=project)
    google = SimpleNamespace(
        account_token=relay.token('employee', audience=_MY_ACCOUNT),
        accounts=[{'id': 'google-employee', 'connection': DRIVE_CONNECTION, 'scopes': [DRIVE_SCOPE]}],
        metadata=dict(_DOC),
        search=[
            {**_DOC, 'id': 'OutOfScope', 'parentId': 'OtherFolder'},
            {**_DOC, 'id': 'Shortcut', 'shortcutDetails': {'targetId': 'OutOfScope'}},
            {**_DOC, 'id': 'MovedBeforeRead'},
            dict(_DOC),
        ],
        content='The battery test is Friday.',
        read_denied=False,
        nested=None,
        auth0_calls=[],
        mcp_calls=[],
    )
    accounts = load('drive_mcp_accounts', 'token_vault/connected_accounts.py').ConnectedAccounts(
        ISSUER, relay.verifier, type(relay.verifier)(ISSUER, _MY_ACCOUNT), 'https://localhost/connected'
    )
    vault = load('drive_mcp_vault', 'token_vault/client.py').TokenVault(
        ISSUER, 'synthetic-client', 'synthetic-secret', relay.verifier
    )

    def list_accounts(method, url, *, headers, json, params, timeout, allow_redirects):
        assert method == 'GET' and url == ISSUER + 'me/v1/connected-accounts/accounts'
        assert headers == {'Authorization': 'Bearer ' + google.account_token}
        assert json is None and params == {'connection': DRIVE_CONNECTION}
        assert timeout == 5 and allow_redirects is False
        google.auth0_calls.append('accounts')
        return SimpleNamespace(status_code=200, json=lambda: {'accounts': google.accounts})

    def exchange(url, *, json, timeout, allow_redirects):
        assert url == ISSUER + 'oauth/token'
        assert json['subject_token'] == employee and json['connection'] == DRIVE_CONNECTION
        assert timeout == 5 and allow_redirects is False
        google.auth0_calls.append('exchange')
        return SimpleNamespace(status_code=200, json=lambda: {'access_token': _PROVIDER_TOKEN, 'scope': DRIVE_SCOPE})

    def mcp_response(request, payload, *, error=False, legacy=False):
        result = {'content': [], 'isError': error}
        if legacy:
            result['content'] = [{'type': 'text', 'text': json.dumps(payload)}]
        else:
            result['structuredContent'] = payload
        return httpx2.Response(200, json={'jsonrpc': '2.0', 'id': request['id'], 'result': result})

    async def google_request(request):
        assert str(request.url) == DRIVE_MCP and request.method == 'POST'
        assert request.headers['Authorization'] == 'Bearer ' + _PROVIDER_TOKEN
        assert request.headers['Accept'] == 'application/json, text/event-stream'
        message = json.loads(request.content)
        method = message['method']
        if method == 'initialize':
            return httpx2.Response(
                200,
                json={
                    'jsonrpc': '2.0',
                    'id': message['id'],
                    'result': {
                        'protocolVersion': '2025-11-25',
                        'capabilities': {'tools': {}},
                        'serverInfo': {'name': 'fixture-drive', 'version': '1'},
                    },
                },
            )
        if method == 'notifications/initialized':
            return httpx2.Response(202)
        if method == 'tools/list':
            tools = [
                {'name': name, 'inputSchema': {'type': 'object'}}
                for name in ('search_files', 'get_file_metadata', 'read_file_content', 'create_file')
            ]
            return httpx2.Response(200, json={'jsonrpc': '2.0', 'id': message['id'], 'result': {'tools': tools}})
        assert method == 'tools/call'
        name, arguments = message['params']['name'], message['params']['arguments']
        google.mcp_calls.append((name, arguments))
        if name == 'search_files':
            if google.nested is not None:
                if "parentId = 'TestFolder'" in arguments['query']:
                    return mcp_response(message, {'files': [google.nested]})
                assert "parentId = 'NestedFolder'" in arguments['query']
                return mcp_response(message, {'files': [google.metadata]})
            return mcp_response(message, {'files': google.search, 'nextPageToken': 'not-followed'})
        if name == 'get_file_metadata':
            if arguments['fileId'] == 'NestedFolder':
                return mcp_response(message, google.nested)
            if arguments['fileId'] == 'MovedBeforeRead':
                return mcp_response(message, {**_DOC, 'id': 'MovedBeforeRead', 'parentId': 'OtherFolder'})
            assert arguments['fileId'] in {_DOC['id'], 'PickerFolder'} and arguments['excludeContentSnippets'] is True
            return mcp_response(message, google.metadata)
        assert name == 'read_file_content' and arguments == {'fileId': _DOC['id'], 'includeComments': False}
        return mcp_response(message, {'fileContent': google.content}, error=google.read_denied, legacy=True)

    http_client = httpx2.AsyncClient
    monkeypatch.setattr(
        httpx2, 'AsyncClient', lambda **kwargs: http_client(transport=httpx2.MockTransport(google_request), **kwargs)
    )
    monkeypatch.setattr(requests, 'request', list_accounts)
    monkeypatch.setattr(requests, 'post', exchange)
    fga = Mock()
    fga.check.side_effect = lambda **check: (
        check == {'subject': 'user:' + member_id, 'relation': 'can_view', 'resource': 'document:' + source['id']}
    )
    generate = AsyncMock(return_value=_ANSWER)
    knowledge = DriveKnowledge(relay.store, fga, accounts, vault, generate)
    return SimpleNamespace(
        google=google,
        accounts=accounts,
        vault=vault,
        owner=owner,
        employee=employee,
        org=org,
        project=project,
        member_id=member_id,
        source=source,
        fga=fga,
        generate=generate,
        knowledge=knowledge,
        answer=lambda question=_QUESTION: knowledge.answer(employee, google.account_token, org, question),
    )


@pytest.mark.asyncio
async def test_live_drive_scoped_search_real_mcp_sdk_and_cited_answer(drive):
    answer = await drive.answer()
    assert answer['answer'] == _ANSWER
    assert [x['source_id'] for x in answer['citations']] == ['https://drive.google.com/open?id=TestFile']
    records = drive.generate.call_args.args[1]
    assert [x['content'] for x in records] == [drive.google.content]
    search, moved, metadata, read, recheck_metadata, recheck_read = drive.google.mcp_calls
    assert search == (
        'search_files',
        {
            'query': "parentId = 'TestFolder' and trashed = false and (fullText contains 'battery' or fullText contains 'schedule')",
            'pageSize': 8,
            'excludeContentSnippets': True,
        },
    )
    assert moved[1]['fileId'] == 'MovedBeforeRead'
    assert metadata == recheck_metadata and read == recheck_read
    assert drive.google.auth0_calls == ['accounts', 'exchange'] * 2


@pytest.mark.asyncio
async def test_project_find_checks_nested_drive_path_and_date_again_after_folder_move(drive):
    drive.google.nested = {
        'id': 'NestedFolder',
        'parentId': 'TestFolder',
        'title': 'Plans',
        'mimeType': 'application/vnd.google-apps.folder',
    }
    drive.google.metadata = {**_DOC, 'parentId': 'NestedFolder', 'modifiedTime': '2026-10-23T12:00:00Z'}

    evidence = await drive.knowledge.retrieve(
        drive.employee,
        drive.google.account_token,
        drive.org,
        'battery schedule',
        nested=True,
        start_date='2026-10-01',
        end_date='2026-10-31',
    )

    assert [row['updated_at'] for row in evidence.records] == ['2026-10-23T12:00:00+00:00']
    assert "modifiedTime >= '2026-10-01T00:00:00Z'" in drive.google.mcp_calls[0][1]['query']
    assert await evidence.provider_current() is True

    drive.google.nested['parentId'] = 'OutsideFolder'
    assert await evidence.provider_current() is False


@pytest.mark.asyncio
async def test_selected_preview_folders_use_viewer_grants_and_current_google_account(relay, drive):
    leadership = relay.store.create_project(drive.owner, drive.org, 'Leadership')['id']
    owner = relay.store.membership(drive.owner, drive.org)['id']
    for project in (drive.project, leadership):
        relay.store.set_project_member(drive.owner, drive.org, project, owner, present=True)
    check = Mock(return_value=True)
    background = Mock()
    pilot = PreviewDrive(
        relay.store,
        None,
        drive.org,
        drive.accounts,
        drive.vault,
        check,
        background=background,
        selected_folders={'TestFolder': drive.project, 'LeadershipFolder': leadership},
    )
    drive.google.search.insert(
        0,
        {
            'id': 'LeadershipFolder',
            'parentId': 'TestFolder',
            'title': 'Leadership',
            'mimeType': 'application/vnd.google-apps.folder',
        },
    )
    assert [folder['id'] for folder in pilot.drive_folders(drive.owner, drive.org)[1]] == [
        'TestFolder',
        'LeadershipFolder',
    ]
    evidence = await pilot.find(drive.employee, drive.google.account_token, drive.org, _QUESTION, limit=6)
    assert [row['source_id'] for row in evidence.records] == ['https://drive.google.com/open?id=TestFile']
    check.assert_called_once_with('user:' + drive.member_id, 'document:TestFolder')
    assert evidence.relay_current() and await evidence.provider_current()
    assert drive.google.auth0_calls == ['accounts', 'exchange'] * 2
    assert not any('LeadershipFolder' in str(call) for call in drive.google.mcp_calls)

    # A request without the viewer's My Account token never uses the owner's background binding.
    with pytest.raises(DriveUnavailable, match='linked Google account'):
        await pilot.find(drive.employee, None, drive.org, _QUESTION, limit=6)
    background.execute.assert_not_called()

    background.execute.return_value = ('owner-account', [])
    assert await pilot.find(drive.owner, None, drive.org, _QUESTION, limit=6) is None
    assert background.execute.call_args.args[:2] == ('drive', drive.owner)

    relay.store.set_project_member(drive.owner, drive.org, drive.project, drive.member_id, present=False)
    assert not evidence.relay_current()
    drive.google.auth0_calls.clear()
    assert await pilot.find(drive.employee, drive.google.account_token, drive.org, _QUESTION, limit=6) is None
    assert not drive.google.auth0_calls


@pytest.mark.asyncio
async def test_background_drive_read_and_old_citation_lose_access_together(tmp_path, relay, drive):
    subject = relay.verifier.verify(drive.employee).subject
    background = PreviewProviderReads(
        tmp_path / 'bindings.sqlite',
        ISSUER,
        subject,
        drive.org,
        drive.accounts,
        drive.vault,
        {'drive': ProviderRead(DRIVE_CONNECTION, (DRIVE_SCOPE,), lambda _token: 'fixture-google-account')},
    )
    background.observe('drive', drive.employee, drive.google.account_token, drive.google.accounts[0]['id'])
    drive.google.auth0_calls.clear()
    knowledge = DriveKnowledge(
        relay.store, drive.fga, drive.accounts, drive.vault, drive.generate, background=background
    )
    answer = await knowledge.answer(drive.employee, None, drive.org, _QUESTION)
    (citation,) = answer['citations']
    assert drive.google.auth0_calls == ['exchange'] * 2
    drive.google.read_denied = True
    denied = await knowledge.answer(drive.employee, None, drive.org, _QUESTION)
    assert denied['citations'] == []
    assert drive.google.content not in denied['answer']
    with pytest.raises(PermissionError, match='Citation unavailable'):
        await knowledge.read_citation(
            drive.employee, None, drive.org, citation['source_id'], citation['version'], citation['chunk_id']
        )
    assert drive.generate.await_count == 1
    assert 'accounts' not in drive.google.auth0_calls


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'change', ['drive-denial', 'move', 'content', 'relay-project', 'fga', 'account-switch', 'folder-removal']
)
async def test_access_changes_during_generation_do_not_return_answer(relay, drive, change):
    async def revoke(question, records):
        if change == 'drive-denial':
            drive.google.read_denied = True
        elif change == 'move':
            drive.google.metadata['parentId'] = 'OtherFolder'
        elif change == 'content':
            drive.google.content = 'The battery test was canceled.'
        elif change == 'relay-project':
            relay.store.set_project_member(drive.owner, drive.org, drive.project, drive.member_id, present=False)
        elif change == 'fga':
            drive.fga.check.side_effect = None
            drive.fga.check.return_value = False
        elif change == 'account-switch':
            drive.google.accounts[0]['id'] = 'another-google-account'
        else:
            assert relay.store.remove_drive_folder(drive.owner, drive.org, drive.source['id'])
        return _ANSWER

    drive.generate.side_effect = revoke
    assert await drive.answer() == {'answer': 'Source access changed. Ask the question again.', 'citations': []}
    if change in {'drive-denial', 'move', 'relay-project', 'folder-removal', 'fga'}:
        drive.generate.reset_mock()
        assert (await drive.answer('Can you repeat the battery schedule?'))['citations'] == []
        drive.generate.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('failure', ['wrong-subject', 'ambiguous', 'missing-scope'])
async def test_no_mcp_request_without_unique_same_subject_link_with_read_scope(relay, drive, failure):
    if failure == 'wrong-subject':
        drive.google.account_token = relay.token('owner', audience=_MY_ACCOUNT)
    elif failure == 'ambiguous':
        drive.google.accounts.append({**drive.google.accounts[0], 'id': 'another-google-account'})
    else:
        drive.google.accounts[0]['scopes'] = []
    with pytest.raises(DriveUnavailable, match='linked Google account'):
        await drive.answer()
    assert 'exchange' not in drive.google.auth0_calls
    assert not drive.google.mcp_calls
    drive.generate.assert_not_called()


def test_admin_drive_selection_is_persistent_and_org_scoped(relay, drive):
    with pytest.raises(PermissionError):
        relay.store.add_drive_folder(drive.employee, drive.org, 'PrivateFolder')
    with pytest.raises(PermissionError):
        relay.store.remove_drive_folder(drive.employee, drive.org, drive.source['id'])
    with pytest.raises(PermissionError):
        relay.store.drive_folders(drive.employee, drive.org, administer=True)
    second_org = relay.store.create_organization(drive.employee, 'Other organization')['id']
    with pytest.raises(ValueError, match='Unknown project'):
        relay.store.add_drive_folder(drive.employee, second_org, 'TestFolder', project_id=drive.project)
    for invalid in ('root', "Folder' OR true", 'https://drive.google.com/drive/folders/RootID'):
        with pytest.raises(ValueError, match='explicit Drive folder ID'):
            relay.store.add_drive_folder(drive.employee, second_org, invalid)
    with pytest.raises(ValueError, match='already selected'):
        relay.store.add_drive_folder(drive.owner, drive.org, 'TestFolder')
    assert relay.store.remove_drive_folder(drive.employee, second_org, drive.source['id']) is False
    restarted = RelayMemberships(relay.path, relay.verifier)
    assert restarted.drive_folders(drive.owner, drive.org)[1] == []
    assert restarted.drive_folders(drive.owner, drive.org, administer=True)[1] == [drive.source]
    assert restarted.drive_folders(drive.employee, drive.org) == (drive.member_id, [drive.source])
    assert restarted.drive_folders(drive.employee, second_org)[1] == []


@pytest.mark.asyncio
async def test_fga_denial_stops_provider_lookup_and_model(drive):
    drive.fga.check.side_effect = None
    drive.fga.check.return_value = False
    assert (await drive.answer())['citations'] == []
    assert not drive.google.auth0_calls and not drive.google.mcp_calls
    drive.generate.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('change', ['revoked', 'deleted', 'moved', 'updated', 'disconnected', 'project', 'other-org'])
async def test_drive_citation_uses_current_permissions_and_exact_version(relay, drive, change):
    citation = (await drive.answer())['citations'][0]
    fields = {field: citation[field] for field in ('source_id', 'version', 'chunk_id')}
    args = (drive.employee, drive.google.account_token, drive.org)
    assert await drive.knowledge.read_citation(*args, **fields) == {'text': drive.google.content}

    drive.google.mcp_calls.clear()
    if change == 'revoked':
        drive.google.read_denied = True
    elif change == 'deleted':
        drive.google.metadata['trashed'] = True
    elif change == 'moved':
        drive.google.metadata['parentId'] = 'OtherFolder'
    elif change == 'updated':
        drive.google.content += ' Edited.'
    elif change == 'disconnected':
        drive.google.accounts.clear()
    elif change == 'project':
        relay.store.set_project_member(drive.owner, drive.org, drive.project, drive.member_id, present=False)
    else:
        args = (*args[:2], relay.store.create_organization(drive.employee, 'Other')['id'])

    with pytest.raises(PermissionError, match='Citation unavailable'):
        await drive.knowledge.read_citation(*args, **fields)
    if change in {'disconnected', 'project', 'other-org'}:
        assert not drive.google.mcp_calls
    if change in {'deleted', 'moved'}:
        assert [tool for tool, _ in drive.google.mcp_calls] == ['get_file_metadata']


@pytest.mark.asyncio
async def test_drive_admin_picker_only_selects_current_readable_folders(relay, drive):
    bearer, account = drive.employee, drive.google.account_token
    with pytest.raises(PermissionError):
        await drive.knowledge.list_available_folders(bearer, account, drive.org)
    assert not drive.google.mcp_calls

    org = relay.store.create_organization(bearer, 'Drive picker')['id']
    folder = {'id': 'PickerFolder', 'title': 'Test folder', 'mimeType': 'application/vnd.google-apps.folder'}
    drive.google.search = [_DOC, folder, {**folder, 'id': 'root'}, {**folder, 'id': 'Trash', 'trashed': True}]
    available = await drive.knowledge.list_available_folders(bearer, account, org)
    assert available == {'folders': [{'id': 'PickerFolder', 'title': 'Test folder'}], 'limited': True}
    assert drive.google.mcp_calls[0] == (
        'search_files',
        {
            'query': "mimeType = 'application/vnd.google-apps.folder' and trashed = false",
            'pageSize': 50,
            'excludeContentSnippets': True,
        },
    )

    drive.google.metadata = {**folder, 'trashed': True}
    with pytest.raises(PermissionError):
        await drive.knowledge.select_folder(bearer, account, org, 'PickerFolder')
    assert relay.store.drive_folders(bearer, org)[1] == []
    drive.google.metadata = folder
    selection = await drive.knowledge.select_folder(bearer, account, org, 'PickerFolder')
    assert selection['folder_id'] == 'PickerFolder' and selection['title'] == 'Test folder'
    assert (await drive.knowledge.answer(bearer, account, org, _QUESTION))['citations'] == []
    drive.generate.assert_not_called()
