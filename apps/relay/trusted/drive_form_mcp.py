"""Bounded read-only Drive MCP transport with user-approved form elicitation."""

import json
import unicodedata
from contextlib import asynccontextmanager
from copy import deepcopy
from itertools import count

_ENDPOINT = 'https://drivemcp.googleapis.com/mcp/v1'
_VERSION = '2026-07-28'
_TOOLS = frozenset({'search_files', 'get_file_metadata', 'read_file_content'})
_CHOICES = frozenset({'ALLOW_ONCE', 'DENY_ONCE', 'ALLOW_RESOURCE_ALWAYS', 'ALLOW_OWNER_ALWAYS', 'ALLOW_TOOL_ALWAYS'})
_MAX_RESPONSE = 1024 * 1024
_MAX_STATE = 16 * 1024
_MAX_ROUNDS = 3
_FORM = 'approval_choice'


class DriveFormUnavailable(RuntimeError):
    """Google Drive could not complete a read through the approval transport."""


class DriveApprovalDeclined(DriveFormUnavailable):
    """The Relay user chose to stop a Drive call requiring approval."""


def _invalid_result():
    return DriveFormUnavailable('Google Drive returned an unrecognized response.')


def _plain(value, limit, secrets):
    if not isinstance(value, str) or not 1 <= len(value) <= limit or any(secret in value for secret in secrets):
        raise _invalid_result()
    text = ''.join(char for char in value if char in '\n\t' or unicodedata.category(char)[0] != 'C').strip()
    if not text:
        raise _invalid_result()
    return text


def _approval_prompt(result, provider_token):
    state, requests = result.get('requestState'), result.get('inputRequests')
    if (
        not isinstance(state, str)
        or not 1 <= len(state) <= _MAX_STATE
        or not isinstance(requests, dict)
        or set(requests) != {_FORM}
    ):
        raise _invalid_result()
    request = requests[_FORM]
    if not isinstance(request, dict) or request.get('method') != 'elicitation/create':
        raise _invalid_result()
    params = request.get('params')
    if not isinstance(params, dict) or params.get('mode') != 'form':
        raise _invalid_result()
    schema = params.get('requestedSchema')
    properties = schema.get('properties') if isinstance(schema, dict) else None
    if schema is None or not isinstance(properties, dict) or set(properties) != {_FORM}:
        raise _invalid_result()
    field = properties[_FORM]
    if schema.get('type') != 'object' or not isinstance(field, dict) or field.get('type') != 'string':
        raise _invalid_result()
    values, labels = field.get('enum'), field.get('enumNames')
    if (
        not isinstance(values, list)
        or not isinstance(labels, list)
        or not 2 <= len(values) == len(labels) <= len(_CHOICES)
        or any(not isinstance(value, str) or value not in _CHOICES for value in values)
        or len(set(values)) != len(values)
        or not {'ALLOW_ONCE', 'DENY_ONCE'}.issubset(values)
    ):
        raise _invalid_result()
    secrets = (provider_token, state)
    return state, {
        'title': _plain(field.get('title'), 240, secrets),
        'message': _plain(params.get('message'), 4800, secrets),
        'options': [
            {'value': value, 'label': _plain(label, 160, secrets)} for value, label in zip(values, labels, strict=True)
        ],
    }


async def _read_response(response, request_id):
    content_type = response.headers.get('content-type', '').split(';', 1)[0].strip().lower()
    if content_type not in {'application/json', 'text/event-stream'}:
        raise _invalid_result()
    received = 0
    buffer = bytearray()
    lines = []
    async for chunk in response.aiter_bytes():
        received += len(chunk)
        if received > _MAX_RESPONSE:
            raise _invalid_result()
        buffer.extend(chunk)
        if content_type != 'text/event-stream':
            continue
        while (end := buffer.find(b'\n')) != -1:
            line = bytes(buffer[:end]).removesuffix(b'\r')
            del buffer[: end + 1]
            if line.startswith(b'data:'):
                lines.append(line[5:].removeprefix(b' '))
            elif not line and lines:
                event = json.loads(b'\n'.join(lines))
                lines.clear()
                if isinstance(event, dict) and type(event.get('id')) is int and event['id'] == request_id:
                    return event
    if content_type == 'application/json':
        return json.loads(buffer)
    raise _invalid_result()


async def _rpc(client, request_id, params):
    import anyio
    import httpx2

    request = {'jsonrpc': '2.0', 'id': request_id, 'method': 'tools/call', 'params': params}
    try:
        with anyio.fail_after(12):
            headers = {'Mcp-Method': 'tools/call', 'Mcp-Name': params['name']}
            async with client.stream('POST', _ENDPOINT, json=request, headers=headers) as response:
                if response.status_code != 200:
                    raise DriveFormUnavailable('Google Drive refused the request.')
                reply = await _read_response(response, request_id)
    except (ValueError, RecursionError, TimeoutError, httpx2.HTTPError):
        raise DriveFormUnavailable('Could not read Google Drive.') from None
    if (
        not isinstance(reply, dict)
        or reply.get('jsonrpc') != '2.0'
        or type(reply.get('id')) is not int
        or reply['id'] != request_id
    ):
        raise _invalid_result()
    result = reply.get('result')
    if 'error' in reply or not isinstance(result, dict):
        raise DriveFormUnavailable('Google Drive refused the request.')
    return result


def _tool_data(result):
    if result.get('resultType') not in (None, 'complete') or result.get('isError', False) is not False:
        raise DriveFormUnavailable('Google Drive did not complete the read.')
    data = result.get('structuredContent')
    content = result.get('content')
    if data is None and isinstance(content, list) and len(content) == 1:
        entry = content[0]
        if isinstance(entry, dict) and entry.get('type') == 'text' and isinstance(entry.get('text'), str):
            try:
                data = json.loads(entry['text'])
            except (ValueError, RecursionError):
                raise _invalid_result() from None
    if not isinstance(data, dict):
        raise _invalid_result()
    return data


@asynccontextmanager
async def drive_form_mcp(provider_token, allowed_tools, approval):
    """Use explicit decisions for the signed-in member's approved Drive reads."""
    import anyio
    import httpx2

    allowed = frozenset(allowed_tools)
    if not allowed <= _TOOLS:
        raise DriveFormUnavailable('The requested Google Drive tool is unavailable.')
    if (
        not isinstance(provider_token, str)
        or not 1 <= len(provider_token) <= 8192
        or not provider_token.isascii()
        or not provider_token.isprintable()
        or ' ' in provider_token
    ):
        raise DriveFormUnavailable('Google Drive requires a delegated account.')
    headers = {
        'Authorization': 'Bearer ' + provider_token,
        'Content-Type': 'application/json',
        'Accept': 'application/json, text/event-stream',
        'MCP-Protocol-Version': _VERSION,
    }
    meta = {
        'io.modelcontextprotocol/protocolVersion': _VERSION,
        'io.modelcontextprotocol/clientInfo': {'name': 'Relay', 'version': '0.1.0'},
        'io.modelcontextprotocol/clientCapabilities': {'elicitation': {'form': {}}},
    }
    request_ids = count(1)
    stopped = False

    async with httpx2.AsyncClient(headers=headers, follow_redirects=False, trust_env=False, timeout=8) as client:

        async def call(name, arguments):
            nonlocal stopped
            if stopped:
                raise DriveApprovalDeclined('Google Drive approval was declined.')
            if name not in allowed or not isinstance(arguments, dict):
                raise DriveFormUnavailable('The requested Google Drive tool is unavailable.')
            base = {'name': name, 'arguments': deepcopy(arguments), '_meta': meta}
            result = await _rpc(client, next(request_ids), base)
            for _ in range(_MAX_ROUNDS):
                if result.get('resultType') != 'input_required':
                    return _tool_data(result)
                if result.get('isError', False) is not False:
                    raise _invalid_result()
                state, prompt = _approval_prompt(result, provider_token)
                offered = {item['value'] for item in prompt['options']}
                try:
                    with anyio.fail_after(90):
                        choice = await approval(prompt)
                except TimeoutError:
                    choice = None
                accepted = isinstance(choice, str) and choice in offered
                decision = {'action': 'accept', 'content': {_FORM: choice}} if accepted else {'action': 'cancel'}
                retry = {**base, 'requestState': state, 'inputResponses': {_FORM: decision}}
                if not accepted or choice == 'DENY_ONCE':
                    stopped = True
                    try:
                        await _rpc(client, next(request_ids), retry)
                    except DriveFormUnavailable:
                        pass
                    raise DriveApprovalDeclined('Google Drive approval was declined.')
                result = await _rpc(client, next(request_ids), retry)
            return _tool_data(result)

        yield call
