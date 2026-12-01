"""One designated member's read-only Notion link for the localhost preview."""

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import tempfile
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

import requests

from authorization import AuthorizationUnavailable
from knowledge_answer import answer_from_evidence
from memberships import notion_id
from notion_knowledge import NOTION_MCP, NotionGrant, NotionKnowledge, NotionUnavailable, notion_identity
from provider_mcp import provider_mcp
from relay_chat_preview import _answer_sample, verified_citation_history
from slack_operator_callback import NOTION_CALLBACK, PreviewUnavailableError

_ISSUER = 'https://mcp.notion.com'
_TIMEOUT = 300
_MAX_PILOT_PAGES = 4


class NotionReconnectionRequired(PreviewUnavailableError):
    """The provider rejected the refresh grant."""


class EncryptedNotionGrant:
    """Persist a single pilot grant encrypted with an operator key held outside the state directory."""

    def __init__(self, path, key):
        from cryptography.fernet import Fernet

        self._path = path
        self._cipher = Fernet(key)

    def load(self):
        try:
            encrypted = self._path.read_bytes()
        except FileNotFoundError:
            return None
        return json.loads(self._cipher.decrypt(encrypted))

    def save(self, value):
        encrypted = self._cipher.encrypt(json.dumps(value).encode())
        with tempfile.NamedTemporaryFile(dir=self._path.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                file.write(encrypted)
                file.close()
                temporary.replace(self._path)
            finally:
                temporary.unlink(missing_ok=True)

    def clear(self):
        self._path.unlink(missing_ok=True)


def _usable_token(value):
    return (
        isinstance(value, str) and 1 <= len(value) <= 8192 and value.isascii() and not any(c.isspace() for c in value)
    )


def enable_notion_preview_diagnostics():
    logger = logging.getLogger('notion_knowledge')
    logger.addHandler(logging.StreamHandler())
    logger.setLevel(logging.DEBUG)
    logger.propagate = False


@dataclass
class PendingNotionConsent:
    state: str
    member_id: str
    verifier: str = field(repr=False)
    expires: float
    code: str | None = field(default=None, repr=False)


async def _identity(token):
    async with provider_mcp(NOTION_MCP, token, frozenset({'notion-get-self'})) as call:
        return await notion_identity(call)


def _unauthorized(error):
    return getattr(getattr(error, 'response', None), 'status_code', None) == 401 or any(
        _unauthorized(child) for child in getattr(error, 'exceptions', ())
    )


class PreviewNotionLink:
    """Bind one OAuth transaction and renewable grant to the verified Relay member."""

    def __init__(
        self,
        verifier,
        memberships,
        organization_id,
        subject,
        workspace_id,
        *,
        page_path=None,
        check_viewer=None,
        grant_store=None,
    ):
        self._verifier = verifier
        self._memberships = memberships
        self._organization = organization_id
        self._subject = subject
        self._workspace = notion_id(workspace_id)
        if self._workspace is None or not organization_id or not subject:
            raise ValueError('A designated Relay member and Notion test workspace are required.')
        self._client_id = None
        self._pending = None
        self._member = None
        self._person = None
        self._token = None
        self._refresh_token = None
        self._expires = 0.0
        self._link_id = None
        self._grant_store = grant_store
        self._storage_failed = False
        self._load_grant()
        self._page_path = page_path
        self._check_viewer = check_viewer
        self._knowledge = (
            NotionKnowledge(self, self, self._grant, _answer_sample) if page_path and check_viewer else None
        )
        self._issued = deque(maxlen=120)

    def _load_grant(self):
        if self._grant_store is None:
            return
        try:
            saved = self._grant_store.load()
            if saved is None:
                return
            if (
                not isinstance(saved, dict)
                or saved.get('workspace') != self._workspace
                or saved.get('organization') != self._organization
                or saved.get('subject') != self._subject
                or not all(
                    isinstance(saved.get(key), str) and saved[key] for key in ('client', 'member', 'person', 'link')
                )
                or not _usable_token(saved.get('refresh'))
            ):
                raise ValueError('Unknown grant binding.')
            self._client_id, self._member, self._person, self._link_id, self._refresh_token = (
                saved[key] for key in ('client', 'member', 'person', 'link', 'refresh')
            )
        except Exception:
            self._storage_failed = True

    def _persist(self):
        if self._grant_store is None:
            return
        if self._refresh_token is None:
            self._grant_store.clear()
        else:
            self._grant_store.save(
                {
                    'organization': self._organization,
                    'subject': self._subject,
                    'workspace': self._workspace,
                    'client': self._client_id,
                    'member': self._member,
                    'person': self._person,
                    'link': self._link_id,
                    'refresh': self._refresh_token,
                }
            )
        self._storage_failed = False

    def _forget(self):
        self._token = self._refresh_token = self._member = self._person = self._link_id = None
        self._expires = 0.0
        self._issued.clear()
        self._persist()

    @staticmethod
    def _token_fields(data):
        token, refresh, ttl = data.get('access_token'), data.get('refresh_token'), data.get('expires_in', 600)
        if (
            not _usable_token(token)
            or (refresh is not None and not _usable_token(refresh))
            or type(ttl) is not int
            or ttl <= 0
            or str(data.get('token_type')).lower() != 'bearer'
        ):
            raise PreviewUnavailableError('Notion did not return a usable connection.')
        return token, refresh, time.monotonic() + min(ttl, 3600)

    def _renew(self, member):
        if member != self._member:
            return False
        if self._token and time.monotonic() < self._expires:
            return True
        if not self._refresh_token:
            return False
        try:
            data = self._post(
                '/token',
                data={
                    'grant_type': 'refresh_token',
                    'client_id': self._client_id,
                    'refresh_token': self._refresh_token,
                    'resource': NOTION_MCP,
                },
            )
        except NotionReconnectionRequired:
            self._forget()
            return False
        self._token, rotated, self._expires = self._token_fields(data)
        if rotated and rotated != self._refresh_token:
            self._refresh_token = rotated
            self._persist()
        return True

    def _pages(self):
        if self._page_path is None:
            return ()
        try:
            content = self._page_path.read_text(encoding='utf-8').strip()
            if page := notion_id(content):
                return (page,)
            values = json.loads(content)
        except (OSError, UnicodeError, json.JSONDecodeError):
            return ()
        if not isinstance(values, list) or not 1 <= len(values) <= _MAX_PILOT_PAGES:
            return ()
        pages = tuple(notion_id(value) for value in values)
        if None in pages or len(set(pages)) != len(pages):
            return ()
        return pages

    @property
    def chat_enabled(self):
        return self._knowledge is not None and bool(self._pages())

    def notion_pages(self, bearer, organization_id):
        if organization_id != self._organization:
            raise PermissionError('Notion pilot organization unavailable.')
        member = self._membership(bearer)
        if member['role'] != 'owner':
            raise PermissionError('Notion pilot is limited to the designated owner.')
        return member['id'], [{'id': page, 'page_id': page, 'workspace_id': self._workspace} for page in self._pages()]

    def check(self, *, subject, relation, resource):
        if relation != 'can_view' or resource not in {'document:' + page for page in self._pages()}:
            return False
        return self._check_viewer(subject, resource)

    def _grant(self, organization, member):
        if (
            organization == self._organization
            and member == self._member
            and self._token
            and self._link_id
            and time.monotonic() < self._expires
        ):
            return NotionGrant(self._link_id, self._workspace, self._person, self._token)
        return None

    async def retrieve(self, bearer, organization, question):
        return await self.find(bearer, organization, question, limit=3)

    async def find(self, bearer, organization, question, *, limit, start_date=None, end_date=None):
        if self._knowledge is None:
            raise PreviewUnavailableError('The Notion chat pilot is disabled.')
        if organization != self._organization or not self._renew(self.notion_pages(bearer, organization)[0]):
            raise NotionUnavailable('Notion connection is unavailable.')
        return await self._knowledge.retrieve(
            bearer, organization, question, limit=limit, start_date=start_date, end_date=end_date
        )

    def remember(self, item):
        self._issued.append((item['source_id'], item['version'], item['chunk_id']))

    def ask(self, bearer, organization, question, *, capture=None):
        async def respond():
            evidence = await self.retrieve(bearer, organization, question)
            batches = [('notion', evidence)] if evidence else []
            return await answer_from_evidence(question.strip(), batches, _answer_sample, capture=capture)

        try:
            answer = asyncio.run(respond())
        except (AuthorizationUnavailable, NotionUnavailable, PreviewUnavailableError, OSError) as error:
            print(f'Notion pilot check: {type(error).__name__}.', flush=True)
            return {
                'answer': 'Relay could not read the approved Notion page. Check the connection in Sources.',
                'citations': [],
                'unavailable': ['notion'],
            }
        for item in answer['citations']:
            self.remember(item)
        return {**answer, 'unavailable': []}

    def citation(self, bearer, organization, source_id, version, chunk_id):
        if self._knowledge is None or (source_id, version, chunk_id) not in self._issued:
            raise PermissionError('Citation unavailable.')
        return self.saved_citation(bearer, organization, source_id, version, chunk_id)

    def saved_citation(self, bearer, organization, source_id, version, chunk_id):
        if not self._renew(self.notion_pages(bearer, organization)[0]):
            raise PermissionError('Notion connection unavailable.')
        return asyncio.run(self._knowledge.read_citation(bearer, organization, source_id, version, chunk_id))

    def history(self, bearer, organization, references):
        return verified_citation_history(
            references, self._issued, lambda *ref: self.citation(bearer, organization, *ref)
        )

    def _actor(self, bearer):
        return self._membership(bearer)['id']

    def _membership(self, bearer):
        if self._verifier.verify(bearer).subject != self._subject:
            raise PermissionError('Notion linking is limited to the designated test member.')
        return self._memberships.membership(bearer, self._organization)

    @staticmethod
    def _post(path, **fields):
        try:
            response = requests.post(_ISSUER + path, timeout=8, allow_redirects=False, **fields)
            if response.status_code in (200, 201):
                payload = response.json()
                if isinstance(payload, dict):
                    return payload
            if (
                response.status_code == 400
                and fields.get('data', {}).get('grant_type') == 'refresh_token'
                and isinstance(payload := response.json(), dict)
                and payload.get('error') == 'invalid_grant'
            ):
                raise NotionReconnectionRequired('Reconnect the Notion account.')
        except (requests.RequestException, ValueError):
            pass
        raise PreviewUnavailableError('Notion did not complete the link.')

    def start(self, bearer):
        member = self._actor(bearer)
        if self._client_id is None:
            registered = self._post(
                '/register',
                json={
                    'client_name': 'Relay Local Preview',
                    'redirect_uris': [NOTION_CALLBACK],
                    'grant_types': ['authorization_code', 'refresh_token'],
                    'response_types': ['code'],
                    'token_endpoint_auth_method': 'none',
                },
            )
            client_id = registered.get('client_id')
            if not isinstance(client_id, str) or not 1 <= len(client_id) <= 256:
                raise PreviewUnavailableError('Notion did not register the preview client.')
            self._client_id = client_id
        verifier, state = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        self._pending = PendingNotionConsent(state, member, verifier, time.monotonic() + _TIMEOUT)
        return {
            'state': state,
            'url': _ISSUER
            + '/authorize?'
            + urlencode(
                {
                    'response_type': 'code',
                    'client_id': self._client_id,
                    'redirect_uri': NOTION_CALLBACK,
                    'state': state,
                    'code_challenge': challenge,
                    'code_challenge_method': 'S256',
                    'scope': 'default',
                    'resource': NOTION_MCP,
                }
            ),
        }

    def receive(self, state, code, issuer):
        pending = self._pending
        if (
            pending is None
            or pending.expires <= time.monotonic()
            or pending.code is not None
            or not state.isascii()
            or not secrets.compare_digest(pending.state, state)
            or issuer not in (None, _ISSUER)
        ):
            return False
        pending.code = code
        return True

    def finish(self, bearer, state):
        member = self._actor(bearer)
        pending = self._pending
        if (
            pending is None
            or pending.expires <= time.monotonic()
            or pending.member_id != member
            or not isinstance(state, str)
            or not state.isascii()
            or not secrets.compare_digest(pending.state, state)
        ):
            raise PermissionError('Notion connection request unavailable.')
        if pending.code is None:
            return {'status': 'authorizing'}
        self._pending = None
        data = self._post(
            '/token',
            data={
                'grant_type': 'authorization_code',
                'client_id': self._client_id,
                'redirect_uri': NOTION_CALLBACK,
                'code': pending.code,
                'code_verifier': pending.verifier,
                'resource': NOTION_MCP,
            },
        )
        token, refresh, expires = self._token_fields(data)
        try:
            workspace, person = asyncio.run(_identity(token))
        except Exception:
            raise PreviewUnavailableError('Relay could not verify the Notion workspace and member.') from None
        if workspace != self._workspace or self._actor(bearer) != member:
            raise PermissionError('Choose the designated Notion test workspace.')
        self._token, self._refresh_token, self._member, self._expires = token, refresh, member, expires
        self._person = person
        self._link_id = secrets.token_urlsafe(24)
        self._issued.clear()
        self._persist()
        return {'status': 'connected'}

    def status(self, bearer):
        member = self._actor(bearer)
        if self._storage_failed:
            return {'status': 'unavailable'}
        had_link = member == self._member
        try:
            if not self._renew(member):
                return {'status': 'reconnect' if had_link else 'not_connected'}
            try:
                workspace, person = asyncio.run(_identity(self._token))
            except Exception as error:
                if not _unauthorized(error):
                    raise
                self._expires = 0.0
                if not self._renew(member):
                    return {'status': 'reconnect'}
                workspace, person = asyncio.run(_identity(self._token))
        except Exception:
            return {'status': 'unavailable', 'linked': had_link}
        if (workspace, person) != (self._workspace, self._person) or self._actor(bearer) != member:
            self._forget()
            return {'status': 'not_connected'}
        return {'status': 'connected'}
