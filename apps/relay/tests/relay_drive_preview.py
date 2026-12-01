"""Operator-selected Drive folders in the local Relay pilot."""

import asyncio
import re
from collections import deque

from authorization import AuthorizationUnavailable
from drive_knowledge import DriveKnowledge, DriveUnavailable
from knowledge_answer import answer_from_evidence
from relay_chat_preview import _answer_sample, verified_citation_history

_FOLDER_ID = re.compile(r'[A-Za-z0-9_-]{1,150}')
_PROJECT_ID = re.compile(r'[a-f0-9]{32}')


def _valid_folder(value):
    return isinstance(value, str) and value != 'root' and _FOLDER_ID.fullmatch(value) is not None


class PreviewDrive:
    def __init__(
        self,
        memberships,
        folder_path,
        organization_id,
        accounts,
        vault,
        check_viewer,
        *,
        background=None,
        selected_folders=None,
        selected_files=None,
    ):
        if selected_folders is not None and (
            not isinstance(selected_folders, dict)
            or any(
                not _valid_folder(folder)
                or (project is not None and (not isinstance(project, str) or not _PROJECT_ID.fullmatch(project)))
                for folder, project in selected_folders.items()
            )
        ):
            raise ValueError('Configure explicit Drive folder and Relay project IDs.')
        self._memberships = memberships
        self._folder_path = folder_path
        self._organization_id = organization_id
        self._check_viewer = check_viewer
        self._selected_folders = dict(selected_folders) if selected_folders is not None else None
        self._selected_files = selected_files
        self._knowledge = DriveKnowledge(
            self, self, accounts, vault, _answer_sample, background=None if self.selected_mode else background
        )
        self._owner_knowledge = (
            DriveKnowledge(self, self, accounts, vault, _answer_sample, background=background)
            if self.selected_mode and background is not None
            else None
        )
        self._issued = deque(maxlen=120)

    @property
    def selected_mode(self):
        return self._selected_folders is not None

    @property
    def form_search_enabled(self):
        return self.selected_mode and bool(self._selected_files)

    def _folder(self):
        try:
            folder_id = self._folder_path.read_text(encoding='utf-8').strip()
        except OSError:
            return None
        return folder_id if _valid_folder(folder_id) else None

    def drive_folders(self, bearer, organization_id):
        if organization_id != self._organization_id:
            raise PermissionError('Drive pilot organization is unavailable.')
        member = self._memberships.membership(bearer, organization_id)
        if self.selected_mode:
            return member['id'], [
                {'id': folder, 'folder_id': folder}
                for folder, project in self._selected_folders.items()
                if project is None or project in member['project_ids']
            ]
        if member['role'] != 'owner':
            raise PermissionError('Drive pilot is limited to the designated owner.')
        folder_id = self._folder()
        return member['id'], [{'id': folder_id, 'folder_id': folder_id}] if folder_id else []

    def check(self, *, subject, relation, resource):
        if relation != 'can_view' or not isinstance(resource, str):
            return False
        folders = self._selected_folders if self.selected_mode else (self._folder(),)
        prefix, _, folder = resource.partition(':')
        if prefix != 'document' or not folder or folder not in folders:
            return False
        # DriveKnowledge obtained this member ID and source from the verified local pilot selection.
        return self._check_viewer(subject, resource)

    def _reader(self, bearer, organization_id):
        if self._owner_knowledge is not None and organization_id == self._organization_id:
            # Background reads separately verify the original, pinned owner subject.
            if self._memberships.membership(bearer, organization_id)['role'] == 'owner':
                return self._owner_knowledge
        return self._knowledge

    async def retrieve(self, api, account, organization, question):
        return await self._reader(api, organization).retrieve(
            api, account, organization, question, limit=3, selected_files=self._selected_files
        )

    async def find(self, api, account, organization, question, *, limit, start_date=None, end_date=None, approval=None):
        return await self._reader(api, organization).retrieve(
            api,
            account,
            organization,
            question,
            limit=limit,
            # A descendant can belong to a differently scoped Relay project.
            nested=not self.selected_mode,
            selected_files=self._selected_files,
            start_date=start_date,
            end_date=end_date,
            approval=approval,
        )

    def remember(self, item):
        self._issued.append((item['source_id'], item['version'], item['chunk_id']))

    def ask(self, api, account, organization, question, *, capture=None):
        async def respond():
            evidence = await self.retrieve(api, account, organization, question)
            batches = [('drive', evidence)] if evidence else []
            return await answer_from_evidence(question.strip(), batches, _answer_sample, capture=capture)

        try:
            answer = asyncio.run(respond())
        except (AuthorizationUnavailable, DriveUnavailable) as error:
            stage = error.stage if isinstance(error, DriveUnavailable) else 'relay_authorization'
            print(f'Drive pilot check: {stage}.', flush=True)
            return {
                'answer': 'Relay could not read the approved Drive folder.',
                'citations': [],
                'unavailable': ['drive'],
                'drive_stage': stage,
            }
        for item in answer['citations']:
            self.remember(item)
        return {**answer, 'unavailable': []}

    def citation(self, api, account, organization, source_id, version, chunk_id):
        if (source_id, version, chunk_id) not in self._issued:
            raise PermissionError('Citation unavailable.')
        return self.saved_citation(api, account, organization, source_id, version, chunk_id)

    def saved_citation(self, api, account, organization, source_id, version, chunk_id):
        reader = self._reader(api, organization)
        options = {} if self._selected_files is None else {'selected_files': self._selected_files}
        return asyncio.run(reader.read_citation(api, account, organization, source_id, version, chunk_id, **options))

    def history(self, api, account, organization, references):
        return verified_citation_history(
            references, self._issued, lambda *ref: self.citation(api, account, organization, *ref)
        )
