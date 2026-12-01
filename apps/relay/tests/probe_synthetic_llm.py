"""Run an offline fictional prompt through RocketRide's local LLM node."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from rocketride import Question, RocketRideClient

from probe_synthetic_store import free_port, wait_ready


def generation_pipeline(model_port):
    return {
        'source': 'chat_1',
        'project_id': str(uuid4()),
        'version': 1,
        'components': [
            {'id': 'chat_1', 'provider': 'chat', 'config': {'mode': 'Source', 'type': 'chat'}},
            {
                'id': 'llm_1',
                'provider': 'llm_ollama',
                'config': {
                    'profile': 'custom',
                    'custom': {
                        'model': 'relay-local',
                        'serverbase': f'http://127.0.0.1:{model_port}/v1',
                        'modelTotalTokens': 2048,
                        'modelOutputTokens': 1024,
                    },
                },
                'input': [{'lane': 'questions', 'from': 'chat_1'}],
            },
            {
                'id': 'response_1',
                'provider': 'response_answers',
                'config': {'laneName': 'answers'},
                'input': [{'lane': 'answers', 'from': 'llm_1'}],
            },
        ],
    }


async def generate(engine_port, model_port):
    pipeline = generation_pipeline(model_port)
    client = RocketRideClient(uri=f'http://127.0.0.1:{engine_port}', auth='relay-synthetic-only', env={})
    token = None
    try:
        await asyncio.wait_for(client.connect(timeout=10000), 15)
        token = (await asyncio.wait_for(client.use(pipeline=pipeline, ttl=300, args=['--trace=debugOut']), 180))[
            'token'
        ]
        question = Question()
        question.addQuestion('In the fictional handbook, what is the planning budget? Answer briefly.')
        question.addContext('The fictional planning budget is 42 paper stars.')
        result = await asyncio.wait_for(client.chat(token=token, question=question), 180)
        answers = result.get('answers')
        if result.get('error') or not isinstance(answers, list) or not answers or not isinstance(answers[0], str):
            raise RuntimeError('The local LLM did not return an answer.')
        print('RocketRide local model answer:', answers[0], flush=True)
        if '42' not in answers[0] or 'star' not in answers[0].lower():
            raise RuntimeError('The local answer did not contain the expected fictional fact.')
    finally:
        if token:
            await asyncio.wait_for(client.terminate(token), 10)
        await asyncio.wait_for(client.disconnect(), 10)


def main():
    root = Path(sys.argv[1]).resolve()
    if 'relay-synthetic-runtime-' not in root.name:
        raise ValueError('A disposable Relay runtime copy is required.')
    local = Path(os.environ['LOCALAPPDATA']) / 'RelaySynthetic'
    llama = local / 'runtime/llama-cpu/llama-server.exe'
    weights = local / 'models/qwen2.5-0.5b-instruct-q4_k_m.gguf'
    engine = root / 'server/engine.exe'
    engine_port, model_port = free_port(), free_port()
    env = dict(os.environ, UV_OFFLINE='1', HF_HUB_OFFLINE='1', ROCKETRIDE_APIKEY='relay-synthetic-only')
    env.pop('ROCKETRIDE_MOCK', None)
    with (root / 'llm-probe.log').open('w', encoding='utf-8') as log:
        processes = []
        try:
            model = subprocess.Popen(
                [
                    str(llama),
                    '-m',
                    str(weights),
                    '--host',
                    '127.0.0.1',
                    '--port',
                    str(model_port),
                    '--alias',
                    'relay-local',
                    '-c',
                    '2048',
                    '-t',
                    '2',
                    '-ngl',
                    '0',
                    '-np',
                    '1',
                ],
                cwd=llama.parent,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            processes.append(model)
            wait_ready(f'http://127.0.0.1:{model_port}/health', model)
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
            asyncio.run(generate(engine_port, model_port))
        finally:
            for process in reversed(processes):
                process.terminate()
                process.wait(timeout=30)


if __name__ == '__main__':
    main()
