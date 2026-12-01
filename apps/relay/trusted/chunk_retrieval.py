"""Rank bounded, already authorized text chunks without sending them to a model."""

import math
import re
import textwrap
from collections import Counter

_STOP = frozenset(
    'about after and are can channel chat could does for from get going happened has how into is just me on please '
    'latest recent recently relay said slack so tell the their this those today up was were what whats when where which '
    'who will with would you'.split()
)


def channel_name(question):
    """Recognize explicit channel names and common Slack search phrases."""
    explicit = re.search(r'(?<![\w/#])#([a-z0-9_-]{1,80})', question, flags=re.IGNORECASE)
    if explicit:
        return explicit[1].lower()
    expected = re.search(
        r'\b([a-z0-9_-]{2,80})\s+(?:channel|slack\s+(?:channel|messages?|updates?))\b', question, flags=re.IGNORECASE
    )
    if expected and expected[1].lower() not in _STOP | {'a', 'any', 'my', 'our', 'that', 'your'}:
        return expected[1].lower()
    return None


def chunks(text, *, width=1100):
    return textwrap.wrap(text, width=width, expand_tabs=False, replace_whitespace=False)


def _terms(text):
    return Counter(re.findall(r'[a-z0-9]+(?:[-_][a-z0-9]+)*', text.lower()))


def rank_chunks(question, records, *, limit, recent=False):
    """Search a request-local sparse vector index. Input is in newest-first order."""
    # An overview of a named channel can return its recent messages even if
    # none contains the generic words in the question.
    if recent:
        seen = set()
        ranked = []
        for record in records:
            if record['source_id'] not in seen:
                seen.add(record['source_id'])
                ranked.append(record)
                if len(ranked) == limit:
                    return ranked
        return ranked

    query = _terms(question)
    for term in _STOP | {channel_name(question)}:
        query.pop(term, None)
    if not query:
        return []

    index = [_terms(record['content']) for record in records]
    occurrences = Counter(term for vector in index for term in query.keys() & vector.keys())
    weights = {term: 1 + math.log((len(index) + 1) / (count + 1)) for term, count in occurrences.items()}
    ranked = []
    for vector, record in zip(index, records, strict=True):
        shared = query.keys() & vector.keys()
        if shared:
            similarity = sum(weights[term] * query[term] * vector[term] for term in shared)
            similarity /= math.sqrt(sum(count * count for count in vector.values()))
            ranked.append((similarity, record))
    return [record for _, record in sorted(ranked, key=lambda item: item[0], reverse=True)[:limit]]
