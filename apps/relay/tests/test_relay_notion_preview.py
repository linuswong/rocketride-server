"""Verify the local Notion OAuth flow without registering a live client."""

import asyncio
import base64
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

import relay_notion_preview
from knowledge_answer import Evidence
from relay_connections import PreviewConnections
from relay_notion_preview import EncryptedNotionGrant, NotionReconnectionRequired, PreviewNotionLink
from slack_operator_callback import (
    NOTION_PATH,
    PREVIEW_ORIGIN,
    PREVIEW_PATH,
    LocalConsentCallback,
    PreviewUnavailableError,
)
from test_memberships import relay as relay
from test_slack_operator_callback import tls_files as tls_files

WORKSPACE = '11111111-1111-4111-8111-111111111111'
PERSON = '22222222-2222-4222-8222-222222222222'
PAGE = '33333333-3333-4333-8333-333333333333'
SECOND_PAGE = '44444444-4444-4444-8444-444444444444'
ISSUER = 'https://mcp.notion.com'


@pytest.fixture
def notion(relay, monkeypatch):
    owner = relay.token('owner')
    organization = relay.store.create_organization(owner, 'Local Notion test')['id']
    link = PreviewNotionLink(relay.verifier, relay.store, organization, 'owner', WORKSPACE)
    post = Mock(
        side_effect=[{'client_id': 'fixture-client'}, {'access_token': 'fixture-token', 'token_type': 'Bearer'}]
    )
    identity = AsyncMock(return_value=(WORKSPACE, PERSON))
    monkeypatch.setattr(link, '_post', post)
    monkeypatch.setattr(relay_notion_preview, '_identity', identity)
    return SimpleNamespace(link=link, owner=owner, post=post, identity=identity)


def test_notion_callback_is_bound_to_member_and_pkce_and_rechecks_provider(notion, relay, tls_files):
    cert, key = tls_files
    host = PreviewConnections(None, None, validator=relay.verifier, notion=notion.link)
    with LocalConsentCallback(cert, key, port=0, preview=host) as listener, requests.Session() as http:
        http.trust_env = False
        origin = f'https://localhost:{listener._port}'
        base = f'https://127.0.0.1:{listener._port}'
        http.headers['Host'] = f'localhost:{listener._port}'

        def api(data, token=notion.owner):
            headers = {'Origin': PREVIEW_ORIGIN, 'Authorization': 'Bearer ' + token}
            return http.post(base + PREVIEW_PATH, json=data, headers=headers, verify=str(cert), timeout=5)

        response = api({'action': 'notion_start'})
        assert response.status_code == 200
        authorization = response.json()
        query = parse_qs(urlsplit(authorization['url']).query)
        assert query['code_challenge_method'] == ['S256']
        finish = {'action': 'notion_finish', 'state': authorization['state']}
        assert api(finish).json() == {'status': 'authorizing'}
        assert api(finish, relay.token('someone-else')).status_code == 403
        data = {'code': 'synthetic-code', 'issuer': ISSUER, 'state': authorization['state']}
        options = {'verify': str(cert), 'timeout': 5}
        assert (
            http.post(base + NOTION_PATH, json=data, headers={'Origin': PREVIEW_ORIGIN}, **options).status_code == 400
        )
        headers = {'Origin': origin}
        assert (
            http.post(
                base + NOTION_PATH, json={**data, 'issuer': 'https://other.test'}, headers=headers, **options
            ).status_code
            == 400
        )
        assert http.post(base + NOTION_PATH, json=data, headers=headers, **options).status_code == 204
        assert http.post(base + NOTION_PATH, json=data, headers=headers, **options).status_code == 400
        assert api(finish).json() == {'status': 'connected'}
        assert api(finish).status_code == 403
        assert api({'action': 'notion_status'}).json() == {'status': 'connected'}
        notion.identity.return_value = (WORKSPACE, 'different-person')
        assert api({'action': 'notion_status'}).json() == {'status': 'not_connected'}

    verifier = notion.post.call_args.kwargs['data']['code_verifier']
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    assert query['code_challenge'] == [challenge]
    assert notion.post.call_count == 2


def test_notion_rejects_a_different_workspace_and_expires_pending_state(notion, monkeypatch):
    first = notion.link.start(notion.owner)['state']
    now = relay_notion_preview.time.monotonic()
    monkeypatch.setattr(relay_notion_preview, 'time', SimpleNamespace(monotonic=lambda: now + 301))
    assert not notion.link.receive(first, 'synthetic-code', ISSUER)
    with pytest.raises(PermissionError):
        notion.link.finish(notion.owner, first)
    second = notion.link.start(notion.owner)['state']
    assert notion.link.receive(second, 'synthetic-code', ISSUER)
    notion.identity.return_value = ('different-workspace', PERSON)
    with pytest.raises(PermissionError, match='designated'):
        notion.link.finish(notion.owner, second)
    assert notion.link.status(notion.owner) == {'status': 'not_connected'}


def test_encrypted_grant_renews_after_restart_and_survives_temporary_failure(relay, tmp_path, monkeypatch):
    from cryptography.fernet import Fernet

    owner = relay.token('owner')
    organization = relay.store.create_organization(owner, 'Notion renewal fixture')['id']
    first_renewal = 'fictional-renewal-1'
    second_renewal = 'fictional-renewal-2'
    key = Fernet.generate_key()
    path = tmp_path / 'notion-grant.fernet'

    def listener(encryption_key):
        return PreviewNotionLink(
            relay.verifier,
            relay.store,
            organization,
            'owner',
            WORKSPACE,
            grant_store=EncryptedNotionGrant(path, encryption_key),
        )

    identity = AsyncMock(return_value=(WORKSPACE, PERSON))
    monkeypatch.setattr(relay_notion_preview, '_identity', identity)
    link = listener(key)
    link._post = Mock(
        side_effect=[
            {'client_id': 'fixture-client'},
            {'access_token': 'fixture-token', 'token_type': 'Bearer', 'refresh_token': first_renewal},
        ]
    )
    started = link.start(owner)
    assert link.receive(started['state'], 'fictional-code', ISSUER)
    assert link.finish(owner, started['state']) == {'status': 'connected'}
    encrypted = path.read_bytes()
    assert b'fixture-token' not in encrypted and first_renewal.encode() not in encrypted
    assert listener(Fernet.generate_key()).status(owner) == {'status': 'unavailable'}

    restarted = listener(key)
    restarted._post = Mock(
        side_effect=[
            PreviewUnavailableError('Temporary fixture outage.'),
            {'access_token': 'second-token', 'token_type': 'Bearer', 'refresh_token': second_renewal},
        ]
    )
    with pytest.raises(PermissionError):
        restarted.status(relay.token('employee'))
    restarted._post.assert_not_called()
    assert restarted.status(owner) == {'status': 'unavailable', 'linked': True}
    assert path.read_bytes() == encrypted
    assert restarted.status(owner) == {'status': 'connected'}
    assert restarted._post.call_args.kwargs['data']['refresh_token'] == first_renewal
    assert path.read_bytes() != encrypted

    revoked = listener(key)
    revoked._post = Mock(side_effect=NotionReconnectionRequired('Fixture grant revoked.'))
    assert revoked.status(owner) == {'status': 'reconnect'}
    assert revoked._post.call_args.kwargs['data']['refresh_token'] == second_renewal
    assert not path.exists()


def test_notion_chat_pins_page_and_checks_each_cited_version(relay, tmp_path, monkeypatch):
    owner = relay.token('owner')
    org = relay.store.create_organization(owner, 'Pinned Notion page')['id']
    other = relay.store.create_organization(owner, 'Other organization')['id']
    path = tmp_path / 'notion-page-id.txt'
    path.write_text(PAGE, encoding='utf-8')
    check = Mock(return_value=True)
    link = PreviewNotionLink(relay.verifier, relay.store, org, 'owner', WORKSPACE, page_path=path, check_viewer=check)
    assert link.chat_enabled
    assert link.notion_pages(owner, org)[1] == [{'id': PAGE, 'page_id': PAGE, 'workspace_id': WORKSPACE}]
    with pytest.raises(PermissionError):
        link.notion_pages(owner, other)
    with pytest.raises(PermissionError):
        link.notion_pages(relay.token('employee'), org)
    assert not link.check(subject='user:owner', relation='can_view', resource='document:' + PERSON)
    check.assert_not_called()

    link._member = relay.store.membership(owner, org)['id']
    link._person, link._token, link._link_id = PERSON, 'fixture-token', 'fixture-connection'
    link._expires = relay_notion_preview.time.monotonic() + 600
    assert link._grant(org, link._member).workspace_id == WORKSPACE
    assert link._grant(other, link._member) is None
    record = {
        'resource': 'document:' + PAGE,
        'chunk_id': 0,
        'title': 'Test page',
        'source_id': 'https://www.notion.so/' + PAGE.replace('-', ''),
        'version': 'a' * 64,
        'content': 'Fictional marker BLUE-814.',
    }
    evidence = Evidence([record], lambda: True, AsyncMock(return_value=True))
    monkeypatch.setattr(link._knowledge, 'retrieve', AsyncMock(return_value=evidence))
    response = link.ask(owner, org, 'What is the Notion marker?')
    assert 'BLUE-814' in response['answer']
    assert response['citations'][0]['provider'] == 'notion' and response['citations'][0]['number'] == 1
    ref = (record['source_id'], record['version'], 0)
    reopen = AsyncMock(return_value={'text': record['content']})
    monkeypatch.setattr(link._knowledge, 'read_citation', reopen)
    assert link.citation(owner, org, *ref) == {'text': record['content']}
    reopen.side_effect = PermissionError('Page access lost.')
    assert link.history(owner, org, {ref}) == {ref: False}
    path.write_text('', encoding='utf-8')
    assert not link.chat_enabled
    assert link.notion_pages(owner, org)[1] == []


def test_notion_chat_rechecks_each_approved_page(relay, tmp_path, monkeypatch):
    owner = relay.token('owner')
    organization = relay.store.create_organization(owner, 'Selected Notion pages')['id']
    path = tmp_path / 'notion-page-id.txt'
    path.write_text(json.dumps([PAGE, SECOND_PAGE]), encoding='utf-8')
    allowed_pages = {SECOND_PAGE}
    check = Mock(side_effect=lambda _subject, resource: resource.removeprefix('document:') in allowed_pages)
    link = PreviewNotionLink(
        relay.verifier, relay.store, organization, 'owner', WORKSPACE, page_path=path, check_viewer=check
    )
    link._member = relay.store.membership(owner, organization)['id']
    link._person, link._token, link._link_id = PERSON, 'fixture-token', 'fixture-connection'
    link._expires = relay_notion_preview.time.monotonic() + 600
    restricted = {
        'title': 'Harbor review',
        'content': 'Harbor review approved.',
        'updated_at': None,
        'version': 'a' * 64,
    }
    read = AsyncMock(return_value=[restricted])
    monkeypatch.setattr(link._knowledge, '_read_pages', read)

    evidence = asyncio.run(link.find(owner, organization, 'Harbor review', limit=4))
    assert {call.args[1] for call in check.call_args_list} == {'document:' + PAGE, 'document:' + SECOND_PAGE}
    assert [page['page_id'] for page in read.call_args.args[1]] == [SECOND_PAGE]
    assert [record['resource'] for record in evidence.records] == ['document:' + SECOND_PAGE]
    assert evidence.relay_current()
    assert asyncio.run(evidence.provider_current())

    path.write_text(PAGE, encoding='utf-8')
    assert not evidence.relay_current()
    assert not asyncio.run(evidence.provider_current())
    with pytest.raises(PermissionError, match='Citation unavailable'):
        link.saved_citation(owner, organization, evidence.records[0]['source_id'], 'a' * 64, 0)

    for invalid in ([PAGE, False], [PAGE, PAGE.replace('-', '')], [PAGE] * 5, {'page': PAGE}):
        path.write_text(json.dumps(invalid), encoding='utf-8')
        assert not link.chat_enabled
        assert link.notion_pages(owner, organization)[1] == []
