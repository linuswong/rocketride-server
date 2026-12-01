"""Combine request-local evidence and verify it before releasing an answer."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from synthetic_answers import checked_answer

ACCESS_CHANGED = 'Source access changed. Ask the question again.'
NO_ANSWER = 'I could not find an answer in the available sources.'


@dataclass(frozen=True)
class Evidence:
    """Excerpts and checks owned by one source and valid only for this request."""

    records: list[dict] = field(repr=False)
    relay_current: Callable[[], bool] = field(repr=False)
    provider_current: Callable[[], Awaitable[bool]] | None = field(default=None, repr=False)


def normalize_question(question):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200:
        raise ValueError('Invalid question.')
    return question.strip()


def source_timestamp(value):
    """Normalize a provider-supplied timestamp without guessing its timezone."""
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return parsed.astimezone(timezone.utc).isoformat() if parsed.tzinfo else None
    except (OverflowError, ValueError):
        return None


async def answer_from_evidence(question, batches, generate, *, no_answer=NO_ANSWER, member_current=None, capture=None):
    """Generate once and recheck all model inputs, including uncited excerpts."""
    if not batches:
        if capture is not None:
            capture([])
        return {'answer': no_answer, 'citations': []}

    def access_current():
        return (member_current is None or member_current() is True) and all(
            evidence.relay_current() is True for _, evidence in batches
        )

    def changed():
        return {'answer': ACCESS_CHANGED, 'citations': []}

    if not access_current():
        return changed()
    records = evidence_records(batches)
    answer = checked_answer(await generate(question, records), records)
    if not access_current():
        return changed()
    if answer['citations']:
        checks = [evidence.provider_current() for _, evidence in batches if evidence.provider_current is not None]
        if checks:
            current = await asyncio.gather(*checks)
            if not all(decision is True for decision in current) or not access_current():
                return changed()
    if capture is not None:
        capture(evidence_dependencies(batches))
    return answer


def evidence_records(batches):
    """Label checked evidence and keep citation IDs distinct across providers."""
    return [
        {**record, 'provider': provider, 'resource': f'{provider}/{record["resource"]}'} if provider else record
        for provider, evidence in batches
        for record in evidence.records
    ]


def evidence_dependencies(batches):
    """Capture every model-input source without storing excerpts in metadata.

    Only trusted retrieval records may be passed here. Refuse to save an
    answer if any record cannot be revalidated later.
    """
    dependencies = []
    for record in evidence_records(batches):
        provider, source, version, chunk = (record.get(key) for key in ('provider', 'source_id', 'version', 'chunk_id'))
        if (
            provider not in ('uploads', 'slack', 'drive', 'notion')
            or not isinstance(source, str)
            or not source
            or not isinstance(version, str)
            or not version
            or type(chunk) is not int
            or chunk < 0
        ):
            raise ValueError('Model input cannot be saved without source identity and version.')
        dependency = [provider, source, version, 0 if provider == 'slack' else chunk]
        if dependency not in dependencies:
            dependencies.append(dependency)
    return dependencies
