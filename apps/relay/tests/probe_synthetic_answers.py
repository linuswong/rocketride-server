"""Run fixed, synthetic-only scenarios using retrieved records and a local LLM."""

import asyncio
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from rocketride import Question


async def run_scenarios(client, samples, bindings, store_helpers):
    app = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(app / 'trusted'))
    from synthetic_answers import checked_extractive_answer, select_relevant_sentence
    from synthetic_candidates import map_candidates
    from synthetic_catalog import load_catalog

    from probe_synthetic_llm import generation_pipeline

    spec = importlib.util.spec_from_file_location(
        'relay_demo_authz', app.parents[1] / 'nodes/src/nodes/tool_auth0/fga/workflow.py'
    )
    workflow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workflow)
    catalog = load_catalog(app / 'data/synthetic')

    class Validator:
        def verify(self, token):
            if token not in ('manager', 'intern', 'outage'):
                raise ValueError('Unknown synthetic identity.')
            return SimpleNamespace(subject=token)

    class Fga:
        def check(self, *, subject, relation, resource):
            if subject == 'user:outage':
                raise RuntimeError('synthetic outage')
            return subject == 'user:manager' or resource != 'document:compensation'

    def authorize(subject, question, docs):
        # This demonstration uses only the highest-ranked source for each fixed question.
        mapped = map_candidates(docs[:1], bindings, catalog)
        flow = workflow.AuthorizedRetrieval(
            Validator(),
            Fga(),
            lambda _: list(mapped),
            lambda ref: mapped[ref][0],
            lambda _, items: items,
            lambda _: True,
        )
        return flow.answer(subject, question)

    try:
        authorize('outage', samples['compensation']['question'], samples['compensation']['documents'])
    except workflow.RetrievalError:
        pass
    else:
        raise RuntimeError('Synthetic FGA outage did not fail closed.')
    if authorize('intern', samples['compensation']['question'], samples['compensation']['documents']):
        raise RuntimeError('Intern received the restricted synthetic source.')

    local = Path(os.environ['LOCALAPPDATA']) / 'RelaySynthetic'
    executable = local / 'runtime/llama-cpu/llama-server.exe'
    weights = local / 'models/qwen2.5-0.5b-instruct-q4_k_m.gguf'
    port = store_helpers.free_port()
    model = subprocess.Popen(
        [
            str(executable),
            '-m',
            str(weights),
            '--host',
            '127.0.0.1',
            '--port',
            str(port),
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
        cwd=executable.parent,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    token = None
    results = []
    try:
        store_helpers.wait_ready(f'http://127.0.0.1:{port}/health', model)
        token = (
            await asyncio.wait_for(
                client.use(pipeline=generation_pipeline(port), ttl=300, args=['--trace=debugOut']), 180
            )
        )['token']
        for subject, key in (('manager', 'compensation'), ('manager', 'engineering'), ('intern', 'engineering')):
            sample = samples[key]
            records = authorize(subject, sample['question'], sample['documents'])
            if not records:
                raise RuntimeError('Synthetic authorized source was unexpectedly denied.')
            if subject == 'intern' and any(record['resource'] == 'document:compensation' for record in records):
                raise RuntimeError('Restricted content reached intern context.')
            question = Question()
            passage = select_relevant_sentence(sample['question'], records[0])
            if not passage:
                raise RuntimeError('No relevant authorized passage was found.')
            if key == 'engineering':
                question.addQuestion('Quote the supplied context exactly to answer: ' + sample['question'])
                question.addContext(passage)
            else:
                question.addQuestion(sample['question'] + ' Answer in one sentence using only the supplied context.')
                question.addContext(passage)
            response = await asyncio.wait_for(client.chat(token=token, question=question), 180)
            values = response.get('answers')
            if response.get('error') or not isinstance(values, list) or not values or not isinstance(values[0], str):
                raise RuntimeError('The synthetic model did not return an answer.')
            checked = checked_extractive_answer(values[0], [{**records[0], 'content': passage}])
            method = 'validated_model_answer'
            if not checked['citations']:
                checked = checked_extractive_answer(passage, [{**records[0], 'content': passage}])
                method = 'verified_source_excerpt'
            if not checked['citations']:
                raise RuntimeError('No authorized source excerpt could be verified.')
            if key == 'compensation' and ('42' not in checked['answer'] or 'star' not in checked['answer'].lower()):
                raise RuntimeError(
                    'The compensation answer omitted the expected fictional fact: ' + checked['answer'][:1000]
                )
            if key == 'engineering' and 'review' not in checked['answer'].lower():
                raise RuntimeError(
                    'The engineering answer omitted the expected review policy: ' + checked['answer'][:1000]
                )
            results.append({'identity': subject, 'question': sample['question'], 'method': method, **checked})
            print(f'Local model: {subject} {key} result {method} with an authorized citation', flush=True)
        results.append(
            {
                'identity': 'intern',
                'question': samples['compensation']['question'],
                'answer': 'This source is not available to this synthetic identity.',
                'citations': [],
            }
        )
        for identity in ('manager', 'intern'):
            results.append(
                {
                    'identity': identity,
                    'question': 'An unsupported question',
                    'answer': 'This fixed synthetic demonstration does not support that question.',
                    'citations': [],
                }
            )
        print('Mock FGA denial and outage stopped generation; unsupported scenario has no citation', flush=True)
        return results
    finally:
        if token:
            await asyncio.wait_for(client.terminate(token), 15)
        model.terminate()
        model.wait(timeout=30)
