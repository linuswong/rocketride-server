"""Organization-scoped upload and RAG workflow for a private Relay host."""

import json
import math
import sqlite3
from contextlib import closing
from uuid import uuid4

from authorization import AuthorizationUnavailable
from knowledge_answer import NO_ANSWER as NO_ANSWER
from knowledge_answer import Evidence, answer_from_evidence, normalize_question

UPLOAD_TYPES = {'text/plain', 'text/markdown'}
MAX_UPLOAD_BYTES = 1024 * 1024
MAX_CHUNKS = 256
CONTEXT_LIMIT = 6


def _unit_vector(values, dimensions):
    if (
        not isinstance(values, list)
        or len(values) != dimensions
        or any(type(value) not in (float, int) or not math.isfinite(value) for value in values)
    ):
        raise ValueError('Invalid embedding vector.')
    length = math.hypot(*values)
    if not math.isfinite(length) or not length:
        raise ValueError('Invalid embedding vector.')
    return [value / length for value in values]


class UploadKnowledge:
    """Store current upload versions and apply live membership and FGA checks.

    The application host owns the SQLite path, embedding model, and worker
    callbacks. This local index needs a protected deployment before use with
    employee data. Ingest, embed_query, and generate are async callbacks.
    """

    def __init__(self, path, memberships, fga, ingest, embed_query, generate, *, model, dimensions):
        if not isinstance(model, str) or not model or type(dimensions) is not int or dimensions < 1:
            raise ValueError('An embedding model and dimension are required.')
        self._path, self._memberships, self._fga = path, memberships, fga
        self._ingest, self._embed_query, self._generate = ingest, embed_query, generate
        self._model, self._dimensions = model, dimensions
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS uploads (
                organization_id TEXT NOT NULL,
                id TEXT NOT NULL,
                version TEXT NOT NULL,
                title TEXT NOT NULL,
                project_id TEXT,
                model TEXT NOT NULL,
                chunks TEXT NOT NULL,
                PRIMARY KEY (organization_id, id)
            )""")

    def _connect(self):
        db = sqlite3.connect(self._path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _require_admin(self, bearer, organization_id, project_id):
        member = self._memberships.membership(bearer, organization_id)
        if member['role'] not in ('owner', 'admin'):
            raise PermissionError('Upload administration requires an owner or admin.')
        if project_id is not None and not any(
            item['id'] == project_id for item in self._memberships.list_projects(bearer, organization_id)
        ):
            raise ValueError('Unknown project in this organization.')

    def _chunks(self, rows, object_id):
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CHUNKS:
            raise ValueError('Invalid upload chunks.')
        chunks = {}
        for row in rows:
            metadata = row.get('metadata') if isinstance(row, dict) else None
            if not isinstance(metadata, dict) or metadata.get('objectId') != object_id:
                raise ValueError('Upload chunk does not belong to the submitted document.')
            chunk_id, content = metadata.get('chunkId'), row.get('page_content')
            if (
                type(chunk_id) is not int
                or chunk_id < 0
                or chunk_id in chunks
                or not isinstance(content, str)
                or len(content) > 4096
                or not content.strip()
                or row.get('embedding_model') != self._model
            ):
                raise ValueError('Invalid upload chunk.')
            chunks[chunk_id] = {
                'chunk_id': chunk_id,
                'content': content,
                'vector': _unit_vector(row.get('embedding'), self._dimensions),
            }
        return list(chunks.values())

    async def upload(
        self,
        bearer,
        organization_id,
        *,
        file_name,
        data,
        mime_type,
        project_id=None,
        document_id=None,
        expected_version=None,
    ):
        self._require_admin(bearer, organization_id, project_id)
        if (
            not isinstance(file_name, str)
            or not 1 <= len(file_name.strip()) <= 160
            or any(char in file_name for char in '/\\\0')
            or not isinstance(mime_type, str)
            or mime_type not in UPLOAD_TYPES
            or not isinstance(data, bytes)
            or not 1 <= len(data) <= MAX_UPLOAD_BYTES
            or (document_id is None) != (expected_version is None)
        ):
            raise ValueError('Invalid upload.')
        if document_id is not None and self._header(organization_id, document_id, expected_version) is None:
            raise ValueError('The upload version is no longer available.')
        object_id = str(uuid4())
        chunks = self._chunks(await self._ingest(file_name, data, mime_type, object_id), object_id)
        self._require_admin(bearer, organization_id, project_id)
        version, rows = uuid4().hex, json.dumps(chunks)
        with closing(self._connect()) as db, db:
            if document_id is None:
                document_id = uuid4().hex
                db.execute(
                    'INSERT INTO uploads (organization_id, id, version, title, project_id, model, chunks) VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (organization_id, document_id, version, file_name.strip(), project_id, self._model, rows),
                )
            elif (
                db.execute(
                    """UPDATE uploads SET version = ?, title = ?, project_id = ?, model = ?, chunks = ?
                WHERE organization_id = ? AND id = ? AND version = ?""",
                    (
                        version,
                        file_name.strip(),
                        project_id,
                        self._model,
                        rows,
                        organization_id,
                        document_id,
                        expected_version,
                    ),
                ).rowcount
                != 1
            ):
                raise ValueError('The upload version is no longer available.')
        return {'id': document_id, 'version': version}

    def list_uploads(self, bearer, organization_id):
        self._require_admin(bearer, organization_id, None)
        return [
            {key: row[key] for key in ('id', 'version', 'title', 'project_id')}
            for row in self._headers(organization_id)
        ]

    def remove_upload(self, bearer, organization_id, document_id, expected_version):
        self._require_admin(bearer, organization_id, None)
        with closing(self._connect()) as db, db:
            if (
                db.execute(
                    'DELETE FROM uploads WHERE organization_id = ? AND id = ? AND version = ?',
                    (organization_id, document_id, expected_version),
                ).rowcount
                != 1
            ):
                raise ValueError('The upload version is no longer available.')

    def _headers(self, organization_id):
        with closing(self._connect()) as db:
            return [
                dict(row)
                for row in db.execute(
                    'SELECT id, version, title, project_id, model FROM uploads WHERE organization_id = ?',
                    (organization_id,),
                )
            ]

    def _header(self, organization_id, document_id, version):
        with closing(self._connect()) as db:
            row = db.execute(
                'SELECT id, version, title, project_id, model FROM uploads WHERE organization_id = ? AND id = ? AND version = ?',
                (organization_id, document_id, version),
            ).fetchone()
        return None if row is None else dict(row)

    def _allowed(self, member, row):
        if row['project_id'] is not None and row['project_id'] not in member['project_ids']:
            return False
        try:
            decision = self._fga.check(
                subject='user:' + member['id'], relation='can_view', resource='document:' + row['id']
            )
            if type(decision) is not bool:
                raise ValueError('Invalid authorization decision.')
            return decision
        except Exception:
            raise AuthorizationUnavailable('Upload access could not be established.') from None

    def _records(self, organization_id, row):
        with closing(self._connect()) as db:
            data = db.execute(
                'SELECT chunks FROM uploads WHERE organization_id = ? AND id = ? AND version = ?',
                (organization_id, row['id'], row['version']),
            ).fetchone()
        if data is None:
            return []
        return [
            {
                **chunk,
                'resource': 'document:' + row['id'],
                'title': row['title'],
                'source_id': row['id'],
                'version': row['version'],
            }
            for chunk in json.loads(data['chunks'])
        ]

    def _current_access(self, bearer, organization_id, expected):
        member = self._memberships.membership(bearer, organization_id)
        current = {row['id']: row for row in self._headers(organization_id)}
        return all(current.get(row['id']) == row and self._allowed(member, row) for row in expected)

    async def answer(self, bearer, organization_id, question):
        evidence = await self.retrieve(bearer, organization_id, question)
        return await answer_from_evidence(question.strip(), [(None, evidence)] if evidence else [], self._generate)

    async def retrieve(self, bearer, organization_id, question, *, limit=CONTEXT_LIMIT):
        question = normalize_question(question)
        member = self._memberships.membership(bearer, organization_id)
        eligible = [
            row for row in self._headers(organization_id) if row['model'] == self._model and self._allowed(member, row)
        ]
        if not eligible:
            return None
        embedding_model, values = await self._embed_query(question)
        if embedding_model != self._model:
            raise ValueError('Query and upload embedding models do not match.')
        query = _unit_vector(values, self._dimensions)
        ranked = []
        for row in eligible:
            for record in self._records(organization_id, row):
                score = math.fsum(value * weight for value, weight in zip(record.pop('vector'), query, strict=True))
                if score > 0:
                    ranked.append((score, row, record))
        selected = sorted(ranked, key=lambda item: item[0], reverse=True)[:limit]
        if not selected:
            return None
        sources = {row['id']: row for _, row, _ in selected}
        records = [record for _, _, record in selected]
        return Evidence(records, lambda: self._current_access(bearer, organization_id, sources.values()))

    def read_citation(self, bearer, organization_id, document_id, version, chunk_id):
        member = self._memberships.membership(bearer, organization_id)
        if type(chunk_id) is not int or chunk_id < 0:
            raise ValueError('Invalid citation.')
        candidate = self._header(organization_id, document_id, version)
        if candidate is not None and self._allowed(member, candidate):
            for record in self._records(organization_id, candidate):
                if record['chunk_id'] == chunk_id and self._current_access(bearer, organization_id, [candidate]):
                    record.pop('vector')
                    return record
        raise PermissionError('Citation unavailable.')
