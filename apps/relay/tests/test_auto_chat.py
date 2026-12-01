"""Exercise model-directed search through the authenticated organization preview."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import requests

from knowledge_answer import ACCESS_CHANGED, Evidence
from live_chat import generate_gemini_auto
from relay_connections import PreviewConnections, SlackAcceptance
from relay_organizations_preview import PreviewOrganizations
from slack_operator_callback import PREVIEW_ORIGIN, PREVIEW_PATH, LocalConsentCallback, PreviewUnavailableError
from test_memberships import relay as relay
from test_slack_operator_callback import tls_files as tls_files


@pytest.fixture
def auto_preview(relay):
    owner = relay.token('owner')
    organization = relay.store.create_organization(owner, 'Synthetic planning fixture')['id']
    preview = PreviewOrganizations(relay.store, relay.path.with_name('uploads.sqlite'))
    upload = preview.request(
        {
            'action': 'organizations',
            'operation': 'add_preview_upload',
            'organization_id': organization,
            'file_name': 'fixture.md',
            'text': 'Open task: update the synthetic release checklist.',
            'project_id': None,
        },
        owner,
    )['result']
    model = AsyncMock()
    slack = AsyncMock(return_value=None)
    acceptance = SlackAcceptance('owner', (), Mock(), organization, retrieve=slack)
    host = PreviewConnections(
        None, None, validator=relay.verifier, organizations=preview, slack_test=acceptance, generate_auto=model
    )

    def ask(question, token=owner):
        return host.organization_request(
            {
                'action': 'organizations',
                'operation': 'preview_auto_chat',
                'organization_id': organization,
                'question': question,
            },
            token,
        )['result']

    return SimpleNamespace(
        ask=ask, model=model, slack=slack, preview=preview, owner=owner, org=organization, upload=upload, host=host
    )


def test_signed_in_auto_uses_work_evidence_and_opens_the_citation(auto_preview, tls_files):
    auto = auto_preview
    auto.model.side_effect = [
        {'query': 'open task release checklist', 'sources': ['uploads']},
        'Update the synthetic release checklist [1].',
    ]
    cert, key = tls_files
    with LocalConsentCallback(cert, key, port=0, preview=auto.host) as listener, requests.Session() as session:
        session.trust_env = False
        session.headers.update(
            {
                'Host': f'localhost:{listener._port}',
                'Origin': PREVIEW_ORIGIN,
                'Authorization': f'Bearer {auto.owner}',
            }
        )
        endpoint = f'https://127.0.0.1:{listener._port}{PREVIEW_PATH}'

        def request(operation, **fields):
            response = session.post(
                endpoint,
                verify=str(cert),
                timeout=5,
                json={'action': 'organizations', 'operation': operation, 'organization_id': auto.org, **fields},
            )
            assert response.status_code == 200
            return response.json()['result']

        answer = request('preview_auto_chat', question='What work can I do today?')
        assert answer['answer'] == 'Update the synthetic release checklist [1].'
        assert answer['searched'] == ['uploads'] and answer['unavailable'] == []
        (citation,) = answer['citations']
        assert citation['source_id'] == auto.upload['id']
        fields = {key: citation[key] for key in ('provider', 'source_id', 'version', 'chunk_id')}
        assert request('preview_citation', **fields)['text'] == 'Open task: update the synthetic release checklist.'
    auto.slack.assert_not_awaited()


def test_general_answer_and_missing_membership_make_no_provider_calls(auto_preview, relay, monkeypatch):
    auto = auto_preview
    retrieve = AsyncMock()
    monkeypatch.setattr(auto.preview, 'retrieve_uploads', retrieve)
    auto.model.return_value = 'Sort the backlog by urgency and impact.'
    with pytest.raises(PermissionError):
        auto.ask('What work can I do today?', relay.token('stranger'))
    auto.model.assert_not_awaited()
    assert auto.ask('How do I prioritize a backlog?') == {
        'answer': auto.model.return_value,
        'citations': [],
        'searched': [],
        'unavailable': [],
    }
    auto.slack.assert_not_awaited()
    retrieve.assert_not_awaited()


def test_named_source_starts_first_then_widens_on_partial_failure(auto_preview):
    auto = auto_preview
    auto.slack.side_effect = RuntimeError('Sensitive provider error')
    auto.model.side_effect = [
        {'query': 'open tasks', 'sources': ['slack']},
        {'query': 'open task release checklist', 'sources': ['uploads']},
        'Update the synthetic release checklist [1].',
    ]
    answer = auto.ask('Check Slack for what I can work on today.')
    assert answer['searched'] == ['slack', 'uploads']
    assert answer['unavailable'] == ['slack']
    assert answer['citations'][0]['provider'] == 'uploads'
    assert [call.args[1] for call in auto.model.await_args_list] == [['slack'], ['uploads'], []]
    assert 'Sensitive' not in str(auto.model.await_args_list)


@pytest.mark.parametrize('question', ['Only check Slack.', 'Check only Slack.', 'Slack only.'])
def test_auto_enforces_an_explicit_source_limit(auto_preview, monkeypatch, question):
    auto = auto_preview
    retrieve = AsyncMock()
    monkeypatch.setattr(auto.preview, 'retrieve_uploads', retrieve)
    auto.model.side_effect = [
        {'query': 'open tasks', 'sources': ['slack']},
        'Slack returned too little. Which project should I focus on?',
    ]
    answer = auto.ask(question)
    assert answer['searched'] == ['slack'] and answer['unavailable'] == []
    assert 'I found too little' in answer['answer']
    assert [call.args[1] for call in auto.model.await_args_list] == [['slack'], []]
    retrieve.assert_not_awaited()


@pytest.mark.parametrize('target', ['uploads', 'notion', 'gmail'])
def test_auto_rejects_a_model_proposed_source_outside_scope(auto_preview, monkeypatch, target):
    auto = auto_preview
    retrieve = AsyncMock()
    monkeypatch.setattr(auto.preview, 'retrieve_uploads', retrieve)
    auto.model.return_value = {'query': 'open tasks', 'sources': [target]}
    with pytest.raises(PreviewUnavailableError, match='Auto chat is temporarily unavailable'):
        auto.ask('Only search Slack for open tasks.')
    auto.model.assert_awaited_once()
    auto.slack.assert_not_awaited()
    retrieve.assert_not_awaited()


def test_unchecked_provider_evidence_is_withheld_from_the_model(auto_preview):
    auto = auto_preview
    current = AsyncMock(return_value=False)
    auto.slack.return_value = Evidence([{'content': 'A revoked Slack excerpt.'}], lambda: True, current)
    auto.model.return_value = {'query': 'open tasks', 'sources': ['slack']}
    assert auto.ask('Check Slack for open tasks.') == {
        'answer': ACCESS_CHANGED,
        'citations': [],
        'unavailable': [],
    }
    auto.model.assert_awaited_once()
    current.assert_awaited_once()


def test_gemini_auto_proposes_a_function_call_with_bounded_options(monkeypatch):
    args = {'query': 'open tasks', 'sources': ['uploads']}
    part = {'functionCall': {'name': 'search_workspace', 'args': args}}
    reply = SimpleNamespace(status_code=200, json=lambda: {'candidates': [{'content': {'parts': [part]}}]})
    post = Mock(return_value=reply)
    monkeypatch.setattr('live_chat.requests.post', post)
    assert generate_gemini_auto('synthetic-key', 'What work can I do today?', ['uploads'], [], [], [], None) == args
    body = post.call_args.kwargs['json']
    assert body['generationConfig']['thinkingConfig'] == {'thinkingLevel': 'LOW'}
    assert body['toolConfig'] == {'functionCallingConfig': {'mode': 'AUTO'}}
    (declaration,) = body['tools'][0]['functionDeclarations']
    assert declaration['parameters']['properties']['sources']['items']['enum'] == ['uploads']
    assert json.loads(body['contents'][0]['parts'][0]['text'])['excerpts'] == ''
