"""Exercise mixed-source chat through the four trusted source adapters."""

from contextlib import asynccontextmanager
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import notion_knowledge
from drive_knowledge import DriveKnowledge, DriveUnavailable
from knowledge_answer import ACCESS_CHANGED
from notion_knowledge import NotionGrant, NotionKnowledge
from organization_chat import OrganizationChat
from rocketride_uploads import generate_answer
from slack_knowledge import SlackBinding, SlackKnowledge
from test_memberships import relay as relay
from upload_rag import UploadKnowledge

_MODEL = 'synthetic-encoder'
_WORKSPACE = '11111111-1111-4111-8111-111111111111'
_USER = '22222222-2222-4222-8222-222222222222'
_PAGE = '33333333-3333-4333-8333-333333333333'
_QUESTION = 'Summarize the battery schedule and draft the next steps.'
_ANSWER = 'Battery schedule combines these four sources [1] [2] [3] [4].'


@pytest.fixture
def chat(relay, tmp_path, monkeypatch):
    owner, employee, intern = (relay.token(name) for name in ('owner', 'employee', 'intern'))
    organization = relay.store.create_organization(owner, 'Battery company')['id']
    project = relay.store.create_project(owner, organization, 'Battery project')['id']
    invite = relay.store.invite(owner, organization, 'employee@example.test', project_ids=[project])
    member_id = relay.store.accept_invitation(employee, invite['code'])['member_id']
    invite = relay.store.invite(owner, organization, 'intern@example.test')
    relay.store.accept_invitation(intern, invite['code'])
    folder = relay.store.add_drive_folder(owner, organization, 'BatteryFolder', project_id=project)
    relay.store.add_slack_channel(owner, organization, 'TTEAM1', 'CCHAN1', project_id=project)
    relay.store.add_notion_page(owner, organization, _WORKSPACE, _PAGE, project_id=project)
    fga = Mock()
    fga.check.return_value = True
    standalone = AsyncMock(side_effect=AssertionError('Combined chat must generate only once.'))
    provider = SimpleNamespace(drive_failed=False, drive_revoked=False, drive_reads=0, slack_searches=0, notion_reads=0)

    async def ingest(_name, data, _mime, object_id):
        return [
            {
                'metadata': {'objectId': object_id, 'chunkId': i},
                'page_content': line,
                'embedding': [1, 0],
                'embedding_model': _MODEL,
            }
            for i, line in enumerate(data.decode().splitlines())
        ]

    uploads = UploadKnowledge(
        tmp_path / 'uploads.sqlite',
        relay.store,
        fga,
        ingest,
        AsyncMock(return_value=(_MODEL, [1, 0])),
        standalone,
        model=_MODEL,
        dimensions=2,
    )
    drive = DriveKnowledge(relay.store, fga, None, None, standalone)
    slack = SlackKnowledge(
        relay.store,
        fga,
        None,
        None,
        lambda org, member: (
            SlackBinding('slack-link', 'TTEAM1', 'U1') if (org, member) == (organization, member_id) else None
        ),
        standalone,
        connection='synthetic-slack',
    )
    notion = NotionKnowledge(
        relay.store,
        fga,
        lambda org, member: (
            NotionGrant('notion-link', _WORKSPACE, _USER, 'fixture-token')
            if (org, member) == (organization, member_id)
            else None
        ),
        standalone,
    )

    async def drive_delegate(bearer, account, operation, *, expected_account=None):
        assert (bearer, account) == (employee, 'synthetic-my-account')
        assert expected_account in (None, 'drive-link')
        if provider.drive_failed:
            raise DriveUnavailable('Provider detail and credential that must stay private')
        meta = {
            'id': 'BatteryFile',
            'parentId': folder['folder_id'],
            'title': 'Battery schedule',
            'mimeType': 'text/plain',
        }

        async def call(tool, args):
            if tool == 'search_files':
                assert "parentId = 'BatteryFolder'" in args['query']
                return {'files': [] if provider.drive_revoked else [meta]}
            assert args['fileId'] == 'BatteryFile'
            if tool == 'get_file_metadata':
                return {} if provider.drive_revoked else meta
            assert tool == 'read_file_content'
            provider.drive_reads += 1
            return {'fileContent': 'Battery timing in Drive is 10 AM.'}

        return 'drive-link', await operation(call)

    async def slack_delegate(bearer, account, binding, operation):
        assert (bearer, account, binding.account_id) == (employee, 'synthetic-my-account', 'slack-link')

        def post(_url, **kwargs):
            assert 'in:<#CCHAN1>' in kwargs['json']['query']
            provider.slack_searches += 1
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    'ok': True,
                    'results': {
                        'messages': [
                            {
                                'team_id': 'TTEAM1',
                                'channel_id': 'CCHAN1',
                                'message_ts': '1795520000.123456',
                                'content': 'Battery lead confirmed in Slack.',
                            }
                        ]
                    },
                },
            )

        return operation(SimpleNamespace(post=post), 'fixture-slack-token', ['public_channel'])

    @asynccontextmanager
    async def notion_session(endpoint, token, tools):
        assert endpoint == notion_knowledge.NOTION_MCP and token == 'fixture-token'
        assert tools == {'notion-fetch', 'notion-get-self'}

        async def call(tool, args):
            if tool == 'notion-get-self':
                return {'workspace': {'id': _WORKSPACE}, 'user': {'type': 'person', 'id': _USER}}
            assert args['id'] == _PAGE
            provider.notion_reads += 1
            return {
                'title': 'Battery runbook',
                'text': 'Battery checklist is on Notion.',
                'metadata': {'type': 'page'},
                'url': 'https://www.notion.so/' + _PAGE.replace('-', ''),
            }

        yield call

    monkeypatch.setattr(drive, '_delegated', drive_delegate)
    monkeypatch.setattr(slack, '_delegated', slack_delegate)
    monkeypatch.setattr(notion_knowledge, 'provider_mcp', notion_session)
    client = SimpleNamespace(chat=AsyncMock(return_value={'answers': [_ANSWER]}))
    workflow = OrganizationChat(
        relay.store, uploads, drive, slack, notion, partial(generate_answer, client, 'private-model-task')
    )

    async def publish(context, project_id=None):
        return await uploads.upload(
            owner,
            organization,
            file_name='handbook.md',
            data=context.encode(),
            mime_type='text/markdown',
            project_id=project_id,
        )

    return SimpleNamespace(
        owner=owner,
        employee=employee,
        intern=intern,
        org=organization,
        member=member_id,
        project=project,
        folder=folder,
        provider=provider,
        publish=publish,
        model=client.chat,
        standalone=standalone,
        fga=fga,
        answer=lambda bearer=employee, question=_QUESTION: workflow.answer(
            bearer, organization, question, account_token='synthetic-my-account'
        ),
    )


@pytest.mark.asyncio
async def test_one_tool_free_model_call_uses_four_sources_and_issues_labeled_citations(chat):
    upload = await chat.publish('Battery instructions from the upload.')
    answer = await chat.answer()
    assert answer['answer'] == _ANSWER and answer['unavailable'] == []
    assert [item['provider'] for item in answer['citations']] == ['uploads', 'drive', 'slack', 'notion']
    assert answer['citations'][0]['source_id'] == upload['id']
    assert (chat.provider.drive_reads, chat.provider.slack_searches, chat.provider.notion_reads) == (2, 2, 2)
    chat.standalone.assert_not_called()
    chat.model.assert_awaited_once()
    call = chat.model.call_args.kwargs
    question = call['question'].model_dump()
    assert call['token'] == 'private-model-task'
    for passage in ('from the upload', 'in Drive', 'in Slack', 'on Notion'):
        assert passage in str(question['context'])
    for label in ('[1] Admin upload', '[2] Google Drive', '[3] Slack', '[4] Notion'):
        assert label in str(question['context'])
    assert 'draft' in str(question['instructions'])
    assert not question['history'] and not question.get('tools')


@pytest.mark.asyncio
async def test_project_denial_and_cross_organization_denial_skip_provider_calls(chat, relay):
    await chat.publish('Battery confidential schedule.', project_id=chat.project)
    await chat.publish('Battery public handbook.')
    chat.model.return_value = {'answers': ['The handbook covers the battery [1].']}
    answer = await chat.answer(chat.intern)
    assert [item['provider'] for item in answer['citations']] == ['uploads']
    call = chat.model.call_args.kwargs['question'].model_dump()
    assert 'public handbook' in str(call['context']) and 'confidential schedule' not in str(call['context'])
    assert (chat.provider.drive_reads, chat.provider.slack_searches, chat.provider.notion_reads) == (0, 0, 0)
    chat.model.reset_mock()
    with pytest.raises(PermissionError):
        await chat.answer(relay.token('outsider'))
    chat.model.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('failure', ['provider', 'fga'])
async def test_failed_source_uses_remaining_evidence_without_exposing_failure_detail(chat, failure):
    await chat.publish('Battery handbook instructions.')
    if failure == 'provider':
        chat.provider.drive_failed = True
    else:

        def check(**request):
            if request['resource'] == 'document:' + chat.folder['id']:
                raise RuntimeError('Private FGA failure detail')
            return True

        chat.fga.check.side_effect = check
    chat.model.return_value = {'answers': ['Use the handbook and ask the Slack lead [1] [2].']}
    result = await chat.answer()
    assert result['unavailable'] == ['drive']
    assert [item['provider'] for item in result['citations']] == ['uploads', 'slack']
    assert 'private' not in str(result).casefold()
    assert chat.provider.drive_reads == 0


@pytest.mark.asyncio
async def test_revoked_uncited_input_withholds_full_answer_and_next_turn_has_fresh_context(chat):
    await chat.publish('Battery handbook instructions.')

    def revoke(**_):
        chat.provider.drive_revoked = True
        return {'answers': ['The upload backs this answer [1].']}

    chat.model.side_effect = revoke
    assert await chat.answer() == {'answer': ACCESS_CHANGED, 'citations': [], 'unavailable': []}
    chat.model.side_effect = None
    chat.model.return_value = {'answers': ['The handbook and Notion cover it [1] [3].']}
    result = await chat.answer(question='Repeat the battery schedule?')
    assert [item['provider'] for item in result['citations']] == ['uploads', 'notion']
    assert '10 AM' not in str(chat.model.call_args.kwargs['question'].model_dump()['context'])


@pytest.mark.asyncio
async def test_context_cap_preserves_room_for_other_providers(chat):
    await chat.publish('\n'.join(f'Battery note {i}.' for i in range(8)))
    chat.model.return_value = {'answers': ['Slack confirmed it [5] and the upload has a note [2].']}
    cites = (await chat.answer())['citations']
    assert [(item['number'], item['provider']) for item in cites] == [(5, 'slack'), (2, 'uploads')]
    prompt = str(chat.model.call_args.kwargs['question'].model_dump()['context'])
    assert all(f'Battery note {i}' in prompt for i in range(3))
    assert 'Battery note 3' not in prompt and 'on Notion' in prompt
