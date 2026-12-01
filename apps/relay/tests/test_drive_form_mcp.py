"""Exercise the Drive stateless form protocol without contacting Google."""

import json
from unittest.mock import AsyncMock

import httpx2
import pytest

from drive_form_mcp import DriveApprovalDeclined, DriveFormUnavailable, drive_form_mcp

_TOKEN = 'fixture-provider-token'
_STATE = '{"elicitationId":"fixture","requestBinding":"opaque fixture"}'
_TOOLS = {'search_files', 'get_file_metadata', 'read_file_content'}


def _challenge(*, message='Read **Harbor rollout plan**.\u202e'):
    return {
        'resultType': 'input_required',
        'requestState': _STATE,
        'inputRequests': {
            'approval_choice': {
                'method': 'elicitation/create',
                'params': {
                    'mode': 'form',
                    'message': message,
                    'requestedSchema': {
                        'type': 'object',
                        'required': ['approval_choice'],
                        'properties': {
                            'approval_choice': {
                                'type': 'string',
                                'title': 'Allow Relay to read this Drive file?',
                                'enum': ['ALLOW_ONCE', 'ALLOW_RESOURCE_ALWAYS', 'DENY_ONCE'],
                                'enumNames': ['Allow once', 'Always allow this file', 'Do not allow'],
                            }
                        },
                    },
                },
            }
        },
    }


def _mock_client(monkeypatch, responder):
    requests = []

    def google(request):
        assert str(request.url) == 'https://drivemcp.googleapis.com/mcp/v1' and request.method == 'POST'
        assert request.headers['authorization'] == 'Bearer ' + _TOKEN
        assert request.headers['mcp-protocol-version'] == '2026-07-28'
        assert request.headers['accept'] == 'application/json, text/event-stream'
        assert request.headers['content-type'] == 'application/json'
        assert request.headers['mcp-method'] == 'tools/call'
        rpc = json.loads(request.content)
        assert request.headers['mcp-name'] == rpc['params']['name']
        assert rpc['jsonrpc'] == '2.0' and rpc['method'] == 'tools/call'
        assert rpc['params']['_meta']['io.modelcontextprotocol/clientCapabilities'] == {'elicitation': {'form': {}}}
        requests.append(rpc)
        return responder(rpc, len(requests))

    client = httpx2.AsyncClient
    monkeypatch.setattr(
        httpx2, 'AsyncClient', lambda **kwargs: client(transport=httpx2.MockTransport(google), **kwargs)
    )
    return requests


def _reply(request, result, *, sse=False):
    event = {'jsonrpc': '2.0', 'id': request['id'], 'result': result}
    if sse:
        data = '\r\n'.join('data: ' + line for line in json.dumps(event, indent=2).splitlines())
        return httpx2.Response(
            200, text=': connected\r\n\r\n' + data + '\r\n\r\n', headers={'content-type': 'text/event-stream'}
        )
    return httpx2.Response(200, json=event)


@pytest.mark.asyncio
async def test_drive_approval_replays_only_the_original_read_and_opaque_state(monkeypatch):
    value = {'fileContent': 'December 8 at Breakwater and Seaview.'}

    def respond(request, attempt):
        if attempt == 1:
            return _reply(request, _challenge(), sse=True)
        return _reply(request, {'resultType': 'complete', 'structuredContent': value})

    requests = _mock_client(monkeypatch, respond)
    arguments = {'fileId': 'HarborRollout', 'includeComments': False}

    async def approve(prompt):
        assert prompt == {
            'title': 'Allow Relay to read this Drive file?',
            'message': 'Read **Harbor rollout plan**.',
            'options': [
                {'value': 'ALLOW_ONCE', 'label': 'Allow once'},
                {'value': 'ALLOW_RESOURCE_ALWAYS', 'label': 'Always allow this file'},
                {'value': 'DENY_ONCE', 'label': 'Do not allow'},
            ],
        }
        arguments['fileId'] = 'OtherFile'
        return 'ALLOW_ONCE'

    async with drive_form_mcp(_TOKEN, _TOOLS, approve) as call:
        assert await call('read_file_content', arguments) == value
    original, retried = [request['params'] for request in requests]
    assert original['arguments'] == {'fileId': 'HarborRollout', 'includeComments': False}
    assert retried == {
        **original,
        'requestState': _STATE,
        'inputResponses': {'approval_choice': {'action': 'accept', 'content': {'approval_choice': 'ALLOW_ONCE'}}},
    }
    assert [request['id'] for request in requests] == [1, 2]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'choice, decision',
    [
        ('DENY_ONCE', {'action': 'accept', 'content': {'approval_choice': 'DENY_ONCE'}}),
        (None, {'action': 'cancel'}),
        ('ALLOW_TOOL_ALWAYS', {'action': 'cancel'}),
    ],
)
async def test_denial_or_unoffered_value_fails_closed(monkeypatch, choice, decision):
    def respond(request, attempt):
        result = _challenge() if attempt == 1 else {'resultType': 'complete', 'structuredContent': {'files': []}}
        return _reply(request, result)

    requests = _mock_client(monkeypatch, respond)
    approve = AsyncMock(return_value=choice)
    async with drive_form_mcp(_TOKEN, _TOOLS, approve) as call:
        for _ in range(2):
            with pytest.raises(DriveApprovalDeclined, match='declined'):
                await call('search_files', {'query': "parentId = 'DemoProject'"})
    assert len(requests) == 2 and requests[1]['params']['inputResponses'] == {'approval_choice': decision}
    approve.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize('bad_message', [_TOKEN, _STATE, 'x' * 4801])
async def test_malformed_or_sensitive_prompt_is_never_presented(monkeypatch, bad_message):
    requests = _mock_client(monkeypatch, lambda request, _: _reply(request, _challenge(message=bad_message)))
    approve = AsyncMock()
    async with drive_form_mcp(_TOKEN, _TOOLS, approve) as call:
        with pytest.raises(DriveFormUnavailable, match='unrecognized response') as error:
            await call('get_file_metadata', {'fileId': 'HarborRollout'})
    assert _TOKEN not in str(error.value) and _STATE not in str(error.value)
    assert len(requests) == 1
    approve.assert_not_called()


@pytest.mark.asyncio
async def test_stateless_transport_blocks_writes_and_unbounded_prompts(monkeypatch):
    requests = _mock_client(monkeypatch, lambda request, _: _reply(request, _challenge()))
    approve = AsyncMock(return_value='ALLOW_ONCE')
    with pytest.raises(DriveFormUnavailable, match='tool is unavailable'):
        async with drive_form_mcp(_TOKEN, {'create_file'}, approve):
            pytest.fail('Write tool appeared in the allowlist')
    async with drive_form_mcp(_TOKEN, _TOOLS, approve) as call:
        with pytest.raises(DriveFormUnavailable, match='tool is unavailable'):
            await call('create_file', {})
        with pytest.raises(DriveFormUnavailable, match='did not complete'):
            await call('search_files', {'query': "parentId = 'DemoProject'"})
    assert len(requests) == 4 and approve.await_count == 3


@pytest.mark.asyncio
async def test_redirect_is_refused_without_sending_the_delegated_token_elsewhere(monkeypatch):
    requests = _mock_client(monkeypatch, lambda *_: httpx2.Response(307, headers={'location': 'https://example.test/'}))
    approve = AsyncMock()
    async with drive_form_mcp(_TOKEN, _TOOLS, approve) as call:
        with pytest.raises(DriveFormUnavailable, match='refused'):
            await call('search_files', {'query': "parentId = 'DemoProject'"})
    assert len(requests) == 1
    approve.assert_not_called()
