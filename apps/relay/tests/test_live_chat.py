"""Check authorization and citations for the live chat orchestration with synthetic data."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'trusted'))
from live_chat import LiveChat, generate_gemini, generate_gemini_general  # noqa: E402


def test_general_gemini_requests_only_the_user_question(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {
        'candidates': [{'content': {'parts': [{'text': 'internal', 'thought': True}, {'text': 'The rewritten text.'}]}}]
    }
    post = Mock(return_value=response)
    monkeypatch.setattr('live_chat.requests.post', post)
    question = 'Rewrite this politely: Send the update now.'
    assert generate_gemini_general('synthetic-key', question) == 'The rewritten text.'
    request = post.call_args.kwargs
    assert post.call_args.args == (
        'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent',
    )
    assert request['json']['generationConfig'] == {
        'maxOutputTokens': 2048,
        'thinkingConfig': {'thinkingLevel': 'LOW'},
    }
    assert request['json']['contents'] == [{'role': 'user', 'parts': [{'text': question}]}]
    assert 'tools' not in request['json']
    assert question not in str(request['json']['systemInstruction'])


def test_cited_gemini_uses_medium_thinking(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {'candidates': [{'content': {'parts': [{'text': 'The pilot is Dec 8 [1].'}]}}]}
    post = Mock(return_value=response)
    monkeypatch.setattr('live_chat.requests.post', post)
    assert generate_gemini('synthetic-key', 'When is the pilot?', [{'content': 'The pilot is Dec 8.'}]) == (
        'The pilot is Dec 8 [1].'
    )
    assert post.call_args.kwargs['json']['generationConfig']['thinkingConfig'] == {'thinkingLevel': 'MEDIUM'}


@pytest.fixture
def chat():
    caller = SimpleNamespace(subject='employee')
    verifier, fga, accounts, vault, slack, drive, generate = (Mock() for _ in range(7))
    verifier.verify.return_value = caller
    accounts._identity.return_value = caller
    accounts.list_accounts.return_value = [{'id': 'synthetic-account'}]
    slack.read_connected.return_value = {
        'messages': [{'text': 'The battery check is complete.', 'ts': '1795520000.000001'}]
    }
    drive.read_connected.return_value = {'title': 'Demo document', 'text': 'The battery log was filed today.'}
    config = {
        'subjects': {'employee': 'user:employee'},
        'slack_members': {'employee': {'workspace': 'T123', 'member': 'U123'}},
        'sources': [
            {'provider': 'slack', 'id': 'C123', 'resource': 'document:mechanical', 'title': 'Mechanical Slack'},
            {'provider': 'drive', 'id': 'File_1', 'resource': 'document:drive_demo'},
        ],
    }
    handler = LiveChat(config, verifier, fga, accounts, vault, slack, drive, generate)
    return SimpleNamespace(handler=handler, fga=fga, accounts=accounts, slack=slack, drive=drive, generate=generate)


def test_chat_uses_both_authorized_sources_and_actual_links(chat):
    chat.fga.check.return_value = True
    chat.generate.return_value = 'The check is complete [1] and the log was filed [2].'
    checked = chat.handler.answer('api', 'account', 'What happened with the battery?')
    assert [item['source_id'] for item in checked['citations']] == [
        'https://app.slack.com/archives/C123/p1795520000000001',
        'https://drive.google.com/open?id=File_1',
    ]
    context = chat.generate.call_args.args[1]
    assert {item['resource'] for item in context} == {'document:mechanical', 'document:drive_demo'}


def test_denied_source_never_reaches_provider_or_model(chat):
    chat.fga.check.side_effect = lambda **request: request['resource'] == 'document:drive_demo'
    chat.generate.return_value = 'The log was filed [1].'
    checked = chat.handler.answer('api', 'account', 'What happened with the battery?')
    assert len(checked['citations']) == 1
    chat.slack.read_connected.assert_not_called()
    assert {item['resource'] for item in chat.generate.call_args.args[1]} == {'document:drive_demo'}


def test_rejects_subject_mismatch_before_any_source_read(chat):
    chat.accounts._identity.side_effect = ValueError('Mismatched authentication.')
    with pytest.raises(ValueError):
        chat.handler.answer('api', 'other-account', 'Any updates?')
    chat.fga.check.assert_not_called()
    chat.generate.assert_not_called()
