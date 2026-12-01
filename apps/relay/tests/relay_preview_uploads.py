"""Local text indexing for fictional files in the organization preview."""

import asyncio
import re
import textwrap
from hashlib import blake2b
from pathlib import PurePath

from knowledge_answer import Evidence
from upload_rag import UploadKnowledge

PREVIEW_UPLOAD_BYTES = 8192
_DIMENSIONS = 2048
_MODEL = 'relay-preview-terms-v1'
_MIME_TYPES = {'.txt': 'text/plain', '.md': 'text/markdown', '.markdown': 'text/markdown'}
_STOP = frozenset(
    {
        'the',
        'what',
        'which',
        'who',
        'where',
        'when',
        'how',
        'and',
        'for',
        'are',
        'with',
        'this',
        'from',
        'about',
        'does',
        'was',
        'can',
        'tell',
        'could',
        'please',
    }
)


def _terms(text):
    return set(re.findall(r'[^\W_]{3,}', text.casefold())) - _STOP


def _vector(text):
    counts = [0] * _DIMENSIONS
    for term in _terms(text):
        digest = int.from_bytes(blake2b(term.encode('utf-8'), digest_size=2).digest(), 'big')
        counts[1 + digest % (_DIMENSIONS - 1)] = 1
    if not any(counts):
        counts[0] = 1
    return counts


async def _ingest(file_name, data, _mime_type, object_id):
    parts = textwrap.wrap(data.decode('utf-8'), width=1200, expand_tabs=False, replace_whitespace=False)
    return [
        {
            'metadata': {'objectId': object_id, 'chunkId': number},
            'page_content': part,
            'embedding': _vector(PurePath(file_name).stem + ' ' + part),
            'embedding_model': _MODEL,
        }
        for number, part in enumerate(parts)
    ]


async def _embed(question):
    return _MODEL, _vector(question)


class _PreviewFga:
    @staticmethod
    def check(**_):
        return True


class PreviewUploads:
    """Index local files with deterministic embeddings and the real upload access checks."""

    def __init__(self, path, memberships, generate):
        self.knowledge = UploadKnowledge(
            path, memberships, _PreviewFga(), _ingest, _embed, generate, model=_MODEL, dimensions=_DIMENSIONS
        )

    def add_preview_upload(self, bearer, organization_id, file_name, text, project_id):
        if not isinstance(file_name, str) or not isinstance(text, str) or len(text) > PREVIEW_UPLOAD_BYTES:
            raise ValueError('Choose a fictional text or Markdown file up to 8 KiB.')
        mime_type = _MIME_TYPES.get(PurePath(file_name).suffix.lower())
        data = text.encode('utf-8')
        if (
            mime_type is None
            or not 1 <= len(data) <= PREVIEW_UPLOAD_BYTES
            or not text.strip()
            or any(ord(char) < 32 and char not in '\t\n\r' for char in text)
        ):
            raise ValueError('Choose a fictional text or Markdown file up to 8 KiB.')
        return asyncio.run(
            self.knowledge.upload(
                bearer, organization_id, file_name=file_name, data=data, mime_type=mime_type, project_id=project_id
            )
        )

    def list_preview_uploads(self, bearer, organization_id):
        return self.knowledge.list_uploads(bearer, organization_id)

    def remove_preview_upload(self, bearer, organization_id, document_id, expected_version):
        return self.knowledge.remove_upload(bearer, organization_id, document_id, expected_version)


class PreviewUploadSource:
    """Keep the original sample handbook alongside indexed preview files."""

    def __init__(self, uploads, handbook):
        self._uploads, self._handbook = uploads, handbook

    async def retrieve(self, bearer, organization_id, question, *, limit):
        indexed = await self._uploads.retrieve(bearer, organization_id, question)
        query = _terms(question)
        # Hash collisions in the test embedder must not turn unrelated uploads into evidence.
        records = (
            [
                record
                for record in indexed.records
                if query & _terms(PurePath(record['title']).stem + ' ' + record['content'])
            ][:limit]
            if indexed
            else []
        )
        remaining = limit - len(records)
        sample = (
            await self._handbook.retrieve(bearer, organization_id, question, limit=remaining) if remaining else None
        )
        if not records:
            return sample
        if sample is None:
            return Evidence(records, indexed.relay_current)
        return Evidence(records + sample.records, lambda: indexed.relay_current() and sample.relay_current())
