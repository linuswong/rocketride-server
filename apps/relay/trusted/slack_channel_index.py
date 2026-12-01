"""Index current channel messages within one verified Slack workspace and request."""

import re
from collections.abc import Callable, Collection
from hashlib import sha256

from chunk_retrieval import channel_name, chunks, rank_chunks
from knowledge_answer import normalize_question
from slack_brief import slack_brief
from slack_knowledge import slack_message_date

_CHANNEL_TYPES = 'public_channel,private_channel'
_MAX_CHANNEL_PAGES = 10
_MAX_SEARCH_CHANNELS = 6
_MAX_MESSAGES = 50
_SUMMARY = re.compile(
    r"\b(?:going on|what(?:'|’)?s (?:in|new|happening)|(?:latest|recent) (?:messages|updates)|summari[sz]e|overview|status update)\b"
    r'|^(?:the\s+)?[a-z0-9_-]{2,80}\s+slack\s+(?:messages?|updates?)[.!?]?$',
    re.I,
)
_SLACK_ID = re.compile(r'[CG][A-Z0-9]{1,31}')
_TIMESTAMP = re.compile(r'\d{8,15}\.\d{6}')
_MESSAGE_URL = re.compile(r'https://app\.slack\.com/archives/([CG][A-Z0-9]{1,31})/p([0-9]{14,21})')
_IGNORED_SUBTYPES = {'channel_join', 'channel_leave', 'channel_topic', 'channel_purpose', 'channel_name', 'tombstone'}
_CHANNEL_ACCESS_DENIED = {'access_denied', 'channel_is_limited_access', 'channel_not_found', 'not_in_channel'}


def _channels(client, name):
    cursor = ''
    seen = set()
    found = []
    for _ in range(_MAX_CHANNEL_PAGES):
        page = client.conversations_list(types=_CHANNEL_TYPES, exclude_archived=True, limit=200, cursor=cursor or None)
        if page.get('ok') is not True or not isinstance(page.get('channels'), list):
            raise ValueError('Slack did not return a channel list.')
        for item in page['channels']:
            if not isinstance(item, dict):
                raise ValueError('Slack returned an invalid channel.')
            channel_id, title = item.get('id'), item.get('name')
            if (
                not isinstance(channel_id, str)
                or not _SLACK_ID.fullmatch(channel_id)
                or not isinstance(title, str)
                or not re.fullmatch(r'[a-z0-9_-]{1,80}', title)
                or item.get('is_ext_shared')
                or item.get('is_archived')
                or channel_id in seen
            ):
                continue
            seen.add(channel_id)
            if name == title:
                return [(channel_id, title)], False
            if name is None:
                found.append((channel_id, title))
        cursor = (page.get('response_metadata') or {}).get('next_cursor', '')
        if not cursor:
            return found, False
    return found, True


def _adjacent_timestamp(timestamp, step):
    seconds, micros = divmod(int(timestamp.replace('.', '')) + step, 1_000_000)
    return f'{seconds}.{micros:06d}'


def _message_version(message):
    timestamp, content = message.get('ts'), message.get('text')
    if (
        isinstance(timestamp, str)
        and _TIMESTAMP.fullmatch(timestamp)
        and isinstance(content, str)
        and content.strip()
        and message.get('subtype') not in _IGNORED_SUBTYPES
    ):
        return sha256(content.encode()).hexdigest()
    return None


def _scoped_response(method, **kwargs):
    from slack_sdk.errors import SlackApiError

    try:
        response = method(**kwargs)
    except SlackApiError as error:
        response = error.response
    if response.get('ok') is True:
        return response
    if response.get('error') in _CHANNEL_ACCESS_DENIED:
        return None
    raise ValueError('Slack could not verify a selected channel.')


def _is_member(client, channel, member):
    if 'is_member' in channel:
        return channel['is_member'] is True
    cursor = None
    for _ in range(_MAX_CHANNEL_PAGES):
        response = _scoped_response(client.conversations_members, channel=channel['id'], cursor=cursor, limit=200)
        if response is None:
            return False
        members = response.get('members')
        if not isinstance(members, list):
            raise ValueError('Slack returned invalid channel membership.')
        if member in members:
            return True
        cursor = (response.get('response_metadata') or {}).get('next_cursor')
        if not cursor:
            return False
    return False


class SlackChannelIndex:
    """A bounded local index. Slack visibility is re-established for every ask."""

    def __init__(
        self,
        connector_for: Callable,
        listing_for: Callable,
        allow_channel: Callable,
        binding,
        *,
        approved_channels: Collection[str] | None = None,
    ):
        self._connector_for = connector_for
        self._listing_for = listing_for
        self._allow_channel = allow_channel
        self._binding = binding
        if approved_channels is not None and (
            isinstance(approved_channels, str)
            or not 0 < len(approved_channels) <= _MAX_SEARCH_CHANNELS
            or not all(isinstance(channel, str) and _SLACK_ID.fullmatch(channel) for channel in approved_channels)
        ):
            raise ValueError('Choose between one and six approved Slack channel IDs.')
        self._approved_channels = None if approved_channels is None else frozenset(approved_channels)

    def _verified_connector(self, token):
        if not token.startswith(('xoxp-', 'xoxe.xoxp-')):
            raise PermissionError('A delegated Slack user token is required.')
        connector = self._connector_for(token)
        identity = connector.check_connection()
        if (
            identity.get('bot_id')
            or identity.get('team_id') != self._binding['workspace']
            or identity.get('user_id') != self._binding['member']
        ):
            raise PermissionError('The linked Slack account could not be verified.')
        return connector

    def list_channels(self, token):
        self._verified_connector(token)
        return self._visible_channels(token)

    def _visible_channels(self, token, name=None, *, candidates=None):
        client = self._listing_for(token)
        if self._approved_channels is None:
            return _channels(client, name)
        channel_ids = self._approved_channels if candidates is None else self._approved_channels & candidates
        found = []
        for channel_id in sorted(channel_ids):
            response = _scoped_response(client.conversations_info, channel=channel_id)
            if response is None:
                continue
            channel = response.get('channel')
            if not isinstance(channel, dict) or channel.get('id') != channel_id:
                raise ValueError('Slack returned different channel metadata.')
            title = channel.get('name')
            if (
                not isinstance(title, str)
                or not re.fullmatch(r'[a-z0-9_-]{1,80}', title)
                or (name is not None and title != name)
                or channel.get('is_private') is not True
                or not (channel.get('is_channel') is True or channel.get('is_group') is True)
                or any(
                    channel.get(flag)
                    for flag in (
                        'is_im',
                        'is_mpim',
                        'is_archived',
                        'is_shared',
                        'is_ext_shared',
                        'is_pending_ext_shared',
                    )
                )
                or channel.get('context_team_id', self._binding['workspace']) != self._binding['workspace']
                or not _is_member(client, channel, self._binding['member'])
            ):
                continue
            found.append((channel_id, title))
        return found, False

    def _read_selection(self, selected):
        if selected is not None:
            return selected()
        return None if self._approved_channels is None else frozenset()

    def _permitted(self, channel, selected):
        return (
            (self._approved_channels is None or selected is not None and channel in self._approved_channels)
            and (selected is None or channel in selected)
            and self._allow_channel(channel) is True
        )

    def _collect(self, text, token, selected):
        connector = self._verified_connector(token)
        name = channel_name(text)
        approved = self._read_selection(selected)
        channels, incomplete = self._visible_channels(token, name, candidates=approved)
        if name and not channels:
            message = (
                'Slack returned only part of the channel list. Try again.'
                if incomplete
                else 'I could not find that channel among the channels your Slack connection can access.'
            )
            return [], False, message, []

        records = []
        checked = set()
        blocked = False
        eligible = [(channel, title) for channel, title in channels if approved is None or channel in approved]
        for channel_id, title in eligible[:_MAX_SEARCH_CHANNELS]:
            if not self._permitted(channel_id, approved):
                blocked = True
                continue
            checked.add(channel_id)
            for message in connector.channel_history(channel_id, limit=_MAX_MESSAGES):
                timestamp, content = message.get('ts'), message.get('text')
                version = _message_version(message)
                if version is None:
                    continue
                for chunk in chunks(content[:40_000]):
                    records.append(
                        {
                            'channel_id': channel_id,
                            'resource': 'document:slack-' + channel_id,
                            'source_id': f'https://app.slack.com/archives/{channel_id}/p{timestamp.replace(".", "")}',
                            'title': '#' + title,
                            'version': version,
                            'chunk_id': len(records),
                            'content': chunk,
                            'timestamp': timestamp,
                            'updated_at': slack_message_date(timestamp),
                        }
                    )

        records.sort(key=lambda record: record['timestamp'], reverse=True)
        if not eligible and approved is not None:
            return [], False, 'There are no approved Slack channels you can search here.', []
        if blocked and not checked:
            return [], False, 'Relay could not verify permission to search that Slack channel.', ['slack']
        limited = name is None and (incomplete or len(eligible) > _MAX_SEARCH_CHANNELS)
        return records, limited, None, []

    def retrieve(self, question, token, *, selected=None, limit=3):
        text = normalize_question(question)
        records, _, _, unavailable = self._collect(text, token, selected)
        if unavailable:
            raise PermissionError('Slack channel access could not be verified.')
        ranked = rank_chunks(text, records, limit=limit, recent=bool(channel_name(text) and _SUMMARY.search(text)))
        return (ranked or records)[:limit]

    def answer(self, question, token, *, selected=None):
        text = normalize_question(question)
        records, limited, message, unavailable = self._collect(text, token, selected)
        if message:
            return {'answer': message, 'citations': [], 'unavailable': unavailable}
        recent = channel_name(text) is not None and bool(_SUMMARY.search(text))
        result = slack_brief(text, records, overview=recent)
        cited_sources = {item['source_id'] for item in result['citations']}
        cited_channels = {item['channel_id'] for item in records if item['source_id'] in cited_sources}
        if self._approved_channels is not None and cited_channels:
            visible, _ = self._visible_channels(token, candidates=cited_channels)
            if cited_channels != {channel for channel, _ in visible}:
                return {'answer': 'Slack access changed. Ask again.', 'citations': [], 'unavailable': []}
        current = self._read_selection(selected) if cited_channels else None
        if not all(self._permitted(channel, current) for channel in cited_channels):
            return {'answer': 'Slack access changed. Ask again.', 'citations': [], 'unavailable': []}

        return {**result, 'unavailable': [], 'limited': limited}

    def history_access(self, references, token, *, selected=None):
        """Compare retained references to currently readable, unchanged messages."""
        connector = self._verified_connector(token)
        requested = set()
        for source_id, version in references:
            match = _MESSAGE_URL.fullmatch(source_id)
            if match and re.fullmatch(r'[0-9a-f]{64}', version):
                channel, digits = match.groups()
                requested.add((channel, digits[:-6] + '.' + digits[-6:], version))
        if not requested:
            return set()

        approved = self._read_selection(selected)
        candidates = None if approved is None else approved & {channel for channel, _, _ in requested}
        channels, _ = self._visible_channels(token, candidates=candidates)
        visible = {channel for channel, _ in channels}
        if approved is not None:
            visible &= approved
        current = set()
        for channel in sorted({item[0] for item in requested} & visible)[:_MAX_SEARCH_CHANNELS]:
            if not self._permitted(channel, approved):
                continue
            recent = {
                message['ts']: version
                for message in connector.channel_history(channel, limit=_MAX_MESSAGES)
                if (version := _message_version(message)) is not None
            }
            for target, timestamp, version in sorted(requested):
                if target != channel:
                    continue
                if timestamp not in recent:
                    # Saved messages can fall outside the recent channel window.
                    # Bound the lookup to the exact timestamp and verify the returned version.
                    messages = connector.channel_history(
                        channel,
                        limit=1,
                        oldest=_adjacent_timestamp(timestamp, -1),
                        latest=_adjacent_timestamp(timestamp, 1),
                    )
                    recent[timestamp] = next(
                        (_message_version(message) for message in messages if message.get('ts') == timestamp), None
                    )
                if recent[timestamp] == version:
                    current.add((channel, timestamp, version))
            if self._allow_channel(channel) is not True:
                current = {reference for reference in current if reference[0] != channel}

        latest = self._read_selection(selected) if current else None
        return {
            (f'https://app.slack.com/archives/{channel}/p{timestamp.replace(".", "")}', version)
            for channel, timestamp, version in current
            if latest is None or channel in latest
        }
