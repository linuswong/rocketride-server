"""Authenticated preview operations for durable Relay chats."""

import re

from knowledge_answer import normalize_question
from memberships import MembershipAuthenticationError
from slack_operator_callback import PreviewAuthenticationError, PreviewUnavailableError, PreviewVerificationRequired

_PROVIDERS = ('drive', 'slack', 'notion', 'uploads')
_FIELDS = {
    'saved_chats_list': (),
    'saved_chats_create': ('chat_id',),
    'saved_chats_open': ('chat_id', 'before'),
    'saved_chats_citation': ('chat_id', 'turn_id', 'reference'),
    'saved_chats_send': ('chat_id', 'turn_id', 'question', 'selection'),
    'saved_chats_rename': ('chat_id', 'title'),
    'saved_chats_delete': ('chat_id',),
}


def _valid_id(value):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{32}', value)


class PreviewSavedChats:
    def __init__(self, host, store):
        self._host = host
        self._store = store

    def request(self, data, api, account):
        operation = data.get('operation')
        fields = _FIELDS.get(operation)
        if fields is None or set(data) != {'action', 'operation', 'organization_id', *fields}:
            raise ValueError('Invalid saved chat operation.')
        org = data['organization_id']
        chat = data.get('chat_id')
        if not _valid_id(org) or ('chat_id' in fields and not _valid_id(chat)):
            raise ValueError('Invalid saved chat ID.')
        try:
            return {'result': self._request(operation, data, api, account, org, chat)}
        except MembershipAuthenticationError:
            raise PreviewAuthenticationError('Relay could not verify the employee session.') from None

    def _request(self, operation, data, api, account, org, chat):
        if operation == 'saved_chats_list':
            return self._store.list(api, org)
        if operation == 'saved_chats_create':
            return self._store.create(api, org, chat_id=chat)
        if operation == 'saved_chats_rename':
            self._store.rename(api, org, chat, data['title'])
            return True
        if operation == 'saved_chats_delete':
            self._store.delete(api, org, chat)
            return True

        decisions = {}

        def access(refs):
            if not refs:
                return True
            key = tuple(tuple(ref) for ref in refs)
            if key not in decisions:
                checked = self._host.history_request(
                    {'action': 'check_history', 'organization_id': org, 'turns': [refs]}, api, account, saved=True
                )
                decisions[key] = checked['result'] == [True]
            return decisions[key]

        if operation == 'saved_chats_citation':
            return self._citation(api, account, org, chat, data['turn_id'], data['reference'], access)

        if operation == 'saved_chats_open':
            before = data['before']
            if before is not None and (type(before) is not int or not 1 <= before <= 2**53 - 1):
                raise ValueError('Invalid saved chat cursor.')
            return self._store.read(api, org, chat, access, before=before, page_size=10)

        question = normalize_question(data['question'])
        selection, turn_id = data['selection'], data['turn_id']
        if not _valid_id(turn_id) or selection not in ('auto', 'general', 'all', *_PROVIDERS):
            raise ValueError('Invalid saved chat turn.')
        existing = self._store.read(api, org, chat, access, turn_id=turn_id)
        if existing:
            turn = existing[0]
            if 'payload' in turn and (
                turn['payload']['question'] != question or turn['payload']['selection'] != selection
            ):
                raise ValueError('Turn ID already used.')
            return turn

        parts, skipped, refs = self._generate(api, account, org, question, selection)
        payload = {'question': question, 'selection': selection, 'parts': parts, 'skipped': skipped}
        self._store.append_trusted(api, org, chat, turn_id, payload, refs)
        if selection == 'all' and not access(refs):
            return {'id': turn_id, 'unavailable': True}
        return {'id': turn_id, 'payload': payload}

    def _citation(self, api, account, org, chat, turn_id, reference, access):
        if not _valid_id(turn_id) or not isinstance(reference, list) or len(reference) != 4:
            raise ValueError('Invalid saved chat citation.')
        turn = self._store.read(api, org, chat, lambda refs: reference in refs and access(refs), turn_id=turn_id)
        if not turn or 'payload' not in turn[0]:
            raise PermissionError('Saved citation unavailable.')
        provider, source, version, chunk = reference
        cited = any(
            (item.get('provider') == provider or (part == 'slack' and provider == 'slack'))
            and item['source_id'] == source
            and item['version'] == version
            and (provider == 'slack' or item['chunk_id'] == chunk)
            for part, answer in turn[0]['payload']['parts']
            for item in answer['citations']
        )
        if not cited:
            raise PermissionError('Saved citation unavailable.')
        host = self._host
        if provider == 'slack' and source.startswith('https://'):
            return {'url': source}
        if provider == 'drive' and source.startswith('https://'):
            return host._drive.saved_citation(api, account, org, source, version, chunk)
        if provider == 'notion' and source.startswith('https://'):
            return host._notion.saved_citation(api, org, source, version, chunk)
        return host._organizations._chat.preview_citation(api, org, provider, source, version, chunk)

    def _generate(self, api, account, org, question, selection):
        host = self._host
        if selection in ('auto', 'general'):
            if re.fullmatch(r'(?:hi|hello|hey)(?:\s+relay)?[!.?]*', question, re.I):
                answer = {
                    'answer': 'Hi. Ask me about your organization or choose a source to search.',
                    'citations': [],
                    'unavailable': [],
                }
                return [[selection, answer]], [], []
            if selection == 'general':
                answer = host._organizations._chat.preview_general_chat(api, org, question)
                return [[selection, answer]], [], []
            refs = []
            answer = host._auto_chat(api, account, org, question, save=lambda _, captured: refs.extend(captured))
            return [[selection, answer]], [], refs

        parts, skipped, refs = [], [], []
        test = host._slack_test
        pilot = test and org == test.organization_id and host._validator.verify(api).subject == test.subject
        enabled = {
            'drive': pilot and host._drive is not None,
            'slack': pilot and test.ask is not None,
            'notion': pilot and host._notion is not None and host._notion.chat_enabled,
            'uploads': True,
        }
        for provider in _PROVIDERS if selection == 'all' else (selection,):
            if not enabled[provider]:
                skipped.append(provider)
                continue
            dependencies = []
            try:
                answer = self._search(api, account, org, question, provider, dependencies.extend)
                if 'error' in answer or provider in answer.get('unavailable', []):
                    raise PreviewUnavailableError('The selected source is unavailable.')
            except (PermissionError, PreviewUnavailableError, PreviewVerificationRequired):
                if selection != 'all':
                    raise
                skipped.append(provider)
                continue
            parts.append([provider, answer])
            refs.extend(ref for ref in dependencies if ref not in refs)
        if not parts:
            raise PreviewUnavailableError('The selected sources are unavailable.')
        return parts, skipped, refs

    def _search(self, api, account, org, question, provider, capture):
        host = self._host
        if provider == 'uploads':
            return host._organizations._chat.preview_upload_chat(api, org, question, capture=capture)
        if provider == 'notion':
            return host._notion.ask(api, org, question, capture=capture)
        if not account and not host._background_allowed(api):
            raise PreviewVerificationRequired('Verify the linked account to continue.')
        action = 'ask_slack_test' if provider == 'slack' else 'ask_drive_test'
        reply = host.operation(
            {'action': action, 'organization_id': org, 'question': question}, api, account, capture=capture
        )
        return reply if provider == 'slack' else reply['result']
