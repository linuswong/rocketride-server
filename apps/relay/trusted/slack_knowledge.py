"""Search selected Slack channels with the signed-in member's delegated account."""

import asyncio
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256

import requests

from authorization import AuthorizationUnavailable
from knowledge_answer import Evidence, answer_from_evidence, normalize_question

PUBLIC_SCOPE = 'search:read.public'
PRIVATE_SCOPE = 'search:read.private'
_API = 'https://slack.com/api/'
_MESSAGE_TS = re.compile(r'\d{8,15}\.\d{6}', re.ASCII)
_MAX_CHANNELS = 3
_MAX_PER_CHANNEL = 6
_MAX_CONTEXT = 6
_NO_ANSWER = 'I could not find an answer in the available Slack channels.'


class SlackUnavailable(RuntimeError):
    """Slack could not establish current delegated access."""


@dataclass(frozen=True)
class SlackBinding:
    """Verified mapping supplied by the trusted host after linking Slack."""

    account_id: str
    workspace_id: str
    user_id: str


def _post(http, token, method, arguments):
    response = http.post(
        _API + method,
        headers={'Authorization': 'Bearer ' + token},
        json=arguments,
        timeout=6,
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise SlackUnavailable('Slack did not complete the request.')
    value = response.json()
    if not isinstance(value, dict) or value.get('ok') is not True:
        raise SlackUnavailable('Slack did not complete the request.')
    return value


def slack_message_date(timestamp):
    """Use the message timestamp as its date, including thread replies."""
    try:
        seconds, micros = timestamp.split('.')
        return datetime.fromtimestamp(int(seconds), timezone.utc).replace(microsecond=int(micros)).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _date_bounds(start_date, end_date):
    epoch = date(1970, 1, 1)
    bounds = {}
    if start_date:
        bounds['after'] = (date.fromisoformat(start_date) - epoch).days * 86_400 - 1
    if end_date:
        bounds['before'] = ((date.fromisoformat(end_date) - epoch).days + 1) * 86_400
    return bounds


def _search(http, token, channel_types, channel, query, *, historical=False, bounds=None):
    channel_id = channel['channel_id']
    result = _post(
        http,
        token,
        'assistant.search.context',
        {
            'query': f'{query} in:<#{channel_id}>',
            'channel_types': channel_types,
            'content_types': ['messages'],
            'include_context_messages': False,
            'include_archived_channels': historical,
            'limit': _MAX_PER_CHANNEL,
            **(bounds or {}),
        },
    )
    results = result.get('results')
    if not isinstance(results, dict) or not isinstance(results.get('messages', []), list):
        raise SlackUnavailable('Slack returned an unrecognized search result.')
    records = {}
    for message in results.get('messages', [])[:_MAX_PER_CHANNEL]:
        if (
            not isinstance(message, dict)
            or message.get('team_id') != channel['workspace_id']
            or message.get('channel_id') != channel_id
        ):
            continue
        timestamp, text = message.get('message_ts'), message.get('content')
        if not isinstance(timestamp, str) or not _MESSAGE_TS.fullmatch(timestamp):
            continue
        if not isinstance(text, str) or not text.strip():
            continue
        records.setdefault(
            timestamp,
            {
                'timestamp': timestamp,
                'resource': 'document:' + channel['id'],
                'title': 'Slack message',
                'source_id': f'https://app.slack.com/archives/{channel_id}/p{timestamp.replace(".", "")}',
                'version': sha256(text.encode('utf-8')).hexdigest(),
                'content': text[:1800],
                'updated_at': slack_message_date(timestamp),
            },
        )
    return list(records.values())


class SlackKnowledge:
    """Authorize live message search and recheck results before returning citations."""

    def __init__(self, memberships, fga, accounts, vault, binding_for, generate, *, connection):
        self._memberships, self._fga = memberships, fga
        self._accounts, self._vault, self._connection = accounts, vault, connection
        self._binding_for, self._generate = binding_for, generate

    def _channels(self, bearer, organization_id):
        member, channels = self._memberships.slack_channels(bearer, organization_id)
        permitted = []
        try:
            for channel in channels:
                decision = self._fga.check(
                    subject='user:' + member, relation='can_view', resource='document:' + channel['id']
                )
                if type(decision) is not bool:
                    raise ValueError('Invalid FGA decision.')
                if decision:
                    permitted.append(channel)
        except Exception:
            raise AuthorizationUnavailable('Slack access could not be established.') from None
        return member, permitted

    async def _delegated(self, bearer, account_token, binding, operation):
        def run():
            scopes = []

            def permitted(_principal):
                account = self._accounts.select_unique(
                    bearer, account_token, self._connection, binding.account_id, required_scopes=(PUBLIC_SCOPE,)
                )
                scopes.extend(account['scopes'])
                return True

            def use_provider(_principal, token):
                if not token.startswith(('xoxp-', 'xoxe.xoxp-')):
                    raise SlackUnavailable('A delegated Slack user token is required.')
                with requests.Session() as http:
                    http.trust_env = False
                    identity = _post(http, token, 'auth.test', {})
                    if (
                        identity.get('bot_id')
                        or identity.get('team_id') != binding.workspace_id
                        or identity.get('user_id') != binding.user_id
                    ):
                        raise SlackUnavailable('The linked Slack identity could not be verified.')
                    channel_types = ['public_channel']
                    if PRIVATE_SCOPE in scopes:
                        channel_types.append('private_channel')
                    return operation(http, token, channel_types)

            return self._vault.execute(bearer, self._connection, use_provider, authorize=permitted)

        try:
            return await asyncio.to_thread(run)
        except Exception:
            raise SlackUnavailable('Slack is unavailable. Check your linked Slack account and try again.') from None

    async def answer(self, bearer, account_token, organization_id, question):
        evidence = await self.retrieve(bearer, account_token, organization_id, question)
        return await answer_from_evidence(
            question.strip(), [(None, evidence)] if evidence else [], self._generate, no_answer=_NO_ANSWER
        )

    async def retrieve(
        self,
        bearer,
        account_token,
        organization_id,
        question,
        *,
        limit=_MAX_CONTEXT,
        historical=False,
        start_date=None,
        end_date=None,
    ):
        question = normalize_question(question)
        query = ' '.join(re.findall(r'[^\W_]+', question))
        member, channels = self._channels(bearer, organization_id)
        if not query or not channels:
            return None
        binding = self._binding_for(organization_id, member)
        if not isinstance(binding, SlackBinding) or not binding.account_id or not binding.user_id:
            raise SlackUnavailable('Link your Slack account to search the selected channels.')
        channels = [channel for channel in channels if channel['workspace_id'] == binding.workspace_id][:_MAX_CHANNELS]
        if not channels:
            return None

        bounds = _date_bounds(start_date, end_date)

        def retrieve(http, token, channel_types):
            return [
                _search(http, token, channel_types, channel, query, historical=historical, bounds=bounds)
                for channel in channels
            ]

        batches = await self._delegated(bearer, account_token, binding, retrieve)
        # Keep Slack's rank within each channel while giving each selected channel a slot.
        ranked = [batch[i] for i in range(_MAX_PER_CHANNEL) for batch in batches if i < len(batch)]
        records = [{**record, 'chunk_id': i} for i, record in enumerate(ranked[:limit])]
        if not records:
            return None
        used = {record['resource'] for record in records}
        sources = [channel for channel in channels if 'document:' + channel['id'] in used]

        def relay_access_current():
            current_member, current_channels = self._channels(bearer, organization_id)
            return (
                current_member == member
                and self._binding_for(organization_id, member) == binding
                and all(channel in current_channels for channel in sources)
            )

        def slack_access_current(http, token, channel_types):
            current = {
                (record['resource'], record['timestamp']): record['version']
                for channel in sources
                for record in _search(http, token, channel_types, channel, query, historical=historical, bounds=bounds)
            }
            return all(
                current.get((record['resource'], record['timestamp'])) == record['version'] for record in records
            )

        async def provider_current():
            try:
                return await self._delegated(bearer, account_token, binding, slack_access_current) is True
            except SlackUnavailable:
                return False

        return Evidence(records, relay_access_current, provider_current)
