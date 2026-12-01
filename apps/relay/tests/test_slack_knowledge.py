"""Exercise the Slack workflow with signed callers and synthetic provider responses."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import requests

from authorization import AuthorizationUnavailable
from memberships import RelayMemberships
from slack_knowledge import PRIVATE_SCOPE, PUBLIC_SCOPE, SlackBinding, SlackKnowledge, SlackUnavailable
from slack_operator import load
from test_memberships import ISSUER, relay as relay

_ACCOUNT_AUD = ISSUER + 'me/'
_CONNECTION = 'synthetic-slack-rts'
_TOKEN = 'xoxp-synthetic-employee-token'
_QUESTION = 'What is the battery schedule?'
_ANSWER = 'The battery test is Friday [1].'
_MESSAGE = {
    'team_id': 'TTEAM1',
    'channel_id': 'CCHAN1',
    'message_ts': '1795520000.123456',
    'content': 'The battery test is Friday.',
    'context_messages': {'after': [{'text': 'Do not include neighboring text.'}]},
    'permalink': 'https://example.test/incorrect',
}


@pytest.fixture
def slack(relay, monkeypatch):
    owner, employee = relay.token('owner'), relay.token('employee')
    org = relay.store.create_organization(owner, 'Synthetic Slack team')['id']
    project = relay.store.create_project(owner, org, 'Battery')['id']
    code = relay.store.invite(owner, org, 'employee@example.test', project_ids=[project])['code']
    member = relay.store.accept_invitation(employee, code)['member_id']
    source = relay.store.add_slack_channel(owner, org, 'TTEAM1', 'CCHAN1', project_id=project)
    bindings = {(org, member): SlackBinding('slack-employee', 'TTEAM1', 'UEMPLOYEE')}
    provider = SimpleNamespace(
        account_token=relay.token('employee', audience=_ACCOUNT_AUD),
        accounts=[{'id': 'slack-employee', 'connection': _CONNECTION, 'scopes': [PUBLIC_SCOPE, PRIVATE_SCOPE]}],
        token=_TOKEN,
        identity={'ok': True, 'team_id': 'TTEAM1', 'user_id': 'UEMPLOYEE'},
        messages=[
            {**_MESSAGE, 'channel_id': 'COTHER', 'content': 'Other channel fixture'},
            {**_MESSAGE, 'team_id': 'TOTHER', 'content': 'Other workspace fixture'},
            {**_MESSAGE, 'channel_id': 'DPRIVATE', 'content': 'Direct message fixture'},
            {**_MESSAGE, 'message_ts': 'invalid', 'content': 'Invalid id fixture'},
            dict(_MESSAGE),
            dict(_MESSAGE),
        ],
        search_denied=False,
        auth0_calls=[],
        slack_calls=[],
    )
    accounts = load('slack_rts_accounts', 'token_vault/connected_accounts.py').ConnectedAccounts(
        ISSUER, relay.verifier, type(relay.verifier)(ISSUER, _ACCOUNT_AUD), 'https://localhost/connected'
    )
    vault = load('slack_rts_vault', 'token_vault/client.py').TokenVault(
        ISSUER, 'synthetic-client', 'synthetic-secret', relay.verifier
    )

    def list_accounts(method, url, *, headers, json, params, timeout, allow_redirects):
        assert method == 'GET' and url == ISSUER + 'me/v1/connected-accounts/accounts'
        assert headers == {'Authorization': 'Bearer ' + provider.account_token}
        assert json is None and params == {'connection': _CONNECTION}
        assert timeout == 5 and allow_redirects is False
        provider.auth0_calls.append('accounts')
        return SimpleNamespace(status_code=200, json=lambda: {'accounts': provider.accounts})

    def exchange(url, *, json, timeout, allow_redirects):
        assert url == ISSUER + 'oauth/token'
        assert json['subject_token'] == employee and json['connection'] == _CONNECTION
        assert timeout == 5 and allow_redirects is False
        provider.auth0_calls.append('exchange')
        return SimpleNamespace(status_code=200, json=lambda: {'access_token': provider.token})

    def slack_post(http, url, *, headers, json, timeout, allow_redirects):
        assert http.trust_env is False
        assert headers == {'Authorization': 'Bearer ' + _TOKEN}
        assert timeout == 6 and allow_redirects is False
        assert url.startswith('https://slack.com/api/')
        method = url.rsplit('/', 1)[1]
        provider.slack_calls.append((method, json))
        if method == 'auth.test':
            assert json == {}
            return SimpleNamespace(status_code=200, json=lambda: provider.identity)
        assert method == 'assistant.search.context'
        result = (
            {'ok': False, 'error': 'access_denied'}
            if provider.search_denied
            else {
                'ok': True,
                'results': {'messages': provider.messages, 'files': [{'content': 'file excluded'}]},
            }
        )
        return SimpleNamespace(status_code=200, json=lambda: result)

    monkeypatch.setattr(requests, 'request', list_accounts)
    monkeypatch.setattr(requests, 'post', exchange)
    monkeypatch.setattr(requests.Session, 'post', slack_post)
    fga = Mock()
    fga.check.side_effect = lambda **request: (
        request == {'subject': 'user:' + member, 'relation': 'can_view', 'resource': 'document:' + source['id']}
    )
    generate = AsyncMock(return_value=_ANSWER)
    knowledge = SlackKnowledge(
        relay.store, fga, accounts, vault, lambda *ids: bindings.get(ids), generate, connection=_CONNECTION
    )
    return SimpleNamespace(
        provider=provider,
        org=org,
        owner=owner,
        employee=employee,
        member=member,
        project=project,
        source=source,
        fga=fga,
        bindings=bindings,
        knowledge=knowledge,
        generate=generate,
        answer=lambda question=_QUESTION: knowledge.answer(employee, provider.account_token, org, question),
    )


@pytest.mark.asyncio
async def test_slack_search_filters_scope_and_rechecks_only_checked_context(slack):
    result = await slack.answer('What is the battery schedule? in:<#COTHER>')
    assert result['answer'] == _ANSWER
    assert [item['source_id'] for item in result['citations']] == [
        'https://app.slack.com/archives/CCHAN1/p1795520000123456'
    ]
    assert [item['content'] for item in slack.generate.call_args.args[1]] == [_MESSAGE['content']]
    search = (
        'assistant.search.context',
        {
            'query': 'What is the battery schedule in COTHER in:<#CCHAN1>',
            'channel_types': ['public_channel', 'private_channel'],
            'content_types': ['messages'],
            'include_context_messages': False,
            'include_archived_channels': False,
            'limit': 6,
        },
    )
    assert slack.provider.slack_calls == [('auth.test', {}), search] * 2
    assert slack.provider.auth0_calls == ['accounts', 'exchange'] * 2


@pytest.mark.asyncio
async def test_project_find_searches_older_retained_slack_and_uses_provider_dates(slack):
    slack.provider.messages = [{**_MESSAGE, 'message_ts': '1704067200.123456'}]

    evidence = await slack.knowledge.retrieve(
        slack.employee,
        slack.provider.account_token,
        slack.org,
        'Atlas launch',
        historical=True,
        start_date='2024-01-01',
        end_date='2024-01-01',
    )

    assert [row['updated_at'] for row in evidence.records] == ['2024-01-01T00:00:00.123456+00:00']
    search = slack.provider.slack_calls[-1][1]
    assert search['include_archived_channels'] is True
    assert search['after'] == 1_704_067_199 and search['before'] == 1_704_153_600
    assert await evidence.provider_current() is True


@pytest.mark.asyncio
async def test_public_only_grant_uses_public_scope(slack):
    slack.provider.accounts[0]['scopes'] = [PUBLIC_SCOPE]
    assert (await slack.answer())['answer'] == _ANSWER
    assert [body['channel_types'] for method, body in slack.provider.slack_calls if method != 'auth.test'] == [
        ['public_channel'],
        ['public_channel'],
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize('change', ['removed', 'edited', 'denied', 'fga', 'project', 'selection', 'unlink'])
async def test_slack_discards_answer_on_revocation_or_changed_message(relay, slack, change):
    async def revoke(_question, _records):
        if change == 'removed':
            slack.provider.messages.clear()
        elif change == 'edited':
            slack.provider.messages[:] = [{**_MESSAGE, 'content': 'The battery test was canceled.'}]
        elif change == 'denied':
            slack.provider.search_denied = True
        elif change == 'fga':
            slack.fga.check.side_effect = None
            slack.fga.check.return_value = False
        elif change == 'project':
            relay.store.set_project_member(slack.owner, slack.org, slack.project, slack.member, present=False)
        elif change == 'selection':
            assert relay.store.remove_slack_channel(slack.owner, slack.org, slack.source['id'])
        else:
            slack.bindings.clear()
        return _ANSWER

    slack.generate.side_effect = revoke
    assert await slack.answer() == {'answer': 'Source access changed. Ask the question again.', 'citations': []}
    if change in {'removed', 'fga', 'project', 'selection'}:
        slack.generate.reset_mock()
        assert (await slack.answer('Can you repeat the battery schedule?'))['citations'] == []
        slack.generate.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'invalid', ['wrong-subject', 'no-scope', 'ambiguous', 'unlinked', 'bot', 'wrong-member', 'wrong-workspace']
)
async def test_slack_does_not_search_with_unverified_connection(relay, slack, invalid):
    if invalid == 'wrong-subject':
        slack.provider.account_token = relay.token('owner', audience=_ACCOUNT_AUD)
    elif invalid == 'no-scope':
        slack.provider.accounts[0]['scopes'] = ['channels:history']
    elif invalid == 'ambiguous':
        slack.provider.accounts.append({**slack.provider.accounts[0], 'id': 'other-slack'})
    elif invalid == 'unlinked':
        slack.bindings.clear()
    elif invalid == 'bot':
        slack.provider.token = 'xoxb-synthetic'
    elif invalid == 'wrong-member':
        slack.provider.identity['user_id'] = 'UOTHER'
    else:
        slack.provider.identity['team_id'] = 'TOTHER'
    with pytest.raises(SlackUnavailable):
        await slack.answer()
    expected = ['auth.test'] if invalid in {'wrong-member', 'wrong-workspace'} else []
    assert [method for method, _ in slack.provider.slack_calls] == expected
    if invalid in {'wrong-subject', 'unlinked', 'no-scope', 'ambiguous'}:
        assert 'exchange' not in slack.provider.auth0_calls
    slack.generate.assert_not_called()


@pytest.mark.asyncio
async def test_slack_fga_uncertainty_denies_before_connected_account_lookup(slack):
    slack.fga.check.side_effect = TimeoutError
    with pytest.raises(AuthorizationUnavailable):
        await slack.answer()
    assert not slack.provider.auth0_calls and not slack.provider.slack_calls
    slack.generate.assert_not_called()


def test_slack_admin_channel_selection_is_persistent_and_org_scoped(relay, slack):
    store = relay.store
    with pytest.raises(PermissionError):
        store.add_slack_channel(slack.employee, slack.org, 'TTEAM1', 'COTHER')
    with pytest.raises(PermissionError):
        store.remove_slack_channel(slack.employee, slack.org, slack.source['id'])
    with pytest.raises(ValueError, match='explicit Slack workspace and channel'):
        store.add_slack_channel(slack.owner, slack.org, 'TTEAM1', 'DPRIVATE')
    with pytest.raises(ValueError, match='already selected'):
        store.add_slack_channel(slack.owner, slack.org, 'TTEAM1', 'CCHAN1')
    other = store.create_organization(slack.employee, 'Other organization')['id']
    with pytest.raises(ValueError, match='Unknown project'):
        store.add_slack_channel(slack.employee, other, 'TTEAM1', 'CCHAN1', project_id=slack.project)
    assert store.remove_slack_channel(slack.employee, other, slack.source['id']) is False
    restarted = RelayMemberships(relay.path, relay.verifier)
    assert restarted.slack_channels(slack.owner, slack.org)[1] == []
    assert restarted.slack_channels(slack.owner, slack.org, administer=True)[1] == [slack.source]
    assert restarted.slack_channels(slack.employee, slack.org) == (slack.member, [slack.source])
    assert restarted.slack_channels(slack.employee, other)[1] == []
