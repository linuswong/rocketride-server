"""Upload only Relay's bundled fictional documents through an existing SDK client.

The caller must start and isolate the synthetic-only pipeline and store. Upload
success is not proof of vector persistence or safe re-ingestion.
"""

from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from synthetic_catalog import load_catalog


async def upload_fixture(client, token):
    """Upload the fixed corpus and return object IDs bound to fixture resources."""
    folder = Path(__file__).resolve().parents[1] / 'data' / 'synthetic'
    catalog = load_catalog(folder)
    records = list(catalog.values())
    files = [
        (
            str(folder / item['file']),
            {'name': item['file'], 'objectId': str(uuid5(NAMESPACE_URL, item['source_id']))},
            'text/markdown',
        )
        for item in records
    ]
    results = await client.send_files(files, token)
    if not isinstance(results, list) or len(results) != len(records):
        raise RuntimeError('Synthetic upload did not return all results.')
    bindings = {}
    for record, file, result in zip(records, files, results):
        if not isinstance(result, dict) or result.get('action') != 'complete' or result.get('error'):
            raise RuntimeError('Synthetic upload failed.')
        output = result.get('result')
        if not isinstance(output, dict) or output.get('error'):
            raise RuntimeError('Synthetic processing failed.')
        object_id = output.get('objectId')
        if object_id != file[1]['objectId'] or object_id in bindings:
            raise RuntimeError('Synthetic upload returned an invalid object identifier.')
        bindings[object_id] = record['resource']
    return bindings
