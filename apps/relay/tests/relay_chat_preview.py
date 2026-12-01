"""Local uploads and optional fixture evidence for the authenticated preview."""

import asyncio
import re

from knowledge_answer import Evidence, answer_from_evidence, normalize_question
from organization_chat import OrganizationChat
from relay_preview_uploads import PreviewUploads, PreviewUploadSource
from slack_operator_callback import PreviewUnavailableError

_VERSION = 'preview-v1'
_PROVIDERS = ('uploads', 'drive', 'slack', 'notion')


def _source_id(organization_id, provider, selection_id):
    return f'synthetic:{organization_id}:{provider}:{selection_id}'


class _PreviewSource:
    def __init__(self, sources, provider):
        self._sources, self._provider = sources, provider

    async def retrieve(self, bearer, *args, limit):
        if self._sources is None:
            return None
        # Drive and Slack receive an unused account-token position in OrganizationChat.
        organization_id, question = args[-2:]
        member, visible = self._sources.visible(bearer, organization_id, self._provider)
        terms = set(re.findall(r'[a-z]+', question.casefold()))
        selected = [(key, sample) for key, sample in visible.items() if terms & sample.keywords][:limit]
        if not selected:
            return None

        def current():
            current_member, current_visible = self._sources.visible(bearer, organization_id, self._provider)
            return current_member == member and all(key in current_visible for key, _ in selected)

        records = []
        for key, sample in selected:
            source_id = _source_id(organization_id, self._provider, key)
            records.append(
                {
                    'resource': source_id,
                    'source_id': source_id,
                    'title': sample.title,
                    'content': sample.content,
                    'version': _VERSION,
                    'chunk_id': 0,
                    'sample': True,
                    'updated_at': sample.updated_at,
                }
            )
        return Evidence(records, current)


async def _answer_sample(question, records):
    lines = []
    for number, record in enumerate(records, 1):
        text = re.sub(r'\[(\d+)\]', r'［\1］', record['content'])
        lines.append(f'• {text} [{number}]')
    if re.search(r'\bdraft\b', question.casefold()):
        heading = 'Draft for the Pine launch team' if re.search(r'\bpine\b', question.casefold()) else 'Draft update'
        return heading + '\n\nHi team, here’s what the available sources say.\n\n' + '\n'.join(lines)
    return '\n'.join(lines)


def verified_citation_history(references, issued, read):
    """Recheck each issued file or page version once, without returning content."""
    decisions, versions = {}, {}
    for reference in references:
        if reference not in issued:
            decisions[reference] = False
            continue
        key = reference[:2]
        if key not in versions:
            try:
                read(*reference)
                versions[key] = True
            except (PermissionError, ValueError):
                versions[key] = False
        decisions[reference] = versions[key]
    return decisions


class PreviewOrganizationChat:
    """Answer with indexed preview uploads and explicitly enabled test fixtures."""

    def __init__(self, memberships, sources, upload_path, generate_general=None):
        self._memberships = memberships
        self._sources = sources
        self.uploads = PreviewUploads(upload_path, memberships, _answer_sample)
        self._generate_general = generate_general
        self._uploaded = PreviewUploadSource(self.uploads.knowledge, _PreviewSource(sources, 'uploads'))
        self._sample_sources = {provider: _PreviewSource(sources, provider) for provider in _PROVIDERS[1:]}
        self._chat = OrganizationChat(
            memberships,
            self._uploaded,
            *self._sample_sources.values(),
            _answer_sample,
        )

    async def retrieve_uploads(self, bearer, organization_id, question):
        return await self._uploaded.retrieve(bearer, organization_id, question, limit=3)

    async def retrieve_find_sample(self, provider, bearer, organization_id, question, *, limit):
        return await self._sample_sources[provider].retrieve(bearer, organization_id, question, limit=limit)

    def preview_chat(self, bearer, organization_id, question):
        return asyncio.run(self._chat.answer(bearer, organization_id, question))

    def preview_upload_chat(self, bearer, organization_id, question, *, capture=None):
        question = normalize_question(question)
        member = self._memberships.membership(bearer, organization_id)['id']

        def current():
            return self._memberships.membership(bearer, organization_id)['id'] == member

        async def respond():
            evidence = await self.uploads.knowledge.retrieve(bearer, organization_id, question, limit=3)
            batches = [('uploads', evidence)] if evidence else []
            return await answer_from_evidence(
                question, batches, _answer_sample, member_current=current, capture=capture
            )

        return {**asyncio.run(respond()), 'unavailable': []}

    def preview_general_chat(self, bearer, organization_id, question):
        question = normalize_question(question)
        member = self._memberships.membership(bearer, organization_id)['id']
        if self._generate_general is None:
            raise PreviewUnavailableError('General answers are temporarily unavailable.')
        try:
            answer = asyncio.run(self._generate_general(question))
        except Exception:
            raise PreviewUnavailableError('General answers are temporarily unavailable.') from None
        if self._memberships.membership(bearer, organization_id)['id'] != member:
            raise PermissionError('Organization access changed.')
        if not isinstance(answer, str) or not answer.strip() or len(answer) > 10000:
            raise PreviewUnavailableError('General answers are temporarily unavailable.')
        return {'answer': answer.strip(), 'citations': [], 'unavailable': []}

    def preview_history(self, bearer, organization_id, member, turns):
        if self._memberships.membership(bearer, organization_id)['id'] != member:
            raise PermissionError('Organization access changed.')

        def visible(references):
            try:
                for citation in references:
                    self.preview_citation(bearer, organization_id, *citation)
            except PermissionError:
                return False
            return True

        allowed = [visible(references) for references in turns]
        if self._memberships.membership(bearer, organization_id)['id'] != member:
            raise PermissionError('Organization access changed.')
        return allowed

    def preview_citation(self, bearer, organization_id, provider, source_id, version, chunk_id):
        if (
            provider == 'uploads'
            and isinstance(source_id, str)
            and re.fullmatch(r'[a-f0-9]{32}', source_id)
            and isinstance(version, str)
            and re.fullmatch(r'[a-f0-9]{32}', version)
        ):
            record = self.uploads.knowledge.read_citation(bearer, organization_id, source_id, version, chunk_id)
            return {'text': record['content']}
        if (
            self._sources is None
            or not isinstance(provider, str)
            or provider not in _PROVIDERS
            or version != _VERSION
            or type(chunk_id) is not int
            or chunk_id != 0
        ):
            raise PermissionError('Citation unavailable.')
        _, visible = self._sources.visible(bearer, organization_id, provider)
        for key, sample in visible.items():
            if source_id == _source_id(organization_id, provider, key):
                return {'text': sample.content}
        raise PermissionError('Citation unavailable.')
