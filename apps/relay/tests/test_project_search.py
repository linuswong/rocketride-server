"""Verify local Find across signed sessions, selected sources, and current grants."""

from unittest.mock import AsyncMock, Mock

import pytest
import requests

from knowledge_answer import Evidence
from project_search import FindRequest, find_project_sources
from relay_connections import PreviewConnections
from relay_organizations_preview import PreviewOrganizations
from slack_operator_callback import PREVIEW_ORIGIN, PREVIEW_PATH, LocalConsentCallback
from test_memberships import relay as relay
from test_slack_operator_callback import tls_files as tls_files

_REQUEST = {'action': 'find', 'organization_id': 'fixture', 'query': 'Pine launch plan'}


def _evidence(*records, provider_current=True, relay_current=None):
    provider_check = AsyncMock(return_value=provider_current) if provider_current is not None else None
    return Evidence(list(records), relay_current or Mock(return_value=True), provider_check)


def _record(source_id, title, text, **metadata):
    return {'source_id': source_id, 'version': 'fixture', 'title': title, 'content': text, **metadata}


@pytest.mark.parametrize(
    'fields',
    [
        {'query': ' '},
        {'query': 'x' * 1201},
        {'organization_id': []},
        {'source': 'uploads'},
        {'type': 'spreadsheet'},
        {'from': '2026-02-29'},
        {'to': '2026-01-01T00:00:00Z'},
        {'from': '2026-11-16', 'to': '2026-11-15'},
        {'role': 'owner'},
    ],
)
def test_search_rejects_invalid_filters_and_caller_supplied_role(fields):
    with pytest.raises(ValueError):
        FindRequest.parse({**_REQUEST, **fields})


async def test_search_ranks_exact_title_validates_links_and_deduplicates_chunks():
    drive_url = 'https://drive.google.com/open?id=fixture_plan'
    notion_url = 'https://www.notion.so/' + 'a' * 32
    drive = _evidence(
        _record(drive_url, 'Pine launch plan', 'Pine launch plan goes live on Friday.', updated_at='2026-11-16'),
        _record(drive_url, 'Pine launch plan', 'Review the appendix before launch.'),
        _record('https://drive.google.com/open?id=wrong&extra=bad', 'Pine launch plan', 'Discard this result.'),
        _record('https://drive.google.com.example/open?id=spoof', 'Pine launch plan', 'Discard this result too.'),
    )
    notion = _evidence(
        _record(
            notion_url, 'Release FAQ', 'Read the Pine launch plan for details.', updated_at='2026-11-18T12:30:00-08:00'
        ),
    )
    unrelated = _evidence(_record('https://app.slack.com/archives/C123/p1665595000000010', 'Ordinary chat', 'Hello.'))

    result = await find_project_sources(
        FindRequest.parse(_REQUEST),
        {
            'drive': AsyncMock(return_value=drive),
            'notion': AsyncMock(return_value=notion),
            'slack': AsyncMock(return_value=unrelated),
        },
        lambda: True,
    )

    assert result == {
        'results': [
            {
                'source': 'drive',
                'type': 'document',
                'title': 'Pine launch plan',
                'excerpt': 'Pine launch plan goes live on Friday.',
                'url': drive_url,
                'updated_at': '2026-11-16T00:00:00Z',
            },
            {
                'source': 'notion',
                'type': 'page',
                'title': 'Release FAQ',
                'excerpt': 'Read the Pine launch plan for details.',
                'url': notion_url,
                'updated_at': '2026-11-18T20:30:00Z',
            },
        ],
        'unavailable': [],
    }
    drive.provider_current.assert_awaited_once()


async def test_search_rechecks_grants_filters_undated_results_and_isolates_failures():
    request = FindRequest.parse({**_REQUEST, 'from': '2025-09-12', 'to': '2025-09-12'})
    slack_url = 'https://app.slack.com/archives/C123/p1665595000000010'
    slack = _evidence(
        _record(slack_url, 'Pine launch decision', 'Pine launch moved to Tuesday', updated_at='2025-09-12T05:00:00Z'),
        _record(
            'https://app.slack.com/archives/C123/p1665595500000010', 'Pine launch change', 'Pine launch moved to Friday'
        ),
    )
    drive = _evidence(
        _record('https://drive.google.com/open?id=revoked', 'Private Pine launch plan', 'Restricted snippet.'),
        relay_current=Mock(side_effect=[True, False]),
    )
    notion = AsyncMock(side_effect=ValueError('sensitive provider fail detail'))
    sources = {'slack': AsyncMock(return_value=slack), 'drive': AsyncMock(return_value=drive), 'notion': notion}
    result = await find_project_sources(request, sources, lambda: True)
    assert [record['url'] for record in result['results']] == [slack_url]
    assert result['unavailable'] == ['drive', 'notion']
    assert 'Restricted' not in repr(result) and 'sensitive' not in repr(result)

    empty = await find_project_sources(
        FindRequest.parse({**_REQUEST, 'source': 'slack', 'type': 'page'}), sources, lambda: True
    )
    assert empty == {'results': [], 'unavailable': []}
    sources['slack'].assert_awaited_once()


async def test_search_requires_live_provider_proof_and_checks_membership_before_reading():
    record = _record(
        'https://drive.google.com/open?id=fixture', 'Pine launch plan', 'Visible only with current access.'
    )
    drive = AsyncMock(return_value=_evidence(record, provider_current=None))
    request = FindRequest.parse({**_REQUEST, 'source': 'drive'})
    with pytest.raises(PermissionError):
        await find_project_sources(request, {'drive': drive}, lambda: False)
    drive.assert_not_awaited()
    assert await find_project_sources(request, {'drive': drive}, lambda: True) == {
        'results': [],
        'unavailable': ['drive'],
    }


def test_find_over_https_requires_current_selected_organization_and_project_access(relay, tls_files):
    owner, member, outsider = (relay.token(name) for name in ('owner', 'member', 'outsider'))
    org = relay.store.create_organization(owner, 'Pine')['id']
    project = relay.store.create_project(owner, org, 'Launch')['id']
    code = relay.store.invite(owner, org, 'member@example.test', project_ids=[project])['code']
    relay.store.accept_invitation(member, code)
    member_id = relay.store.membership(member, org)['id']
    uploads_path = relay.path.with_name('uploads.sqlite')
    organizations = PreviewOrganizations(relay.store, uploads_path, sample_sources=True)
    preview = PreviewConnections(None, None, validator=relay.verifier, organizations=organizations)
    for sample, scope in [('schedule', None), ('runbook', None), ('original-decision', project)]:
        organizations.request(
            {
                'action': 'organizations',
                'operation': 'add_preview_source',
                'organization_id': org,
                'sample_key': sample,
                'project_id': scope,
            },
            owner,
        )
    cert, key = tls_files

    with LocalConsentCallback(cert, key, port=0, preview=preview) as listener, requests.Session() as browser:
        browser.trust_env = False

        def find(token, status=200, **fields):
            response = browser.post(
                f'https://127.0.0.1:{listener._port}{PREVIEW_PATH}',
                verify=str(cert),
                timeout=5,
                headers={
                    'Host': f'localhost:{listener._port}',
                    'Origin': PREVIEW_ORIGIN,
                    'Authorization': f'Bearer {token}',
                },
                json={**_REQUEST, 'organization_id': org, 'query': 'Pine launch', **fields},
            )
            assert response.status_code == status
            assert response.headers['Cache-Control'] == 'no-store'
            return response.json()

        assert find(outsider, status=403) == {}
        assert find('bad-token', status=401) == {}
        assert find(member, status=400, user_id=member_id) == {}
        assert {row['source'] for row in find(member)['results']} == {'drive', 'slack', 'notion'}
        past = find(member, source='slack', to='2025-09-12')['results']
        assert len(past) == 1 and past[0]['title'] == 'Pine rehearsal timing decision'
        assert past[0]['sample'] is True and past[0]['url'] is None
        answer = find(member, action='ask_project')
        assert answer['results'][answer['answer']['decision']]['title'] == past[0]['title']
        assert answer['results'][answer['answer']['plan']]['type'] in ('document', 'page')
        assert organizations.conversations.list(member, org) == []
        relay.store.set_project_member(owner, org, project, member_id, present=False)
        assert find(member, source='slack')['results'] == []
        assert 'decision' not in find(member, action='ask_project')['answer']
        assert relay.store.membership(member, org)['id'] == member_id

        relay.store.set_project_member(owner, org, project, member_id, present=True)
        preview._organizations = PreviewOrganizations(relay.store, uploads_path)
        assert find(member) == {'results': [], 'unavailable': []}
        assert find(member, action='ask_project')['results'] == []
