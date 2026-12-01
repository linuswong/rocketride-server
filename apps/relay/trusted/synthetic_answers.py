"""Numbered context, citation validation, and synthetic answer fixtures.

The caller must obtain records through the existing trusted authorization
boundary before invoking this module.
"""

import re
from itertools import combinations

from citations import PROVIDER_LABELS, citations_for


_REFERENCE = re.compile(r'\[(\d+)\]')
_QUESTION_STOP = {'what', 'does', 'the', 'handbook', 'say', 'about', 'this', 'that', 'with', 'from'}


def select_relevant_sentence(question, record):
    """Choose a small passage from an already authorized synthetic chunk."""
    if not isinstance(question, str) or not isinstance(record, dict) or not isinstance(record.get('content'), str):
        raise ValueError('Invalid synthetic context.')
    terms = {word for word in re.findall(r'\w+', question.casefold()) if len(word) >= 4 and word not in _QUESTION_STOP}
    parts = [part.strip() for part in re.split(r'(?<=[.!?])\s+|\n+', record['content']) if part.strip()]
    ranked = [(len(terms.intersection(re.findall(r'\w+', part.casefold()))), part) for part in parts]
    score, passage = max(ranked, key=lambda item: (item[0], len(item[1])), default=(0, ''))
    return passage if score else ''


def source_context(authorized_records):
    """Build numbered context from records already checked by the caller."""
    if not isinstance(authorized_records, list) or len(authorized_records) > 20:
        raise ValueError('Invalid authorized context.')
    parts = []
    for index, item in enumerate(authorized_records, 1):
        if not isinstance(item, dict) or not isinstance(item.get('content'), str) or not item['content'].strip():
            raise ValueError('Invalid authorized context.')
        label = PROVIDER_LABELS[item['provider']] + '\n' if 'provider' in item else ''
        parts.append(f'[{index}] {label}{item["content"]}')
    return '\n\n'.join(parts)


def checked_answer(text, authorized_records):
    """Return only citations that resolve to records in the authorized context."""
    if not isinstance(text, str) or not text.strip() or len(text) > 10000:
        raise ValueError('Invalid model answer.')
    matches = _REFERENCE.findall(text)
    if not matches:
        return {'answer': 'I could not find an answer in the available sources.', 'citations': []}
    references = []
    for match in matches:
        index = int(match)
        if index < 1 or index > len(authorized_records):
            raise ValueError('Model cited an unavailable source.')
        item = authorized_records[index - 1]
        references.append({'resource': item['resource'], 'chunk_id': item['chunk_id']})
    return {'answer': text.strip(), 'citations': citations_for(authorized_records, references)}


def checked_extractive_answer(text, authorized_records):
    """Cite only text found in an authorized chunk, allowing source-title words.

    This intentionally conservative fixture rejects paraphrases and cannot
    establish the truth of a source; it prevents invented source references.
    """
    if not isinstance(text, str) or not text.strip() or len(text) > 10000:
        raise ValueError('Invalid model answer.')
    plain = _REFERENCE.sub('', text).strip()

    def normalized(value):
        return ' '.join(re.findall(r'\w+', value.casefold()))

    needle = normalized(plain)
    if len(needle) < 8:
        return {'answer': 'I could not find an answer in the available sources.', 'citations': []}
    for item in authorized_records:
        source = normalized(item['content'])
        words = needle.split()
        title_words = set(normalized(item['title']).split()) - {'no', 'not', 'never'}
        title_positions = [i for i, word in enumerate(words) if word in title_words and not word.isdigit()][:8]
        variants = [needle]
        for count in (1, 2):
            for positions in combinations(title_positions, count):
                variants.append(' '.join(word for i, word in enumerate(words) if i not in positions))
        if any(len(variant) >= 8 and variant in source for variant in variants):
            reference = {'resource': item['resource'], 'chunk_id': item['chunk_id']}
            return {'answer': plain + ' [1]', 'citations': citations_for(authorized_records, [reference])}
        for sentence in re.split(r'(?<=[.!?])\s+|\n+', item['content']):
            passage = sentence.strip()
            match = normalized(passage)
            if len(match) >= 25 and match in needle:
                reference = {'resource': item['resource'], 'chunk_id': item['chunk_id']}
                return {'answer': passage + ' [1]', 'citations': citations_for(authorized_records, [reference])}
    return {'answer': 'I could not find an answer in the available sources.', 'citations': []}
