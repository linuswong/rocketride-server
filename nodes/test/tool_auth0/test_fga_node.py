"""Offline tests for the separate read-only FGA service."""

import importlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import test_configuration
from test_auth0_tools import load_dispatcher

node = test_configuration.node


@pytest.fixture
def modules(node):
    package, *_ = node
    name = package.__name__ + '.fga'
    module = SimpleNamespace(
        __name__=name,
        IInstance=importlib.import_module(name + '.IInstance').IInstance,
        IGlobal=importlib.import_module(name + '.IGlobal').IGlobal,
    )
    return module, importlib.import_module(name + '.client'), importlib.import_module(name + '.IGlobal')


def test_descriptor_is_separate_and_secret_is_configured():
    path = test_configuration.NODE / 'services.fga.json'
    service = json.loads(path.read_text(encoding='utf-8'))
    assert service['protocol'] == 'tool_auth0_fga://'
    assert service['path'] == 'nodes.tool_auth0.fga'
    assert service['propertyDefinitions']['tool_auth0_fga.clientSecret']['secret'] is True


def test_fga_dispatch_and_tool_discovery(modules, monkeypatch):
    """Expose exactly the seven reads and dispatch the JSON payload through RocketLib."""
    module, _, _ = modules
    dispatcher = load_dispatcher(monkeypatch)

    class Tool(module.IInstance, dispatcher):
        def _tool_config_description(self):
            return ''

    tool = Tool()
    tool.IGlobal = Mock()
    tool.IGlobal.client.check.return_value = False
    descriptors = tool._build_tool_descriptors(tool._collect_tool_methods())
    assert {item['name'] for item in descriptors} == {
        'fga_check',
        'fga_batch_check',
        'fga_get_model',
        'fga_list_models',
        'fga_read_tuples',
        'fga_list_objects',
        'fga_list_users',
    }
    args = {'subject': 'user:intern', 'relation': 'viewer', 'resource': 'document:salary'}
    result = tool._dispatch_tool({'tool_name': 'fga_check', 'input': json.dumps(args)}, 'tool.invoke')
    assert result['output'] == {'success': True, 'allowed': False}
    tool.IGlobal.client.check.assert_called_once_with(**args)


def test_tool_returns_decisions_and_never_grants_on_failure(modules):
    module, client_module, _ = modules
    tool = object.__new__(module.IInstance)
    tool.IGlobal = Mock()
    tool.IGlobal.client.check.return_value = False
    args = {'subject': 'user:intern', 'relation': 'viewer', 'resource': 'document:salary'}
    assert tool.fga_check(args) == {'success': True, 'allowed': False}
    tool.IGlobal.client.check.return_value = True
    assert tool.fga_check(json.dumps(args)) == {'success': True, 'allowed': True}
    tool.IGlobal.client.check.side_effect = client_module.FgaError('secret')
    assert tool.fga_check(args) == {'success': False, 'error': 'FGA authorization service failed.'}
    assert tool.fga_check({**args, 'store': 'other'})['success'] is False


def test_node_lifecycle_initializes_and_clears_credentials(node, modules):

    _, get_config, _, _ = node
    module, _, _ = modules
    get_config.return_value = {
        'apiUrl': 'https://api.us1.fga.dev',
        'storeId': 'Store123',
        'modelId': 'Model123',
        'clientId': 'client',
        'clientSecret': 'synthetic-secret',
    }
    global_node = object.__new__(module.IGlobal)
    global_node.beginGlobal()
    get_config.assert_called_once_with('auth0_fga')
    assert global_node.client is not None
    credentials = global_node.credentials
    http = global_node._http
    assert global_node.client._http is http and credentials._http is http
    global_node.endGlobal()
    http.close.assert_called_once_with()
    assert global_node.client is None and credentials._secret is None


def test_client_credentials_cache_and_close(modules, monkeypatch):
    _, client_module, _ = modules
    response = Mock(status_code=200)
    response.json.return_value = {'access_token': 'synthetic-token', 'expires_in': 100}
    post = Mock(return_value=response)
    monkeypatch.setattr(client_module.requests, 'post', post)
    credentials = client_module.ClientCredentials('client', 'secret', 'https://api.us1.fga.dev/')
    assert credentials() == credentials() == 'synthetic-token'
    assert post.call_count == 1
    assert post.call_args.args[0] == 'https://auth.fga.dev/oauth/token'
    assert post.call_args.kwargs['json']['audience'] == 'https://api.us1.fga.dev/'
    assert post.call_args.kwargs['allow_redirects'] is False
    credentials.close()
    with pytest.raises(client_module.FgaError):
        credentials()


@pytest.mark.parametrize(
    'body', [{}, {'access_token': 's', 'expires_in': True}, {'access_token': 's', 'expires_in': 0}]
)
def test_bad_token_response_is_sanitized(modules, monkeypatch, body):
    _, client_module, _ = modules
    response = Mock(status_code=200)
    response.json.return_value = body
    monkeypatch.setattr(client_module.requests, 'post', Mock(return_value=response))
    credentials = client_module.ClientCredentials('client', 'secret', 'https://api.us1.fga.dev/')
    with pytest.raises(client_module.FgaError) as error:
        credentials()
    assert 'secret' not in str(error.value)


def test_unresolved_secret_and_untrusted_endpoint_are_rejected(modules):
    _, _, global_module = modules
    cfg = {
        'apiUrl': 'https://api.us1.fga.dev',
        'storeId': 'Store123',
        'modelId': 'Model123',
        'clientId': 'client',
        'clientSecret': '${ROCKETRIDE_FGA_SECRET}',
    }
    with pytest.raises(ValueError):
        global_module.build_client(cfg, Mock())
    cfg['clientSecret'] = 'secret'
    cfg['apiUrl'] = 'https://api.us1.fga.dev.attacker.example'
    with pytest.raises(ValueError):
        global_module.build_client(cfg, Mock())


@pytest.mark.parametrize(
    'method,args,route,response,expected',
    [
        (
            'list_objects',
            ('user:a', 'viewer', 'document'),
            '/list-objects',
            {'objects': ['document:one']},
            ['document:one'],
        ),
        (
            'list_users',
            ('document', 'one', 'viewer', 'user'),
            '/list-users',
            {'users': [{'object': {'id': 'a'}}]},
            [{'object': {'id': 'a'}}],
        ),
        (
            'read_tuples',
            ('document:one',),
            '/read',
            {'tuples': [], 'continuation_token': 'next'},
            {'tuples': [], 'continuation_token': 'next'},
        ),
        (
            'get_model',
            (),
            '/authorization-models/Model123',
            {'authorization_model': {'id': 'Model123'}},
            {'id': 'Model123'},
        ),
        (
            'list_models',
            (),
            '/authorization-models',
            {'authorization_models': [], 'continuation_token': ''},
            {'authorization_models': [], 'continuation_token': ''},
        ),
    ],
)
def test_read_only_query_contracts(modules, monkeypatch, method, args, route, response, expected):
    _, client_module, _ = modules
    reply = Mock(status_code=200)
    reply.json.return_value = response
    request = Mock(return_value=reply)
    monkeypatch.setattr(client_module.requests, 'request', request)
    client = client_module.FgaClient('https://api.us1.fga.dev', 'Store123', 'Model123', lambda: 'secret')
    assert getattr(client, method)(*args) == expected
    assert request.call_args.args[1] == 'https://api.us1.fga.dev/stores/Store123' + route
    assert request.call_args.kwargs['allow_redirects'] is False


@pytest.mark.parametrize('payload', [{'error': 'private'}, {'tuples': ['private']}, {'continuation_token': 123}])
def test_tuple_reads_reject_malformed_pages_without_forwarding_data(modules, monkeypatch, payload):
    module, client_module, _ = modules
    response = Mock(status_code=200)
    response.json.return_value = payload
    monkeypatch.setattr(client_module.requests, 'request', Mock(return_value=response))
    tool = object.__new__(module.IInstance)
    tool.IGlobal = Mock()
    tool.IGlobal.client = client_module.FgaClient('https://api.us1.fga.dev/', 'Store123', 'Model123', lambda: 'secret')
    assert tool.fga_read_tuples({'resource': 'document:one'}) == {
        'success': False,
        'error': 'FGA authorization service failed.',
    }


def test_batch_aborts_all_results_on_error(modules):
    module, client_module, _ = modules
    tool = object.__new__(module.IInstance)
    tool.IGlobal = Mock()
    tool.IGlobal.client.check.side_effect = [True, client_module.FgaError('secret')]
    item = {'subject': 'user:a', 'relation': 'viewer', 'resource': 'document:a'}
    assert tool.fga_batch_check({'checks': [item, item]}) == {
        'success': False,
        'error': 'FGA authorization service failed.',
    }
    assert tool.fga_batch_check({'checks': []})['success'] is False


def test_native_batch_correlates_and_fails_closed(modules, monkeypatch):
    _, client_module, _ = modules
    response = Mock(status_code=200)
    response.json.return_value = {'result': {'1': {'allowed': False}, '0': {'allowed': True}}}
    request = Mock(return_value=response)
    monkeypatch.setattr(client_module.requests, 'request', request)
    client = client_module.FgaClient('https://api.us1.fga.dev', 'Store123', 'Model123', lambda: 'secret')
    checks = [{'subject': 'user:a', 'relation': 'viewer', 'resource': 'document:a'}] * 2
    assert client.batch_check(checks) == [True, False]
    assert request.call_args.args[1].endswith('/stores/Store123/batch-check')
    assert request.call_args.kwargs['json']['checks'][0]['tuple_key']['user'] == 'user:a'
    for bad in (
        {'result': {'0': {'allowed': True}}},
        {'result': {'0': {'allowed': True}, '1': {'error': {'message': 'secret'}}}},
        {'result': {'0': {'allowed': True}, '1': {'allowed': 'false'}}},
    ):
        response.json.return_value = bad
        with pytest.raises(client_module.FgaError):
            client.batch_check(checks)


def test_tool_native_batch_is_opt_in(modules):
    module, _, _ = modules
    tool = object.__new__(module.IInstance)
    tool.IGlobal = Mock()
    tool.IGlobal.client.batch_check.return_value = [True]
    check = {'subject': 'user:a', 'relation': 'viewer', 'resource': 'document:a'}
    assert tool.fga_batch_check({'checks': [check], 'native': True}) == {
        'success': True,
        'results': [{'allowed': True}],
    }
    tool.IGlobal.client.batch_check.assert_called_once_with([check])
    assert tool.fga_batch_check({'checks': [check], 'native': 'yes'})['success'] is False


@pytest.mark.parametrize(
    'name,args,client_method,value,fields',
    [
        (
            'fga_batch_check',
            {'checks': [{'subject': 'user:a', 'relation': 'viewer', 'resource': 'doc:a'}], 'native': True},
            'batch_check',
            [True],
            {'results': 'array'},
        ),
        (
            'fga_list_objects',
            {'subject': 'user:a', 'relation': 'viewer', 'resource_type': 'doc'},
            'list_objects',
            ['doc:a'],
            {'objects': 'array'},
        ),
        (
            'fga_list_users',
            {'resource_type': 'doc', 'resource_id': 'a', 'relation': 'viewer', 'user_type': 'user'},
            'list_users',
            [{'object': {'id': 'a'}}],
            {'users': 'array'},
        ),
        (
            'fga_read_tuples',
            {'resource': 'doc:a'},
            'read_tuples',
            {'tuples': [{'key': {'user': 'user:a'}}], 'continuation_token': 'next'},
            {'tuples': 'array', 'continuation_token': 'string'},
        ),
        ('fga_get_model', {}, 'get_model', {'id': 'model'}, {'model': 'object'}),
        (
            'fga_list_models',
            {},
            'list_models',
            {'authorization_models': [{'id': 'model'}], 'continuation_token': ''},
            {'authorization_models': 'array', 'continuation_token': 'string'},
        ),
    ],
)
def test_tool_output_schema_matches_success_and_error(modules, name, args, client_method, value, fields):
    module, client_module, _ = modules
    tool = object.__new__(module.IInstance)
    tool.IGlobal = Mock()
    operation = getattr(tool, name)
    method = getattr(tool.IGlobal.client, client_method)
    method.return_value = value
    schema = operation.__tool_meta__['output_schema']
    assert schema['type'] == 'object'
    assert schema['properties']['success']['type'] == 'boolean'
    assert schema['properties']['error']['type'] == 'string'
    assert {key: schema['properties'][key]['type'] for key in fields} == fields
    result = operation(args)
    assert result['success'] is True
    type_map = {'array': list, 'object': dict, 'string': str}
    for field, kind in fields.items():
        assert isinstance(result[field], type_map[kind])
    if name == 'fga_batch_check':
        assert schema['properties']['results']['items']['properties']['allowed']['type'] == 'boolean'
        assert result['results'] == [{'allowed': True}]
    method.side_effect = client_module.FgaError('private')
    assert operation(args) == {'success': False, 'error': 'FGA authorization service failed.'}


def test_admin_tuple_sync_is_separate_and_does_not_expose_tool(modules, monkeypatch):
    module, client_module, _ = modules
    admin = importlib.import_module(module.__name__ + '.admin')
    post = Mock(return_value=Mock(status_code=200))
    monkeypatch.setattr(client_module.requests, 'post', post)
    writer = admin.FgaTupleWriter('https://api.us1.fga.dev', 'Store123', 'Model123', lambda: 'write-token')
    item = {'user': 'user:manager', 'relation': 'viewer', 'object': 'document:salary'}
    writer.write_tuples(writes=[item])
    assert post.call_args.args[0].endswith('/stores/Store123/write')
    assert post.call_args.kwargs['json']['writes']['tuple_keys'] == [item]
    assert post.call_args.kwargs['allow_redirects'] is False
    assert not hasattr(module.IInstance, 'fga_write_tuples')
    with pytest.raises(ValueError):
        writer.write_tuples(writes=[{**item, 'store': 'other'}])
    post.side_effect = client_module.requests.Timeout('write-token')
    with pytest.raises(client_module.FgaError) as error:
        writer.write_tuples(deletes=[item])
    assert 'write-token' not in str(error.value)


def test_tuple_writer_uses_only_supplied_transport(modules, monkeypatch):
    module, client_module, _ = modules
    admin = importlib.import_module(module.__name__ + '.admin')
    default_post = Mock(side_effect=AssertionError('Unexpected default transport'))
    monkeypatch.setattr(client_module.requests, 'post', default_post)
    http = Mock()
    http.post.return_value.status_code = 204
    writer = admin.FgaTupleWriter(
        'https://api.us1.fga.dev', 'Store123', 'Model123', lambda: 'synthetic', http=http, timeout=3
    )
    item = {'user': 'user:test', 'relation': 'viewer', 'object': 'document:test'}
    writer.write_tuples(deletes=[item])
    http.post.assert_called_once_with(
        'https://api.us1.fga.dev/stores/Store123/write',
        headers={'Authorization': 'Bearer synthetic'},
        json={'authorization_model_id': 'Model123', 'deletes': {'tuple_keys': [item]}},
        timeout=3,
        allow_redirects=False,
    )
    default_post.assert_not_called()
