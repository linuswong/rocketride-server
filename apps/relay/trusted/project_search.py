"""Rank authorized project evidence without storing it or calling a model."""

import asyncio
import re
from dataclasses import dataclass
from datetime import date

from knowledge_answer import normalize_question, source_timestamp

SOURCE_TYPES = {'slack': 'message', 'drive': 'document', 'notion': 'page'}
FIND_SOURCE_LIMIT = 12
_RESULT_LIMIT = 20
_EXCERPT_LIMIT = 420
_DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
_STOP_WORDS = frozenset(
    'a an and are as at be by can did do does for from get had has have how i in is it me of on or our please '
    'show tell that the this to was were what when where which who why will with would you'.split()
)
_LINKS = {
    'slack': re.compile(r'https://app\.slack\.com/archives/[CG][A-Z0-9]{1,31}/p[0-9]{14,21}'),
    'drive': re.compile(r'https://drive\.google\.com/open\?id=[A-Za-z0-9_-]{1,150}'),
    'notion': re.compile(r'https://www\.notion\.so/[0-9a-f]{32}'),
}


@dataclass(frozen=True)
class FindRequest:
    organization_id: str
    query: str
    providers: tuple[str, ...]
    start_date: str | None
    end_date: str | None

    @classmethod
    def parse(cls, data):
        required = {'action', 'organization_id', 'query'}
        optional = {'source', 'from', 'to', 'type'}
        if (
            not isinstance(data, dict)
            or not required <= data.keys() <= required | optional
            or data['action'] not in ('find', 'ask_project')
        ):
            raise ValueError('Invalid project search request.')
        organization = data['organization_id']
        if not isinstance(organization, str) or not 1 <= len(organization) <= 128:
            raise ValueError('Invalid project search organization.')
        query = normalize_question(data['query'])
        source, kind = data.get('source'), data.get('type')
        if 'source' in data and (not isinstance(source, str) or source not in SOURCE_TYPES):
            raise ValueError('Invalid project search source.')
        if 'type' in data and kind not in SOURCE_TYPES.values():
            raise ValueError('Invalid project search result type.')
        start_date = _date_filter(data['from']) if 'from' in data else None
        end_date = _date_filter(data['to']) if 'to' in data else None
        if start_date and end_date and start_date > end_date:
            raise ValueError('Invalid project search date range.')
        providers = tuple(
            provider
            for provider, source_kind in SOURCE_TYPES.items()
            if source in (None, provider) and kind in (None, source_kind)
        )
        return cls(organization, query, providers, start_date, end_date)


def _date_filter(value):
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        raise ValueError('Invalid project search date.')
    return date.fromisoformat(value).isoformat()


def _updated_at(value):
    if isinstance(value, str) and _DATE.fullmatch(value):
        value += 'T00:00:00Z'
    current = source_timestamp(value)
    return current.replace('+00:00', 'Z') if current else None


def _words(value):
    return re.findall(r'[^\W_]+', value.casefold())


def _candidate(provider, record, request, rank):
    if not isinstance(record, dict):
        return None
    source, version = record.get('source_id'), record.get('version')
    title, content = record.get('title'), record.get('content')
    if not all(isinstance(value, str) and value.strip() for value in (source, version, title, content)):
        return None
    sample = record.get('sample') is True and source.startswith('synthetic:')
    if len(source) > 220 or len(version) > 512 or (not sample and not _LINKS[provider].fullmatch(source)):
        return None
    updated = _updated_at(record.get('updated_at'))
    if request.start_date and (not updated or updated[:10] < request.start_date):
        return None
    if request.end_date and (not updated or updated[:10] > request.end_date):
        return None

    query_words, title_words = _words(request.query), _words(title)
    terms = set(query_words) - _STOP_WORDS
    title_matches, body_matches = terms.intersection(title_words), terms.intersection(_words(content))
    if not title_matches and not body_matches:
        return None
    phrase, title_phrase = ' '.join(query_words), ' '.join(title_words)
    score = (
        phrase == title_phrase,
        f' {phrase} ' in f' {title_phrase} ',
        len(title_matches) * 3 + len(body_matches),
        len(title_matches),
        updated or '',
        -rank,
    )
    snippet = ' '.join(content.split())
    if len(snippet) > _EXCERPT_LIMIT:
        hits = re.search(r'\b(?:' + '|'.join(map(re.escape, sorted(terms))) + r')\b', snippet, re.IGNORECASE)
        start = max(0, hits.start() - 60) if hits else 0
        snippet = ('…' if start else '') + snippet[start : start + _EXCERPT_LIMIT - 2].strip() + '…'
    result = {
        'source': provider,
        'type': SOURCE_TYPES[provider],
        'title': ' '.join(title.split())[:220],
        'excerpt': snippet,
        'url': None if sample else source,
    }
    if sample:
        result['sample'] = True
    if updated is not None:
        result['updated_at'] = updated
    return score, source, result


async def find_project_sources(request, sources, member_current):
    """Retrieve only selected sources and release current authorized results."""

    async def retrieve(provider):
        try:
            return provider, await sources[provider](request.query), False
        except Exception:
            # Provider failures may include credentials and restricted resource metadata.
            return provider, None, True

    async def recheck(provider, evidence, failed):
        if evidence is None:
            return provider, None, failed
        try:
            if evidence.relay_current() is not True:
                return provider, None, True
            if evidence.provider_current is None:
                current = all(isinstance(record, dict) and record.get('sample') is True for record in evidence.records)
            else:
                current = await evidence.provider_current()
            if current is True:
                return provider, evidence, False
        except Exception:
            pass
        return provider, None, True

    selected = tuple(provider for provider in request.providers if provider in sources)
    _require_member(member_current)
    batches = await asyncio.gather(*(retrieve(provider) for provider in selected))
    _require_member(member_current)
    batches = await asyncio.gather(*(recheck(*batch) for batch in batches))

    candidates, unavailable = [], []
    for provider, evidence, failed in batches:
        if evidence is not None:
            try:
                if evidence.relay_current() is True:
                    batch_candidates = [
                        candidate
                        for rank, record in enumerate(evidence.records[:FIND_SOURCE_LIMIT])
                        if (candidate := _candidate(provider, record, request, rank)) is not None
                    ]
                    candidates.extend(batch_candidates)
                    continue
            except Exception:
                pass  # A stale or malformed evidence batch is unavailable.
            failed = True
        if failed:
            unavailable.append(provider)

    _require_member(member_current)
    unique = {}
    for _, source, result in sorted(candidates, key=lambda item: item[0], reverse=True):
        unique.setdefault((result['source'], source), result)
        if len(unique) == _RESULT_LIMIT:
            break
    return {'results': list(unique.values()), 'unavailable': unavailable}


def _require_member(member_current):
    if member_current() is not True:
        raise PermissionError('Organization access changed during the search.')
