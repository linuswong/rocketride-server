"""Map isolated synthetic RocketRide candidates to the fixture catalog.

Object bindings must come from the current isolated ingestion run. This helper
does not authenticate users, verify stored content, or authorize access.
"""


def map_candidates(documents, object_resources, catalog):
    """Resolve native document metadata; fail closed on ambiguous candidates."""
    if not isinstance(documents, list) or not isinstance(object_resources, dict) or not isinstance(catalog, dict):
        raise ValueError('Invalid synthetic candidates.')
    if not all(
        isinstance(key, str) and key and isinstance(value, str) and value for key, value in object_resources.items()
    ):
        raise ValueError('Invalid synthetic object bindings.')
    if len(set(object_resources.values())) != len(object_resources):
        raise ValueError('Ambiguous synthetic object bindings.')
    groups = {}
    seen = set()
    for document in documents:
        if not isinstance(document, dict) or not isinstance(document.get('metadata'), dict):
            raise ValueError('Missing candidate metadata.')
        meta = document['metadata']
        object_id, chunk_id = meta.get('objectId'), meta.get('chunkId')
        if not isinstance(object_id, str) or not object_id or type(chunk_id) is not int or chunk_id < 0:
            raise ValueError('Invalid candidate metadata.')
        resource = object_resources.get(object_id)
        source = catalog.get(resource)
        deleted = meta.get('isDeleted')
        if (
            not isinstance(source, dict)
            or source.get('resource') != resource
            or (deleted is not None and deleted is not False)
        ):
            raise ValueError('Unknown or deleted synthetic candidate.')
        content = document.get('page_content')
        if not isinstance(content, str) or not content.strip():
            raise ValueError('Invalid candidate content.')
        key = (resource, chunk_id)
        if key in seen:
            raise ValueError('Duplicate synthetic chunk.')
        seen.add(key)
        groups.setdefault(resource, []).append(
            {
                'resource': resource,
                'chunk_id': chunk_id,
                'content': content,
                'title': source['title'],
                'source_id': source['source_id'],
                'version': source['version'],
            }
        )
    return groups
