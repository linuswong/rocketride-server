"""Private conversation persistence primitives for Relay's local preview.

Only trusted server code may append turns. This module is not an HTTP handler.
A host must record all model-input dependencies and supply a current access
check before exposing stored content or using it as model context.
"""

import json
import time
from uuid import uuid4

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chat_conversations (
    organization_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    id TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (organization_id, member_id, id),
    FOREIGN KEY (organization_id, member_id)
        REFERENCES memberships (organization_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS chat_turns (
    organization_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    id TEXT NOT NULL,
    payload TEXT NOT NULL,
    dependencies TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    sequence INTEGER NOT NULL,
    PRIMARY KEY (organization_id, member_id, conversation_id, id),
    UNIQUE (organization_id, member_id, conversation_id, sequence),
    FOREIGN KEY (organization_id, member_id, conversation_id)
        REFERENCES chat_conversations (organization_id, member_id, id) ON DELETE CASCADE
);
"""


def _bounded_json(value, limit):
    try:
        result = json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError('Invalid conversation data.') from None
    if len(result.encode('utf-8')) > limit:
        raise ValueError('Conversation data is too large.')
    return result


class ConversationStore:
    """Persist account-owned conversations in the membership database.

    Dependencies are server-owned data. The caller must never accept them from
    an untrusted client and must check every dependency before releasing a turn.
    """

    def __init__(self, memberships):
        self._memberships = memberships
        with memberships._database() as db:
            db.executescript(_SCHEMA)

    def _owner(self, db, bearer, organization_id):
        identity = self._memberships._authenticate(bearer)
        return self._memberships._require_member(db, organization_id, identity)['id']

    @staticmethod
    def _require_chat(db, organization_id, member_id, chat_id):
        row = db.execute(
            'SELECT id, title, created_at, updated_at FROM chat_conversations '
            'WHERE organization_id = ? AND member_id = ? AND id = ?',
            (organization_id, member_id, chat_id),
        ).fetchone()
        if row is None:
            raise PermissionError('Conversation unavailable.')
        return row

    def create(self, bearer, organization_id, *, chat_id=None):
        with self._memberships._database(write=True) as db:
            member = self._owner(db, bearer, organization_id)
            chat_id, now = chat_id or uuid4().hex, time.time_ns() // 1_000_000
            db.execute(
                'INSERT INTO chat_conversations VALUES (?, ?, ?, ?, ?, ?) '
                'ON CONFLICT (organization_id, member_id, id) DO NOTHING',
                (organization_id, member, chat_id, 'New chat', now, now),
            )
            return dict(self._require_chat(db, organization_id, member, chat_id))

    def list(self, bearer, organization_id):
        with self._memberships._database() as db:
            member = self._owner(db, bearer, organization_id)
            return [
                dict(row)
                for row in db.execute(
                    'SELECT id, title, created_at, updated_at FROM chat_conversations '
                    'WHERE organization_id = ? AND member_id = ? ORDER BY updated_at DESC, id',
                    (organization_id, member),
                )
            ]

    def rename(self, bearer, organization_id, chat_id, title):
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
            raise ValueError('Invalid conversation title.')
        with self._memberships._database(write=True) as db:
            member = self._owner(db, bearer, organization_id)
            self._require_chat(db, organization_id, member, chat_id)
            db.execute(
                'UPDATE chat_conversations SET title = ?, updated_at = ? '
                'WHERE organization_id = ? AND member_id = ? AND id = ?',
                (title.strip(), time.time_ns() // 1_000_000, organization_id, member, chat_id),
            )

    def delete(self, bearer, organization_id, chat_id):
        with self._memberships._database(write=True) as db:
            member = self._owner(db, bearer, organization_id)
            self._require_chat(db, organization_id, member, chat_id)
            db.execute(
                'DELETE FROM chat_conversations WHERE organization_id = ? AND member_id = ? AND id = ?',
                (organization_id, member, chat_id),
            )

    def append_trusted(self, bearer, organization_id, chat_id, turn_id, payload, dependencies):
        """Atomically append server-produced content, retrying safely by turn ID."""
        if not isinstance(turn_id, str) or not 1 <= len(turn_id) <= 128:
            raise ValueError('Invalid turn ID.')
        if not isinstance(payload, dict) or not isinstance(dependencies, list):
            raise ValueError('Invalid conversation data.')
        content, refs = _bounded_json(payload, 65536), _bounded_json(dependencies, 32768)
        with self._memberships._database(write=True) as db:
            member = self._owner(db, bearer, organization_id)
            self._require_chat(db, organization_id, member, chat_id)
            key = (organization_id, member, chat_id)
            previous = db.execute(
                'SELECT payload, dependencies FROM chat_turns '
                'WHERE organization_id = ? AND member_id = ? AND conversation_id = ? AND id = ?',
                (*key, turn_id),
            ).fetchone()
            if previous is not None:
                if previous['payload'] != content or previous['dependencies'] != refs:
                    raise ValueError('Turn ID already used.')
                return
            sequence = db.execute(
                'SELECT COALESCE(MAX(sequence), 0) + 1 FROM chat_turns '
                'WHERE organization_id = ? AND member_id = ? AND conversation_id = ?',
                key,
            ).fetchone()[0]
            now = time.time_ns() // 1_000_000
            db.execute(
                'INSERT INTO chat_turns VALUES (?, ?, ?, ?, ?, ?, ?, ?)', (*key, turn_id, content, refs, now, sequence)
            )
            db.execute(
                'UPDATE chat_conversations SET updated_at = ? WHERE organization_id = ? AND member_id = ? AND id = ?',
                (now, *key),
            )

    def read(self, bearer, organization_id, chat_id, check_dependencies, *, before=None, turn_id=None, page_size=None):
        """Return only turns whose server-recorded dependencies are currently allowed."""
        with self._memberships._database() as db:
            member = self._owner(db, bearer, organization_id)
            self._require_chat(db, organization_id, member, chat_id)
            query = (
                'SELECT id, sequence, payload, dependencies FROM chat_turns '
                'WHERE organization_id = ? AND member_id = ? AND conversation_id = ?'
            )
            args = [organization_id, member, chat_id]
            if turn_id is not None:
                query += ' AND id = ?'
                args.append(turn_id)
            if before is not None:
                query += ' AND sequence < ?'
                args.append(before)
            query += ' ORDER BY sequence DESC'
            if page_size is not None:
                query += ' LIMIT ?'
                args.append(page_size + 1)
            rows = db.execute(query, args).fetchall()

        next_before = None
        if page_size is not None and len(rows) > page_size:
            rows = rows[:page_size]
            next_before = rows[-1]['sequence']
        result = []
        for row in reversed(rows):
            try:
                allowed = check_dependencies(json.loads(row['dependencies'])) is True
            except Exception:
                allowed = False
            result.append(
                {'id': row['id'], 'payload': json.loads(row['payload'])}
                if allowed
                else {'id': row['id'], 'unavailable': True}
            )
        # Membership can change while a provider check is in flight.
        with self._memberships._database() as db:
            current = self._owner(db, bearer, organization_id)
            if current != member:
                raise PermissionError('Conversation unavailable.')
            self._require_chat(db, organization_id, current, chat_id)
        return {'turns': result, 'before': next_before} if page_size is not None else result
