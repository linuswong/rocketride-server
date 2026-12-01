"""Summarize authorized Slack excerpts and suggest small, cited follow-ups."""

import re

from chunk_retrieval import rank_chunks
from synthetic_answers import checked_answer, select_relevant_sentence

_TASK_REQUEST = re.compile(
    r"\b(?:next steps?|action items?|to-?dos?|what(?:['’]s| is) (?:a |the )?task(?: (?:i|we) (?:can|could|should) do)?"
    r'|tasks? (?:i|we) (?:can|could|should) do|what (?:should|can|could) (?:i|we) (?:do|help with)|how can i help'
    r'|(?:a|any) (?:pending |open )?tasks? (?:for me|to pick up))\b',
    re.I,
)
_MISSING = re.compile(
    r"^([\w][\w &'’/()\-,]{1,80}?) (?:is|are|remain|remains) (?:still )?"
    r'(?:the (?:last|only|remaining) )?(?:missing|incomplete|unfinished|outstanding)\b',
    re.I,
)
_OPEN = re.compile(r'^(?:we (?:still )?need to|someone needs to|remaining work\s*:)\s*(.+)', re.I)
_OWNED = re.compile(
    r"^([A-Z][a-z'-]{1,25}(?: [A-Z][a-z'-]{1,25})?) is "
    r'((?:checking|reviewing|investigating|testing|updating|preparing|working on) .+)'
)
_ADDED = re.compile(r'^I (?:put|added|uploaded|included|placed) (.{1,150}?) (?:in|into|to) (.{1,120})\.$')
_FIRST_PERSON = re.compile(r"^(?:I|we)(?:['’]|\s)", re.I)


def _sentences(content):
    # Keep decimal values and discard bare Slack list numbers at section breaks.
    content = re.sub(r'(?m)^\s*\d+\.\s+|(?<=[.!?])\s+\d+\.\s*$', '', content)
    content = re.sub(r'(?<!\w)\*([^*\n]+)\*(?!\w)', r'\1', content)
    content = re.sub(r'\[(\d+)\]', r'［\1］', ' '.join(content.split()))
    return [part for part in re.split(r'(?<=[.!?])\s+', content) if len(part) > 4]


def _reported(sentence):
    added = _ADDED.fullmatch(sentence)
    if added:
        location = added[2]
        return f'{location[0].upper()}{location[1:]} now includes {added[1]}.'
    if _FIRST_PERSON.match(sentence):
        return f'A Slack update says “{sentence}”'
    return sentence


def _follow_up(sentences):
    """Prefer a missing deliverable or explicit open work to someone's in-progress task."""
    owned = None
    for index, sentence in enumerate(sentences):
        missing = _MISSING.match(sentence)
        if missing:
            item = re.sub(r'^The\b', 'the', missing[1])
            context = ' '.join(_reported(part) for part in sentences[max(0, index - 1) : index + 1])
            return 0, context, f'Check whether {item} is still open, then offer to complete it.'
        open_work = _OPEN.match(sentence)
        if open_work and len(open_work[1]) <= 180:
            work = open_work[1].rstrip('.!?')
            return 0, _reported(sentence), f'Confirm this is still unassigned, then {work}.'
        owner = _OWNED.match(sentence)
        if owner and owned is None:
            work = owner[2].split(' and will ', 1)[0].rstrip('.!?')
            if len(work) <= 160:
                owned = (1, sentence, f'Ask {owner[1]} if you can help by {work}.')
    return owned


def slack_brief(question, records, *, overview=False, limit=3):
    """Build a concise answer and optionally attach proposed actions with the same citations."""
    wants_tasks = bool(_TASK_REQUEST.search(question))
    if wants_tasks:
        topic = _TASK_REQUEST.sub('', question)
        relevant = rank_chunks(topic, records, limit=12)
        candidates = [
            (work, record)
            for record in relevant or records
            if (work := _follow_up(_sentences(record['content']))) is not None
        ]
        candidates.sort(key=lambda item: item[0][0])
        ranked = [record for _, record in candidates] or relevant or records
    else:
        ranked = rank_chunks(question, records, limit=limit, recent=overview)

    selected, seen = [], set()
    for record in ranked:
        if record['source_id'] not in seen:
            selected.append(record)
            seen.add(record['source_id'])
            if len(selected) == limit:
                break
    if not selected:
        return {'answer': 'No matching messages were found in the Slack history Relay could check.', 'citations': []}

    facts, actions = [], []
    for number, record in enumerate(selected, 1):
        sentences = _sentences(record['content'])
        follow_up = _follow_up(sentences) if wants_tasks or overview else None
        content = ' '.join(sentences)
        if follow_up:
            _, summary, action = follow_up
            if len(actions) < 2 and action not in {item.rsplit(' [', 1)[0] for item in actions}:
                actions.append(f'{action} [{number}]')
        else:
            summary = select_relevant_sentence(question, {**record, 'content': content}) if not overview else ''
            summary = _reported(summary) if summary else ' '.join(_reported(part) for part in sentences[:2])
            summary = summary or _reported(record['content'])
        brief = summary[:380].rstrip()
        if len(summary) > len(brief):
            brief += '…'
        safe = re.sub(r'\[(\d+)\]', r'［\1］', brief)
        facts.append(f'{safe} [{number}]')

    answer = '\n\n'.join(facts)
    if wants_tasks and not actions:
        answer = 'I didn’t find a clear task to pick up. Here’s what the messages say.\n\n' + answer
    result = checked_answer('\n'.join([answer, *actions]), selected)
    return {**result, 'answer': answer, 'proposed_actions': actions}
