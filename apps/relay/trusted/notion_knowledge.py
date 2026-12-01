"""Retrieve exact Notion pages through a verified member's MCP connection."""

import asyncio
import logging
import re
from dataclasses import dataclass, field
from hashlib import sha256
from urllib.parse import urlsplit

from authorization import AuthorizationUnavailable
from knowledge_answer import Evidence, answer_from_evidence, normalize_question, source_timestamp
from memberships import notion_id
from provider_mcp import McpToolUnavailable, provider_mcp

NOTION_MCP = 'https://mcp.notion.com/mcp'
_NOTION_TOOLS = frozenset({'notion-get-self', 'notion-fetch'})
_NOTION_HOSTS = {'notion.so', 'www.notion.so', 'app.notion.com'}
_NOTION_URL_ID = re.compile(
    r'(?:^|[-/])([\da-f]{32}|[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})$', re.IGNORECASE | re.ASCII
)
_MAX_PAGES = 4
_MAX_TEXT = 12000
_CHUNK_SIZE = 1800
_MAX_CONTEXT = 6
_INLINE_FORMATTING = re.compile(r'</?(?:b|i|strong|em|u|s|strike|mark)>', re.IGNORECASE)
_LINE_BREAK = re.compile(r'<br\s*/?>', re.IGNORECASE)
_STOP_WORDS = {'what', 'when', 'where', 'which', 'the', 'and', 'for', 'from', 'with', 'does', 'about', 'can', 'you'}
_NO_ANSWER = 'I could not find an answer in the available Notion pages.'
_LOG = logging.getLogger(__name__)


class NotionUnavailable(RuntimeError):
    """Notion could not establish current member access."""


@dataclass(frozen=True)
class NotionGrant:
    """The protected host resolves this grant for the verified Relay member."""

    link_id: str
    workspace_id: str
    user_id: str
    access_token: str = field(repr=False, compare=False)


def _terms(text):
    return set(re.findall(r'[^\W_]{3,}', text.casefold())) - _STOP_WORDS


def _page_chunk(text, offset):
    # Keep versioning and citation offsets tied to the provider's original text.
    chunk = _LINE_BREAK.sub('\n', text[offset : offset + _CHUNK_SIZE])
    return _INLINE_FORMATTING.sub('', chunk).strip()


def _page_url_id(url, *, provider_reference=False):
    if not isinstance(url, str):
        return None
    try:
        target = urlsplit(url)
    except ValueError:
        return None
    # References in an authenticated MCP response can use legacy HTTP URLs.
    # Relay only compares their ID and emits a canonical HTTPS citation.
    schemes = ('https', 'http') if provider_reference else ('https',)
    if target.scheme not in schemes or target.netloc not in _NOTION_HOSTS:
        return None
    match = _NOTION_URL_ID.search(target.path)
    return notion_id(match[1]) if match else None


async def _fetch(call, selection, access_token):
    page_id = selection['page_id']
    try:
        page = await call('notion-fetch', {'id': page_id, 'include_file_urls': False})
    except McpToolUnavailable:
        _LOG.debug('Notion rejected the page fetch or returned an unusable tool result.')
        return None
    metadata = page.get('metadata')
    native_page = isinstance(metadata, dict) and metadata.get('type') == 'page'
    matching_page = _page_url_id(page.get('url'), provider_reference=True) == page_id
    complete = page.get('truncated', False) is False
    if not (native_page and matching_page and complete):
        _LOG.debug(
            'Notion fetch validation: native page=%s, matching ID=%s, complete=%s.',
            native_page,
            matching_page,
            complete,
        )
        return None
    title, text = page.get('title'), page.get('text')
    if not isinstance(title, str) or not title.strip() or not isinstance(text, str) or not text.strip():
        _LOG.debug('Notion fetch returned an empty title or body.')
        return None
    if access_token in title or access_token in text:
        return None
    # Exclude the response envelope when Notion wraps page Markdown in content tags.
    _, start, content = text.partition('<content>')
    if start:
        text, end, _ = content.rpartition('</content>')
        if not end or not text.strip():
            return None
    return {
        'title': title.strip()[:220],
        'content': text.strip()[:_MAX_TEXT],
        'version': sha256(text.encode('utf-8')).hexdigest(),
        'updated_at': source_timestamp(
            metadata.get('last_edited_time') or page.get('last_edited_time') or page.get('page_last_edited_at')
        ),
    }


async def notion_identity(call):
    """Get the normalized workspace and person from the member's own MCP session."""
    identity = await call('notion-get-self', {})
    workspace, user = identity.get('workspace'), identity.get('user')
    workspace_id = notion_id(workspace.get('id')) if isinstance(workspace, dict) else None
    user_id = notion_id(user.get('id')) if isinstance(user, dict) and user.get('type') == 'person' else None
    if workspace_id is None or user_id is None:
        raise NotionUnavailable('Notion did not establish a workspace and person.')
    return workspace_id, user_id


class NotionKnowledge:
    """Check organization grants, Notion identity and direct page access on each answer."""

    def __init__(self, memberships, fga, resolve_grant, generate):
        self._memberships, self._fga = memberships, fga
        self._resolve_grant, self._generate = resolve_grant, generate

    async def select_page(self, bearer, organization_id, page_url, *, project_id=None):
        """Verify an admin's current workspace and ability to open the selected native page."""
        member, _ = self._memberships.notion_pages(bearer, organization_id, administer=True)
        page_id = _page_url_id(page_url)
        if page_id is None:
            raise ValueError('Choose a Notion page link.')
        grant = self._grant(organization_id, member)
        [page] = await self._read_pages(grant, [{'page_id': page_id}])
        current, _ = self._memberships.notion_pages(bearer, organization_id, administer=True)
        if page is None or current != member or self._grant(organization_id, current) != grant:
            raise PermissionError('Notion page unavailable.')
        selection = self._memberships.add_notion_page(
            bearer, organization_id, grant.workspace_id, page_id, project_id=project_id
        )
        return {**selection, 'title': page['title']}

    def _pages(self, bearer, organization_id):
        member, pages = self._memberships.notion_pages(bearer, organization_id)
        visible = []
        try:
            for page in pages:
                decision = self._fga.check(
                    subject='user:' + member, relation='can_view', resource='document:' + page['id']
                )
                if type(decision) is not bool:
                    raise ValueError('Invalid FGA decision.')
                if decision:
                    visible.append(page)
        except Exception:
            raise AuthorizationUnavailable('Notion access could not be established.') from None
        return member, visible

    def _grant(self, organization_id, member):
        try:
            grant = self._resolve_grant(organization_id, member)
            if (
                isinstance(grant, NotionGrant)
                and isinstance(grant.link_id, str)
                and grant.link_id
                and notion_id(grant.workspace_id) is not None
                and notion_id(grant.user_id) is not None
                and isinstance(grant.access_token, str)
                and grant.access_token.strip()
            ):
                return grant
        except Exception:
            pass
        raise NotionUnavailable('Link your Notion account to read the selected pages.') from None

    @staticmethod
    async def _read_pages(grant, selections):
        try:
            async with provider_mcp(NOTION_MCP, grant.access_token, _NOTION_TOOLS) as call:
                workspace, user = await notion_identity(call)
                if (workspace, user) != (notion_id(grant.workspace_id), notion_id(grant.user_id)):
                    raise NotionUnavailable('Notion returned a different workspace or user.')
                return await asyncio.gather(*(_fetch(call, selection, grant.access_token) for selection in selections))
        except Exception:
            raise NotionUnavailable('Notion is unavailable. Check your linked Notion account and try again.') from None

    async def answer(self, bearer, organization_id, question):
        evidence = await self.retrieve(bearer, organization_id, question)
        return await answer_from_evidence(
            question.strip(), [(None, evidence)] if evidence else [], self._generate, no_answer=_NO_ANSWER
        )

    async def retrieve(self, bearer, organization_id, question, *, limit=_MAX_CONTEXT, start_date=None, end_date=None):
        question = normalize_question(question)
        member, pages = self._pages(bearer, organization_id)
        terms = _terms(question)
        if not pages or not terms:
            return None
        grant = self._grant(organization_id, member)
        selections = [page for page in pages if page['workspace_id'] == notion_id(grant.workspace_id)][:_MAX_PAGES]
        if not selections:
            return None
        content = await self._read_pages(grant, selections)
        ranked = []
        for page, fetched in zip(selections, content, strict=True):
            if fetched is None:
                continue
            updated = fetched['updated_at']
            if start_date and (updated is None or updated[:10] < start_date):
                continue
            if end_date and (updated is None or updated[:10] > end_date):
                continue
            for offset in range(0, len(fetched['content']), _CHUNK_SIZE):
                chunk = _page_chunk(fetched['content'], offset)
                score = len(terms & (_terms(chunk) | _terms(fetched['title'])))
                if score and chunk:
                    record = {
                        'resource': 'document:' + page['id'],
                        'chunk_id': offset // _CHUNK_SIZE,
                        'title': fetched['title'],
                        'source_id': 'https://www.notion.so/' + page['page_id'].replace('-', ''),
                        'version': fetched['version'],
                        'content': chunk,
                        'updated_at': updated,
                    }
                    ranked.append((score, page, fetched, record))
        selected = sorted(ranked, key=lambda row: row[0], reverse=True)[:limit]
        if not selected:
            return None
        used = {page['id']: (page, fetched) for _, page, fetched, _ in selected}
        records = [record for _, _, _, record in selected]

        def current_grant():
            current_member, visible = self._pages(bearer, organization_id)
            if current_member == member and all(page in visible for page, _ in used.values()):
                try:
                    current = self._grant(organization_id, member)
                except NotionUnavailable:
                    return None
                if current == grant:
                    return current
            return None

        async def provider_current():
            current = current_grant()
            if current is None:
                return False
            current_pages, old_content = zip(*used.values(), strict=True)
            try:
                return list(old_content) == await self._read_pages(current, current_pages)
            except NotionUnavailable:
                return False

        return Evidence(records, lambda: current_grant() is not None, provider_current)

    async def read_citation(self, bearer, organization_id, source_id, version, chunk_id):
        page_id = _page_url_id(source_id)
        if (
            page_id is None
            or not isinstance(version, str)
            or not re.fullmatch(r'[0-9a-f]{64}', version)
            or type(chunk_id) is not int
            or not 0 <= chunk_id <= (_MAX_TEXT - 1) // _CHUNK_SIZE
        ):
            raise ValueError('Invalid Notion citation.')
        member, pages = self._pages(bearer, organization_id)
        if not any(page['page_id'] == page_id for page in pages):
            raise PermissionError('Citation unavailable.')
        try:
            grant = self._grant(organization_id, member)
            selection = next(
                (
                    page
                    for page in pages
                    if page['page_id'] == page_id and page['workspace_id'] == notion_id(grant.workspace_id)
                ),
                None,
            )
            if selection is None:
                raise PermissionError('Citation unavailable.')
            [page] = await self._read_pages(grant, [selection])
            if page is not None and page['version'] == version:
                offset = chunk_id * _CHUNK_SIZE
                chunk = _page_chunk(page['content'], offset)
                current, selected = self._pages(bearer, organization_id)
                if (
                    chunk
                    and current == member
                    and selection in selected
                    and self._grant(organization_id, member) == grant
                ):
                    return {'text': chunk}
        except NotionUnavailable:
            pass
        raise PermissionError('Citation unavailable.')
