"""Relay organization membership operations for an authenticated server host."""

import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from uuid import UUID, uuid4

import requests

INVITE_LIFETIME = 7 * 24 * 60 * 60
MEMBER_LEVELS = ('manager', 'intern')
ASSIGNABLE_ROLES = ('admin', 'member', *MEMBER_LEVELS)
SOURCE_TABLES = {'drive': 'drive_folders', 'slack': 'slack_channels', 'notion': 'notion_pages'}
SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS organizations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memberships (
    organization_id TEXT NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    issuer TEXT NOT NULL,
    subject TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'member')),
    email TEXT,
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, issuer, subject)
);
CREATE TABLE IF NOT EXISTS projects (
    organization_id TEXT NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (organization_id, id)
);
CREATE TABLE IF NOT EXISTS project_members (
    organization_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    PRIMARY KEY (organization_id, project_id, member_id),
    FOREIGN KEY (organization_id, project_id) REFERENCES projects (organization_id, id) ON DELETE CASCADE,
    FOREIGN KEY (organization_id, member_id) REFERENCES memberships (organization_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS invitations (
    digest TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL,
    issued_by TEXT NOT NULL,
    email TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'member')),
    project_ids TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    used_at INTEGER,
    FOREIGN KEY (organization_id, issued_by) REFERENCES memberships (organization_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS drive_folders (
    organization_id TEXT NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    folder_id TEXT NOT NULL,
    project_id TEXT,
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, folder_id),
    FOREIGN KEY (organization_id, project_id) REFERENCES projects (organization_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS slack_channels (
    organization_id TEXT NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    project_id TEXT,
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, workspace_id, channel_id),
    FOREIGN KEY (organization_id, project_id) REFERENCES projects (organization_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS notion_pages (
    organization_id TEXT NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    page_id TEXT NOT NULL,
    project_id TEXT,
    PRIMARY KEY (organization_id, id),
    UNIQUE (organization_id, workspace_id, page_id),
    FOREIGN KEY (organization_id, project_id) REFERENCES projects (organization_id, id) ON DELETE CASCADE
);
COMMIT;
"""


class MembershipAuthenticationError(PermissionError):
    """The organization operation could not verify its caller."""


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 120:
        raise ValueError('A name of up to 120 characters is required.')
    return value.strip()


def _email(value):
    if not isinstance(value, str) or len(value) > 254:
        raise ValueError('An email address is required.')
    local, separator, domain = value.partition('@')
    if not separator or not local or not domain or '@' in domain or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError('An email address is required.')
    return local + '@' + domain.lower()


def notion_id(value):
    """Normalize a Notion UUID without accepting URLs or special MCP IDs."""
    if isinstance(value, str) and len(value) in (32, 36):
        try:
            parsed = UUID(value)
        except ValueError:
            return None
        if value.lower() in (str(parsed), parsed.hex):
            return str(parsed)
    return None


class RelayMemberships:
    """Verify the caller on each operation and scope every lookup to its organization.

    The host supplies the existing Auth0 AccessTokenValidator and a private
    SQLite path. Only the invitation issuer receives the original invite code.
    """

    def __init__(self, database_path, verifier):
        self._path = database_path
        self._verifier = verifier
        with self._database() as db:
            db.executescript(SCHEMA)
        with self._database(write=True) as db:
            # Keep the existing privilege columns and foreign keys intact on preview databases.
            for table in ('memberships', 'invitations'):
                columns = {row['name'] for row in db.execute(f'PRAGMA table_info({table})')}
                if 'member_level' not in columns:
                    db.execute(
                        f'ALTER TABLE {table} ADD COLUMN member_level TEXT '
                        "CHECK (member_level IS NULL OR (role = 'member' AND member_level IN ('manager', 'intern')))"
                    )
            columns = {row['name'] for row in db.execute('PRAGMA table_info(invitations)')}
            if 'invite_id' not in columns:
                db.execute('ALTER TABLE invitations ADD COLUMN invite_id TEXT')
                db.execute('UPDATE invitations SET invite_id = lower(hex(randomblob(16)))')
            db.execute('CREATE UNIQUE INDEX IF NOT EXISTS invitations_invite_id ON invitations (invite_id)')

    @contextmanager
    def _database(self, *, write=False):
        with closing(sqlite3.connect(self._path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys = ON')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db

    @staticmethod
    def _find_member(db, organization_id, identity):
        return db.execute(
            """SELECT id, COALESCE(member_level, role) AS role FROM memberships
            WHERE organization_id = ? AND issuer = ? AND subject = ?""",
            (organization_id, identity.issuer, identity.subject),
        ).fetchone()

    def _require_member(self, db, organization_id, identity, *, administer=False):
        member = self._find_member(db, organization_id, identity)
        if member is None or (administer and member['role'] not in ('owner', 'admin')):
            raise PermissionError('Organization access denied.')
        return member

    @staticmethod
    def _require_project(db, organization_id, project_id):
        if project_id is not None and (
            not isinstance(project_id, str)
            or db.execute(
                'SELECT 1 FROM projects WHERE organization_id = ? AND id = ?', (organization_id, project_id)
            ).fetchone()
            is None
        ):
            raise ValueError('Unknown project in this organization.')

    def _verified_email(self, bearer, identity):
        try:
            response = requests.get(
                self._verifier.issuer + 'userinfo',
                headers={'Authorization': 'Bearer ' + bearer},
                timeout=self._verifier.timeout,
                allow_redirects=False,
            )
            if response.status_code == 200:
                profile = response.json()
                if profile.get('sub') == identity.subject and profile.get('email_verified') is True:
                    return _email(profile.get('email'))
        except (requests.RequestException, AttributeError, ValueError):
            pass
        raise PermissionError('A verified Auth0 email is required.')

    def _authenticate(self, bearer):
        try:
            return self._verifier.verify(bearer)
        except Exception:
            raise MembershipAuthenticationError('Relay could not verify the employee session.') from None

    def create_organization(self, bearer, name):
        identity = self._authenticate(bearer)
        organization_id, member_id, name = uuid4().hex, uuid4().hex, _name(name)
        with self._database(write=True) as db:
            db.execute('INSERT INTO organizations (id, name) VALUES (?, ?)', (organization_id, name))
            db.execute(
                "INSERT INTO memberships (organization_id, id, issuer, subject, role) VALUES (?, ?, ?, ?, 'owner')",
                (organization_id, member_id, identity.issuer, identity.subject),
            )
        return {'id': organization_id, 'name': name, 'role': 'owner'}

    def list_organizations(self, bearer):
        identity = self._authenticate(bearer)
        with self._database() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT o.id, o.name, COALESCE(m.member_level, m.role) AS role FROM organizations o
                    JOIN memberships m ON m.organization_id = o.id
                    WHERE m.issuer = ? AND m.subject = ? ORDER BY o.name, o.id""",
                    (identity.issuer, identity.subject),
                )
            ]

    def membership(self, bearer, organization_id):
        identity = self._authenticate(bearer)
        with self._database() as db:
            member = self._require_member(db, organization_id, identity)
            projects = db.execute(
                'SELECT project_id FROM project_members WHERE organization_id = ? AND member_id = ? ORDER BY project_id',
                (organization_id, member['id']),
            )
            return {**dict(member), 'project_ids': [row['project_id'] for row in projects]}

    def list_members(self, bearer, organization_id):
        identity = self._authenticate(bearer)
        with self._database() as db:
            self._require_member(db, organization_id, identity, administer=True)
            members = {
                row['id']: {**dict(row), 'project_ids': []}
                for row in db.execute(
                    """SELECT id, COALESCE(member_level, role) AS role, email FROM memberships
                    WHERE organization_id = ? ORDER BY email, id""",
                    (organization_id,),
                )
            }
            for grant in db.execute(
                'SELECT member_id, project_id FROM project_members WHERE organization_id = ? ORDER BY project_id',
                (organization_id,),
            ):
                members[grant['member_id']]['project_ids'].append(grant['project_id'])
            return list(members.values())

    def create_project(self, bearer, organization_id, name):
        identity = self._authenticate(bearer)
        project = {'id': uuid4().hex, 'name': _name(name)}
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            db.execute(
                'INSERT INTO projects (organization_id, id, name) VALUES (?, ?, ?)',
                (organization_id, project['id'], project['name']),
            )
        return project

    def list_projects(self, bearer, organization_id):
        identity = self._authenticate(bearer)
        with self._database() as db:
            member = self._require_member(db, organization_id, identity)
            return [
                dict(row)
                for row in db.execute(
                    """SELECT p.id, p.name FROM projects p WHERE p.organization_id = ? AND (
                        ? IN ('owner', 'admin') OR EXISTS (
                            SELECT 1 FROM project_members g
                            WHERE g.organization_id = p.organization_id AND g.project_id = p.id AND g.member_id = ?
                        )
                    ) ORDER BY p.name, p.id""",
                    (organization_id, member['role'], member['id']),
                )
            ]

    def add_drive_folder(self, bearer, organization_id, folder_id, *, project_id=None):
        identity = self._authenticate(bearer)
        if (
            not isinstance(folder_id, str)
            or folder_id == 'root'
            or not re.fullmatch(r'[A-Za-z0-9_-]{1,150}', folder_id)
        ):
            raise ValueError('An explicit Drive folder ID is required.')
        source = {'id': uuid4().hex, 'folder_id': folder_id, 'project_id': project_id}
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            self._require_project(db, organization_id, project_id)
            if not db.execute(
                """INSERT INTO drive_folders (organization_id, id, folder_id, project_id) VALUES (?, ?, ?, ?)
                   ON CONFLICT (organization_id, folder_id) DO NOTHING""",
                (organization_id, source['id'], folder_id, project_id),
            ).rowcount:
                raise ValueError('This Drive folder is already selected.')
        return source

    def remove_drive_folder(self, bearer, organization_id, source_id):
        identity = self._authenticate(bearer)
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            return bool(
                db.execute(
                    'DELETE FROM drive_folders WHERE organization_id = ? AND id = ?', (organization_id, source_id)
                ).rowcount
            )

    def drive_folders(self, bearer, organization_id, *, administer=False):
        """Return selected folders and the member ID from the same transaction."""
        identity = self._authenticate(bearer)
        with self._database() as db:
            member = self._require_member(db, organization_id, identity, administer=administer)
            folders = db.execute(
                """SELECT f.id, f.folder_id, f.project_id FROM drive_folders f WHERE f.organization_id = ? AND (
                    ? OR f.project_id IS NULL OR EXISTS (
                        SELECT 1 FROM project_members g WHERE g.organization_id = f.organization_id
                        AND g.project_id = f.project_id AND g.member_id = ?
                    )
                ) ORDER BY f.id""",
                (organization_id, administer, member['id']),
            )
            return member['id'], [dict(row) for row in folders]

    def add_slack_channel(self, bearer, organization_id, workspace_id, channel_id, *, project_id=None):
        identity = self._authenticate(bearer)
        if (
            not isinstance(workspace_id, str)
            or not re.fullmatch(r'T[A-Z0-9]{1,31}', workspace_id)
            or not isinstance(channel_id, str)
            or not re.fullmatch(r'[CG][A-Z0-9]{1,31}', channel_id)
        ):
            raise ValueError('An explicit Slack workspace and channel are required.')
        source = {'id': uuid4().hex, 'workspace_id': workspace_id, 'channel_id': channel_id, 'project_id': project_id}
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            self._require_project(db, organization_id, project_id)
            if not db.execute(
                """INSERT INTO slack_channels (organization_id, id, workspace_id, channel_id, project_id)
                   VALUES (?, ?, ?, ?, ?) ON CONFLICT (organization_id, workspace_id, channel_id) DO NOTHING""",
                (organization_id, source['id'], workspace_id, channel_id, project_id),
            ).rowcount:
                raise ValueError('This Slack channel is already selected.')
        return source

    def remove_slack_channel(self, bearer, organization_id, source_id):
        identity = self._authenticate(bearer)
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            return bool(
                db.execute(
                    'DELETE FROM slack_channels WHERE organization_id = ? AND id = ?', (organization_id, source_id)
                ).rowcount
            )

    def slack_channels(self, bearer, organization_id, *, administer=False):
        """Return selected channels and the member ID from the same transaction."""
        identity = self._authenticate(bearer)
        with self._database() as db:
            member = self._require_member(db, organization_id, identity, administer=administer)
            channels = db.execute(
                """SELECT c.id, c.workspace_id, c.channel_id, c.project_id FROM slack_channels c
                WHERE c.organization_id = ? AND (? OR c.project_id IS NULL OR EXISTS (
                    SELECT 1 FROM project_members g WHERE g.organization_id = c.organization_id
                    AND g.project_id = c.project_id AND g.member_id = ?
                )) ORDER BY c.id""",
                (organization_id, administer, member['id']),
            )
            return member['id'], [dict(row) for row in channels]

    def add_notion_page(self, bearer, organization_id, workspace_id, page_id, *, project_id=None):
        identity = self._authenticate(bearer)
        workspace_id, page_id = notion_id(workspace_id), notion_id(page_id)
        if workspace_id is None or page_id is None:
            raise ValueError('An explicit Notion workspace and page are required.')
        source = {'id': uuid4().hex, 'workspace_id': workspace_id, 'page_id': page_id, 'project_id': project_id}
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            self._require_project(db, organization_id, project_id)
            if not db.execute(
                """INSERT INTO notion_pages (organization_id, id, workspace_id, page_id, project_id)
                   VALUES (?, ?, ?, ?, ?) ON CONFLICT (organization_id, workspace_id, page_id) DO NOTHING""",
                (organization_id, source['id'], workspace_id, page_id, project_id),
            ).rowcount:
                raise ValueError('This Notion page is already selected.')
        return source

    def remove_notion_page(self, bearer, organization_id, source_id):
        identity = self._authenticate(bearer)
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            return bool(
                db.execute(
                    'DELETE FROM notion_pages WHERE organization_id = ? AND id = ?', (organization_id, source_id)
                ).rowcount
            )

    def notion_pages(self, bearer, organization_id, *, administer=False):
        """Return selected pages and the member ID from the same transaction."""
        identity = self._authenticate(bearer)
        with self._database() as db:
            member = self._require_member(db, organization_id, identity, administer=administer)
            pages = db.execute(
                """SELECT p.id, p.workspace_id, p.page_id, p.project_id FROM notion_pages p
                WHERE p.organization_id = ? AND (? OR p.project_id IS NULL OR EXISTS (
                    SELECT 1 FROM project_members g WHERE g.organization_id = p.organization_id
                    AND g.project_id = p.project_id AND g.member_id = ?
                )) ORDER BY p.id""",
                (organization_id, administer, member['id']),
            )
            return member['id'], [dict(row) for row in pages]

    def set_source_project(self, bearer, organization_id, provider, source_id, *, expected_project_id, project_id):
        identity = self._authenticate(bearer)
        table = SOURCE_TABLES.get(provider) if isinstance(provider, str) else None
        if table is None or not isinstance(source_id, str) or not re.fullmatch(r'[0-9a-f]{32}', source_id):
            raise ValueError('Invalid source selection.')
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            self._require_project(db, organization_id, expected_project_id)
            self._require_project(db, organization_id, project_id)
            if not db.execute(
                f'UPDATE {table} SET project_id = ? WHERE organization_id = ? AND id = ? AND project_id IS ?',
                (project_id, organization_id, source_id, expected_project_id),
            ).rowcount:
                raise ValueError('The source selection changed.')

    def invite(self, bearer, organization_id, email, *, role='member', project_ids=()):
        identity = self._authenticate(bearer)
        email = _email(email)
        if (
            role not in ASSIGNABLE_ROLES
            or not isinstance(project_ids, (list, tuple))
            or any(not isinstance(project_id, str) for project_id in project_ids)
        ):
            raise ValueError('Invalid starting role or project groups.')
        project_ids = tuple(dict.fromkeys(project_ids))
        code = secrets.token_urlsafe(32)
        digest = hashlib.sha256(code.encode()).hexdigest()
        member_level = role if role in MEMBER_LEVELS else None
        with self._database(write=True) as db:
            actor = self._require_member(db, organization_id, identity, administer=True)
            if role == 'admin' and actor['role'] != 'owner':
                raise PermissionError('Only an owner can invite an administrator.')
            for project_id in project_ids:
                if not db.execute(
                    'SELECT 1 FROM projects WHERE organization_id = ? AND id = ?', (organization_id, project_id)
                ).fetchone():
                    raise ValueError('Invalid starting project group.')
            expires_at = int(time.time()) + INVITE_LIFETIME
            db.execute(
                """INSERT INTO invitations (digest, invite_id, organization_id, issued_by, email, role, member_level,
                project_ids, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    digest,
                    uuid4().hex,
                    organization_id,
                    actor['id'],
                    email,
                    'member' if member_level else role,
                    member_level,
                    json.dumps(project_ids),
                    expires_at,
                ),
            )
        return {'code': code, 'expires_at': expires_at}

    def list_invitations(self, bearer, organization_id):
        identity = self._authenticate(bearer)
        with self._database() as db:
            self._require_member(db, organization_id, identity, administer=True)
            return [
                {**dict(row), 'project_ids': json.loads(row['project_ids'])}
                for row in db.execute(
                    """SELECT invite_id AS id, email, COALESCE(member_level, role) AS role, project_ids, expires_at
                    FROM invitations WHERE organization_id = ? AND expires_at > ? AND used_at IS NULL
                    ORDER BY expires_at, invite_id""",
                    (organization_id, int(time.time())),
                )
            ]

    def revoke_invitation(self, bearer, organization_id, invitation_id):
        identity = self._authenticate(bearer)
        if not isinstance(invitation_id, str) or not re.fullmatch(r'[0-9a-f]{32}', invitation_id):
            raise ValueError('Invalid invitation ID.')
        with self._database(write=True) as db:
            actor = self._require_member(db, organization_id, identity, administer=True)
            if not db.execute(
                """DELETE FROM invitations WHERE organization_id = ? AND invite_id = ? AND expires_at > ?
                AND used_at IS NULL AND (role != 'admin' OR ?)""",
                (organization_id, invitation_id, int(time.time()), actor['role'] == 'owner'),
            ).rowcount:
                raise PermissionError('Invitation unavailable.')

    def accept_invitation(self, bearer, code):
        identity = self._authenticate(bearer)
        if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', code):
            raise PermissionError('Invitation unavailable.')
        email = self._verified_email(bearer, identity)
        digest = hashlib.sha256(code.encode()).hexdigest()
        with self._database(write=True) as db:
            now = int(time.time())
            invite = db.execute(
                """SELECT i.organization_id, i.role, i.member_level, i.project_ids FROM invitations i
                JOIN memberships m ON m.organization_id = i.organization_id AND m.id = i.issued_by
                WHERE i.digest = ? AND i.email = ? AND i.expires_at > ? AND i.used_at IS NULL
                AND (m.role = 'owner' OR (m.role = 'admin' AND i.role = 'member'))""",
                (digest, email, now),
            ).fetchone()
            if invite is None:
                raise PermissionError('Invitation unavailable.')
            organization_id, member_id = invite['organization_id'], uuid4().hex
            if self._find_member(db, organization_id, identity) is not None:
                raise PermissionError('Invitation unavailable.')
            db.execute(
                """INSERT INTO memberships (organization_id, id, issuer, subject, role, member_level, email)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    organization_id,
                    member_id,
                    identity.issuer,
                    identity.subject,
                    invite['role'],
                    invite['member_level'],
                    email,
                ),
            )
            db.executemany(
                'INSERT INTO project_members (organization_id, project_id, member_id) VALUES (?, ?, ?)',
                ((organization_id, project_id, member_id) for project_id in json.loads(invite['project_ids'])),
            )
            db.execute('UPDATE invitations SET used_at = ? WHERE digest = ?', (now, digest))
        return {
            'organization_id': organization_id,
            'member_id': member_id,
            'role': invite['member_level'] or invite['role'],
        }

    def set_member_role(self, bearer, organization_id, member_id, *, role):
        identity = self._authenticate(bearer)
        if role not in ASSIGNABLE_ROLES:
            raise ValueError('Choose Admin, Manager, Employee, or Intern.')
        member_level = role if role in MEMBER_LEVELS else None
        privilege = 'member' if member_level else role
        with self._database(write=True) as db:
            actor = self._require_member(db, organization_id, identity, administer=True)
            if actor['role'] != 'owner':
                raise PermissionError('Only an owner can change organization roles.')
            scope = (organization_id, member_id)
            target = db.execute(
                'SELECT role, member_level FROM memberships WHERE organization_id = ? AND id = ?', scope
            ).fetchone()
            if target is None or target['role'] == 'owner':
                raise PermissionError('Organization access denied.')
            if target['role'] == privilege and target['member_level'] == member_level:
                return
            db.execute(
                'UPDATE memberships SET role = ?, member_level = ? WHERE organization_id = ? AND id = ?',
                (privilege, member_level, *scope),
            )
            if target['role'] == 'admin' and privilege == 'member':
                db.execute(
                    'DELETE FROM invitations WHERE organization_id = ? AND issued_by = ? AND used_at IS NULL', scope
                )

    def set_project_member(self, bearer, organization_id, project_id, member_id, *, present):
        identity = self._authenticate(bearer)
        if type(present) is not bool:
            raise ValueError('Project membership requires a boolean decision.')
        with self._database(write=True) as db:
            self._require_member(db, organization_id, identity, administer=True)
            scope = (organization_id, project_id, member_id)
            if not db.execute(
                """SELECT 1 FROM projects p JOIN memberships m ON p.organization_id = m.organization_id
                WHERE p.organization_id = ? AND p.id = ? AND m.id = ?""",
                scope,
            ).fetchone():
                raise ValueError('Invalid project or organization member.')
            if present:
                db.execute(
                    """INSERT INTO project_members (organization_id, project_id, member_id) VALUES (?, ?, ?)
                    ON CONFLICT (organization_id, project_id, member_id) DO NOTHING""",
                    scope,
                )
            else:
                db.execute(
                    'DELETE FROM project_members WHERE organization_id = ? AND project_id = ? AND member_id = ?',
                    scope,
                )

    def remove_member(self, bearer, organization_id, member_id):
        identity = self._authenticate(bearer)
        with self._database(write=True) as db:
            actor = self._require_member(db, organization_id, identity, administer=True)
            target = db.execute(
                'SELECT role FROM memberships WHERE organization_id = ? AND id = ?', (organization_id, member_id)
            ).fetchone()
            if target is None or target['role'] == 'owner' or (target['role'] == 'admin' and actor['role'] != 'owner'):
                raise PermissionError('Organization access denied.')
            db.execute('DELETE FROM memberships WHERE organization_id = ? AND id = ?', (organization_id, member_id))
