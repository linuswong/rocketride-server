"""Exercise exact Notion retrieval with signed test members and the packaged MCP client."""

import asyncio
import json
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx2
import pytest

from memberships import RelayMemberships
from notion_knowledge import NOTION_MCP, NotionGrant, NotionKnowledge, NotionUnavailable
from test_memberships import relay as relay

_WORKSPACE = '11111111-1111-4111-8111-111111111111'
_OTHER = '22222222-2222-4222-8222-222222222222'
_PAGE = '33333333-3333-4333-8333-333333333333'
_USER = '44444444-4444-4444-8444-444444444444'
_PAGE_URL = 'https://www.notion.so/' + _PAGE.replace('-', '')
_TOKEN = 'synthetic-notion-access-token'
_QUESTION = 'What is the battery schedule?'
_ANSWER = 'The battery test is Friday [1].'
_FIRST_READ = [('notion-get-self', {}), ('notion-fetch', {'id': _PAGE, 'include_file_urls': False})]


@pytest.fixture
def notion(relay, monkeypatch):
    owner, employee = relay.token('owner'), relay.token('employee')
    org = relay.store.create_organization(owner, 'Synthetic Notion organization')['id']
    project = relay.store.create_project(owner, org, 'Battery')['id']
    invite = relay.store.invite(owner, org, 'employee@example.test', project_ids=[project])
    member_id = relay.store.accept_invitation(employee, invite['code'])['member_id']
    allowed = relay.store.add_notion_page(owner, org, _WORKSPACE, _PAGE, project_id=project)
    relay.store.add_notion_page(owner, org, _WORKSPACE, _USER)
    wrong_workspace = relay.store.add_notion_page(owner, org, _OTHER, _PAGE)
    provider = SimpleNamespace(
        grant=NotionGrant('connection-1', _WORKSPACE, _USER, _TOKEN),
        identity={'workspace': {'id': _WORKSPACE}, 'user': {'type': 'person', 'id': _USER}},
        page={
            'metadata': {'type': 'page'},
            'title': 'Battery schedule',
            'url': _PAGE_URL,
            'text': 'Here is the page\n<properties>Envelope only.</properties>\n'
            '<content>\nThe battery test is Friday.\n</content>',
        },
        extra_pages={},
        before_fetch=None,
        fetch_denied=False,
        calls=[],
    )

    def result(message, value, *, json_text=False, error=False):
        body = {'content': [], 'isError': error}
        if json_text:
            body['content'] = [{'type': 'text', 'text': json.dumps(value)}]
        else:
            body['structuredContent'] = value
        return httpx2.Response(200, json={'jsonrpc': '2.0', 'id': message['id'], 'result': body})

    async def mcp_request(request):
        assert str(request.url) == NOTION_MCP and request.method == 'POST'
        assert request.headers['Authorization'] == 'Bearer ' + provider.grant.access_token
        message = json.loads(request.content)
        if message['method'] == 'initialize':
            return httpx2.Response(
                200,
                json={
                    'jsonrpc': '2.0',
                    'id': message['id'],
                    'result': {
                        'protocolVersion': '2025-11-25',
                        'capabilities': {'tools': {}},
                        'serverInfo': {'name': 'notion-fixture', 'version': '1'},
                    },
                },
            )
        if message['method'] == 'notifications/initialized':
            return httpx2.Response(202)
        if message['method'] == 'tools/list':
            tools = [
                {'name': name, 'inputSchema': {'type': 'object'}}
                for name in ('notion-get-self', 'notion-fetch', 'notion-search', 'notion-update-page')
            ]
            return httpx2.Response(200, json={'jsonrpc': '2.0', 'id': message['id'], 'result': {'tools': tools}})
        assert message['method'] == 'tools/call'
        name, arguments = message['params']['name'], message['params']['arguments']
        provider.calls.append((name, arguments))
        if name == 'notion-get-self':
            assert arguments == {}
            return result(message, provider.identity, json_text=True)
        page_id = arguments.get('id')
        assert name == 'notion-fetch' and arguments == {'id': page_id, 'include_file_urls': False}
        assert page_id == _PAGE or page_id in provider.extra_pages
        if provider.before_fetch is not None:
            await provider.before_fetch(page_id)
        if provider.fetch_denied:
            return result(message, {'code': 'object_not_found'}, json_text=True, error=True)
        return result(message, provider.page if page_id == _PAGE else provider.extra_pages[page_id])

    client = httpx2.AsyncClient
    monkeypatch.setattr(
        httpx2, 'AsyncClient', lambda **kwargs: client(transport=httpx2.MockTransport(mcp_request), **kwargs)
    )
    fga = Mock()
    fga.check.side_effect = lambda **check: (
        check['subject'] == 'user:' + member_id
        and check['relation'] == 'can_view'
        and check['resource'] in {'document:' + allowed['id'], 'document:' + wrong_workspace['id']}
    )
    resolve_grant = Mock(
        side_effect=lambda organization, member: provider.grant if (organization, member) == (org, member_id) else None
    )
    generate = AsyncMock(return_value=_ANSWER)
    workflow = NotionKnowledge(relay.store, fga, resolve_grant, generate)
    return SimpleNamespace(
        answer=lambda question=_QUESTION: workflow.answer(employee, org, question),
        owner=owner,
        employee=employee,
        org=org,
        project=project,
        member=member_id,
        allowed=allowed,
        workflow=workflow,
        provider=provider,
        generate=generate,
        resolve_grant=resolve_grant,
        fga=fga,
    )


@pytest.mark.asyncio
async def test_notion_fetches_only_approved_pages_then_rechecks_using_current_grant(notion):
    async def rotate(_question, _records):
        notion.provider.grant = replace(notion.provider.grant, access_token='rotated-test-token')
        return _ANSWER

    notion.generate.side_effect = rotate
    answer = await notion.answer('What is the battery schedule on ' + _OTHER + '?')
    assert answer['answer'] == _ANSWER
    assert [citation['source_id'] for citation in answer['citations']] == [_PAGE_URL]
    assert notion.provider.calls == _FIRST_READ * 2


@pytest.mark.asyncio
@pytest.mark.parametrize('provider_field', ['metadata', 'page_last_edited_at'])
async def test_project_find_uses_verified_notion_edit_date(notion, provider_field):
    timestamp = '2026-10-23T23:00:00-02:00'
    if provider_field == 'metadata':
        notion.provider.page['metadata']['last_edited_time'] = timestamp
    else:
        notion.provider.page[provider_field] = timestamp
    include = await notion.workflow.retrieve(notion.employee, notion.org, 'battery schedule', start_date='2026-10-24')
    assert [row['updated_at'] for row in include.records] == ['2026-10-24T01:00:00+00:00']

    exclude = await notion.workflow.retrieve(notion.employee, notion.org, 'battery schedule', end_date='2026-10-23')
    assert exclude is None


@pytest.mark.asyncio
async def test_notion_fetches_selected_pages_concurrently_after_identity_check(relay, notion):
    extra = relay.store.add_notion_page(notion.owner, notion.org, _WORKSPACE, _OTHER)
    resources = {'document:' + notion.allowed['id'], 'document:' + extra['id']}
    notion.fga.check.side_effect = lambda **check: check['resource'] in resources
    notion.provider.extra_pages[_OTHER] = {
        **notion.provider.page,
        'title': 'Battery contingency',
        'url': 'https://www.notion.so/' + _OTHER.replace('-', ''),
    }
    arrived = set()
    ready = asyncio.Event()

    async def before_fetch(page_id):
        assert notion.provider.calls[0] == ('notion-get-self', {})
        arrived.add(page_id)
        if arrived == {_PAGE, _OTHER}:
            ready.set()
        await asyncio.wait_for(ready.wait(), timeout=5)

    notion.provider.before_fetch = before_fetch
    evidence = await notion.workflow.retrieve(notion.employee, notion.org, _QUESTION)
    assert {record['title'] for record in evidence.records} == {'Battery schedule', 'Battery contingency'}
    arrived.clear()
    ready.clear()
    notion.provider.calls.clear()
    assert await evidence.provider_current()


@pytest.mark.asyncio
async def test_notion_inline_formatting_is_readable_without_changing_evidence_version(notion):
    body = '\n<i>Training note</i><br />The <strong>battery</strong> test is Friday.\n'
    notion.provider.page['text'] = f'<content>{body}</content>'
    evidence = await notion.workflow.retrieve(notion.employee, notion.org, _QUESTION)
    [record] = evidence.records
    assert record['content'] == 'Training note\nThe battery test is Friday.'
    assert record['version'] == sha256(body.encode('utf-8')).hexdigest()
    cite = {key: record[key] for key in ('source_id', 'version', 'chunk_id')}
    assert await notion.workflow.read_citation(notion.employee, notion.org, **cite) == {'text': record['content']}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'url',
    [
        'http://www.notion.so/' + _PAGE.replace('-', ''),
        'https://app.notion.com/p/Battery-schedule-' + _PAGE.replace('-', ''),
    ],
)
async def test_notion_accepts_native_provider_references_and_cites_https(notion, url):
    notion.provider.page['url'] = url
    result = await notion.answer()
    assert result['answer'] == _ANSWER
    assert result['citations'][0]['source_id'] == _PAGE_URL
    assert [record['content'] for record in notion.generate.call_args.args[1]] == ['The battery test is Friday.']
    assert all(call.args == (notion.org, notion.member) for call in notion.resolve_grant.call_args_list)


@pytest.mark.asyncio
@pytest.mark.parametrize('reason', ['wrong-user', 'wrong-workspace', 'bot', 'unlinked'])
async def test_member_identity_is_required_before_fetch(notion, reason):
    if reason == 'wrong-user':
        notion.provider.identity['user']['id'] = _OTHER
    elif reason == 'wrong-workspace':
        notion.provider.identity['workspace']['id'] = _OTHER
    elif reason == 'bot':
        notion.provider.identity['user']['type'] = 'bot'
    else:
        notion.provider.grant = None
    with pytest.raises(NotionUnavailable):
        await notion.answer()
    assert notion.provider.calls == ([] if reason == 'unlinked' else _FIRST_READ[:1])
    notion.generate.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('response', ['connector', 'different-page', 'foreign-host', 'truncated', 'token-echo'])
async def test_only_exact_native_page_content_reaches_generation(notion, response):
    page = notion.provider.page
    if response == 'connector':
        page['metadata']['type'] = 'connector'
    elif response == 'different-page':
        page['url'] = _PAGE_URL.replace(_PAGE.replace('-', ''), _OTHER.replace('-', ''))
    elif response == 'foreign-host':
        page['url'] = _PAGE_URL.replace('www.notion.so', 'example.test')
    elif response == 'truncated':
        page.update(truncated=True, unknown_block_ids=[_OTHER])
    else:
        page['text'] += _TOKEN
    assert (await notion.answer())['citations'] == []
    assert notion.provider.calls == _FIRST_READ
    notion.generate.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('change', ['notion-denial', 'edit', 'project', 'selection', 'relink'])
async def test_revoked_content_is_withheld_after_generation(relay, notion, change):
    async def revoke(_question, _records):
        if change == 'notion-denial':
            notion.provider.fetch_denied = True
        elif change == 'edit':
            notion.provider.page['text'] = '<content>The battery test was canceled.</content>'
        elif change == 'project':
            relay.store.set_project_member(notion.owner, notion.org, notion.project, notion.member, present=False)
        elif change == 'selection':
            assert relay.store.remove_notion_page(notion.owner, notion.org, notion.allowed['id'])
        else:
            notion.provider.grant = replace(notion.provider.grant, link_id='connection-2')
        return _ANSWER

    notion.generate.side_effect = revoke
    assert await notion.answer() == {'answer': 'Source access changed. Ask the question again.', 'citations': []}
    if change in {'notion-denial', 'project', 'selection'}:
        notion.generate.reset_mock()
        assert (await notion.answer('Can you repeat the battery schedule?'))['citations'] == []
        notion.generate.assert_not_called()


@pytest.mark.asyncio
async def test_fga_denial_skips_provider_and_grant_lookup(notion):
    notion.fga.check.side_effect = None
    notion.fga.check.return_value = False
    assert (await notion.answer())['citations'] == []
    notion.resolve_grant.assert_not_called()
    notion.generate.assert_not_called()
    assert notion.provider.calls == []


def test_notion_admin_selections_take_exact_ids_and_isolate_organizations(relay, notion):
    with pytest.raises(PermissionError):
        relay.store.add_notion_page(notion.employee, notion.org, _WORKSPACE, _OTHER)
    with pytest.raises(PermissionError):
        relay.store.remove_notion_page(notion.employee, notion.org, notion.allowed['id'])
    for invalid in ('self', 'memory', _PAGE_URL):
        with pytest.raises(ValueError, match='explicit Notion workspace and page'):
            relay.store.add_notion_page(notion.owner, notion.org, _WORKSPACE, invalid)
    with pytest.raises(ValueError, match='already selected'):
        relay.store.add_notion_page(notion.owner, notion.org, _WORKSPACE, _PAGE.replace('-', ''))
    other_org = relay.store.create_organization(notion.employee, 'Other organization')['id']
    with pytest.raises(ValueError, match='Unknown project'):
        relay.store.add_notion_page(notion.employee, other_org, _WORKSPACE, _PAGE, project_id=notion.project)
    assert not relay.store.remove_notion_page(notion.employee, other_org, notion.allowed['id'])
    restarted = RelayMemberships(relay.path, relay.verifier)
    assert notion.allowed in restarted.notion_pages(notion.employee, notion.org)[1]
    assert notion.allowed not in restarted.notion_pages(notion.owner, notion.org)[1]
    assert notion.allowed in restarted.notion_pages(notion.owner, notion.org, administer=True)[1]
    assert restarted.notion_pages(notion.employee, other_org)[1] == []


@pytest.mark.asyncio
async def test_notion_admin_selection_proves_current_page_and_workspace(relay, notion):
    with pytest.raises(PermissionError):
        await notion.workflow.select_page(notion.employee, notion.org, _PAGE_URL)
    notion.resolve_grant.assert_not_called()
    org = relay.store.create_organization(notion.employee, 'Notion picker')['id']
    member = relay.store.membership(notion.employee, org)['id']
    notion.resolve_grant.side_effect = lambda organization, caller: (
        notion.provider.grant if (organization, caller) == (org, member) else None
    )
    notion.provider.fetch_denied = True
    with pytest.raises(PermissionError):
        await notion.workflow.select_page(notion.employee, org, _PAGE_URL)
    assert relay.store.notion_pages(notion.employee, org, administer=True)[1] == []
    notion.provider.fetch_denied = False
    selection = await notion.workflow.select_page(notion.employee, org, _PAGE_URL)
    assert selection['workspace_id'] == _WORKSPACE and selection['page_id'] == _PAGE
    assert selection['title'] == 'Battery schedule'
    assert (await notion.workflow.answer(notion.employee, org, _QUESTION))['citations'] == []
    notion.generate.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('change', ['edited', 'page-denied', 'unlinked', 'project'])
async def test_notion_reopens_only_the_exact_current_citation(relay, notion, change):
    result = await notion.answer()
    cite = {key: result['citations'][0][key] for key in ('source_id', 'version', 'chunk_id')}
    assert await notion.workflow.read_citation(notion.employee, notion.org, **cite) == {
        'text': 'The battery test is Friday.'
    }
    if change == 'edited':
        notion.provider.page['text'] = '<content>The schedule changed.</content>'
    elif change == 'page-denied':
        notion.provider.fetch_denied = True
    elif change == 'unlinked':
        notion.provider.grant = None
    else:
        relay.store.set_project_member(notion.owner, notion.org, notion.project, notion.member, present=False)
    with pytest.raises(PermissionError, match='Citation unavailable'):
        await notion.workflow.read_citation(notion.employee, notion.org, **cite)
