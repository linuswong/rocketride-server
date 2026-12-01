"""Exercise the native Qdrant node with synthetic vectors, not a real embedding model.

Use only with the disposable runtime and verified local Qdrant binary prepared
for this fixture. This is not a full ingestion or authorization test.
"""

import asyncio
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from uuid import NAMESPACE_URL, uuid4, uuid5

from rocketride import Question, RocketRideClient


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def http(url, body=None):
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type': 'application/json'},
        method='GET' if body is None else 'POST',
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=2) as response:
        return json.load(response)


def wait_ready(url, process):
    for _ in range(240):
        if process.poll() is not None:
            raise RuntimeError('Local test process exited before readiness.')
        try:
            http(url)
            return
        except (OSError, urllib.error.URLError):
            time.sleep(0.5)
    raise TimeoutError('Local test process did not become ready.')


def verify_mock_authorization(points, expected):
    """Apply the existing trusted helper to real synthetic store records."""
    app = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(app / 'trusted'))
    from citations import citations_for
    from synthetic_candidates import map_candidates
    from synthetic_catalog import load_catalog

    workflow_path = app.parents[1] / 'nodes/src/nodes/tool_auth0/fga/workflow.py'
    spec = importlib.util.spec_from_file_location('relay_test_authz', workflow_path)
    workflow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workflow)
    docs = [{'page_content': point['payload']['content'], 'metadata': point['payload']['meta']} for point in points]
    mapped = map_candidates(docs, expected, load_catalog(app / 'data/synthetic'))

    class Validator:
        def verify(self, token):
            return SimpleNamespace(subject=token)

    class Fga:
        def check(self, *, subject, relation, resource):
            if subject == 'user:outage':
                raise RuntimeError('synthetic authorization outage')
            return subject == 'user:manager' or resource != 'document:compensation'

    model_calls = []

    def model(question, records):
        model_calls.append(records)
        refs = [{'resource': item['resource'], 'chunk_id': item['chunk_id']} for item in records]
        return citations_for(records, refs)

    flow = workflow.AuthorizedRetrieval(
        Validator(), Fga(), lambda _: list(mapped), lambda resource: mapped[resource][0], model, lambda _: True
    )
    if len(flow.answer('manager', 'fixture question')) != 3 or len(flow.answer('intern', 'fixture question')) != 2:
        raise RuntimeError('Unexpected mocked authorization result.')
    if any(record['resource'] == 'document:compensation' for record in model_calls[-1]):
        raise RuntimeError('Restricted fixture reached intern model context.')
    before = len(model_calls)
    try:
        flow.answer('outage', 'fixture question')
    except workflow.RetrievalError:
        pass
    else:
        raise RuntimeError('Mock FGA outage did not fail closed.')
    if len(model_calls) != before:
        raise RuntimeError('Model callback ran during mock FGA outage.')
    print('Stored candidates: mocked manager/intern filtering and outage checks passed', flush=True)


async def run(engine_port, store_port, collection, use_model=False):
    folder = Path(__file__).parents[1] / 'data/synthetic'
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    pipeline = {
        'source': 'webhook_1',
        'project_id': str(uuid4()),
        'version': 1,
        'components': [
            {'id': 'webhook_1', 'provider': 'webhook', 'config': {'mode': 'Source', 'type': 'webhook'}},
            {
                'id': 'qdrant_1',
                'provider': 'qdrant',
                'config': {
                    'profile': 'local',
                    'local': {'host': '127.0.0.1', 'port': store_port, 'collection': collection},
                },
                'input': [{'lane': 'documents', 'from': 'webhook_1'}],
            },
        ],
    }
    if use_model:
        pipeline = json.loads((folder.parents[1] / 'pipelines/synthetic-ingest.pipe').read_text(encoding='utf-8'))
        for component in pipeline['components']:
            if component['provider'] == 'embedding_transformer':
                model = Path(os.environ['LOCALAPPDATA']) / 'RelaySynthetic/models/all-MiniLM-L6-v2'
                component['config'] = {'profile': 'custom', 'custom': {'model': str(model)}}
            if component['provider'] == 'qdrant':
                component['config'] = {
                    'profile': 'local',
                    'local': {'host': '127.0.0.1', 'port': store_port, 'collection': collection},
                }
    client = RocketRideClient(uri=f'http://127.0.0.1:{engine_port}', auth='relay-synthetic-only', env={})
    token = None
    try:
        await asyncio.wait_for(client.connect(timeout=10000), 15)
        token = (await asyncio.wait_for(client.use(pipeline=pipeline, ttl=900, args=['--trace=debugOut']), 600))[
            'token'
        ]
        print('Native Qdrant task started', flush=True)
        expected = {}
        fixture_docs = []
        for index, record in enumerate(manifest['documents']):
            object_id = str(uuid5(NAMESPACE_URL, record['source_id']))
            expected[object_id] = record['resource']
            # Orthogonal fixture vectors exercise storage only; they are not generated embeddings.
            vector = [1.0 if dimension == index else 0.0 for dimension in range(len(manifest['documents']))]
            doc = {
                'page_content': (folder / record['file']).read_text(encoding='utf-8'),
                'embedding': vector,
                'embedding_model': 'relay-synthetic-fixture',
                'metadata': {'objectId': object_id, 'chunkId': 0, 'nodeId': 'relay-fixture', 'parent': record['file']},
            }
            fixture_docs.append((record, object_id, doc))
        url = f'http://127.0.0.1:{store_port}/collections/{collection}/points/scroll'
        for attempt in (1, 2):
            for record, object_id, doc in fixture_docs:
                result = await asyncio.wait_for(
                    client.send(
                        token,
                        (folder / record['file']).read_bytes() if use_model else json.dumps([doc]),
                        objinfo={'name': record['file'], 'objectId': object_id},
                        mimetype='text/markdown' if use_model else 'lane/documents',
                    ),
                    180 if use_model else 60,
                )
                if result.get('error'):
                    raise RuntimeError('The native store rejected a fixture document.')
            points = http(url, {'limit': 100, 'with_payload': True, 'with_vector': use_model})['result']['points']
            stored = [p for p in points if p.get('payload', {}).get('meta', {}).get('objectId') in expected]
            ids = [p['payload']['meta']['objectId'] for p in stored]
            if set(ids) != set(expected) or len(ids) != len(expected):
                raise RuntimeError('Stored object IDs do not match the synthetic fixtures or contain duplicates.')
            if any(p['payload']['meta'].get('chunkId') != 0 for p in stored):
                raise RuntimeError('Stored fixture chunk metadata did not match.')
            if use_model and any(len(p.get('vector') or []) != 384 for p in stored):
                raise RuntimeError('Stored fixture embeddings did not have the expected dimensions.')
            print(f'Native Qdrant write {attempt}: {len(stored)} fixture chunks; no duplicates', flush=True)
        if not use_model:
            query_url = f'http://127.0.0.1:{store_port}/collections/{collection}/points/query'
            query = http(query_url, {'query': [1.0, 0.0, 0.0], 'limit': 1, 'with_payload': True})
            if query['result']['points'][0]['payload']['meta']['objectId'] != fixture_docs[0][1]:
                raise RuntimeError('Fixture vector lookup returned an unexpected object.')
            print('Controlled vector lookup returned the expected object', flush=True)
        by_id = {object_id: record for record, object_id, _ in fixture_docs}
        payload_url = f'http://127.0.0.1:{store_port}/collections/{collection}/points/payload?wait=true'
        for point in stored:
            record = by_id[point['payload']['meta']['objectId']]
            http(
                payload_url,
                {
                    'points': [point['id']],
                    'key': 'meta',
                    'payload': {
                        'resource': record['resource'],
                        'source_id': record['source_id'],
                        'version': record['version'],
                    },
                },
            )
        points = http(url, {'limit': 100, 'with_payload': True})['result']['points']
        stored = [p for p in points if p.get('payload', {}).get('meta', {}).get('objectId') in expected]
        for point in stored:
            meta = point['payload']['meta']
            record = by_id[meta['objectId']]
            if any(meta.get(key) != record[key] for key in ('resource', 'source_id', 'version')):
                raise RuntimeError('Stored source metadata did not match the fixture manifest.')
        print('Stored fixture source and version metadata matched the manifest', flush=True)
        verify_mock_authorization(stored, expected)
        if use_model:
            await asyncio.wait_for(client.terminate(token), 20)
            token = None
            candidates = json.loads(
                (folder.parents[1] / 'pipelines/synthetic-candidates.pipe').read_text(encoding='utf-8')
            )
            for component in candidates['components']:
                if component['provider'] == 'embedding_transformer':
                    model = Path(os.environ['LOCALAPPDATA']) / 'RelaySynthetic/models/all-MiniLM-L6-v2'
                    component['config'] = {'profile': 'custom', 'custom': {'model': str(model)}}
                if component['provider'] == 'qdrant':
                    component['config'] = {
                        'profile': 'local',
                        'local': {'host': '127.0.0.1', 'port': store_port, 'collection': collection},
                    }
            token = (await asyncio.wait_for(client.use(pipeline=candidates, ttl=900, args=['--trace=debugOut']), 600))[
                'token'
            ]
            samples = {}
            for key, text, expected_resource in (
                ('compensation', 'What is the fictional compensation planning budget?', 'document:compensation'),
                (
                    'engineering',
                    'What does the engineering handbook say about peer review?',
                    'document:engineering-handbook',
                ),
            ):
                question = Question()
                question.addQuestion(text)
                result = await asyncio.wait_for(client.chat(token=token, question=question), 180)
                docs = result.get('documents') or []
                if result.get('error') or not docs:
                    raise RuntimeError('Native candidate retrieval returned no documents.')
                top_object = docs[0].get('metadata', {}).get('objectId')
                if expected.get(top_object) != expected_resource:
                    raise RuntimeError('Native candidate retrieval did not rank the expected source first.')
                print(f'Native query retrieval ranked {expected_resource} first', flush=True)
                samples[key] = {'question': text, 'documents': docs}
            if '--answers' in sys.argv[2:]:
                await asyncio.wait_for(client.terminate(token), 20)
                token = None
                import probe_synthetic_store as store_helpers
                from probe_synthetic_answers import run_scenarios

                results = await run_scenarios(client, samples, expected, store_helpers)
                if '--write-replay' in sys.argv[2:]:
                    target = folder.parents[2] / 'relay-ui/src/synthetic-results.json'
                    target.write_text(
                        json.dumps({'version': 1, 'scenarios': results}, indent=2) + '\n', encoding='utf-8'
                    )
                    print('Recorded synthetic results for Relay UI', flush=True)
    finally:
        if token:
            await asyncio.wait_for(client.terminate(token), 10)
        await asyncio.wait_for(client.disconnect(), 10)


def main():
    root = Path(sys.argv[1]).resolve()
    if 'relay-synthetic-runtime-' not in root.name:
        raise ValueError('A disposable Relay runtime copy is required.')
    engine, qdrant = root / 'server/engine.exe', root / 'qdrant/qdrant.exe'
    engine_port, store_port = free_port(), free_port()
    collection = 'rs_' + uuid4().hex[:8]
    env = dict(os.environ, UV_OFFLINE='1', HF_HUB_OFFLINE='1', ROCKETRIDE_APIKEY='relay-synthetic-only')
    env.pop('ROCKETRIDE_MOCK', None)
    storage = Path(tempfile.mkdtemp(prefix='relay-q-'))
    store_env = dict(
        env,
        QDRANT__SERVICE__HOST='127.0.0.1',
        QDRANT__SERVICE__HTTP_PORT=str(store_port),
        QDRANT__SERVICE__GRPC_PORT='0',
        QDRANT__STORAGE__STORAGE_PATH=str(storage / 'data'),
        QDRANT__STORAGE__SNAPSHOTS_PATH=str(storage / 'snapshots'),
    )
    with (root / 'store-probe.log').open('w', encoding='utf-8') as log:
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
            wait_ready(f'http://127.0.0.1:{store_port}/collections', store)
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
            wait_ready(f'http://127.0.0.1:{engine_port}/version', server)
            asyncio.run(run(engine_port, store_port, collection, '--model' in sys.argv[2:]))
        finally:
            for process in reversed(processes):
                process.terminate()
                process.wait(timeout=30)


if __name__ == '__main__':
    main()
