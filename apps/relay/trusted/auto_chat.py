"""Run bounded model-directed searches over a server-owned source allowlist."""

import asyncio
import re

from knowledge_answer import ACCESS_CHANGED, evidence_dependencies, evidence_records, normalize_question
from synthetic_answers import checked_answer

_PROVIDERS = r'(?P<provider>slack|(?:google )?(?:drive|docs)|notion|(?:admin )?uploads?|uploaded (?:files|documents))'
_SEARCH = r'(?:check|search|look (?:in|at|through)|use|read)'
_NAMED = re.compile(
    rf'^\s*(?:please\s+)?{_SEARCH}\s+(?:in\s+)?{_PROVIDERS}\b'
    r'|\b(?:in|from|check|search)\s+#[a-z0-9_-]+',
    re.I,
)
_COMMAND_START = r'(?:^|[.!?]\s+|\n)\s*(?:please\s+)?'
_ONLY = re.compile(
    rf'{_COMMAND_START}(?:only\s+(?:{_SEARCH}\s+)?|{_SEARCH}\s+(?:in\s+)?only\s+){_PROVIDERS}\b'
    rf'|{_COMMAND_START}(?:{_SEARCH}\s+(?:in\s+)?)?{_PROVIDERS.replace("provider", "trailing")}\s+only\b',
    re.I,
)
_MAX_SEARCHES = 2
_FALLBACK = 'I found too little in the sources I checked to answer. Is there a project or topic I should focus on?'


def _provider(name):
    if name is None or name.casefold() == 'slack':
        return 'slack'
    if name.casefold() == 'notion':
        return 'notion'
    return 'uploads' if 'upload' in name.casefold() else 'drive'


async def auto_answer(question, sources, generate, member_current, *, save=None):
    """Use the model for intent and relevance, and validate every source call here."""
    question = normalize_question(question)
    limit = _ONLY.search(question)
    named = _NAMED.search(question)
    first = (
        _provider(limit['provider'] or limit['trailing']) if limit else _provider(named['provider']) if named else None
    )
    if limit:
        sources = {key: value for key, value in sources.items() if key == first}
    batches, searched, unavailable = [], [], []

    def changed():
        return {'answer': ACCESS_CHANGED, 'citations': [], 'unavailable': []}

    if first is not None and first not in sources:
        if not member_current():
            return changed()
        result = {'answer': _FALLBACK, 'citations': [], 'unavailable': [first], 'searched': []}
        if save is not None:
            save(result, [])
        return result

    async def access_current():
        if not member_current() or not all(evidence.relay_current() for _, evidence in batches):
            return False
        checks = [evidence.provider_current() for _, evidence in batches if evidence.provider_current is not None]
        return (
            all(decision is True for decision in await asyncio.gather(*checks))
            and member_current()
            and all(evidence.relay_current() for _, evidence in batches)
        )

    for round_number in range(_MAX_SEARCHES + 1):
        if not await access_current():
            return changed()
        records = evidence_records(batches)
        remaining = [provider for provider in sources if provider not in searched]
        if round_number == _MAX_SEARCHES:
            remaining = []
        preferred = first if round_number == 0 else None
        if preferred in remaining:
            remaining = [preferred]
        response = await generate(question, remaining, records, searched, unavailable, preferred)
        if isinstance(response, str):
            if preferred in remaining:
                raise ValueError('Auto chat skipped an explicitly requested search.')
            if not await access_current():
                return changed()
            if not response.strip() or len(response) > 10_000:
                raise ValueError('Invalid Auto chat answer.')
            if records:
                answer = checked_answer(response, records)
                if not answer['citations']:
                    answer['answer'] = _FALLBACK
            else:
                answer = {'answer': _FALLBACK if searched else response.strip(), 'citations': []}
            result = {**answer, 'unavailable': unavailable, 'searched': searched}
            if save is not None:
                save(result, evidence_dependencies(batches))
            return result
        if (
            not isinstance(response, dict)
            or set(response) != {'sources', 'query'}
            or not isinstance(targets := response['sources'], list)
            or not 1 <= len(targets) <= len(remaining)
            or not all(isinstance(provider, str) and provider in remaining for provider in targets)
            or len(set(targets)) != len(targets)
        ):
            raise ValueError('Invalid Auto chat search request.')
        if not member_current():
            return changed()
        query = normalize_question(response['query'])

        async def retrieve(provider):
            try:
                return await sources[provider](query), False
            except Exception:
                # Provider errors can include credentials or restricted metadata.
                return None, True

        results = await asyncio.gather(*(retrieve(provider) for provider in targets))
        for provider, (evidence, failed) in zip(targets, results, strict=True):
            searched.append(provider)
            if failed:
                unavailable.append(provider)
            if evidence is not None:
                batches.append((provider, evidence))

    raise ValueError('Auto chat did not return an answer.')
