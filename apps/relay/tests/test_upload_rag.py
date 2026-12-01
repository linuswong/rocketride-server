"""Exercise the upload-to-answer workflow with synthetic RocketRide and FGA replies."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from authorization import AuthorizationUnavailable
from rocketride_uploads import RocketRideUpload, embed_question, generate_answer, query_pipeline, upload_pipeline
from test_memberships import relay as relay
from upload_rag import NO_ANSWER, UploadKnowledge

MODEL = 'synthetic-test-encoder'


@pytest.fixture
def knowledge(relay, tmp_path):
    async def send(token, data, *, objinfo, mimetype):
        assert token == 'private-test-task' and mimetype == 'text/markdown'
        content = data.decode()
        return {
            'documents': [
                {
                    'metadata': {'objectId': objinfo['objectId'], 'chunkId': 0},
                    'page_content': content,
                    'embedding': [1, 0] if 'launch' in content.casefold() else [0, 1],
                    'embedding_model': MODEL,
                }
            ]
        }

    owner, outsider, member = relay.token('owner'), relay.token('outsider'), relay.token('member')
    organization_id = relay.store.create_organization(owner, 'Acme')['id']
    foreign_id = relay.store.create_organization(outsider, 'Beta')['id']
    project_id = relay.store.create_project(owner, organization_id, 'Launch')['id']
    invite = relay.store.invite(owner, organization_id, 'member@example.test', project_ids=[project_id])
    member_id = relay.store.accept_invitation(member, invite['code'])['member_id']
    client = SimpleNamespace(send=AsyncMock(side_effect=send))
    fga = Mock()
    fga.check.return_value = True
    embed = AsyncMock(return_value=(MODEL, [1, 1]))
    generate = AsyncMock(side_effect=lambda _, records: records[0]['content'] + ' [1]')
    service = UploadKnowledge(
        tmp_path / 'uploads.sqlite',
        relay.store,
        fga,
        RocketRideUpload(client, 'private-test-task'),
        embed,
        generate,
        model=MODEL,
        dimensions=2,
    )
    return SimpleNamespace(
        service=service,
        owner=owner,
        member=member,
        outsider=outsider,
        member_id=member_id,
        organization_id=organization_id,
        foreign_id=foreign_id,
        project_id=project_id,
        fga=fga,
        embed=embed,
        generate=generate,
        client=client,
        send=send,
    )


async def upload(context, text, **fields):
    return await context.service.upload(
        context.owner,
        context.organization_id,
        file_name='checklist.md',
        data=text.encode(),
        mime_type='text/markdown',
        **fields,
    )


def test_private_ingestion_pipeline_uses_catalog_lanes():
    pipe = upload_pipeline({'profile': 'miniLM', 'parameters': {}})
    assert [component['provider'] for component in pipe['components']] == [
        'webhook',
        'parse',
        'preprocessor_langchain',
        'embedding_transformer',
        'response_documents',
    ]
    assert pipe['components'][-1]['input'] == [{'lane': 'documents', 'from': 'embedding_1'}]
    query = query_pipeline({'profile': 'miniLM', 'parameters': {}})
    assert [component['provider'] for component in query['components']] == [
        'chat',
        'embedding_transformer',
        'response_questions',
    ]
    assert query['components'][-1]['input'] == [{'lane': 'questions', 'from': 'embedding_1'}]


@pytest.mark.asyncio
async def test_native_query_and_answer_adapters_keep_separate_context():
    client = SimpleNamespace(
        chat=AsyncMock(
            side_effect=[
                {
                    'questions': [
                        {'questions': [{'text': 'What is the marker?', 'embedding_model': MODEL, 'embedding': [1, 0]}]}
                    ]
                },
                {'answers': ['The marker is silver [1].']},
            ]
        )
    )
    text = 'What is the marker?'
    assert await embed_question(client, 'private-embedding', text) == (MODEL, [1, 0])
    assert await generate_answer(client, 'private-model', text, [{'content': 'The marker is silver.'}]) == (
        'The marker is silver [1].'
    )
    query, answer = [call.kwargs['question'].model_dump() for call in client.chat.call_args_list]
    assert query['questions'][0]['text'] == answer['questions'][0]['text'] == text
    assert not query['context']
    assert 'silver' in str(answer['context']) and not answer['history'] and not answer.get('tools')


@pytest.mark.asyncio
async def test_retrieval_and_citations_use_organization_and_current_grants(knowledge, relay):
    k = knowledge
    handbook = await upload(k, 'Handbook confirms equipment is available.')
    restricted = await upload(k, 'Launch access code is the fictional violet marker.', project_id=k.project_id)
    await k.service.upload(
        k.outsider,
        k.foreign_id,
        file_name='other.md',
        data=b'Confidential Beta launch marker.',
        mime_type='text/markdown',
    )
    k.embed.return_value = MODEL, [1, 0]
    result = await k.service.answer(k.member, k.organization_id, 'What is the launch marker?')
    citation = result['citations'][0]
    assert citation['source_id'] == restricted['id']
    assert 'violet marker' in result['answer']
    context = k.generate.call_args.args[1]
    assert len(context) == 1 and 'vector' not in context[0]
    assert (
        k.service.read_citation(k.member, k.organization_id, restricted['id'], restricted['version'], 0)['content']
        == context[0]['content']
    )
    with pytest.raises(PermissionError):
        k.service.read_citation(k.outsider, k.foreign_id, restricted['id'], restricted['version'], 0)
    with pytest.raises(PermissionError):
        await k.service.answer(k.outsider, k.organization_id, 'Any project notes?')
    relay.store.set_project_member(k.owner, k.organization_id, k.project_id, k.member_id, present=False)
    k.generate.reset_mock()
    assert await k.service.answer(k.member, k.organization_id, 'What about the marker?') == {
        'answer': NO_ANSWER,
        'citations': [],
    }
    k.generate.assert_not_called()
    with pytest.raises(PermissionError):
        k.service.read_citation(k.member, k.organization_id, restricted['id'], restricted['version'], 0)
    assert k.service.read_citation(k.member, k.organization_id, handbook['id'], handbook['version'], 0)[
        'content'
    ].startswith('Handbook')


@pytest.mark.asyncio
async def test_revocation_and_fga_outage_do_not_return_restricted_content(knowledge, relay):
    k = knowledge
    await upload(k, 'Launch marker violet.', project_id=k.project_id)

    async def revoke_during_embedding(_):
        relay.store.set_project_member(k.owner, k.organization_id, k.project_id, k.member_id, present=False)
        return MODEL, [1, 0]

    k.embed.side_effect = revoke_during_embedding
    assert not (await k.service.answer(k.member, k.organization_id, 'What is the marker?'))['citations']
    k.generate.assert_not_called()
    relay.store.set_project_member(k.owner, k.organization_id, k.project_id, k.member_id, present=True)
    k.embed.side_effect = None
    k.fga.check.side_effect = RuntimeError('Synthetic protected provider detail')
    with pytest.raises(AuthorizationUnavailable, match='access could not be established'):
        await k.service.answer(k.member, k.organization_id, 'What is the marker?')
    k.generate.assert_not_called()
    k.fga.check.side_effect = None

    async def revoke_during_generation(_, records):
        k.fga.check.return_value = False
        return records[0]['content'] + ' [1]'

    k.generate.side_effect = revoke_during_generation
    assert await k.service.answer(k.member, k.organization_id, 'What is the marker?') == {
        'answer': 'Source access changed. Ask the question again.',
        'citations': [],
    }


@pytest.mark.asyncio
async def test_only_admins_publish_and_replacement_is_atomic(knowledge):
    k = knowledge
    with pytest.raises(PermissionError):
        await k.service.upload(
            k.member,
            k.organization_id,
            file_name='fake.md',
            data=b'fake',
            mime_type='text/markdown',
        )
    k.client.send.assert_not_called()
    original = await upload(k, 'Original handbook.')

    async def wrong_object(*args, **kwargs):
        result = await k.send(*args, **kwargs)
        result['documents'][0]['metadata']['objectId'] = 'different-upload'
        return result

    k.client.send.side_effect = wrong_object
    with pytest.raises(ValueError, match='does not belong'):
        await upload(k, 'Unpublished handbook.', document_id=original['id'], expected_version=original['version'])
    assert (
        k.service.read_citation(k.member, k.organization_id, original['id'], original['version'], 0)['content']
        == 'Original handbook.'
    )

    async def yield_during_ingest(*args, **kwargs):
        await asyncio.sleep(0)
        return await k.send(*args, **kwargs)

    k.client.send.side_effect = yield_during_ingest
    replacements = await asyncio.gather(
        *(
            upload(k, text, document_id=original['id'], expected_version=original['version'])
            for text in ('New handbook first.', 'New handbook second.')
        ),
        return_exceptions=True,
    )
    successful = [result for result in replacements if isinstance(result, dict)]
    assert len(successful) == 1 and sum(isinstance(result, ValueError) for result in replacements) == 1
    with pytest.raises(PermissionError):
        k.service.read_citation(k.member, k.organization_id, original['id'], original['version'], 0)
    answer = await k.service.answer(k.member, k.organization_id, 'What does the handbook say?')
    assert 'Original handbook' not in answer['answer']
    assert answer['citations'][0]['version'] == successful[0]['version']
