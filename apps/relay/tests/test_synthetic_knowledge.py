"""Synthetic provider and identity fixtures; not a deployed authorization test."""

import importlib.util
import json
import shutil
import subprocess
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import NAMESPACE_URL, uuid5

import pytest


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


retrieval = load('synthetic_retrieval', REPO / 'nodes/src/nodes/tool_auth0/fga/workflow.py')
citations = load('synthetic_citations', ROOT / 'trusted/citations.py')
catalog = load('synthetic_catalog', ROOT / 'trusted/synthetic_catalog.py')
candidate_mapping = load('synthetic_candidates', ROOT / 'trusted/synthetic_candidates.py')
ingest = load('synthetic_ingest', ROOT / 'trusted/synthetic_ingest.py')
answers = load('synthetic_answers', ROOT / 'trusted/synthetic_answers.py')


@pytest.fixture
def corpus():
    folder = ROOT / 'data/synthetic'
    return {key: {**value, 'chunk_id': 0} for key, value in catalog.load_catalog(folder).items()}


def test_metadata_and_pipelines_are_separate_from_model(corpus):
    assert set(corpus) == {'document:employee-handbook', 'document:engineering-handbook', 'document:compensation'}
    assert len({value['source_id'] for value in corpus.values()}) == 3
    assert all(len(value['content_sha256']) == 64 for value in corpus.values())
    for name in ('synthetic-ingest.pipe', 'synthetic-candidates.pipe'):
        pipeline = json.loads((ROOT / 'pipelines' / name).read_text(encoding='utf-8'))
        providers = {item['provider'] for item in pipeline['components']}
        assert 'embedding_transformer' in providers and 'qdrant' in providers
        assert not any(provider.startswith(('llm_', 'agent_')) for provider in providers)


def test_catalog_rejects_duplicate_ids_and_paths_outside_fixture(tmp_path):
    record = {
        'resource': 'document:one',
        'title': 'One',
        'source_id': 'synthetic:one',
        'file': 'one.md',
        'classification': 'company',
        'version': '1',
    }
    (tmp_path / 'one.md').write_text('fictional', encoding='utf-8')
    manifest = {'version': 1, 'synthetic': True, 'documents': [record, record]}
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError):
        catalog.load_catalog(tmp_path)
    manifest['documents'] = [{**record, 'file': '../outside.md'}]
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError):
        catalog.load_catalog(tmp_path)


def test_candidate_object_mapping_rejects_unmapped_or_ambiguous_records(corpus):
    resource = 'document:engineering-handbook'
    doc = {'page_content': 'Fictional chunk', 'metadata': {'objectId': 'run-object', 'chunkId': 0}}
    mapped = candidate_mapping.map_candidates([doc], {'run-object': resource}, corpus)
    assert mapped[resource][0]['source_id'] == corpus[resource]['source_id']
    assert mapped[resource][0]['chunk_id'] == 0
    with pytest.raises(ValueError):
        candidate_mapping.map_candidates([doc], {}, corpus)
    with pytest.raises(ValueError):
        candidate_mapping.map_candidates([doc, doc], {'run-object': resource}, corpus)
    with pytest.raises(ValueError):
        candidate_mapping.map_candidates([doc], {'run-object': resource, 'other': resource}, corpus)
    with pytest.raises(ValueError):
        candidate_mapping.map_candidates(
            [{**doc, 'metadata': {**doc['metadata'], 'isDeleted': True}}], {'run-object': resource}, corpus
        )


def test_upload_binds_only_successful_native_object_results():
    source_ids = ['synthetic:employee-handbook', 'synthetic:engineering-handbook', 'synthetic:compensation']
    results = [
        {'action': 'complete', 'result': {'objectId': str(uuid5(NAMESPACE_URL, source_id))}} for source_id in source_ids
    ]
    client = SimpleNamespace(send_files=AsyncMock(return_value=results))
    bindings = asyncio.run(ingest.upload_fixture(client, 'synthetic-token'))
    assert len(bindings) == 3
    assert set(bindings.values()) == {
        'document:employee-handbook',
        'document:engineering-handbook',
        'document:compensation',
    }
    paths = client.send_files.call_args.args[0]
    assert len(paths) == 3 and all(Path(item[0]).parent == ROOT / 'data/synthetic' for item in paths)
    results[1]['result']['error'] = 'processing failed'
    with pytest.raises(RuntimeError):
        asyncio.run(ingest.upload_fixture(client, 'synthetic-token'))
    del results[1]['result']['error']
    results[1]['result']['objectId'] = 'unexpected'
    with pytest.raises(RuntimeError):
        asyncio.run(ingest.upload_fixture(client, 'synthetic-token'))


def test_mapped_native_candidates_are_filtered_before_model(corpus):
    bindings = {'object-eng': 'document:engineering-handbook', 'object-pay': 'document:compensation'}
    documents = [
        {'page_content': corpus[resource]['content'], 'metadata': {'objectId': object_id, 'chunkId': 0}}
        for object_id, resource in bindings.items()
    ]
    mapped = candidate_mapping.map_candidates(documents, bindings, corpus)
    validator, fga, model = Mock(), Mock(), Mock()
    validator.verify.return_value = SimpleNamespace(subject='intern')
    fga.check.side_effect = lambda **kw: kw['resource'] == 'document:engineering-handbook'
    workflow = retrieval.AuthorizedRetrieval(
        validator, fga, lambda _: list(mapped), mapped.__getitem__, model, lambda _: True
    )
    workflow.answer('synthetic', 'What is the compensation policy?')
    model_records = model.call_args.args[1]
    assert len(model_records) == 1
    assert model_records[0][0]['resource'] == 'document:engineering-handbook'
    assert 'paper stars' not in str(model_records)


def test_generated_citations_resolve_only_authorized_sources(corpus):
    records = [corpus['document:engineering-handbook']]
    assert '[1]' in answers.source_context(records)
    answer = answers.checked_answer('A peer review is required. [1]', records)
    assert answer['citations'][0]['source_id'] == 'synthetic:engineering-handbook'
    assert answers.checked_answer('A claim with no source.', records)['citations'] == []
    with pytest.raises(ValueError):
        answers.checked_answer('An invented citation. [2]', records)
    extracted = answers.checked_extractive_answer('Engineers request one peer review before merging a change.', records)
    assert extracted['citations'][0]['source_id'] == 'synthetic:engineering-handbook'
    wrapped = answers.checked_extractive_answer(
        'The relevant sentence is: Engineers request one peer review before merging a change.', records
    )
    assert wrapped['answer'] == 'Engineers request one peer review before merging a change. [1]'
    assert not answers.checked_extractive_answer('Engineers get unlimited vacation.', records)['citations']
    passage = answers.select_relevant_sentence('What does the engineering handbook say about peer review?', records[0])
    assert 'one peer review' in passage and 'incident' not in passage.lower()
    compensation = [corpus['document:compensation']]
    supported = answers.checked_extractive_answer(
        'The fictional compensation planning budget is 42 paper stars.', compensation
    )
    assert supported['citations'][0]['source_id'] == 'synthetic:compensation'
    assert not answers.checked_extractive_answer(
        'The fictional compensation planning budget is not 42 paper stars.', compensation
    )['citations']


def test_pipeline_lanes_match_node_service_definitions():
    if not shutil.which('node'):
        pytest.skip('Node.js is required to parse service definitions')
    paths = {
        'webhook': 'nodes/src/nodes/webhook/services.webhook.json',
        'chat': 'nodes/src/nodes/webhook/services.chat.json',
        'parse': 'nodes/src/nodes/parse/services.json',
        'preprocessor_langchain': 'nodes/src/nodes/preprocessor_langchain/services.json',
        'embedding_transformer': 'nodes/src/nodes/embedding_transformer/services.json',
        'qdrant': 'nodes/src/nodes/store_qdrant/services.json',
        'response_documents': 'nodes/src/nodes/response/services.documents.json',
    }
    script = "const f=require('./scripts/lib/fs');process.stdout.write(JSON.stringify(process.argv.slice(1).map(f.readJsonSync)))"
    result = subprocess.run(['node', '-e', script, *paths.values()], cwd=REPO, capture_output=True, text=True)
    if result.returncode and 'Cannot find module' in result.stderr:
        pytest.skip('JSONC parser dependencies are unavailable')
    assert result.returncode == 0, result.stderr
    services = dict(zip(paths, json.loads(result.stdout)))
    for name in ('synthetic-ingest.pipe', 'synthetic-candidates.pipe'):
        components = json.loads((ROOT / 'pipelines' / name).read_text(encoding='utf-8'))['components']
        by_id = {component['id']: component for component in components}
        for component in components:
            lanes = services[component['provider']]['lanes']
            for edge in component.get('input', []):
                assert edge['lane'] in lanes
                previous = services[by_id[edge['from']]['provider']]['lanes']
                assert any(edge['lane'] in output for output in previous.values())


@pytest.mark.parametrize(
    'subject,expected',
    [
        ('intern', {'document:employee-handbook', 'document:engineering-handbook'}),
        ('manager', {'document:employee-handbook', 'document:engineering-handbook', 'document:compensation'}),
    ],
)
def test_only_authorized_documents_and_citations_reach_synthetic_model(corpus, subject, expected):
    validator = Mock()
    validator.verify.return_value = SimpleNamespace(subject=subject)
    fga = Mock()
    fga.check.side_effect = lambda **kw: kw['resource'] in expected
    fetched = Mock(side_effect=corpus.__getitem__)

    def model(question, records):
        assert {record['resource'] for record in records} == expected
        refs = [{'resource': record['resource'], 'chunk_id': record['chunk_id']} for record in records]
        return {'answer': 'Synthetic answer', 'citations': citations.citations_for(records, refs)}

    model_mock = Mock(side_effect=model)
    workflow = retrieval.AuthorizedRetrieval(
        validator, fga, lambda _: list(corpus), fetched, model_mock, lambda _: True
    )
    result = workflow.answer('synthetic-bearer', 'What are the policies?')
    assert len(result['citations']) == len(expected)
    if subject == 'intern':
        assert 'Compensation' not in str(result)
        assert all(call.args[0] != 'document:compensation' for call in fetched.call_args_list)


def test_stale_or_failed_authorization_never_reaches_model_or_fetch(corpus):
    validator = Mock()
    validator.verify.return_value = SimpleNamespace(subject='intern')
    model, fetch, fga = Mock(), Mock(), Mock()
    fga.check.side_effect = RuntimeError('outage')
    workflow = retrieval.AuthorizedRetrieval(validator, fga, lambda _: list(corpus), fetch, model, lambda _: True)
    with pytest.raises(retrieval.RetrievalError):
        workflow.answer('synthetic', 'question')
    model.assert_not_called()
    fetch.assert_not_called()
    fga.reset_mock(side_effect=True)
    workflow = retrieval.AuthorizedRetrieval(validator, fga, lambda _: list(corpus), fetch, model, lambda _: False)
    with pytest.raises(retrieval.RetrievalError):
        workflow.answer('synthetic', 'question')
    model.assert_not_called()
    fetch.assert_not_called()
    fga.check.assert_not_called()


def test_revocation_before_model_drops_content_and_forged_citations_fail(corpus):
    record = corpus['document:compensation']
    validator, fga, model = Mock(), Mock(), Mock()
    validator.verify.return_value = SimpleNamespace(subject='manager')
    fga.check.side_effect = [True, False]
    workflow = retrieval.AuthorizedRetrieval(
        validator, fga, lambda _: [record['resource']], lambda _: record, model, lambda _: True
    )
    workflow.answer('synthetic', 'question')
    assert model.call_args.args[1] == []
    with pytest.raises(citations.CitationError):
        citations.citations_for([], [{'resource': record['resource'], 'chunk_id': 0}])
    assert citations.citations_for([record], [{'resource': record['resource'], 'chunk_id': 0}] * 2) == [
        {'title': record['title'], 'source_id': record['source_id'], 'version': record['version'], 'chunk_id': 0}
    ]
