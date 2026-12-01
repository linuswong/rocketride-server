"""Continue a verified synthetic collection with offline query vectors and local generation."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from rocketride import RocketRideClient

import probe_synthetic_store as helpers
from probe_synthetic_answers import run_scenarios


async def run(root, engine_port, store_port, collection):
    app = Path(__file__).resolve().parents[1]
    manifest = json.loads((app / 'data/synthetic/manifest.json').read_text(encoding='utf-8'))
    bindings = {str(uuid5(NAMESPACE_URL, item['source_id'])): item['resource'] for item in manifest['documents']}
    rows = helpers.http(
        f'http://127.0.0.1:{store_port}/collections/{collection}/points/scroll', {'limit': 100, 'with_payload': True}
    )['result']['points']
    fixture = [row for row in rows if row.get('payload', {}).get('meta', {}).get('objectId') in bindings]
    if len(fixture) != len(bindings) or len(rows) != len(bindings) + 1:
        raise RuntimeError('The isolated store does not contain exactly the expected fictional documents.')
    for row in fixture:
        meta = row['payload']['meta']
        if meta.get('resource') != bindings[meta['objectId']]:
            raise RuntimeError('Synthetic resource metadata is missing or inconsistent.')
    vectors = json.loads((root / 'query-vectors.json').read_text(encoding='utf-8'))
    scenarios = (
        ('compensation', 'What is the fictional compensation planning budget?', 'document:compensation'),
        ('engineering', 'What does the engineering handbook say about peer review?', 'document:engineering-handbook'),
    )
    samples = {}
    for vector, (key, question, expected) in zip(vectors, scenarios):
        result = helpers.http(
            f'http://127.0.0.1:{store_port}/collections/{collection}/points/query',
            {'query': vector, 'limit': 3, 'with_payload': True},
        )
        points = result['result']['points']
        docs = [
            {'page_content': point['payload']['content'], 'metadata': point['payload']['meta'], 'score': point['score']}
            for point in points
            if point.get('payload', {}).get('meta', {}).get('objectId') in bindings
        ]
        if not docs or bindings[docs[0]['metadata']['objectId']] != expected:
            raise RuntimeError('The expected synthetic source was not the top vector result.')
        samples[key] = {'question': question, 'documents': docs}
        print(f'Offline semantic query ranked {expected} first', flush=True)
    client = RocketRideClient(uri=f'http://127.0.0.1:{engine_port}', auth='relay-synthetic-only', env={})
    try:
        await asyncio.wait_for(client.connect(timeout=10000), 15)
        results = await run_scenarios(client, samples, bindings, helpers)
        target = app.parent / 'relay-ui/src/synthetic-results.json'
        target.write_text(json.dumps({'version': 1, 'scenarios': results}, indent=2) + '\n', encoding='utf-8')
        print('Recorded synthetic scenario results for Relay UI', flush=True)
    finally:
        await asyncio.wait_for(client.disconnect(), 10)


def main():
    root, storage = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if (
        'relay-synthetic-runtime-' not in root.name
        or not storage.name.startswith('relay-q-')
        or storage.parent != Path(tempfile.gettempdir()).resolve()
    ):
        raise ValueError('Only disposable Relay runtime and store directories are permitted.')
    collections = list((storage / 'data/collections').iterdir())
    if len(collections) != 1 or not collections[0].name.startswith('rs_'):
        raise ValueError('Expected one isolated synthetic collection.')
    collection = collections[0].name
    engine, qdrant = root / 'server/engine.exe', root / 'qdrant/qdrant.exe'
    engine_port, store_port = helpers.free_port(), helpers.free_port()
    env = dict(os.environ, UV_OFFLINE='1', HF_HUB_OFFLINE='1', ROCKETRIDE_APIKEY='relay-synthetic-only')
    env.pop('ROCKETRIDE_MOCK', None)
    store_env = dict(
        env,
        QDRANT__SERVICE__HOST='127.0.0.1',
        QDRANT__SERVICE__HTTP_PORT=str(store_port),
        QDRANT__SERVICE__GRPC_PORT='0',
        QDRANT__STORAGE__STORAGE_PATH=str(storage / 'data'),
        QDRANT__STORAGE__SNAPSHOTS_PATH=str(storage / 'snapshots'),
    )
    with (root / 'resume-probe.log').open('w', encoding='utf-8') as log:
        processes = []
        try:
            store = subprocess.Popen(
                [str(qdrant)],
                cwd=qdrant.parent,
                env=store_env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            processes.append(store)
            helpers.wait_ready(f'http://127.0.0.1:{store_port}/collections', store)
            server = subprocess.Popen(
                [
                    str(engine),
                    '--autoterm',
                    'ai/eaas.py',
                    '--host=127.0.0.1',
                    f'--port={engine_port}',
                    '--base_port=45000',
                    '--trace=debugOut',
                ],
                cwd=engine.parent,
                env=env,
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            processes.append(server)
            helpers.wait_ready(f'http://127.0.0.1:{engine_port}/version', server)
            asyncio.run(run(root, engine_port, store_port, collection))
        finally:
            for process in reversed(processes):
                process.terminate()
                process.wait(timeout=30)


if __name__ == '__main__':
    main()
