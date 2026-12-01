"""Load Relay's fictional corpus and stable source metadata for offline tests.

This is a fixture catalog, not an ingestion service or authorization boundary.
"""

import hashlib
import json
from pathlib import Path


def load_catalog(folder):
    """Read the declared synthetic Markdown files with bounded local paths."""
    folder = Path(folder).resolve()
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('synthetic') is not True or manifest.get('version') != 1:
        raise ValueError('Invalid synthetic catalog.')
    items = manifest.get('documents')
    if not isinstance(items, list) or not items or len(items) > 100:
        raise ValueError('Invalid synthetic catalog.')
    records, sources = {}, set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {
            'resource',
            'title',
            'source_id',
            'file',
            'classification',
            'version',
        }:
            raise ValueError('Invalid synthetic document.')
        if not all(isinstance(value, str) and value.strip() and len(value) <= 512 for value in item.values()):
            raise ValueError('Invalid synthetic document.')
        path = (folder / item['file']).resolve()
        if path.parent != folder or path.suffix.lower() != '.md':
            raise ValueError('Invalid synthetic document path.')
        if item['resource'] in records or item['source_id'] in sources:
            raise ValueError('Duplicate synthetic document.')
        raw = path.read_bytes()
        if len(raw) > 1024 * 1024:
            raise ValueError('Synthetic document is too large.')
        records[item['resource']] = {
            **item,
            'content': raw.decode('utf-8'),
            'content_sha256': hashlib.sha256(raw).hexdigest(),
        }
        sources.add(item['source_id'])
    return records
