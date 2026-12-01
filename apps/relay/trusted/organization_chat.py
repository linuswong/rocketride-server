"""One request-local answer across the organization sources available to a member."""

import asyncio

from authorization import AuthorizationUnavailable
from knowledge_answer import ACCESS_CHANGED, answer_from_evidence, normalize_question

_EXCERPTS_PER_SOURCE = 3


class OrganizationChat:
    """Compose trusted source adapters and a private, tool-free model callback."""

    def __init__(self, memberships, uploads, drive, slack, notion, generate):
        self._memberships = memberships
        self._uploads, self._drive, self._slack, self._notion = uploads, drive, slack, notion
        self._generate = generate

    async def answer(self, bearer, organization_id, question, *, account_token=None):
        question = normalize_question(question)
        member_id = self._memberships.membership(bearer, organization_id)['id']

        def member_current():
            return self._memberships.membership(bearer, organization_id)['id'] == member_id

        async def retrieve(provider, service, *identity):
            try:
                evidence = await service.retrieve(*identity, organization_id, question, limit=_EXCERPTS_PER_SOURCE)
                return provider, evidence, False
            except PermissionError:
                raise
            except Exception:
                # Provider and embedding failures can contain credentials or source metadata.
                return provider, None, True

        results = await asyncio.gather(
            retrieve('uploads', self._uploads, bearer),
            retrieve('drive', self._drive, bearer, account_token),
            retrieve('slack', self._slack, bearer, account_token),
            retrieve('notion', self._notion, bearer),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException):
                raise result
        if not member_current():
            return {'answer': ACCESS_CHANGED, 'citations': [], 'unavailable': []}
        batches = [(provider, evidence) for provider, evidence, _ in results if evidence is not None]
        unavailable = [provider for provider, _, failed in results if failed]
        try:
            answer = await answer_from_evidence(question, batches, self._generate, member_current=member_current)
        except AuthorizationUnavailable:
            answer = {'answer': ACCESS_CHANGED, 'citations': []}
        return {**answer, 'unavailable': unavailable}
