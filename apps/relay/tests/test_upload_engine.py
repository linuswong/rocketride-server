"""Run the scoped RAG adapters through a disposable engine and loopback model fixture."""

import asyncio
import json
import os
import subprocess
import threading
from functools import partial
from hashlib import sha1, sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from rocketride import RocketRideClient

from knowledge_answer import ACCESS_CHANGED, Evidence
from organization_chat import OrganizationChat
from probe_synthetic_llm import generation_pipeline
from probe_synthetic_store import free_port, wait_ready
from rocketride_uploads import RocketRideUpload, embed_question, generate_answer, query_pipeline, upload_pipeline
from test_memberships import relay as relay
from upload_rag import NO_ANSWER, UploadKnowledge

ROOT = Path(__file__).resolve().parents[3]
MODEL = 'text-embedding-3-small'
PROVIDER = 'embedding_openai'
ENGINE_KEY = 'relay-upload-test-only'
ENCODING_URL = 'https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken'
ENCODING_HASH = '223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7'


@pytest.fixture
def disposable_engine():
    value = os.environ.get('RELAY_TEST_ENGINE')
    if value is None:
        pytest.skip('requires an explicitly selected disposable Relay test runtime')
    engine = Path(value).resolve()
    if (
        engine.name.lower() != 'engine.exe'
        or engine.parent.name != 'server'
        or engine.parent.parent.parent != (ROOT / 'build').resolve()
        or not engine.is_file()
        or (engine.parent / '.env').exists()
    ):
        pytest.fail('Select an existing disposable build runtime without an .env file.')
    tokenizer_dir = os.environ.get('TIKTOKEN_CACHE_DIR')
    cache_key = sha1(ENCODING_URL.encode(), usedforsecurity=False).hexdigest()
    encoding = Path(tokenizer_dir) / cache_key if tokenizer_dir else None
    if encoding is None or not encoding.is_file() or sha256(encoding.read_bytes()).hexdigest() != ENCODING_HASH:
        pytest.fail('The local tokenizer fixture cache is required.')
    return engine


@pytest.fixture
def model_server(disposable_engine):
    import tiktoken

    tokenizer = tiktoken.get_encoding('cl100k_base')
    chat_requests, embedding_requests = [], []

    class Model(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):  # noqa: N802
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= 65536:
                self.send_error(400)
                return
            body = json.loads(self.rfile.read(size))
            if self.path == '/v1/embeddings':
                values = body['input']
                # The OpenAI client can send text or pretokenized text.
                if isinstance(values, str) or (values and isinstance(values[0], int)):
                    values = [values]
                data = []
                for index, item in enumerate(values):
                    text = tokenizer.decode(item) if isinstance(item, list) else item
                    embedding_requests.append(text)
                    if 'launch' in text.casefold():
                        vector = [1.0, 0.0, 0.0]
                    elif 'handbook' in text.casefold():
                        vector = [0.0, 1.0, 0.0]
                    else:
                        vector = [0.0, 0.0, 1.0]
                    data.append({'object': 'embedding', 'index': index, 'embedding': vector})
                self.send_json(
                    {'object': 'list', 'model': MODEL, 'data': data, 'usage': {'prompt_tokens': 1, 'total_tokens': 1}}
                )
                return
            if self.path != '/v1/chat/completions':
                self.send_error(404)
                return
            prompt = json.dumps(body['messages'])
            chat_requests.append(prompt)
            answer = (
                'The launch marker is violet [1].' if 'VIOLET' in prompt else 'The handbook lists safety goggles [1].'
            )
            if 'VIOLET' in prompt and 'SYNTHETIC DRIVE DATE' in prompt:
                answer = 'The launch marker is violet [1] and the Drive date is Friday [2].'
            response = {'id': 'synthetic-answer', 'created': 1, 'model': 'relay-local'}
            if body.get('stream'):
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                for delta, reason in (({'role': 'assistant', 'content': answer}, None), ({}, 'stop')):
                    chunk = {
                        **response,
                        'object': 'chat.completion.chunk',
                        'choices': [
                            {'index': 0, 'delta': delta, 'finish_reason': reason},
                        ],
                    }
                    self.wfile.write(('data: ' + json.dumps(chunk) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n')
            else:
                self.send_json(
                    {
                        **response,
                        'object': 'chat.completion',
                        'choices': [
                            {'index': 0, 'message': {'role': 'assistant', 'content': answer}, 'finish_reason': 'stop'},
                        ],
                        'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2},
                    }
                )

        def send_json(self, value):
            raw = json.dumps(value).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    with ThreadingHTTPServer(('127.0.0.1', 0), Model) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port, chat_requests, embedding_requests
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.fixture
def engine_port(disposable_engine, model_server, tmp_path):
    model_port, _, _ = model_server
    port = free_port()
    inactive = free_port()
    blocked_proxy = f'http://127.0.0.1:{inactive}'
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith(
            ('ROCKETRIDE_', 'RR_', 'OPENAI_', 'AUTH0_', 'GOOGLE_', 'SLACK_', 'NOTION_', 'AWS_')
        )
        and not key.upper().endswith('_PROXY')
    }
    env.update(
        ROCKETRIDE_APIKEY=ENGINE_KEY,
        UV_OFFLINE='1',
        HF_HUB_OFFLINE='1',
        RR_SUBPROCESS_ENV='OPENAI_API_BASE',
        OPENAI_API_BASE=f'http://127.0.0.1:{model_port}/v1',
        OPENAI_API_KEY=ENGINE_KEY,
        HTTP_PROXY=blocked_proxy,
        HTTPS_PROXY=blocked_proxy,
        NO_PROXY='127.0.0.1,localhost',
    )
    with (tmp_path / 'engine.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen(
            [
                str(disposable_engine),
                '--autoterm',
                'ai/eaas.py',
                '--host=127.0.0.1',
                f'--port={port}',
                '--base_port=46300',
            ],
            cwd=disposable_engine.parent,
            env=env,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        try:
            wait_ready(f'http://127.0.0.1:{port}/version', process)
            yield port
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=30)
            process.stdin.close()


@pytest.mark.asyncio
async def test_packaged_engine_upload_embed_and_answer(engine_port, model_server, relay, tmp_path):
    model_port, prompts, embeddings = model_server
    config = {'profile': MODEL, MODEL: {'apikey': ENGINE_KEY}}
    pipelines = (
        upload_pipeline(config, embedding_provider=PROVIDER),
        query_pipeline(config, embedding_provider=PROVIDER),
        generation_pipeline(model_port),
    )
    client = RocketRideClient(uri=f'http://127.0.0.1:{engine_port}', auth=ENGINE_KEY, env={})
    tokens = []
    await asyncio.wait_for(client.connect(timeout=10000), 15)
    try:
        for pipeline in pipelines:
            validation = await asyncio.wait_for(client.validate(pipeline), 25)
            assert not validation['errors'], validation['errors']
            tokens.append((await asyncio.wait_for(client.use(pipeline=pipeline, ttl=600), 150))['token'])
        owner, member = relay.token('owner'), relay.token('member')
        org = relay.store.create_organization(owner, 'Synthetic Acme')['id']
        project = relay.store.create_project(owner, org, 'Launch')['id']
        invite = relay.store.invite(owner, org, 'member@example.test', project_ids=[project])
        member_id = relay.store.accept_invitation(member, invite['code'])['member_id']
        fga = Mock()
        fga.check.return_value = True
        service = UploadKnowledge(
            tmp_path / 'upload-index.sqlite',
            relay.store,
            fga,
            RocketRideUpload(client, tokens[0]),
            partial(embed_question, client, tokens[1]),
            partial(generate_answer, client, tokens[2]),
            model=MODEL,
            dimensions=3,
        )
        handbook = await asyncio.wait_for(
            service.upload(
                owner,
                org,
                file_name='handbook.md',
                data=b'# Handbook\nThe handbook lists safety goggles.\n',
                mime_type='text/markdown',
            ),
            60,
        )
        launch = await asyncio.wait_for(
            service.upload(
                owner,
                org,
                file_name='launch.md',
                data=b'# Launch\nThe launch marker is VIOLET.\n',
                mime_type='text/markdown',
                project_id=project,
            ),
            60,
        )
        answer = await asyncio.wait_for(service.answer(member, org, 'What is the launch marker?'), 60)
        assert answer['answer'] == 'The launch marker is violet [1].'
        assert [item['source_id'] for item in answer['citations']] == [launch['id']]
        assert 'VIOLET' in prompts[0] and 'goggles' not in prompts[0]
        assert any('VIOLET' in text for text in embeddings)
        assert any('What is the launch marker?' in text for text in embeddings)

        fga.check.side_effect = lambda **check: check['resource'] != 'document:' + launch['id']
        denied = await asyncio.wait_for(service.answer(member, org, 'What is the launch marker?'), 60)
        assert denied == {'answer': NO_ANSWER, 'citations': []}
        assert len(prompts) == 1
        fga.check.side_effect = None

        relay.store.set_project_member(owner, org, project, member_id, present=False)
        followup = await asyncio.wait_for(service.answer(member, org, 'Repeat the launch marker.'), 60)
        assert followup == {'answer': NO_ANSWER, 'citations': []}
        assert len(prompts) == 1
        with pytest.raises(PermissionError, match='Citation unavailable'):
            service.read_citation(member, org, launch['id'], launch['version'], 0)
        unrestricted = await asyncio.wait_for(service.answer(member, org, 'What is in the handbook?'), 60)
        assert [item['source_id'] for item in unrestricted['citations']] == [handbook['id']]
        assert 'goggles' in prompts[1] and 'VIOLET' not in prompts[1]

        relay.store.set_project_member(owner, org, project, member_id, present=True)
        provider_check = AsyncMock(side_effect=[True, False])
        drive = Mock(
            retrieve=AsyncMock(
                return_value=Evidence(
                    [
                        {
                            'resource': 'fixture-drive',
                            'chunk_id': 0,
                            'title': 'Synthetic Drive calendar',
                            'source_id': 'https://drive.google.com/open?id=Fixture',
                            'version': 'fixture',
                            'content': 'SYNTHETIC DRIVE DATE is Friday.',
                        }
                    ],
                    lambda: True,
                    provider_check,
                )
            )
        )
        empty = Mock(retrieve=AsyncMock(return_value=None))
        chat = OrganizationChat(relay.store, service, drive, empty, empty, partial(generate_answer, client, tokens[2]))
        ask = 'What are the launch marker and date?'
        combined = await asyncio.wait_for(chat.answer(member, org, ask), 60)
        assert [item['provider'] for item in combined['citations']] == ['uploads', 'drive']
        assert 'VIOLET' in prompts[2] and 'SYNTHETIC DRIVE DATE' in prompts[2]
        changed = await asyncio.wait_for(chat.answer(member, org, ask), 60)
        assert changed == {'answer': ACCESS_CHANGED, 'citations': [], 'unavailable': []}
    finally:
        try:
            for token in reversed(tokens):
                await asyncio.wait_for(client.terminate(token), 20)
        finally:
            await asyncio.wait_for(client.disconnect(), 10)
