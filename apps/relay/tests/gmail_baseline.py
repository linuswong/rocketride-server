"""Opt-in live read-only Gmail verification using the existing connector."""

import asyncio
import base64
import json
import re
from pathlib import Path

from rocketride import RocketRideClient

ROOT = Path(__file__).resolve().parents[1]
SUBJECT = 'Bronco Racing — Sponsor Meeting Update'
GMAIL_READONLY = 'https://www.googleapis.com/auth/gmail.readonly'
NODE = 'tool_gmail_1'


def saved_credential():
    saved = json.loads((ROOT / 'pipelines/gmail-authenticated.local.pipe').read_text(encoding='utf-8'))
    nodes = [node for node in saved['components'] if node.get('provider') == 'tool_gmail']
    if len(nodes) != 1:
        raise ValueError('expected exactly one Gmail node')
    cfg = nodes[0]['config']
    if cfg.get('access') != 'readonly' or cfg.get('authType') != 'user' or not cfg.get('userToken'):
        raise ValueError('expected a read-only user credential')
    return cfg['userToken']


def extract_text(part):
    """Decode inline text MIME parts, without fetching unrelated attachments."""
    texts = []
    if part.get('mimeType', '').lower() in ('text/plain', 'text/html'):
        data = (part.get('body') or {}).get('data')
        if data:
            raw = base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))
            charset = 'utf-8'
            for header in part.get('headers') or []:
                if header.get('name', '').lower() == 'content-type':
                    match = re.search(r'charset\s*=\s*["\']?([^;"\'\s]+)', header.get('value', ''), re.I)
                    if match:
                        charset = match.group(1)
            texts.append(raw.decode(charset, errors='strict'))
    for child in part.get('parts') or []:
        texts.extend(extract_text(child))
    return texts


def verify_body(credential, message_id):
    # message_get's cleaner omits MIME parts. The existing trusted Gmail adapter
    # also uses this client builder and service directly; no token is written.
    from nodes.tool_google_workspace.gmail import client as gmail

    service = gmail.build_service('user', {'userToken': credential}, [GMAIL_READONLY])
    try:
        message = gmail.execute(service.users().messages().get(userId='me', id=message_id, format='full'))
        if message.get('id') != message_id:
            raise ValueError('message ID mismatch')
        text = '\n'.join(extract_text(message.get('payload') or {}))
        if 'RELAY-GMAIL-9362' not in text or not re.search(r'\$\s*5,000(?:\.00)?\b', text):
            raise ValueError('expected body content missing')
    finally:
        close = getattr(service, 'close', None)
        if callable(close):
            close()


async def main():
    print('Preparing the Gmail baseline...', flush=True)
    client = RocketRideClient(request_timeout=60000)
    connected = False
    task = None
    stage = 'reading saved configuration'
    try:
        saved_credential()
        pipeline = json.loads((ROOT / 'pipelines/gmail-baseline.pipe').read_text(encoding='utf-8'))
        stage = 'connecting'
        await client.connect(timeout=15000)
        connected = True
        stage = 'validation'
        if (await client.validate(pipeline)).get('errors'):
            raise ValueError('pipeline validation failed')
        print('Pipeline validation: passed', flush=True)
        for run in range(2):
            credential = saved_credential()
            stage = f'starting run {run + 1}'
            task = (
                await client.use(
                    pipeline=pipeline,
                    name='gmail-baseline',
                    ttl=120,
                    pipelineTraceLevel='none',
                    env={'ROCKETRIDE_RELAY_GMAIL_TOKEN': credential},
                )
            )['token']

            async def invoke(tool, args):
                return await client.tool(token=task, node_id=NODE, tool=tool, input=args, timeout=30000)

            stage = f'connection diagnostics on run {run + 1}'
            diagnostics = await invoke('check_connection', {})
            if diagnostics.get('connection_ok') is not True or diagnostics.get('access') != 'readonly':
                print(
                    f'Diagnostic connection_ok={diagnostics.get("connection_ok")!r}; '
                    f'access={diagnostics.get("access")!r}; '
                    f'keys={sorted(diagnostics.keys())}',
                    flush=True,
                )
                reason = diagnostics.get('errorReason')
                if reason in (
                    'accessNotConfigured',
                    'forbidden',
                    'insufficientPermissions',
                    'rateLimitExceeded',
                    'authError',
                    'serviceDisabled',
                    'SERVICE_DISABLED',
                    'ACCESS_TOKEN_SCOPE_INSUFFICIENT',
                ):
                    print(f'Diagnostic reason: {reason}', flush=True)
                raise ValueError('Gmail diagnostics failed')
            stage = f'search on run {run + 1}'
            result = await invoke('message_search', {'query': 'in:inbox subject:"Bronco Racing"', 'maxResults': 20})
            if result.get('nextPageToken') or len(result.get('messages') or []) != 1:
                raise ValueError('expected one unambiguous search result')
            message_id = result['messages'][0]['id']
            stage = f'metadata on run {run + 1}'
            metadata = await invoke('message_get', {'id': message_id, 'format': 'metadata'})
            headers = {k.lower(): v for k, v in (metadata.get('headers') or {}).items()}
            if metadata.get('id') != message_id or headers.get('subject') != SUBJECT:
                raise ValueError('message subject or ID mismatch')
            stage = f'direct client body read on run {run + 1}'
            await asyncio.to_thread(verify_body, credential, message_id)
            print(
                f'Run {run + 1}: diagnostics PASS; message ID {message_id}; exact subject PASS; '
                'decoded body code and $5,000 PASS',
                flush=True,
            )
            await client.terminate(task)
            task = None
        print('Credential reread and reused after task restart: PASS; refresh not verified')
        return 0
    except Exception as exc:
        print(f'Baseline failed during {stage} ({type(exc).__name__}); details suppressed to protect credentials.')
        return 1
    finally:
        if task:
            try:
                await client.terminate(task)
            except Exception:
                print('Task termination failed; idle TTL is 120 seconds.')
        if connected:
            await client.disconnect()


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
