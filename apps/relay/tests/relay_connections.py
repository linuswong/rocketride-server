"""Loopback Connected Accounts listener for the Relay App Builder preview."""

import asyncio
import getpass
import hashlib
import hmac
import json
import os
import re
import sys
import tempfile
import time
from contextlib import nullcontext
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from threading import Event
from typing import Callable
from urllib.parse import urlsplit

from dotenv import dotenv_values

from relay_drive_approvals import DriveSearchApprovals
from relay_provider_reads import ProviderBindingUnavailable
from slack_operator import (
    CONNECT_SCOPES,
    DEFAULTS_FILE,
    ROOT,
    ask,
    install_account_diagnostics,
    install_vault_diagnostics,
    load,
)
from slack_operator_auth import RELAY_AUDIENCE
from slack_operator_callback import (
    CALLBACK,
    LocalConsentCallback,
    PreviewAuthenticationError,
    PreviewUnavailableError,
    PreviewVerificationRequired,
)

DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive.readonly'
PROVIDERS = {
    'slack': ('sign-in-with-slack', CONNECT_SCOPES),
    'drive': ('google-oauth2', (DRIVE_SCOPE,)),
}
CONSENT_TIMEOUT = 300
MECHANICAL_MARKER = 'RELAY-MECH-4821'


@dataclass
class PendingConsent:
    provider: str
    subject: str
    token_binding: bytes
    expires: float
    code: str | None = None


@dataclass(frozen=True)
class SlackAcceptance:
    subject: str
    scopes: tuple[str, ...]
    verify: Callable[[str, str], dict]
    organization_id: str | None = None
    ask: Callable[..., dict] | None = None
    history: Callable[..., set | None] | None = None
    workspace_id: str | None = None
    channels: Callable[[str, str], tuple | None] | None = None
    drive_factory: Callable | None = None
    check_viewer: Callable[[str, str], bool] | None = None
    background_factory: Callable | None = None
    retrieve: Callable | None = None
    find: Callable | None = None
    find_factory: Callable | None = None
    scoped_channels: bool = False


def selected_project_sources(path):
    """Read the operator's explicit source allowlist for one local organization."""
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    required = {'organization_id', 'slack_channels', 'drive_folders'}
    if not isinstance(data, dict) or not required <= data.keys() <= required | {'drive_files'}:
        raise ValueError('Invalid selected project sources configuration.')
    organization = data['organization_id']
    channels = data['slack_channels']
    folders = data['drive_folders']
    files = data.get('drive_files', {})
    if (
        not isinstance(organization, str)
        or not re.fullmatch(r'[a-f0-9]{32}', organization)
        or not isinstance(channels, list)
        or not 1 <= len(channels) <= 6
        or not all(isinstance(channel, str) and re.fullmatch(r'[CG][A-Z0-9]{1,31}', channel) for channel in channels)
        or len(set(channels)) != len(channels)
        or not isinstance(folders, dict)
        or not 1 <= len(folders) <= 8
        or not all(
            folder != 'root'
            and re.fullmatch(r'[A-Za-z0-9_-]{1,150}', folder)
            and (project is None or isinstance(project, str) and re.fullmatch(r'[a-f0-9]{32}', project))
            for folder, project in folders.items()
        )
        or not isinstance(files, dict)
        or not files.keys() <= folders.keys()
        or not all(
            isinstance(entries, list)
            and 1 <= len(entries) <= 8
            and all(
                isinstance(entry, str)
                and entry not in (*folders, 'root')
                and re.fullmatch(r'[A-Za-z0-9_-]{1,150}', entry)
                for entry in entries
            )
            and len(set(entries)) == len(entries)
            for entries in files.values()
        )
    ):
        raise ValueError('Invalid selected project source identifiers.')
    return data


class PreviewConnections:
    """Host the authenticated local Relay preview."""

    def __init__(
        self,
        accounts,
        workflow,
        *,
        validator,
        chat=None,
        document=None,
        organizations=None,
        slack_test=None,
        link_drive=False,
        select_slack_sources=False,
        notion=None,
        drive=None,
        background=None,
        probe_slack=False,
        test_slack_disconnect=False,
        generate_auto=None,
    ):
        self._accounts = accounts
        self._workflow = workflow
        self._validator = validator
        self._chat = chat
        self._document = document
        self._organizations = organizations
        self._slack_test = slack_test
        self._select_slack_sources = select_slack_sources
        self._notion = notion
        self._drive = drive
        self._background = background
        self._probe_slack = probe_slack
        self._test_slack_disconnect = test_slack_disconnect
        self._generate_auto = generate_auto
        self._drive_search_approvals = (
            DriveSearchApprovals() if getattr(drive, 'form_search_enabled', False) is True else None
        )
        self._link_providers = PROVIDERS if organizations is None or link_drive else ('slack',)
        # The loopback HTTPServer dispatches requests serially.
        self._pending: dict[str, PendingConsent] = {}

    def answer_document(self, question, api_token):
        try:
            identity = self._validator.verify(api_token)
        except Exception:
            raise PreviewAuthenticationError('Relay could not verify the employee session.') from None
        if self._document is None:
            return {'error': 'The prepared rules document is unavailable for this Relay account.'}
        return self._document.answer(question, identity)

    def notion_request(self, data, api_token):
        try:
            self._validator.verify(api_token)
        except Exception:
            raise PreviewAuthenticationError('Relay could not verify the employee session.') from None
        if data == {'action': 'notion_status'}:
            if self._notion is None:
                return {'status': 'preview_disabled'}
            try:
                return self._notion.status(api_token)
            except PermissionError:
                return {'status': 'preview_disabled'}
        if self._notion is None:
            raise PreviewUnavailableError('Notion linking is disabled.')
        if data == {'action': 'notion_start'}:
            return self._notion.start(api_token)
        if data['action'] == 'notion_finish' and set(data) == {'action', 'state'}:
            return self._notion.finish(api_token, data['state'])
        if data['action'] == 'notion_test_ask' and set(data) == {'action', 'organization_id', 'question'}:
            return {'result': self._notion.ask(api_token, data['organization_id'], data['question'])}
        if data['action'] == 'notion_test_citation' and set(data) == {
            'action',
            'organization_id',
            'source_id',
            'version',
            'chunk_id',
        }:
            return {
                'result': self._notion.citation(
                    api_token, data['organization_id'], data['source_id'], data['version'], data['chunk_id']
                )
            }
        raise ValueError('Invalid Notion request.')

    def receive_notion(self, state, code, issuer):
        return self._notion is not None and self._notion.receive(state, code, issuer)

    def organization_request(self, data, api_token, account_token=None):
        if self._organizations is None:
            raise PreviewUnavailableError('The organization preview is disabled.')
        operation = data.get('operation')
        if isinstance(operation, str) and operation.startswith('saved_chats_'):
            from relay_saved_chats import PreviewSavedChats

            return PreviewSavedChats(self, self._organizations.conversations).request(data, api_token, account_token)
        if data.get('operation') == 'preview_auto_chat':
            if set(data) != {'action', 'operation', 'organization_id', 'question'}:
                raise ValueError('Invalid Auto chat request.')
            return {'result': self._auto_chat(api_token, account_token, data['organization_id'], data['question'])}
        reply = self._organizations.request(data, api_token)
        if data.get('operation') == 'list_organizations':
            reply['preview_upload_search'] = True
        test = self._slack_test
        if (
            data.get('operation') == 'list_organizations'
            and test is not None
            and self._selected_drive()
            and any(org['id'] == test.organization_id for org in reply['result'])
        ):
            reply['drive_test_organization'] = test.organization_id
        if (
            data.get('operation') == 'list_organizations'
            and test is not None
            and test.organization_id
            and any(org['id'] == test.organization_id for org in reply['result'])
            and self._validator.verify(api_token).subject == test.subject
        ):
            reply['slack_test_organization'] = test.organization_id
            if self._background is not None and any(
                org['id'] == test.organization_id and org.get('role') == 'owner' for org in reply['result']
            ):
                reply['background_read_organization'] = test.organization_id
                reply['background_read_providers'] = [
                    provider for provider in self._background.providers if self._background.is_bound(provider)
                ]
            if self._drive is not None and any(
                org['id'] == test.organization_id and org.get('role') == 'owner' for org in reply['result']
            ):
                reply['drive_test_organization'] = test.organization_id
            if (
                self._notion is not None
                and self._notion.chat_enabled
                and any(org['id'] == test.organization_id and org.get('role') == 'owner' for org in reply['result'])
            ):
                reply['notion_test_organization'] = test.organization_id
            if self._select_slack_sources and any(
                org['id'] == test.organization_id and org.get('role') in ('owner', 'admin') for org in reply['result']
            ):
                reply['result'] = [
                    {**org, 'live_slack_sources': True} if org['id'] == test.organization_id else org
                    for org in reply['result']
                ]
        return reply

    def _auto_chat(self, api_token, account_token, organization, question, *, save=None):
        from auto_chat import auto_answer
        from knowledge_answer import normalize_question

        membership = {'action': 'organizations', 'operation': 'membership', 'organization_id': organization}
        member = self._organizations.request(membership, api_token)['result']
        question = normalize_question(question)
        if self._generate_auto is None:
            raise PreviewUnavailableError('Auto chat is temporarily unavailable.')

        def member_current():
            return self._organizations.request(membership, api_token)['result']['id'] == member['id']

        sources = {'uploads': partial(self._organizations.retrieve_uploads, api_token, organization)}
        sources.update(self._live_organization_sources(api_token, account_token, organization, member))
        try:
            answer = asyncio.run(auto_answer(question, sources, self._generate_auto, member_current, save=save))
        except (PermissionError, PreviewAuthenticationError):
            raise
        except Exception:
            raise PreviewUnavailableError('Auto chat is temporarily unavailable.') from None
        for citation in answer['citations']:
            if citation['provider'] == 'drive':
                self._drive.remember(citation)
            elif citation['provider'] == 'notion':
                self._notion.remember(citation)
        return answer

    def _selected_drive(self):
        return getattr(self._drive, 'selected_mode', False) is True

    def _live_organization_sources(
        self, api_token, account_token, organization, member, *, find=None, drive_approval=None
    ):
        from project_search import FIND_SOURCE_LIMIT

        test = self._slack_test
        if not test or organization != test.organization_id:
            return {}

        designated = self._validator.verify(api_token).subject == test.subject
        sources = {}
        provider_filters = (
            {'limit': FIND_SOURCE_LIMIT, 'start_date': find.start_date, 'end_date': find.end_date} if find else {}
        )
        designated_owner = designated and member['role'] == 'owner'
        background = self._background if designated_owner else None
        slack_find = getattr(test, 'find', None) if designated and find else None
        if slack_find is not None:
            sources['slack'] = partial(slack_find, api_token, account_token, organization, **provider_filters)
        elif designated and test.retrieve and (find is None or self._select_slack_sources):
            scope = self._slack_scope(api_token, organization, test)
            sources['slack'] = partial(test.retrieve, api_token, account_token, background=background, **scope)
        if self._drive is not None and (designated_owner or self._selected_drive()):
            drive_find = getattr(self._drive, 'find', None) if find else None
            drive_options = {**provider_filters} if drive_find else {}
            if drive_find and drive_approval is not None:
                drive_options['approval'] = drive_approval
            sources['drive'] = partial(
                drive_find or self._drive.retrieve,
                api_token,
                account_token,
                organization,
                **drive_options,
            )
        if designated_owner and self._notion is not None and self._notion.chat_enabled:
            notion_find = getattr(self._notion, 'find', None) if find else None
            sources['notion'] = partial(
                notion_find or self._notion.retrieve,
                api_token,
                organization,
                **(provider_filters if notion_find else {}),
            )
        return sources

    def find_request(self, data, api_token, account_token):
        from project_search import FindRequest

        if self._organizations is None:
            raise PreviewUnavailableError('The organization preview is disabled.')
        request = FindRequest.parse(data)
        organization = request.organization_id
        membership = {'action': 'organizations', 'operation': 'membership', 'organization_id': organization}
        member = self._organizations.request(membership, api_token)['result']
        work = partial(self._find_result, request, data['action'], api_token, account_token, membership, member)
        if (
            self._drive_search_approvals is not None
            and organization == self._slack_test.organization_id
            and account_token is not None
            and member['role'] != 'owner'
            and 'drive' in request.providers
        ):
            return self._drive_search_approvals.start((organization, member['id']), work)
        return work(None)

    def _find_result(self, request, action, api_token, account_token, membership, member, drive_approval):
        from project_search import FIND_SOURCE_LIMIT, find_project_sources

        organization = request.organization_id

        def member_current():
            return self._organizations.request(membership, api_token)['result']['id'] == member['id']

        sources = self._live_organization_sources(
            api_token, account_token, organization, member, find=request, drive_approval=drive_approval
        )
        recent_slack = (
            'slack' in sources and 'slack' in request.providers and not getattr(self._slack_test, 'find', None)
        )
        if self._organizations.sample_sources_enabled:
            for provider in request.providers:
                if provider not in sources:
                    sources[provider] = partial(
                        self._organizations.retrieve_find_sample,
                        provider,
                        api_token,
                        organization,
                        limit=FIND_SOURCE_LIMIT,
                    )
        result = asyncio.run(find_project_sources(request, sources, member_current))
        if recent_slack:
            result['limited'] = ['slack']
        if action == 'ask_project':
            from project_answer import answer_from_find

            return answer_from_find(result, request.query)
        return result

    def _resolve_drive_search(self, data, api_token):
        if self._drive_search_approvals is None or self._slack_test is None or self._organizations is None:
            raise PreviewUnavailableError('Drive read approvals are unavailable.')
        if set(data) != {'action', 'organization_id', 'approval_id', 'choice'}:
            raise ValueError('Invalid Drive approval request.')
        organization, approval_id, choice = (data[key] for key in ('organization_id', 'approval_id', 'choice'))
        if (
            organization != self._slack_test.organization_id
            or not isinstance(approval_id, str)
            or not re.fullmatch(r'[a-f0-9]{32}', approval_id)
        ):
            raise PermissionError('Drive approval is unavailable.')
        if not isinstance(choice, str) or choice not in ('ALLOW_ONCE', 'DENY_ONCE', 'ALLOW_RESOURCE_ALWAYS'):
            raise ValueError('Invalid Drive approval decision.')
        membership = {'action': 'organizations', 'operation': 'membership', 'organization_id': organization}
        member = self._organizations.request(membership, api_token)['result']
        return self._drive_search_approvals.resolve((organization, member['id']), approval_id, choice)

    def history_request(self, data, api_token, account_token, *, saved=False):
        if set(data) != {'action', 'organization_id', 'turns'}:
            raise ValueError('Invalid history request.')
        turns = data['turns']
        if not isinstance(turns, list) or not 1 <= len(turns) <= 10:
            raise ValueError('Invalid history request.')
        organization = {'action': 'organizations', 'organization_id': data['organization_id']}
        member = self.organization_request({**organization, 'operation': 'membership'}, api_token)['result']['id']
        local_turns, slack_turns, drive_turns, notion_turns = [], [], [], []
        for turn in turns:
            if not isinstance(turn, list) or len(turn) > (20 if saved else 15):
                raise ValueError('Invalid history references.')
            local, slack, drive, notion = [], set(), set(), set()
            for ref in turn:
                if (
                    not isinstance(ref, list)
                    or len(ref) != 4
                    or ref[0] not in ('uploads', 'drive', 'slack', 'notion')
                    or not isinstance(ref[1], str)
                    or not 1 <= len(ref[1]) <= (200 if saved else 160)
                    or not isinstance(ref[2], str)
                    or not 1 <= len(ref[2]) <= 64
                    or type(ref[3]) is not int
                    or not 0 <= ref[3] < 256
                ):
                    raise ValueError('Invalid history references.')
                if ref[0] == 'slack' and ref[1].startswith('https://'):
                    slack.add((ref[1], ref[2]))
                elif ref[0] == 'drive' and ref[1].startswith('https://'):
                    drive.add(tuple(ref[1:]))
                elif ref[0] == 'notion' and ref[1].startswith('https://'):
                    notion.add(tuple(ref[1:]))
                else:
                    local.append(ref)
            local_turns.append(local)
            slack_turns.append(slack)
            drive_turns.append(drive)
            notion_turns.append(notion)

        current_slack = None
        slack_refs = set().union(*slack_turns)
        test = self._slack_test
        background = account_token is None and (slack_refs or any(drive_turns)) and self._background_allowed(api_token)
        if (
            slack_refs
            and (account_token or background)
            and test
            and test.history
            and organization['organization_id'] == test.organization_id
        ):
            try:
                employee = self._provider_employee(api_token, account_token)
                if employee.subject == test.subject:
                    options = self._slack_scope(api_token, organization['organization_id'], test)
                    if background:
                        options['background'] = self._background
                    current_slack = test.history(api_token, account_token, slack_refs, **options)
            except Exception:
                pass  # Leave Slack answers hidden if verified current evidence is unavailable.

        allowed = self._organizations.history(api_token, organization['organization_id'], member, local_turns)
        current_drive = {}
        drive_refs = set().union(*drive_turns)
        if drive_refs and (account_token or background) and self._drive is not None and test:
            try:
                employee = self._provider_employee(api_token, account_token)
            except Exception:
                employee = None
            if (
                employee is not None
                and (employee.subject == test.subject or self._selected_drive())
                and data['organization_id'] == test.organization_id
            ):
                current_drive = (
                    self._check_saved_refs(
                        drive_refs,
                        lambda *ref: self._drive.saved_citation(
                            api_token, account_token, data['organization_id'], *ref
                        ),
                    )
                    if saved
                    else self._drive.history(api_token, account_token, data['organization_id'], drive_refs)
                )
        notion_refs = set().union(*notion_turns)
        current_notion = (
            (
                self._check_saved_refs(
                    notion_refs, lambda *ref: self._notion.saved_citation(api_token, data['organization_id'], *ref)
                )
                if saved
                else self._notion.history(api_token, data['organization_id'], notion_refs)
            )
            if (
                notion_refs
                and self._notion is not None
                and test
                and data['organization_id'] == test.organization_id
                and self._validator.verify(api_token).subject == test.subject
            )
            else {}
        )
        result = []
        for local, slack, drive, notion in zip(allowed, slack_turns, drive_turns, notion_turns, strict=True):
            checks = [local, *(current_drive.get(ref) for ref in drive), *(current_notion.get(ref) for ref in notion)]
            if slack:
                checks.append(None if current_slack is None else slack <= current_slack)
            result.append(False if False in checks else None if None in checks else True)
        return {'result': result}

    @staticmethod
    def _check_saved_refs(refs, read):
        from relay_chat_preview import verified_citation_history

        return verified_citation_history(refs, refs, read)

    def _slack_scope(self, api_token, organization_id, test):
        if not self._select_slack_sources:
            return {}

        def selected():
            return {
                row['channel_id']
                for row in self._organizations.slack_channels(api_token, organization_id)
                if row['workspace_id'] == test.workspace_id
            }

        return {'selected': selected}

    def _slack_sources(self, data, api_token, account_token, test):
        if not self._select_slack_sources or self._organizations is None or self._slack_test is None:
            raise PreviewUnavailableError('Slack source setup is unavailable.')
        organization = data.get('organization_id')
        if (
            not test
            or not test.organization_id
            or organization != test.organization_id
            or not test.channels
            or not test.workspace_id
        ):
            raise PermissionError('Slack source setup is unavailable for this organization or account.')
        operation = data.get('operation')
        scope = {'action', 'organization_id', 'operation'}
        rows = self._organizations.slack_channels(api_token, organization, administer=True)
        selections = {row['channel_id']: row for row in rows if row['workspace_id'] == test.workspace_id}
        if operation == 'remove' and set(data) == scope | {'selection_id'}:
            selection_id = data['selection_id']
            if not any(row['id'] == selection_id for row in selections.values()):
                raise PermissionError('Slack selection unavailable.')
            if not self._organizations.remove_slack_channel(api_token, organization, selection_id):
                raise ValueError('The Slack selection changed.')
            return {'result': True}
        if operation == 'update' and set(data) == scope | {'selection_id', 'expected_project_id', 'project_id'}:
            if not any(row['id'] == data['selection_id'] for row in selections.values()):
                raise PermissionError('Slack selection unavailable.')
            self._organizations.set_slack_project(
                api_token, organization, data['selection_id'], data['expected_project_id'], data['project_id']
            )
            return {'result': True}
        if (operation != 'list' or set(data) != scope) and (
            operation != 'add' or set(data) != scope | {'channel_id', 'project_id'}
        ):
            raise ValueError('Invalid Slack source request.')
        try:
            discovery = (
                test.channels(api_token, account_token, background=self._background)
                if account_token is None
                else test.channels(api_token, account_token)
            )
        except Exception:
            raise PreviewUnavailableError('Slack channel discovery is unavailable.') from None
        if discovery is None:
            raise PreviewUnavailableError('Slack read access is required.')
        channels, limited = discovery
        if operation == 'add':
            channel = data['channel_id']
            if not isinstance(channel, str) or not any(channel == candidate for candidate, _ in channels):
                raise PermissionError('Slack channel unavailable.')
            self._organizations.add_slack_channel(
                api_token, organization, test.workspace_id, channel, data['project_id']
            )
            return {'result': True}
        # Keep unavailable saved selections editable without revealing their names or provider IDs.
        visible = dict(channels)
        choices = []
        for channel, name in channels:
            row = selections.get(channel, {})
            choices.append(
                {
                    'channel_id': channel,
                    'title': '#' + name,
                    'selection_id': row.get('id'),
                    'project_id': row.get('project_id'),
                }
            )
        choices.extend(
            {
                'channel_id': None,
                'title': 'Unavailable Slack channel',
                'selection_id': row['id'],
                'project_id': row['project_id'],
            }
            for channel, row in selections.items()
            if channel not in visible
        )
        self._organizations.slack_channels(api_token, organization, administer=True)
        return {'result': {'channels': choices, 'limited': limited}}

    @staticmethod
    def _bind(api_token, account_token):
        return hashlib.sha256(api_token.encode() + b'\0' + account_token.encode()).digest()

    def _status(self, api_token, account_token, provider, slack_test=None, *, remember=False):
        connection, _ = PROVIDERS[provider]
        accounts = self._accounts.list_accounts(api_token, account_token, connection)
        result = self._account_status(accounts, provider, slack_test)
        if remember and self._background_allowed(api_token):
            self._remember_verified_links(api_token, account_token, {provider: result}, accounts)
        return result

    def _provider_employee(self, api_token, account_token):
        if account_token is None:
            return self._validator.verify(api_token)
        return self._accounts._identity(api_token, account_token)

    def _background_allowed(self, api_token):
        if self._background is None:
            return False
        test = self._slack_test
        try:
            if self._validator.verify(api_token).subject != test.subject:
                return False
            member = self._organizations.request(
                {
                    'action': 'organizations',
                    'operation': 'membership',
                    'organization_id': test.organization_id,
                },
                api_token,
            )['result']
            return member['role'] == 'owner'
        except Exception:
            return False

    def _background_status(self, api_token):
        if self._probe_slack:
            self._probe_slack = False
            try:
                self._background.probe_slack(api_token)
            except Exception:
                print('Slack exchange without an account selector: verification failed.', flush=True)
            else:
                print(
                    'Slack exchange without an account selector: verified the expected member and workspace.',
                    flush=True,
                )
        result = dict.fromkeys(self._link_providers, 'preview_disabled')
        if self._test_slack_disconnect:
            result['slack_disconnect_test'] = True
        for provider in self._background.providers:
            try:
                self._background.execute(provider, api_token, lambda _principal, _token: True)
                result[provider] = 'connected'
            except Exception:
                result[provider] = 'verification_required'
        return result

    def _disconnect_slack_test(self, api_token, account_token):
        if not self._test_slack_disconnect or not self._background_allowed(api_token):
            raise PermissionError('Slack disconnect test is unavailable.')
        connection = PROVIDERS['slack'][0]
        accounts = self._accounts.list_accounts(api_token, account_token, connection)
        if len(accounts) != 1 or self._background.probe_slack(api_token) is not True:
            raise PermissionError('Verify the designated Slack test link before disconnecting.')
        self._accounts.select_unique(
            api_token, account_token, connection, accounts[0]['id'], required_scopes=self._slack_test.scopes
        )
        self._test_slack_disconnect = False
        self._background.forget('slack')
        self._accounts.delete_account(api_token, account_token, accounts[0]['id'])
        print('Slack test disconnect: Auth0 removed the designated link.', flush=True)
        if self._accounts.list_accounts(api_token, account_token, connection):
            return {'status': 'verification_required'}
        try:
            self._background.probe_slack(api_token)
        except Exception:
            print('Slack test disconnect: subsequent server exchange was denied.', flush=True)
        else:
            print('Slack test disconnect: subsequent server exchange still succeeded.', flush=True)
        return {'status': 'not_connected'}

    def _remember_verified_links(self, api_token, account_token, statuses, accounts):
        for provider, spec in self._background.providers.items():
            if provider not in statuses:
                continue
            if statuses[provider] != 'connected':
                self._background.forget(provider)
                continue
            account_id = next(row['id'] for row in accounts if row['connection'] == spec.connection)
            try:
                self._background.observe(provider, api_token, account_token, account_id)
            except ProviderBindingUnavailable as failure:
                print(f'Background {provider} enrollment failed at {failure}.', flush=True)
            except Exception:
                print(f'Could not verify the exact linked {provider} account for background reads.', flush=True)

    @staticmethod
    def _account_status(accounts, provider, slack_test=None):
        if not accounts:
            return 'not_connected'
        if len(accounts) != 1:
            return 'multiple_accounts'
        if provider == 'slack' and slack_test and not set(slack_test.scopes).issubset(accounts[0]['scopes']):
            return 'scope_required'
        if provider == 'drive' and DRIVE_SCOPE not in accounts[0]['scopes']:
            return 'permission_required'
        return 'connected'

    def _purge(self):
        now = time.monotonic()
        self._pending = {state: pending for state, pending in self._pending.items() if pending.expires > now}

    def receive(self, state, code):
        self._purge()
        pending = self._pending.get(state)
        if pending is None or pending.code is not None:
            return False
        pending.code = code
        return True

    def operation(self, data, api_token, account_token, *, capture=None):
        if not isinstance(data, dict):
            raise ValueError('Invalid request.')
        if data.get('action') in ('find', 'ask_project'):
            return self.find_request(data, api_token, account_token)
        if data.get('action') == 'resolve_drive_search':
            return self._resolve_drive_search(data, api_token)
        # Linking a provider grants no organization access or unrestricted chat.
        background = account_token is None
        scoped_slack_picker = (
            data.get('action') == 'slack_sources' and self._slack_test is not None and self._slack_test.scoped_channels
        )
        if (
            background
            and data.get('action')
            not in (
                'background_status',
                'ask_slack_test',
                'ask_drive_test',
                'drive_test_citation',
            )
            and not scoped_slack_picker
        ):
            raise PreviewAuthenticationError('Verify your linked account to continue.')
        try:
            user = self._provider_employee(api_token, account_token)
        except Exception:
            raise PreviewAuthenticationError('Relay could not verify the employee session.') from None
        if background:
            if self._background is None:
                raise PreviewVerificationRequired('Background verification is unavailable.')
            if not self._background_allowed(api_token):
                raise PermissionError('Background reads are limited to the designated pilot owner.')
            if data == {'action': 'background_status'}:
                return self._background_status(api_token)
            provider = 'slack' if scoped_slack_picker or data.get('action') == 'ask_slack_test' else 'drive'
            if data.get('organization_id') != self._slack_test.organization_id:
                raise PermissionError('Background reads are limited to the designated pilot organization.')
            if not self._background.is_bound(provider):
                raise PreviewVerificationRequired('Verify the exact linked account before reading this source.')
        slack_test = self._slack_test if self._slack_test and self._slack_test.subject == user.subject else None
        self._purge()
        if data == {'action': 'disconnect_slack_test'}:
            return self._disconnect_slack_test(api_token, account_token)
        if data.get('action') in ('ask_drive_test', 'drive_test_citation'):
            if self._drive is None or self._slack_test is None:
                raise PreviewUnavailableError('The Drive pilot is disabled.')
            organization = self._slack_test.organization_id
            if (slack_test is None and not self._selected_drive()) or data.get('organization_id') != organization:
                raise PermissionError('The Drive pilot is limited to the designated organization and owner.')
            if data['action'] == 'ask_drive_test' and set(data) == {'action', 'organization_id', 'question'}:
                options = {'capture': capture} if capture is not None else {}
                return {'result': self._drive.ask(api_token, account_token, organization, data['question'], **options)}
            if data['action'] == 'drive_test_citation' and set(data) == {
                'action',
                'organization_id',
                'source_id',
                'version',
                'chunk_id',
            }:
                return {
                    'result': self._drive.citation(
                        api_token, account_token, organization, data['source_id'], data['version'], data['chunk_id']
                    )
                }
            raise ValueError('Invalid Drive pilot request.')
        if data.get('action') == 'slack_sources':
            return self._slack_sources(data, api_token, account_token, slack_test)
        if data == {'action': 'verify_slack_test'}:
            if self._slack_test is None or self._select_slack_sources:
                raise PreviewUnavailableError('The Slack acceptance test is disabled.')
            if slack_test is None:
                raise PermissionError('The Slack acceptance test is limited to the designated test identity.')
            return slack_test.verify(api_token, account_token)
        if data.get('action') == 'ask_slack_test' and set(data) == {'action', 'organization_id', 'question'}:
            if self._organizations is None or self._slack_test is None or self._slack_test.organization_id is None:
                raise PreviewUnavailableError('The Slack chat test is disabled.')
            if slack_test is None or data['organization_id'] != slack_test.organization_id:
                raise PermissionError('The Slack chat test is limited to the designated organization and identity.')
            if slack_test.ask is None:
                raise PreviewUnavailableError('The Slack channel index is disabled.')
            membership = {
                'action': 'organizations',
                'operation': 'membership',
                'organization_id': slack_test.organization_id,
            }
            member = self._organizations.request(membership, api_token)['result']['id']
            options = self._slack_scope(api_token, data['organization_id'], slack_test)
            if background:
                options['background'] = self._background
            answer = slack_test.ask(api_token, account_token, data['question'], **options)
            if self._organizations.request(membership, api_token)['result']['id'] != member:
                raise PermissionError('Organization access changed during the Slack request.')
            if capture is not None and 'error' not in answer and not answer.get('unavailable'):
                # The extractive Slack brief cites every message used in its text and proposed actions.
                capture([['slack', item['source_id'], item['version'], 0] for item in answer['citations']])
            return answer
        if set(data) == {'action', 'question'} and data['action'] == 'ask':
            if self._organizations is not None:
                raise PreviewUnavailableError('Live chat is disabled in the organization preview.')
            if self._chat is None:
                return {'error': 'Live chat needs the Token Vault client and approved source mappings.'}
            return self._chat.answer(api_token, account_token, data['question'])
        if data == {'action': 'status'}:
            try:
                if len(self._link_providers) == 1:
                    (provider,) = self._link_providers
                    result = {provider: self._status(api_token, account_token, provider, slack_test, remember=True)}
                else:
                    accounts = self._accounts.list_accounts(api_token, account_token)
                    result = {
                        provider: self._account_status(
                            [account for account in accounts if account['connection'] == PROVIDERS[provider][0]],
                            provider,
                            slack_test,
                        )
                        for provider in self._link_providers
                    }
                    if self._background_allowed(api_token):
                        self._remember_verified_links(api_token, account_token, result, accounts)
            except Exception as failure:
                result = dict.fromkeys(self._link_providers, 'unavailable')
                if 'drive' in result:
                    result['drive_stage'] = (
                        'rate_limited' if getattr(failure, 'status', None) == 429 else 'account_lookup'
                    )
            if slack_test is not None and not self._select_slack_sources:
                result['slack_test'] = True
            return result
        if data.get('action') in ('start', 'start_slack_read', 'start_drive_read') and set(data) == {
            'action',
            'provider',
        }:
            provider = data['provider']
            if not isinstance(provider, str) or provider not in self._link_providers:
                raise ValueError('Invalid provider.')
            slack_read = data['action'] == 'start_slack_read'
            drive_read = data['action'] == 'start_drive_read'
            if slack_read and (provider != 'slack' or slack_test is None):
                raise PermissionError('The Slack read grant is limited to the designated test identity.')
            if drive_read and provider != 'drive':
                raise ValueError('Invalid provider.')
            status = self._status(api_token, account_token, provider, slack_test)
            expected = 'scope_required' if slack_read else 'permission_required' if drive_read else 'not_connected'
            if status != expected:
                return {'status': status}
            for state, pending in tuple(self._pending.items()):
                if pending.subject == user.subject and pending.provider == provider:
                    del self._pending[state]
            if len(self._pending) >= 32:
                raise ValueError('Too many pending connections.')
            connection, scopes = PROVIDERS[provider]
            if slack_read:
                scopes = slack_test.scopes
            url, state = self._workflow.begin(api_token, account_token, connection, list(scopes))
            self._pending[state] = PendingConsent(
                provider, user.subject, self._bind(api_token, account_token), time.monotonic() + CONSENT_TIMEOUT
            )
            return {'url': url, 'state': state}
        if data.get('action') == 'finish' and set(data) == {'action', 'state'} and isinstance(data['state'], str):
            state = data['state']
            pending = self._pending.get(state)
            if pending is None or not hmac.compare_digest(pending.token_binding, self._bind(api_token, account_token)):
                raise ValueError('Invalid or expired connection.')
            if pending.code is None:
                return {'status': 'authorizing'}
            del self._pending[state]
            self._workflow.complete(api_token, account_token, state, pending.code)
            return {'status': self._status(api_token, account_token, pending.provider, slack_test, remember=True)}
        raise ValueError('Invalid request.')


class PreparedRules:
    """Answer the overview question for the saved demo employee."""

    def __init__(self, path, owner):
        with path.open(encoding='utf-8-sig') as source:
            data = json.load(source)
        if data['format'] != 'relay-rules-demo-v1' or not isinstance(owner, str) or not owner.strip():
            raise ValueError('Invalid prepared document.')
        overview = data['overview']
        by_id = {chunk['id']: chunk for chunk in data['chunks']}
        self._answer = {
            'answer': overview['answer'],
            'document': data['title'],
            'citations': [
                {key: by_id[chunk_id][key] for key in ('title', 'text')} for chunk_id in overview['citations']
            ],
        }
        self._owner = owner

    def answer(self, question, identity):
        if identity.subject != self._owner:
            return {'error': 'The prepared rules document is unavailable for this Relay account.'}
        if (
            not isinstance(question, str)
            or len(question) > 1200
            or re.findall(r'[a-z0-9]+', question.casefold()) != ['what', 'are', 'the', 'rule', 'changes']
        ):
            return {'error': 'Ask “What are the rule changes?” to see the prepared document answer.'}
        return self._answer


def configure_prepared_rules():
    path = ROOT / 'build/Rules Change chunks.json'
    if not path.is_file() or not DEFAULTS_FILE.is_file():
        return None
    try:
        defaults = json.loads(DEFAULTS_FILE.read_text(encoding='utf-8'))
        return PreparedRules(path, defaults['Trusted Auth0 subject for this employee'])
    except (OSError, TypeError, KeyError, ValueError):
        print('Prepared rules are unavailable. Check the local document and demo identity settings.', flush=True)
        return None


def mechanical_marker_answer(_question, records):
    for number, record in enumerate(records, 1):
        if re.search(rf'(?<![\w-]){MECHANICAL_MARKER}(?![\w-])', record['content']):
            return f'Found the fictional test marker {MECHANICAL_MARKER} in #mechanical. [{number}]'
    return 'The fictional test marker was not found.'


def _diagnostic_slack_vault(vault):
    """Log only a fixed error category for the opt-in channel probe."""
    allowed = {
        'SlackAuthenticationError',
        'SlackBadRequestError',
        'SlackMissingScopeError',
        'SlackRateLimitError',
        'SlackServerError',
        'ImportError',
        'ModuleNotFoundError',
    }
    reasons = {
        'A delegated Slack user token is required.': 'delegated user token not recognized',
        'Slack identity could not be verified.': 'Slack workspace or user binding mismatch',
    }
    original = vault.execute

    def execute(token, connection, operation, *, authorize, **exchange_options):
        if connection != PROVIDERS['slack'][0]:
            return original(token, connection, operation, authorize=authorize, **exchange_options)

        def observe(principal, provider_token):
            try:
                result = operation(principal, provider_token)
            except Exception as exc:
                kind = type(exc).__name__
                reason = reasons.get(str(exc), 'unknown Slack adapter failure') if kind == 'SlackAccessError' else kind
                if kind not in allowed and kind != 'SlackAccessError':
                    reason = 'unknown Slack adapter failure'
                print(f'Mechanical Slack diagnostic: {reason}.', flush=True)
                raise
            print('Mechanical Slack diagnostic: channel history returned.', flush=True)
            return result

        return original(token, connection, observe, authorize=authorize, **exchange_options)

    vault.execute = execute
    return vault


def _record_mechanical_slack_identity(slack, expected):
    client_factory = slack._client_type

    def load_client():
        class DiagnosticClient(client_factory()):
            def check_connection(self):
                identity = super().check_connection()
                workspace = identity.get('team_id')
                member = identity.get('user_id')
                matches = workspace == expected['workspace']
                user_token = (
                    not identity.get('bot_id') and isinstance(member, str) and re.fullmatch(r'[UW][A-Z0-9]+', member)
                )
                print(
                    f'Mechanical Slack identity: workspace match={matches}; '
                    f'member match={member == expected["member"]}; user identity={bool(user_token)}.',
                    flush=True,
                )
                return identity

        return DiagnosticClient

    slack._client_type = load_client


def _check_slack_history(exchange, index, api_token, account_token, references, *, selected=None):
    def current(token):
        # Token Vault accepts JSON values only, including inside containers.
        return [list(reference) for reference in index.history_access(references, token, selected=selected)]

    verified = exchange(api_token, account_token, current)
    return None if verified is None else {tuple(reference) for reference in verified}


def configure_chat(issuer, validator, accounts, *, mechanical_test=False, project_sources=None):
    source_file = ROOT / 'build/relay-chat-sources.json'
    vars_file = dotenv_values(ROOT / 'dist/server/.env', interpolate=False)

    def setting(name):
        return os.getenv(name) or vars_file.get(name)

    missing = []
    if not source_file.is_file():
        missing.append('approved source mappings')
    defaults = json.loads(DEFAULTS_FILE.read_text(encoding='utf-8')) if DEFAULTS_FILE.is_file() else {}
    vault_id = setting('AUTH0_TEST_CLIENT_ID') or defaults.get('Custom API Client ID')
    vault_secret = setting('AUTH0_TEST_CLIENT_SECRET')
    if not vault_secret and '--prompt-vault' in sys.argv and sys.stdin.isatty():
        vault_secret = getpass.getpass('Custom API Client secret (hidden): ')
    if not vault_id or not vault_secret:
        missing.append('Token Vault client')
    key = setting('ROCKETRIDE_GEMINI_KEY')
    if not key and not mechanical_test:
        missing.append('Gemini key')
    fga_keys = ('API_URL', 'STORE_ID', 'MODEL_ID', 'CLIENT_ID', 'CLIENT_SECRET')
    fga = {key: setting('ROCKETRIDE_FGA_' + key) for key in fga_keys}
    if not all(fga.values()):
        missing.append('FGA reader')
    if missing:
        print('Live chat configuration needed for ' + ', '.join(missing) + '.', flush=True)
        return None

    sys.path.insert(0, str(ROOT / 'apps/relay/trusted'))
    from live_chat import LiveChat, generate_gemini

    config = json.loads(source_file.read_text(encoding='utf-8'))
    admin_subject = defaults.get('Trusted Auth0 subject for this employee')
    if mechanical_test:
        sources = config['sources']
        if (
            len(sources) != 1
            or sources[0].get('provider') != 'slack'
            or sources[0].get('id') != defaults.get('Approved Slack channel ID')
            or sources[0].get('resource') != 'document:slack-mechanical'
            or defaults.get('Expected synthetic message marker') != MECHANICAL_MARKER
            or list(config['subjects'].values()) != ['user:relay-slack-mechanical-test']
        ):
            raise ValueError('The mechanical test requires its single approved channel and employee mapping.')
        (test_subject,) = config['subjects']
        members = config['slack_members']
        expected_member = members[test_subject]
        if (
            set(members) != {test_subject}
            or expected_member.get('workspace') != defaults.get('Expected Slack workspace ID')
            or not re.fullmatch(r'[UW][A-Z0-9]{1,31}', expected_member.get('member', ''))
        ):
            raise ValueError('The mechanical test requires the approved Slack workspace and member binding.')
        organization_id = config.get('mechanical_organization_id')
        if organization_id is not None and (
            not isinstance(organization_id, str) or not re.fullmatch(r'[a-f0-9]{32}', organization_id)
        ):
            raise ValueError('The mechanical chat test requires a valid preview organization ID.')
        binding_organization_id = organization_id
        if project_sources is not None:
            organization_id = project_sources['organization_id']
    elif admin_subject:
        members = config.setdefault('slack_members', {})
        members.setdefault(
            admin_subject,
            {
                'workspace': defaults.get('Expected Slack workspace ID'),
                'member': defaults.get('Expected Slack member ID'),
            },
        )
    vault_module = load('relay_preview_vault', 'token_vault/client.py')
    fga_module = load('relay_preview_fga', 'fga/client.py')
    slack = load('relay_preview_slack', 'token_vault/slack.py')
    if mechanical_test:
        install_vault_diagnostics(vault_module.requests)
        _record_mechanical_slack_identity(slack, expected_member)
    supplier = fga_module.ClientCredentials(fga['CLIENT_ID'], fga['CLIENT_SECRET'], fga['API_URL'].rstrip('/') + '/')
    vault = vault_module.TokenVault(issuer, vault_id, vault_secret, validator)
    fga_client = fga_module.FgaClient(fga['API_URL'], fga['STORE_ID'], fga['MODEL_ID'], supplier)
    chat = LiveChat(
        config,
        validator,
        fga_client,
        accounts,
        _diagnostic_slack_vault(vault) if mechanical_test else vault,
        slack,
        load('relay_preview_drive', 'token_vault/drive.py'),
        mechanical_marker_answer
        if mechanical_test
        else lambda question, records: generate_gemini(key, question, records),
    )
    if not mechanical_test:
        return chat

    from slack_channel_index import SlackChannelIndex
    from slack_knowledge import PUBLIC_SCOPE, SlackBinding, SlackKnowledge, SlackUnavailable
    from slack_sdk import WebClient

    realtime_connection = os.getenv('RELAY_SLACK_REALTIME_CONNECTION', '').strip()
    if realtime_connection and (
        not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', realtime_connection) or realtime_connection == PROVIDERS['slack'][0]
    ):
        raise ValueError('Configure a separate approved Slack Real-time Search connection.')

    def historical_find(memberships):
        async def find(api_token, account_token, organization, question, *, limit=6, start_date=None, end_date=None):
            if organization != organization_id or validator.verify(api_token).subject != test_subject:
                raise PermissionError('Slack search is limited to the designated test member.')
            member = memberships.membership(api_token, organization)['id']
            try:
                linked = await asyncio.to_thread(accounts.list_accounts, api_token, account_token, realtime_connection)
                if len(linked) != 1 or PUBLIC_SCOPE not in linked[0]['scopes']:
                    raise ValueError('Missing Slack search grant.')
                binding = SlackBinding(linked[0]['id'], expected_member['workspace'], expected_member['member'])
            except Exception:
                raise SlackUnavailable('Link the approved Slack search account to continue.') from None

            def binding_for(org_id, member_id):
                return binding if (org_id, member_id) == (organization, member) else None

            knowledge = SlackKnowledge(
                memberships, fga_client, accounts, vault, binding_for, None, connection=realtime_connection
            )
            return await knowledge.retrieve(
                api_token,
                account_token,
                organization,
                question,
                limit=limit,
                historical=True,
                start_date=start_date,
                end_date=end_date,
            )

        return find

    def check_viewer(subject, resource):
        # The pilot supplies a verified resource binding for this check only.
        response = vault_module.requests.post(
            f'{fga["API_URL"].rstrip("/")}/stores/{fga["STORE_ID"]}/check',
            headers={'Authorization': 'Bearer ' + supplier()},
            json={
                'authorization_model_id': fga['MODEL_ID'],
                'tuple_key': {'user': subject, 'relation': 'can_view', 'object': resource},
                'contextual_tuples': {'tuple_keys': [{'user': subject, 'relation': 'viewer', 'object': resource}]},
            },
            timeout=5,
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise ValueError('Auth0 FGA could not verify the pilot resource.')
        return response.json().get('allowed') is True

    def allow_channel(channel_id):
        return check_viewer(
            config['subjects'][test_subject], f'document:slack-{expected_member["workspace"]}-{channel_id}'
        )

    def drive_factory(memberships, folder_path, *, background=None):
        from relay_drive_preview import PreviewDrive

        return PreviewDrive(
            memberships,
            folder_path,
            organization_id,
            accounts,
            vault,
            check_viewer,
            background=background,
            selected_folders=project_sources['drive_folders'] if project_sources else None,
            selected_files=project_sources.get('drive_files') if project_sources else None,
        )

    index = SlackChannelIndex(
        lambda token: slack._client_type()('tool_slack', {'token': token}, {}),
        lambda token: WebClient(token=token, timeout=8),
        allow_channel,
        expected_member,
        approved_channels=project_sources['slack_channels'] if project_sources else None,
    )

    def background_factory(path, *, drive_enabled, slack_single_account=False):
        from relay_provider_reads import PreviewProviderReads, ProviderRead, google_subject

        def slack_identity(token):
            index._verified_connector(token)
            print(f'Slack background credential: rotating={token.startswith("xoxe.xoxp-")}.', flush=True)
            return expected_member['member']

        providers = {
            'slack': ProviderRead(PROVIDERS['slack'][0], slack.SLACK_SCOPES, slack_identity, not slack_single_account)
        }
        if drive_enabled:
            providers['drive'] = ProviderRead(PROVIDERS['drive'][0], (DRIVE_SCOPE,), google_subject)
        # The same designated owner's exact provider links are already verified in this preview.
        # Requests still have to pass membership and selected-source checks in the active organization.
        return PreviewProviderReads(path, issuer, test_subject, binding_organization_id, accounts, vault, providers)

    def with_slack(api_token, account_token, operation, *, background=None):
        if account_token is None and background is not None:
            return background.execute('slack', api_token, lambda _principal, token: operation(token))[1]
        connection = PROVIDERS['slack'][0]
        linked = accounts.list_accounts(api_token, account_token, connection)
        if len(linked) != 1 or not set(slack.SLACK_SCOPES).issubset(linked[0]['scopes']):
            return None

        def authorize(principal):
            if principal.subject != test_subject:
                return False
            accounts.select_unique(
                api_token, account_token, connection, linked[0]['id'], required_scopes=slack.SLACK_SCOPES
            )
            return True

        return vault.execute(api_token, connection, lambda _principal, token: operation(token), authorize=authorize)

    def ask_slack(api_token, account_token, question, *, selected=None, background=None):
        from knowledge_answer import normalize_question

        question = normalize_question(question)
        try:
            answer = with_slack(
                api_token,
                account_token,
                lambda token: index.answer(question, token, selected=selected),
                background=background,
            )
            return (
                answer
                if answer is not None
                else {'error': 'Open Sources and authorize Slack reads before searching Slack.'}
            )
        except Exception:
            return {'error': 'Relay could not search Slack. Check the link in Sources and try again.'}

    def history(api_token, account_token, refs, *, selected=None, background=None):
        def exchange(api, account, operation):
            return with_slack(api, account, operation, background=background)

        return _check_slack_history(exchange, index, api_token, account_token, refs, selected=selected)

    async def retrieve_slack(api_token, account_token, question, *, selected=None, background=None):
        from knowledge_answer import Evidence

        def read():
            return with_slack(
                api_token,
                account_token,
                lambda token: index.retrieve(question, token, selected=selected),
                background=background,
            )

        records = await asyncio.to_thread(read)
        if records is None:
            raise PreviewUnavailableError('The Slack connection is unavailable.')
        if not records:
            return None
        channels = {record['channel_id'] for record in records}
        references = {(record['source_id'], record['version']) for record in records}

        def relay_current():
            approved = selected() if selected is not None else None
            return all(index._permitted(channel, approved) for channel in channels)

        async def provider_current():
            options = {'selected': selected, 'background': background}
            current = await asyncio.to_thread(history, api_token, account_token, references, **options)
            return current is not None and references <= current

        return Evidence(records, relay_current, provider_current)

    def channels(api_token, account_token, *, background=None):
        def list_channels(token):
            rows, limited = index.list_channels(token)
            return [[list(row) for row in rows], limited]

        return with_slack(api_token, account_token, list_channels, background=background)

    def verify(api_token, account_token):
        principal = accounts._identity(api_token, account_token)
        if principal.subject != test_subject:
            raise PermissionError('The Slack acceptance test is limited to the designated test identity.')
        linked = accounts.list_accounts(api_token, account_token, PROVIDERS['slack'][0])
        if len(linked) != 1:
            return {'error': 'Connect exactly one Slack test account before verifying the message.'}
        if not set(slack.SLACK_SCOPES).issubset(linked[0]['scopes']):
            return {'error': 'The linked Slack account is missing channel read permissions.'}
        return chat.answer(api_token, account_token, MECHANICAL_MARKER)

    return SlackAcceptance(
        test_subject,
        slack.SLACK_SCOPES,
        verify,
        organization_id,
        ask_slack,
        history,
        workspace_id=expected_member['workspace'],
        channels=channels,
        drive_factory=drive_factory,
        check_viewer=check_viewer,
        background_factory=background_factory,
        retrieve=retrieve_slack,
        find_factory=historical_find if realtime_connection and organization_id else None,
        scoped_channels=project_sources is not None,
    )


def configure_general_answers():
    """Use the operator's engine task or the existing model transport on loopback."""
    model_task = os.getenv('RELAY_PREVIEW_MODEL_TASK')
    if model_task:
        from rocketride import RocketRideClient
        from rocketride_uploads import generate_general_answer

        local = dotenv_values(ROOT / '.env', interpolate=False)
        uri = urlsplit(local.get('ROCKETRIDE_URI') or '')
        local_engine = uri.hostname in ('127.0.0.1', 'localhost', '::1') and uri.port == 5565
        engine_key = os.getenv('ROCKETRIDE_APIKEY') or (local.get('ROCKETRIDE_APIKEY') if local_engine else None)
        if not engine_key:
            return None

        async def engine_answer(question):
            client = RocketRideClient(uri='http://127.0.0.1:5565', auth=engine_key, env={})
            try:
                await asyncio.wait_for(client.connect(timeout=8000), 10)
                return await asyncio.wait_for(generate_general_answer(client, model_task, question), 40)
            finally:
                await client.disconnect()

        return engine_answer

    from live_chat import generate_gemini_general

    key = _preview_gemini_key()
    if not key:
        return None

    async def gemini_answer(question):
        return await asyncio.to_thread(generate_gemini_general, key, question)

    return gemini_answer


def _preview_gemini_key():
    local = dotenv_values(ROOT / 'dist/server/.env', interpolate=False)
    return os.getenv('ROCKETRIDE_GEMINI_KEY') or local.get('ROCKETRIDE_GEMINI_KEY')


def configure_auto_answers():
    from live_chat import generate_gemini_auto

    key = _preview_gemini_key()
    if key:

        async def answer(*args):
            return await asyncio.to_thread(generate_gemini_auto, key, *args)

        return answer
    return None


def main():
    domain = os.getenv('RELAY_PREVIEW_AUTH0_DOMAIN', '').strip()
    client_id = os.getenv('RELAY_PREVIEW_AUTH0_CLIENT_ID', '').strip()
    audience = os.getenv('RELAY_PREVIEW_AUTH0_AUDIENCE', '').strip()
    settings = (domain, client_id, audience)
    if any(settings) and (not all(settings) or audience in (client_id, f'https://{domain}/me/')):
        raise ValueError('Configure the full Relay preview Auth0 settings with a dedicated API audience.')
    domain = domain or ask('Auth0 tenant domain')
    issuer = f'https://{domain}/'
    identity = load('relay_preview_identity', 'authentication/token_validator.py')
    module = load('relay_preview_accounts', 'token_vault/connected_accounts.py')
    validator = identity.AccessTokenValidator(issuer, audience or RELAY_AUDIENCE)
    accounts = module.ConnectedAccounts(
        issuer, validator, identity.AccessTokenValidator(issuer, issuer + 'me/'), CALLBACK
    )
    organization_preview = '--organization-preview' in sys.argv
    state_dir = os.getenv('RELAY_PREVIEW_STATE_DIR') if organization_preview else None
    if state_dir:
        state_dir = Path(state_dir).resolve()
        if not state_dir.is_relative_to((ROOT / 'build').resolve()) or not state_dir.is_dir():
            raise ValueError('Use an existing directory under build for local preview state.')
    select_slack_sources = '--select-slack-sources' in sys.argv
    use_selected_sources = '--selected-project-sources' in sys.argv
    project_sources = None
    if use_selected_sources:
        if not state_dir or not select_slack_sources or '--verify-mechanical' not in sys.argv:
            raise ValueError('Selected project sources require the configured local source picker.')
        project_sources = selected_project_sources(state_dir / 'project-sources.json')
    chat = None if organization_preview else configure_chat(issuer, validator, accounts)
    slack_test = (
        configure_chat(issuer, validator, accounts, mechanical_test=True, project_sources=project_sources)
        if organization_preview and '--verify-mechanical' in sys.argv
        else None
    )
    if select_slack_sources and (slack_test is None or not slack_test.organization_id):
        raise ValueError('The Slack source picker requires the configured test organization and user.')
    if slack_test is not None:
        install_account_diagnostics(module.requests)
    document = None if organization_preview else configure_prepared_rules()
    tls = ROOT / 'build/relay-slack-tls'
    background_enabled = '--background-provider-reads' in sys.argv
    probe_slack = '--probe-slack-background' in sys.argv
    test_slack_disconnect = '--test-slack-disconnect' in sys.argv
    slack_single_account = '--slack-single-account-reads' in sys.argv
    if (probe_slack or test_slack_disconnect or slack_single_account) and not background_enabled:
        raise ValueError('Slack background options require the loopback background-read pilot.')
    if background_enabled and (not state_dir or slack_test is None or not slack_test.organization_id):
        raise ValueError('Background reads require the designated test organization and persistent preview state.')
    directory = nullcontext(state_dir) if state_dir else tempfile.TemporaryDirectory(prefix='relay-connections-')
    with directory as temp:
        workflow = module.ConnectionWorkflow(accounts, Path(temp) / 'connections.sqlite')
        organizations = None
        notion = None
        drive = None
        background = None
        if organization_preview:
            sys.path.insert(0, str(ROOT / 'apps/relay/trusted'))
            from memberships import RelayMemberships
            from relay_organizations_preview import PreviewOrganizations

            memberships = RelayMemberships(Path(temp) / 'organizations.sqlite', validator)
            if slack_test is not None and slack_test.find_factory is not None:
                slack_test = replace(slack_test, find=slack_test.find_factory(memberships))
                print('Historical Slack search enabled for the designated local member.', flush=True)
            organizations = PreviewOrganizations(
                memberships, Path(temp) / 'uploads.sqlite', generate_general=configure_general_answers()
            )
            print('Organization preview enabled with local test databases.', flush=True)
            folder_path = Path(temp) / 'drive-folder-id.txt'
            drive_enabled = (
                '--link-drive' in sys.argv
                and (project_sources is not None or folder_path.is_file())
                and slack_test
                and slack_test.organization_id
            )
            if background_enabled:
                background = slack_test.background_factory(
                    Path(temp) / 'provider-bindings.sqlite',
                    drive_enabled=drive_enabled,
                    slack_single_account=slack_single_account,
                )
                print('Exact-account Token Vault reads enabled for the designated local owner.', flush=True)
            if drive_enabled:
                drive = slack_test.drive_factory(memberships, folder_path, background=background)
                if project_sources is not None:
                    print('Drive search enabled for the approved local project folders.', flush=True)
                else:
                    print('Drive search enabled for the designated local owner and folder.', flush=True)
            if '--link-notion' in sys.argv:
                from relay_notion_preview import (
                    EncryptedNotionGrant,
                    PreviewNotionLink,
                    enable_notion_preview_diagnostics,
                )

                workspace = os.getenv('RELAY_NOTION_TEST_WORKSPACE_ID')
                workspace_file = Path(temp) / 'notion-workspace-id.txt'
                if not workspace and state_dir and workspace_file.is_file():
                    workspace = workspace_file.read_text(encoding='utf-8').strip()
                if slack_test is None or not slack_test.organization_id or not workspace:
                    raise ValueError('Configure the designated local organization and Notion test workspace first.')
                grant_key = os.getenv('RELAY_NOTION_GRANT_KEY')
                grant_path = Path(temp) / (
                    'project-notion-grant.fernet' if use_selected_sources else 'notion-grant.fernet'
                )
                if grant_path.exists() and not grant_key:
                    raise ValueError('Use the original Notion grant key from protected operator storage.')
                grant_store = EncryptedNotionGrant(grant_path, grant_key) if state_dir and grant_key else None
                notion = PreviewNotionLink(
                    validator,
                    memberships,
                    slack_test.organization_id,
                    slack_test.subject,
                    workspace,
                    page_path=Path(temp)
                    / ('project-notion-page-id.txt' if use_selected_sources else 'notion-page-id.txt'),
                    check_viewer=slack_test.check_viewer,
                    grant_store=grant_store,
                )
                print('Notion linking enabled for the designated test member.', flush=True)
                if notion.chat_enabled:
                    enable_notion_preview_diagnostics()
                    print('Notion search enabled for the designated local owner and approved pages.', flush=True)
        with LocalConsentCallback(
            tls / 'localhost.pem',
            tls / 'localhost-key.pem',
            preview=PreviewConnections(
                accounts,
                workflow,
                validator=validator,
                chat=chat,
                document=document,
                organizations=organizations,
                slack_test=slack_test,
                link_drive='--link-drive' in sys.argv,
                select_slack_sources=select_slack_sources,
                notion=notion,
                drive=drive,
                background=background,
                probe_slack=probe_slack,
                test_slack_disconnect=test_slack_disconnect,
                generate_auto=configure_auto_answers() if organization_preview else None,
            ),
        ):
            if document is not None:
                print('Prepared rules are loaded for the demo employee in Chat.', flush=True)
            if slack_test is not None:
                print('Mechanical Slack acceptance test enabled.', flush=True)
            print('Relay connections ready for the local preview. Press Ctrl+C to stop.', flush=True)
            Event().wait()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (ImportError, OSError, ValueError) as exc:
        raise SystemExit(f'Could not start the local Relay connections listener ({type(exc).__name__}).') from None
