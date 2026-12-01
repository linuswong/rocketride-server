"""Probe a disposable runtime with optional offline synthetic embeddings.

This diagnostic expects a copy of the engine, never the shared installation.
It leaves the log in the caller's temporary directory for inspection.
"""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from rocketride import RocketRideClient


async def probe(port, pipeline, parse_fixture=False, chunk_fixtures=False, embedding_fixtures=False):
    client = RocketRideClient(
        uri=f'http://127.0.0.1:{port}',
        auth='relay-synthetic-only',
        env={'ROCKETRIDE_QDRANT_HOST': '127.0.0.1', 'ROCKETRIDE_COLLECTION_NAME': 'relay_synthetic_probe'},
    )
    token = None
    try:
        await asyncio.wait_for(client.connect(timeout=10000), 15)
        print('SDK connected', flush=True)
        try:
            result = await asyncio.wait_for(
                client.use(pipeline=pipeline, source='webhook_1', ttl=300, args=['--trace=debugOut']),
                180 if embedding_fixtures else 45,
            )
        except Exception:
            try:
                tasks = await asyncio.wait_for(client.get_tasks(), 5)
                for task in tasks:
                    print('Task state:', {key: task.get(key) for key in ('state', 'exitCode', 'completed')}, flush=True)
            except Exception:
                print('Task status unavailable', flush=True)
            raise
        token = result['token']
        print('Probe pipeline started', flush=True)
        if parse_fixture:
            fixture = Path(__file__).parents[1] / 'data/synthetic/engineering-handbook.md'
            result = await asyncio.wait_for(
                client.send(token, fixture.read_bytes(), objinfo={'name': fixture.name}, mimetype='text/markdown'), 60
            )
            if result.get('error') or 'peer review' not in json.dumps(result).lower():
                raise RuntimeError('Parsed fixture content was not returned by the pipeline.')
            print('Synthetic engineering document parsed and returned', flush=True)
        if chunk_fixtures:
            folder = Path(__file__).parents[1] / 'data/synthetic'
            manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
            total = 0
            for document in manifest['documents']:
                path = folder / document['file']
                object_id = str(uuid5(NAMESPACE_URL, document['source_id']))
                result = await asyncio.wait_for(
                    client.send(
                        token,
                        path.read_bytes(),
                        objinfo={'name': path.name, 'objectId': object_id},
                        mimetype='text/markdown',
                    ),
                    180 if embedding_fixtures else 60,
                )
                docs = result.get('documents')
                if result.get('error') or not isinstance(docs, list) or not docs:
                    raise RuntimeError('No synthetic document chunks were returned.')
                if any(item.get('metadata', {}).get('objectId') != object_id for item in docs):
                    raise RuntimeError('A chunk did not retain its supplied object ID.')
                if embedding_fixtures and any(len(item.get('embedding') or []) != 384 for item in docs):
                    raise RuntimeError('The embedding node did not return 384-dimensional vectors.')
                total += len(docs)
            print(f'Synthetic documents: {len(manifest["documents"])}; chunks: {total}; object IDs matched', flush=True)
            if embedding_fixtures:
                print('All chunks have model-generated 384-dimensional embeddings', flush=True)
    finally:
        if token:
            await asyncio.wait_for(client.terminate(token), 10)
        await asyncio.wait_for(client.disconnect(), 10)


def main():
    runtime = Path(sys.argv[1]).resolve()
    exe = runtime / 'server' / 'engine.exe'
    if not exe.is_file() or 'relay-synthetic-runtime-' not in runtime.name:
        raise ValueError('A disposable Relay runtime copy is required.')
    pipe = json.loads((Path(__file__).parents[1] / 'pipelines/synthetic-ingest.pipe').read_text(encoding='utf-8'))
    if '--baseline' in sys.argv[2:]:
        pipe['components'] = [item for item in pipe['components'] if item['provider'] == 'webhook']
        print('Probing a webhook-only baseline', flush=True)
    parse_fixture = '--parse' in sys.argv[2:]
    embedding_fixtures = '--embeddings' in sys.argv[2:]
    chunk_fixtures = '--chunks' in sys.argv[2:] or embedding_fixtures
    if parse_fixture:
        pipe['components'] = [item for item in pipe['components'] if item['provider'] in ('webhook', 'parse')]
        pipe['components'].append(
            {
                'id': 'response_1',
                'provider': 'response_text',
                'config': {},
                'input': [{'lane': 'text', 'from': 'parse_1'}],
            }
        )
        print('Probing synthetic document parsing', flush=True)
    if chunk_fixtures:
        providers = {'webhook', 'parse', 'preprocessor_langchain'}
        if embedding_fixtures:
            providers.add('embedding_transformer')
        pipe['components'] = [item for item in pipe['components'] if item['provider'] in providers]
        if embedding_fixtures:
            model = Path(os.environ['LOCALAPPDATA']) / 'RelaySynthetic/models/all-MiniLM-L6-v2'
            for component in pipe['components']:
                if component['provider'] == 'embedding_transformer':
                    component['config'] = {'profile': 'custom', 'custom': {'model': str(model)}}
        pipe['components'].append(
            {
                'id': 'response_1',
                'provider': 'response_documents',
                'config': {'laneName': 'documents'},
                'input': [{'lane': 'documents', 'from': 'embedding_1' if embedding_fixtures else 'preprocessor_1'}],
            }
        )
        print('Probing synthetic document chunking', flush=True)
    # The startup probe must not connect to an existing local Qdrant instance.
    with socket.socket() as unavailable:
        unavailable.bind(('127.0.0.1', 0))
        unused_port = unavailable.getsockname()[1]
    for component in pipe['components']:
        if component['provider'] == 'qdrant':
            component['config']['local']['port'] = unused_port
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    env = dict(os.environ, ROCKETRIDE_APIKEY='relay-synthetic-only', UV_OFFLINE='1', HF_HUB_OFFLINE='1')
    env.pop('ROCKETRIDE_MOCK', None)
    with (runtime / 'engine.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen(
            [
                str(exe),
                '--autoterm',
                'ai/eaas.py',
                '--host=127.0.0.1',
                f'--port={port}',
                '--base_port=45000',
                '--trace=debugOut',
            ],
            cwd=exe.parent,
            env=env,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(240):
                if process.poll() is not None:
                    raise RuntimeError('Engine exited before listening; inspect engine.log.')
                try:
                    with opener.open(f'http://127.0.0.1:{port}/version', timeout=0.5) as response:
                        if response.status != 200:
                            raise RuntimeError('Unexpected engine readiness response.')
                        break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.5)
            else:
                raise TimeoutError('Engine did not listen; inspect engine.log.')
            print('Engine listening', flush=True)
            asyncio.run(probe(port, pipe, parse_fixture, chunk_fixtures, embedding_fixtures))
        finally:
            process.terminate()
            process.wait(timeout=30)


if __name__ == '__main__':
    main()
