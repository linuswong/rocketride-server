"""Present verifiable project evidence from one completed Find request."""

import re
from datetime import date

_DECISION = re.compile(r'\b(?:decided|agreed|approved|confirmed|chose|moved)\b|\bdecision\s*:', re.IGNORECASE)
_PLAN = re.compile(r'\b(?:plan|roadmap|schedule|milestones|runbook)\b', re.IGNORECASE)
_DRAFT = re.compile(r'\b(?:draft|proposal)\b', re.IGNORECASE)
_WORD = re.compile(r'[^\W_]{2,}')
_QUERY_WORDS = frozenset(
    'about and approved are ask based before can changed come could current date dates decide decided decision did does '
    'find for from get give has have how instead is it last latest launch link me move moved next older only '
    'our plan please project release rollout schedule see show tell the this time to was we were what when where which '
    'who why will with would you'.split()
)
_ISO_DATE = re.compile(r'\b[0-9]{4}-[0-9]{2}-[0-9]{2}\b')


def _mentioned_dates(excerpt):
    dates = set()
    for match in _ISO_DATE.findall(excerpt):
        try:
            dates.add(date.fromisoformat(match))
        except ValueError:
            continue
    return dates


def answer_from_find(result, query):
    """Point to exact excerpts without inferring which source is authoritative."""
    results = result['results']
    subject = set(_WORD.findall(query.casefold())) - _QUERY_WORDS

    def related(item):
        words = _WORD.findall(f'{item["title"]} {item["excerpt"]}'.casefold())
        return not subject or not subject.isdisjoint(words)

    decision = next(
        (
            i
            for i, item in enumerate(results)
            if item['type'] == 'message' and _DECISION.search(item['excerpt']) and related(item)
        ),
        None,
    )
    plans = [
        i
        for i, item in enumerate(results)
        if item['type'] in ('document', 'page') and _PLAN.search(item['title']) and related(item)
    ]
    plan = plans[0] if plans else None
    if decision is None:
        decision = next(
            (
                candidate
                for candidate in plans
                if not _DRAFT.search(results[candidate]['title']) and _DECISION.search(results[candidate]['excerpt'])
            ),
            None,
        )
    if decision is not None:
        excerpt = results[decision]['excerpt'].casefold()
        for candidate in plans:
            title = results[candidate]['title'].casefold()
            if len(_WORD.findall(title)) >= 2 and re.search(rf'(?<!\w){re.escape(title)}(?!\w)', excerpt):
                plan = candidate
                break
    answer = {}
    if decision is not None:
        answer['decision'] = decision
    if plan is not None:
        answer['plan'] = plan
    if decision is None and plan is None:
        answer['note'] = (
            'I found related evidence. Open the results to check the decision or plan.'
            if results
            else 'I could not find a decision or plan in the sources available to this search.'
        )
    elif decision is None:
        answer['note'] = 'I found a plan source but could not verify the decision behind it.'
    elif plan is None:
        answer['note'] = 'I found a decision but could not verify the current plan.'
    elif decision != plan:
        decision_dates = _mentioned_dates(results[decision]['excerpt'])
        plan_dates = _mentioned_dates(results[plan]['excerpt'])
        if len(decision_dates) == len(plan_dates) == 1 and decision_dates != plan_dates:
            answer['note'] = (
                'The decision and plan mention different dates. Check both sources for the latest schedule.'
            )
    return {**result, 'answer': answer}
