"""Opt-in live, read-only Drive verification against the local development engine."""

import asyncio
import base64
import json
from pathlib import Path

from rocketride import RocketRideClient

ROOT = Path(__file__).resolve().parents[1]
NODE = 'tool_drive_1'


async def main():
    stage = 'reading saved configuration'
    print('Preparing the Drive baseline...', flush=True)
    client = RocketRideClient(request_timeout=60000)
    task = None
    connected = False
    try:
        saved = json.loads((ROOT / 'pipelines/drive-baseline.pipe').read_text(encoding='utf-8'))
        drive = [c for c in saved['components'] if c.get('provider') == 'tool_drive']
        if len(drive) != 1 or drive[0]['config'].get('access') != 'readonly':
            raise ValueError('expected one read-only Drive node')
        credential = drive[0]['config'].get('userToken')
        if not credential:
            raise ValueError('missing credential')
        pipeline = json.loads((ROOT / 'pipelines/google-drive-baseline.pipe').read_text(encoding='utf-8'))
        stage = 'connecting'
        print('Connecting to the configured development engine...', flush=True)
        await client.connect(timeout=15000)
        connected = True
        stage = 'validating pipeline'
        validation = await client.validate(pipeline)
        if validation.get('errors'):
            raise ValueError('pipeline validation errors')
        print('Pipeline validation: passed')

        async def invoke(tool, args):
            return await client.tool(token=task, node_id=NODE, tool=tool, input=args, timeout=20000)

        async def listing(query):
            files, page = [], None
            while True:
                args = {'q': query, 'pageSize': 100}
                if page:
                    args['pageToken'] = page
                result = await invoke('file_list', args)
                files.extend(result['files'])
                page = result.get('nextPageToken')
                if not page:
                    return files

        for run in range(2):
            saved = json.loads((ROOT / 'pipelines/drive-baseline.pipe').read_text(encoding='utf-8'))
            drive = [c for c in saved['components'] if c.get('provider') == 'tool_drive']
            if len(drive) != 1 or drive[0]['config'].get('access') != 'readonly':
                raise ValueError('expected one read-only Drive node')
            credential = drive[0]['config'].get('userToken')
            if not credential:
                raise ValueError('missing credential')
            stage = f'starting run {run + 1}'
            task = (
                await client.use(
                    pipeline=pipeline,
                    name='google-drive-baseline',
                    ttl=120,
                    pipelineTraceLevel='none',
                    env={'ROCKETRIDE_RELAY_DRIVE_TOKEN': credential},
                )
            )['token']
            stage = f'listing folders on run {run + 1}'
            folders = await listing(
                "name = 'Bronco Racing' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
            )
            if len(folders) != 1:
                raise ValueError('expected exactly one matching folder')
            stage = f'listing folder on run {run + 1}'
            files = await listing(f"'{folders[0]['id']}' in parents and trashed = false")
            matches = [f for f in files if f.get('name') == 'Relay Integration Test']
            if len(matches) != 1:
                raise ValueError('expected exactly one matching document')
            stage = f'retrieving metadata and export on run {run + 1}'
            metadata = await invoke('file_get', {'fileId': matches[0]['id']})
            if metadata.get('mimeType') != 'application/vnd.google-apps.document':
                raise ValueError('matching file is not a Google Doc')
            exported = await invoke('file_export', {'fileId': metadata['id'], 'mimeType': 'text/plain'})
            content = base64.b64decode(exported['data_base64'], validate=True).decode('utf-8')
            if 'RELAY-DRIVE-7824' not in content:
                raise ValueError('verification code absent')
            print(
                f'Run {run + 1}: {len(files)} folder entries; document ID {metadata["id"]}; '
                f'mimeType {metadata["mimeType"]}; modified {metadata.get("modifiedTime", "unknown")}; '
                'export contains verification code: PASS'
            )
            for item in files:
                print(f'  {item.get("name", "<unnamed>")} ({item.get("mimeType", "unknown")})')
            await client.terminate(task)
            task = None
        print('Saved credential reused after task restart: PASS (refresh not tested)')
        return 0
    except Exception as exc:
        print(f'Baseline failed during {stage} ({type(exc).__name__}); details suppressed to protect credentials.')
        message = str(exc).lower()
        for keyword in (
            'already running',
            'already exists',
            'timeout',
            'dependency',
            'connection',
            'failed to start',
            'no module named',
            'googleapiclient',
            'not found',
            'not available',
            'no node',
            'no tool',
            'unauthorized',
            'forbidden',
        ):
            if keyword in message:
                print(f'Error category: {keyword}.')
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
