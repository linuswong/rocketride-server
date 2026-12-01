"""Build citations only from records already authorized by the trusted caller.

This module does not establish identity, permission freshness or an engine
boundary. Never pass raw vector search results to it as authorized records.
"""

PROVIDER_LABELS = {'uploads': 'Admin upload', 'drive': 'Google Drive', 'slack': 'Slack', 'notion': 'Notion'}


class CitationError(ValueError):
    """A citation cannot be matched to an authorized record."""


def citations_for(authorized_records, references):
    """Resolve model-selected resource/chunk IDs to bounded source metadata."""
    if not isinstance(authorized_records, list) or not isinstance(references, list):
        raise CitationError('Invalid citation data.')
    available = {}
    for number, record in enumerate(authorized_records, 1):
        if not isinstance(record, dict):
            raise CitationError('Invalid citation data.')
        resource, chunk = record.get('resource'), record.get('chunk_id')
        title, source, version = record.get('title'), record.get('source_id'), record.get('version')
        if (
            not all(
                isinstance(value, str) and value.strip() and len(value) <= 512
                for value in (resource, title, source, version)
            )
            or type(chunk) is not int
            or chunk < 0
            or (resource, chunk) in available
        ):
            raise CitationError('Invalid citation data.')
        citation = {'title': title, 'source_id': source, 'version': version, 'chunk_id': chunk}
        if 'provider' in record:
            provider = record['provider']
            if not isinstance(provider, str) or provider not in PROVIDER_LABELS:
                raise CitationError('Invalid citation provider.')
            citation['provider'] = provider
            citation['number'] = number
        available[(resource, chunk)] = citation
    result, seen = [], set()
    for reference in references:
        if not isinstance(reference, dict) or set(reference) != {'resource', 'chunk_id'}:
            raise CitationError('Invalid citation reference.')
        resource, chunk = reference['resource'], reference['chunk_id']
        if not isinstance(resource, str) or type(chunk) is not int:
            raise CitationError('Invalid citation reference.')
        key = (resource, chunk)
        if key not in available:
            raise CitationError('Citation is not available.')
        if key not in seen:
            result.append(available[key])
            seen.add(key)
    return result
