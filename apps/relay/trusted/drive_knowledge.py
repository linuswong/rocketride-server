"""Live Drive retrieval for the protected Relay host."""

import asyncio
import re
from collections import deque
from datetime import date
from hashlib import sha256

from authorization import AuthorizationUnavailable
from knowledge_answer import Evidence, answer_from_evidence, normalize_question, source_timestamp
from provider_mcp import McpToolUnavailable, provider_mcp

DRIVE_CONNECTION = 'google-oauth2'
DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive.readonly'
DRIVE_MCP = 'https://drivemcp.googleapis.com/mcp/v1self'
_DRIVE_TOOLS = frozenset({'search_files', 'get_file_metadata', 'read_file_content'})
DRIVE_MIME_TYPES = {'application/vnd.google-apps.document', 'text/plain', 'text/markdown', 'application/pdf'}
_FOLDER_TYPE = 'application/vnd.google-apps.folder'
_ID = re.compile(r'[A-Za-z0-9_-]{1,150}')
_LINK_PREFIX = 'https://drive.google.com/open?id='
_STOP_WORDS = {
    'what',
    'which',
    'where',
    'when',
    'could',
    'please',
    'about',
    'does',
    'find',
    'show',
    'give',
    'from',
    'this',
    'that',
    'with',
    'have',
    'the',
    'for',
    'and',
    'are',
    'can',
    'how',
    'our',
    'you',
    'tell',
}
_NO_ANSWER = 'I could not find an answer in the available Drive sources.'
_MAX_FOLDERS = 8
_MAX_FILES = 3
_MAX_FIND_FILES = 12
_MAX_FIND_FOLDERS = 20
_MAX_PATH_LENGTH = 4
_MAX_TEXT = 12000
_CHUNK_SIZE = 1800
_CONTEXT_LIMIT = 6


class DriveUnavailable(RuntimeError):
    """Drive could not establish current delegated access."""

    def __init__(self, message, *, stage='provider_read'):
        super().__init__(message)
        self.stage = stage


def _terms(text):
    return {word for word in re.findall(r'[^\W_]{3,}', text.lower()) if word not in _STOP_WORDS}


def _file_in_folder(file, folder_id):
    return (
        isinstance(file, dict)
        and isinstance(file.get('id'), str)
        and _ID.fullmatch(file['id']) is not None
        and file['id'] not in ('root', folder_id)
        and file.get('parentId') == folder_id
        and file.get('trashed', False) is False
        and isinstance(file.get('mimeType'), str)
        and file['mimeType'] in DRIVE_MIME_TYPES
        and not file.get('shortcutDetails')
    )


def _folder_metadata(entry):
    if not isinstance(entry, dict):
        return None
    folder, title = entry.get('id'), entry.get('title')
    if (
        not isinstance(folder, str)
        or not _ID.fullmatch(folder)
        or folder == 'root'
        or not isinstance(title, str)
        or not title.strip()
        or entry.get('mimeType') != _FOLDER_TYPE
        or entry.get('trashed', False) is not False
        or entry.get('shortcutDetails')
    ):
        return None
    return {'id': folder, 'title': title.strip()[:220]}


class DriveKnowledge:
    """Retrieve only current, organization-selected Drive content as the caller."""

    def __init__(self, memberships, fga, accounts, vault, generate, *, background=None):
        self._memberships, self._fga = memberships, fga
        self._accounts, self._vault = accounts, vault
        self._generate = generate
        self._background = background

    async def list_available_folders(self, bearer, account_token, organization_id):
        """List metadata for the first page of folders readable by the signed-in admin."""
        member, _ = self._memberships.drive_folders(bearer, organization_id, administer=True)

        async def discover(call):
            reply = await call(
                'search_files',
                {
                    'query': f"mimeType = '{_FOLDER_TYPE}' and trashed = false",
                    'pageSize': 50,
                    'excludeContentSnippets': True,
                },
            )
            files = reply.get('files')
            if not isinstance(files, list):
                raise DriveUnavailable('Drive returned an unrecognized folder list.')
            visible = {}
            for entry in files[:50]:
                folder = _folder_metadata(entry)
                if folder is not None:
                    visible.setdefault(folder['id'], folder)
            return {'folders': list(visible.values()), 'limited': bool(reply.get('nextPageToken')) or len(files) > 50}

        _, result = await self._delegated(bearer, account_token, discover)
        current, _ = self._memberships.drive_folders(bearer, organization_id, administer=True)
        if current != member:
            raise PermissionError('Organization access changed.')
        return result

    async def select_folder(self, bearer, account_token, organization_id, folder_id, *, project_id=None):
        """Save only a folder the current admin can still read. FGA controls publication."""
        member, _ = self._memberships.drive_folders(bearer, organization_id, administer=True)
        if not isinstance(folder_id, str) or folder_id == 'root' or not _ID.fullmatch(folder_id):
            raise ValueError('Choose a Drive folder.')

        async def read(call):
            return _folder_metadata(
                await call('get_file_metadata', {'fileId': folder_id, 'excludeContentSnippets': True})
            )

        _, folder = await self._delegated(bearer, account_token, read)
        current, _ = self._memberships.drive_folders(bearer, organization_id, administer=True)
        if current != member or folder is None or folder['id'] != folder_id:
            raise PermissionError('Drive folder unavailable.')
        selection = self._memberships.add_drive_folder(bearer, organization_id, folder_id, project_id=project_id)
        return {**selection, 'title': folder['title']}

    def _folders(self, bearer, organization_id):
        member_id, folders = self._memberships.drive_folders(bearer, organization_id)
        eligible = []
        try:
            for folder in folders:
                decision = self._fga.check(
                    subject='user:' + member_id, relation='can_view', resource='document:' + folder['id']
                )
                if type(decision) is not bool:
                    raise ValueError('Invalid FGA decision.')
                if decision:
                    eligible.append(folder)
        except Exception:
            raise AuthorizationUnavailable('Drive access could not be established.') from None
        return member_id, eligible

    async def _delegated(self, bearer, account_token, operation, *, expected_account=None, approval=None):
        def run():
            account_id = None
            stage = 'vault_exchange'

            def permitted(_principal):
                nonlocal account_id, stage
                stage = 'account_lookup'
                accounts = self._accounts.list_accounts(bearer, account_token, DRIVE_CONNECTION)
                stage = 'account_scope'
                if len(accounts) != 1 or DRIVE_SCOPE not in accounts[0]['scopes']:
                    return False
                account_id = accounts[0]['id']
                if expected_account is not None and account_id != expected_account:
                    return False
                stage = 'vault_exchange'
                return True

            def use_provider(_principal, provider_token):
                async def use_session():
                    nonlocal stage
                    stage = 'provider_connection'
                    if approval is not None:
                        from drive_form_mcp import drive_form_mcp

                        session = drive_form_mcp(provider_token, _DRIVE_TOOLS, approval)
                    else:
                        session = provider_mcp(DRIVE_MCP, provider_token, _DRIVE_TOOLS)
                    async with session as call:
                        stage = 'provider_read'
                        return await operation(call)

                return asyncio.run(use_session())

            try:
                if account_token is None and self._background is not None:
                    return self._background.execute('drive', bearer, use_provider, expected_account=expected_account)
                result = self._vault.execute(bearer, DRIVE_CONNECTION, use_provider, authorize=permitted)
            except PermissionError:
                if approval is not None:
                    raise
                raise DriveUnavailable(
                    'Drive is unavailable. Check your linked Google account and try again.', stage=stage
                ) from None
            except Exception:
                raise DriveUnavailable(
                    'Drive is unavailable. Check your linked Google account and try again.', stage=stage
                ) from None
            return account_id, result

        return await asyncio.to_thread(run)

    @staticmethod
    async def _read(call, folders, file_id, *, path=None):
        file = await call('get_file_metadata', {'fileId': file_id, 'excludeContentSnippets': True})
        folder = next(
            (
                candidate
                for candidate in folders
                if (path is None or path[0] == candidate['folder_id'])
                and _file_in_folder(file, path[-1] if path else candidate['folder_id'])
            ),
            None,
        )
        if folder is None or file['id'] != file_id:
            return None
        data = await call('read_file_content', {'fileId': file_id, 'includeComments': False})
        content, title = data.get('fileContent'), file.get('title')
        if data.get('textFormattingNotSupported', False) is not False or not isinstance(content, str):
            return None
        if not content.strip() or not isinstance(title, str) or not title.strip():
            return None
        return {
            'folder': folder,
            'id': file_id,
            'title': title.strip()[:220],
            'content': content[:_MAX_TEXT],
            'version': sha256(content.encode('utf-8')).hexdigest(),
            'updated_at': source_timestamp(file.get('modifiedTime')),
            'path': list(path) if path else None,
        }

    @staticmethod
    async def _path_current(call, path):
        for parent, child in zip(path, path[1:]):
            metadata = await call('get_file_metadata', {'fileId': child, 'excludeContentSnippets': True})
            if _folder_metadata(metadata) is None or metadata['id'] != child or metadata.get('parentId') != parent:
                return False
        return True

    async def _find(self, call, folders, terms, start_date, end_date):
        text = ' or '.join(f"fullText contains '{word}'" for word in sorted(terms)[:6])
        conditions = [f'({text})']
        for value, operator, time in [(start_date, '>=', '00:00:00Z'), (end_date, '<=', '23:59:59.999999Z')]:
            if value:
                conditions.append(f"modifiedTime {operator} '{date.fromisoformat(value).isoformat()}T{time}'")
        match = ' and '.join(conditions)
        pending = deque((folder, (folder['folder_id'],)) for folder in folders)
        visited, files = set(), []
        for _ in range(_MAX_FIND_FOLDERS):
            if not pending:
                break
            folder, path = pending.popleft()
            parent = path[-1]
            if (folder['id'], parent) in visited:
                continue
            visited.add((folder['id'], parent))
            descendants = f"mimeType = '{_FOLDER_TYPE}' or " if len(path) < _MAX_PATH_LENGTH else ''
            result = await call(
                'search_files',
                {
                    'query': f"parentId = '{parent}' and trashed = false and ({descendants}({match}))",
                    'pageSize': 24,
                    'excludeContentSnippets': True,
                },
            )
            entries = result.get('files', [])
            if not isinstance(entries, list):
                raise DriveUnavailable('Drive search returned an unrecognized result.')
            path_verified = len(path) == 1
            for entry in entries[:24]:
                if (
                    descendants
                    and _folder_metadata(entry)
                    and entry.get('parentId') == parent
                    and entry['id'] not in path
                ):
                    pending.append((folder, (*path, entry['id'])))
                if not _file_in_folder(entry, parent):
                    continue
                try:
                    if not path_verified:
                        path_verified = await self._path_current(call, path)
                        if not path_verified:
                            break
                    source = await self._read(call, (folder,), entry['id'], path=path)
                except McpToolUnavailable:
                    continue
                if source and not any(file['id'] == source['id'] for file in files):
                    files.append(source)
                    if len(files) == _MAX_FIND_FILES:
                        return files
        return files

    async def _retrieve(self, call, folders, terms, *, selected_files=None):
        clauses = ' or '.join(f"fullText contains '{word}'" for word in sorted(terms)[:6])
        files = []
        for folder in folders:
            parent = folder['folder_id']
            if selected_files is not None and parent in selected_files:
                for file_id in selected_files[parent]:
                    try:
                        source = await self._read(call, (folder,), file_id)
                    except McpToolUnavailable:
                        continue
                    if source and terms & _terms(source['title'] + ' ' + source['content']):
                        files.append(source)
                        if len(files) == _MAX_FILES:
                            return files
                continue
            result = await call(
                'search_files',
                {
                    'query': f"parentId = '{parent}' and trashed = false and ({clauses})",
                    'pageSize': 8,
                    'excludeContentSnippets': True,
                },
            )
            found = result.get('files', [])
            if not isinstance(found, list):
                raise DriveUnavailable('Drive search returned an unrecognized result.')
            seen = set()
            for file in found[:8]:
                if _file_in_folder(file, parent) and file['id'] not in seen:
                    seen.add(file['id'])
                    try:
                        source = await self._read(call, (folder,), file['id'])
                    except McpToolUnavailable:
                        continue
                    if source:
                        files.append(source)
                    if len(files) == _MAX_FILES:
                        return files
        return files

    async def answer(self, bearer, account_token, organization_id, question):
        evidence = await self.retrieve(bearer, account_token, organization_id, question)
        return await answer_from_evidence(
            question.strip(), [(None, evidence)] if evidence else [], self._generate, no_answer=_NO_ANSWER
        )

    async def retrieve(
        self,
        bearer,
        account_token,
        organization_id,
        question,
        *,
        limit=_CONTEXT_LIMIT,
        nested=False,
        selected_files=None,
        start_date=None,
        end_date=None,
        approval=None,
    ):
        question = normalize_question(question)
        member_id, folders = self._folders(bearer, organization_id)
        terms = _terms(question)
        if not folders or not terms:
            return None

        async def approve_selected_read(prompt):
            def current():
                actual_member, visible = self._folders(bearer, organization_id)
                if actual_member != member_id or not all(folder in visible for folder in folders):
                    raise PermissionError('Drive access changed while waiting for approval.')

            current()
            choice = await approval(prompt)
            current()
            return choice

        form = approve_selected_read if approval is not None else None
        delegation_options = {'approval': form} if form is not None else {}

        async def retrieve(call):
            eligible = folders[:_MAX_FOLDERS]
            if nested:
                return await self._find(call, eligible, terms, start_date, end_date)
            return await self._retrieve(call, eligible, terms, selected_files=selected_files)

        account_id, files = await self._delegated(bearer, account_token, retrieve, **delegation_options)
        ranked = []
        for file in files:
            content = file['content']
            for offset in range(0, len(content), _CHUNK_SIZE):
                chunk = content[offset : offset + _CHUNK_SIZE].strip()
                score = len(terms & (_terms(chunk) | _terms(file['title'])))
                if score and chunk:
                    ranked.append(
                        (
                            score,
                            file,
                            {
                                'resource': 'document:' + file['folder']['id'] + '/' + file['id'],
                                'chunk_id': offset // _CHUNK_SIZE,
                                'title': file['title'],
                                'source_id': _LINK_PREFIX + file['id'],
                                'version': file['version'],
                                'content': chunk,
                                'updated_at': file['updated_at'],
                            },
                        )
                    )
        selected = sorted(ranked, key=lambda row: row[0], reverse=True)[:limit]
        if not selected:
            return None
        records = [record for _, _, record in selected]
        used = {(file['folder']['id'], file['id']): file for _, file, _ in selected}.values()

        def relay_access_current():
            current_member, current_folders = self._folders(bearer, organization_id)
            return current_member == member_id and all(file['folder'] in current_folders for file in used)

        async def drive_access_current(call):
            for file in used:
                path = file['path']
                if path and not await self._path_current(call, path):
                    return False
                if await self._read(call, (file['folder'],), file['id'], path=path) != file:
                    return False
            return True

        async def provider_current():
            try:
                _, current = await self._delegated(
                    bearer, account_token, drive_access_current, expected_account=account_id, **delegation_options
                )
                return current is True
            except DriveUnavailable:
                return False

        return Evidence(records, relay_access_current, provider_current)

    async def read_citation(
        self, bearer, account_token, organization_id, source_id, version, chunk_id, *, selected_files=None
    ):
        """Read the exact cited version through the member's current Drive grant."""
        if (
            not isinstance(source_id, str)
            or not source_id.startswith(_LINK_PREFIX)
            or not _ID.fullmatch(file_id := source_id[len(_LINK_PREFIX) :])
            or file_id == 'root'
            or not isinstance(version, str)
            or not re.fullmatch(r'[0-9a-f]{64}', version)
            or type(chunk_id) is not int
            or not 0 <= chunk_id <= (_MAX_TEXT - 1) // _CHUNK_SIZE
        ):
            raise ValueError('Invalid Drive citation.')
        member, folders = self._folders(bearer, organization_id)
        if selected_files is not None:
            folders = [
                folder
                for folder in folders
                if folder['folder_id'] not in selected_files or file_id in selected_files[folder['folder_id']]
            ]
        if not folders:
            raise PermissionError('Citation unavailable.')

        async def read(call):
            return await self._read(call, folders, file_id)

        try:
            _, file = await self._delegated(bearer, account_token, read)
        except DriveUnavailable:
            raise PermissionError('Citation unavailable.') from None
        if file is not None and file['version'] == version:
            offset = chunk_id * _CHUNK_SIZE
            chunk = file['content'][offset : offset + _CHUNK_SIZE].strip()
            current_member, current_folders = self._folders(bearer, organization_id)
            if chunk and current_member == member and file['folder'] in current_folders:
                return {'text': chunk}
        raise PermissionError('Citation unavailable.')
