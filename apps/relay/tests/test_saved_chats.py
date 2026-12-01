"""Exercise saved chat operations through independent, authenticated preview sessions."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
import requests

from knowledge_answer import Evidence
from memberships import RelayMemberships
from relay_connections import PreviewConnections, SlackAcceptance
from relay_drive_preview import PreviewDrive
from relay_organizations_preview import PreviewOrganizations
from slack_operator_callback import PREVIEW_ORIGIN, PREVIEW_PATH, LocalConsentCallback
from test_memberships import relay as relay
from test_slack_operator_callback import tls_files as tls_files


def _host(relay, *, generate_auto=None):
    memberships = RelayMemberships(relay.path, relay.verifier)
    organizations = PreviewOrganizations(memberships, relay.path.with_name('uploads.sqlite'))
    return PreviewConnections(
        None, None, validator=relay.verifier, organizations=organizations, generate_auto=generate_auto
    )


def _request(host, token, organization, operation, **fields):
    data = {'action': 'organizations', 'operation': operation, 'organization_id': organization, **fields}
    return host.organization_request(data, token)['result']


def test_saved_chat_restart_http_pagination_and_account_isolation(relay, tls_files):
    owner, coworker = relay.token('owner'), relay.token('coworker')
    org = relay.store.create_organization(owner, 'Fixture')['id']
    other_org = relay.store.create_organization(owner, 'Other workspace')['id']
    invite = relay.store.invite(owner, org, 'coworker@example.test')['code']
    relay.store.accept_invitation(coworker, invite)
    cert, key = tls_files

    def request(listener, session, token, operation, status=200, organization_id=org, **fields):
        response = session.post(
            f'https://127.0.0.1:{listener._port}{PREVIEW_PATH}',
            verify=str(cert),
            timeout=5,
            headers={
                'Host': f'localhost:{listener._port}',
                'Origin': PREVIEW_ORIGIN,
                'Authorization': f'Bearer {token}',
            },
            json={'action': 'organizations', 'operation': operation, 'organization_id': organization_id, **fields},
        )
        assert response.status_code == status
        assert response.headers['Cache-Control'] == 'no-store'
        return response.json().get('result')

    with LocalConsentCallback(cert, key, port=0, preview=_host(relay)) as listener, requests.Session() as browser:
        browser.trust_env = False
        chat = uuid4().hex
        created = request(listener, browser, owner, 'saved_chats_create', chat_id=chat)
        assert created['id'] == chat
        assert request(listener, browser, owner, 'saved_chats_create', chat_id=chat) == created
        other_chat = request(listener, browser, owner, 'saved_chats_create', chat_id=uuid4().hex)['id']
        assert request(listener, browser, owner, 'saved_chats_rename', chat_id=chat, title='My fixture chat')
        message = {'chat_id': chat, 'question': 'Hello', 'selection': 'auto', 'turn_id': uuid4().hex}
        first = request(listener, browser, owner, 'saved_chats_send', **message)
        assert request(listener, browser, owner, 'saved_chats_send', **message) == first
        request(listener, browser, owner, 'saved_chats_send', status=400, **{**message, 'question': 'Hey'})
        request(listener, browser, owner, 'saved_chats_send', status=400, **message, answer='client supplied')
        for _ in range(11):
            request(listener, browser, owner, 'saved_chats_send', **{**message, 'turn_id': uuid4().hex})

    # A fresh TLS listener, connection, and session load the same database.
    with LocalConsentCallback(cert, key, port=0, preview=_host(relay)) as listener, requests.Session() as browser:
        browser.trust_env = False
        listing = request(listener, browser, owner, 'saved_chats_list')
        assert {item['id']: item['title'] for item in listing} == {chat: 'My fixture chat', other_chat: 'New chat'}
        page = request(listener, browser, owner, 'saved_chats_open', chat_id=chat, before=None)
        assert len(page['turns']) == 10 and page['before'] is not None
        earlier = request(listener, browser, owner, 'saved_chats_open', chat_id=chat, before=page['before'])
        assert len(earlier['turns']) == 2 and earlier['turns'][0] == first and earlier['before'] is None
        assert request(listener, browser, owner, 'saved_chats_open', chat_id=other_chat, before=None)['turns'] == []
        assert request(listener, browser, coworker, 'saved_chats_list') == []
        request(listener, browser, coworker, 'saved_chats_open', chat_id=chat, before=None, status=403)
        request(
            listener,
            browser,
            owner,
            'saved_chats_open',
            chat_id=chat,
            before=None,
            organization_id=other_org,
            status=403,
        )
        request(listener, browser, 'invalid', 'saved_chats_list', status=401)
        assert request(listener, browser, owner, 'saved_chats_delete', chat_id=chat)
        request(listener, browser, owner, 'saved_chats_open', chat_id=chat, before=None, status=403)


def test_auto_history_withholds_answer_if_uncited_input_is_removed(relay):
    owner = relay.token('owner')
    org = relay.store.create_organization(owner, 'Fixture')['id']
    model_context = []

    async def generate(question, remaining, records, searched, unavailable, preferred):
        if remaining:
            return {'sources': ['uploads'], 'query': question}
        model_context.extend(records)
        return 'Synthetic plan [1].'

    host = _host(relay, generate_auto=generate)
    for i in (1, 2):
        _request(
            host,
            owner,
            org,
            'add_preview_upload',
            file_name=f'plan-{i}.md',
            text=f'Synthetic plan item number {i}.',
            project_id=None,
        )
    chat = _request(host, owner, org, 'saved_chats_create', chat_id=uuid4().hex)['id']
    turn_id = uuid4().hex
    send = {'chat_id': chat, 'turn_id': turn_id, 'selection': 'auto', 'question': 'Find synthetic plan items'}
    result = _request(host, owner, org, 'saved_chats_send', **send)
    assert len(model_context) == 2 and all(not row['source_id'].startswith('synthetic:') for row in model_context)
    answer = result['payload']['parts'][0][1]
    (citation,) = answer['citations']
    reference = [citation[key] for key in ('provider', 'source_id', 'version', 'chunk_id')]
    uncited = next(row for row in model_context if row['source_id'] != citation['source_id'])

    host = _host(relay)
    assert _request(host, owner, org, 'saved_chats_open', chat_id=chat, before=None)['turns'] == [result]
    assert (
        'Synthetic plan'
        in _request(host, owner, org, 'saved_chats_citation', chat_id=chat, turn_id=turn_id, reference=reference)[
            'text'
        ]
    )
    _request(
        host, owner, org, 'remove_preview_upload', document_id=uncited['source_id'], expected_version=uncited['version']
    )
    assert _request(host, owner, org, 'saved_chats_open', chat_id=chat, before=None)['turns'] == [
        {'id': turn_id, 'unavailable': True},
    ]
    assert _request(host, owner, org, 'saved_chats_send', **send) == {'id': turn_id, 'unavailable': True}
    with pytest.raises(PermissionError):
        _request(host, owner, org, 'saved_chats_citation', chat_id=chat, turn_id=turn_id, reference=reference)


def test_saved_drive_citation_rechecks_current_access_without_issued_cache(relay):
    owner = relay.token('owner')
    org = relay.store.create_organization(owner, 'Fixture')['id']
    accounts = Mock()
    accounts._identity.return_value = SimpleNamespace(subject='owner')
    record = {
        'resource': 'document:fixture',
        'chunk_id': 0,
        'title': 'Fixture',
        'source_id': 'https://drive.google.com/open?id=fixture',
        'version': 'e' * 64,
        'content': 'The Drive fixture is ready.',
    }

    def restart():
        memberships = RelayMemberships(relay.path, relay.verifier)
        preview = PreviewOrganizations(memberships, relay.path.with_name('uploads.sqlite'))
        drive = PreviewDrive(memberships, relay.path.with_name('folder.txt'), org, accounts, Mock(), Mock())
        drive.retrieve = AsyncMock(return_value=Evidence([record], lambda: True, AsyncMock(return_value=True)))
        drive._knowledge.read_citation = AsyncMock(return_value={'text': record['content']})
        host = PreviewConnections(
            accounts,
            None,
            validator=relay.verifier,
            organizations=preview,
            drive=drive,
            slack_test=SlackAcceptance('owner', (), Mock(), org),
        )
        return host, drive

    def request(operation, *, delegated=True, **fields):
        data = {'action': 'organizations', 'operation': operation, 'organization_id': org, **fields}
        return host.organization_request(data, owner, 'delegated' if delegated else None)['result']

    host, drive = restart()
    chat = request('saved_chats_create', chat_id=uuid4().hex)['id']
    turn_id = uuid4().hex
    saved = request('saved_chats_send', chat_id=chat, turn_id=turn_id, question='What is ready?', selection='drive')
    (citation,) = saved['payload']['parts'][0][1]['citations']
    reference = [citation[key] for key in ('provider', 'source_id', 'version', 'chunk_id')]

    host, drive = restart()
    assert not drive._issued
    assert request('saved_chats_open', chat_id=chat, before=None)['turns'] == [saved]
    assert request('saved_chats_citation', chat_id=chat, turn_id=turn_id, reference=reference) == {
        'text': record['content']
    }
    assert request('saved_chats_open', delegated=False, chat_id=chat, before=None)['turns'] == [
        {'id': turn_id, 'unavailable': True},
    ]
    drive._knowledge.read_citation.side_effect = PermissionError('Grant revoked.')
    assert request('saved_chats_open', chat_id=chat, before=None)['turns'] == [{'id': turn_id, 'unavailable': True}]
