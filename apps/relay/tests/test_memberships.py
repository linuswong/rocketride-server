"""Verify Relay membership operations with a real database and synthetic Auth0 credentials."""

import hashlib
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from types import SimpleNamespace

import jwt
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import rsa

import memberships
from memberships import MembershipAuthenticationError, RelayMemberships
from relay_connections import PreviewConnections
from relay_organizations_preview import PreviewOrganizations
from slack_operator import load
from slack_operator_callback import PREVIEW_ORIGIN, PREVIEW_PATH, LocalConsentCallback
from test_slack_operator_callback import tls_files as tls_files

ISSUER = 'https://relay-membership-test.auth0.com/'
AUDIENCE = 'https://relay-membership-test.example/api'


@pytest.fixture
def relay(tmp_path, monkeypatch):
    auth = load('relay_membership_test_validator', 'authentication/token_validator.py')
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update({'kid': 'test-key', 'use': 'sig'})
    profiles = {}
    requests = []

    def token(user, *, email=None, verified=True, audience=AUDIENCE):
        bearer = jwt.encode(
            {'iss': ISSUER, 'aud': audience, 'sub': user, 'exp': int(time.time()) + 300},
            key,
            algorithm='RS256',
            headers={'kid': 'test-key'},
        )
        profiles[bearer] = {'sub': user, 'email': email or f'{user}@example.test', 'email_verified': verified}
        return bearer

    def get(url, *, timeout, allow_redirects, headers=None):
        assert timeout == 5 and not allow_redirects
        requests.append(url)
        if url == ISSUER + '.well-known/jwks.json':
            assert headers is None
            return SimpleNamespace(status_code=200, json=lambda: {'keys': [jwk]})
        assert url == ISSUER + 'userinfo'
        return SimpleNamespace(status_code=200, json=lambda: profiles[headers['Authorization'].removeprefix('Bearer ')])

    monkeypatch.setattr(auth.requests, 'get', get)
    path = tmp_path / 'relay.sqlite'
    verifier = auth.AccessTokenValidator(ISSUER, AUDIENCE)
    return SimpleNamespace(
        store=RelayMemberships(path, verifier),
        path=path,
        verifier=verifier,
        token=token,
        profiles=profiles,
        requests=requests,
    )


def test_invitation_requires_verified_matching_email_and_is_single_use(relay):
    owner = relay.token('owner')
    organization = relay.store.create_organization(owner, 'Acme')['id']
    project = relay.store.create_project(owner, organization, 'Launch')['id']
    invitation = relay.store.invite(owner, organization, 'employee@EXAMPLE.TEST', project_ids=[project])
    code = invitation['code']
    employee = relay.token('employee')
    wrong_subject = relay.token('other-profile', email='employee@example.test')
    relay.profiles[wrong_subject]['sub'] = 'employee'
    for bearer in (
        relay.token('wrong'),
        relay.token('unverified', email='employee@example.test', verified=False),
        wrong_subject,
    ):
        with pytest.raises(PermissionError):
            relay.store.accept_invitation(bearer, code)
    relay.requests.clear()
    with pytest.raises(MembershipAuthenticationError):
        relay.store.accept_invitation(relay.token('employee', audience='spa-client-id'), code)
    assert ISSUER + 'userinfo' not in relay.requests

    def accept():
        try:
            return relay.store.accept_invitation(employee, code)
        except PermissionError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = (pool.submit(accept), pool.submit(accept))
        accepted = [result for result in (first.result(), second.result()) if result is not None]
    assert len(accepted) == 1
    assert relay.store.membership(employee, organization) == {
        'id': accepted[0]['member_id'],
        'role': 'member',
        'project_ids': [project],
    }
    with closing(sqlite3.connect(relay.path)) as db:
        assert db.execute('SELECT digest FROM invitations').fetchone()[0] != code


def test_organizations_projects_and_live_revocation_are_isolated(relay):
    alice, bob = relay.token('alice'), relay.token('bob')
    acme = relay.store.create_organization(alice, 'Acme')
    beta = relay.store.create_organization(bob, 'Beta')
    acme_launch = relay.store.create_project(alice, acme['id'], 'Launch')['id']
    beta_launch = relay.store.create_project(bob, beta['id'], 'Launch')['id']
    with pytest.raises(ValueError, match='project group'):
        relay.store.invite(bob, beta['id'], 'alice@example.test', project_ids=[acme_launch])
    invite = relay.store.invite(bob, beta['id'], 'alice@example.test')
    member = relay.store.accept_invitation(alice, invite['code'])['member_id']
    restarted = RelayMemberships(relay.path, relay.verifier)
    assert restarted.list_organizations(alice) == [acme, {**beta, 'role': 'member'}]
    assert restarted.membership(alice, acme['id'])['role'] == 'owner'
    assert restarted.membership(alice, beta['id'])['role'] == 'member'
    assert restarted.list_projects(alice, acme['id']) == [{'id': acme_launch, 'name': 'Launch'}]
    assert restarted.list_projects(alice, beta['id']) == []
    with pytest.raises(PermissionError):
        restarted.list_members(alice, beta['id'])
    with pytest.raises(PermissionError):
        restarted.set_project_member(alice, beta['id'], beta_launch, member, present=True)
    for present in (True, False):
        with pytest.raises(ValueError, match='Invalid project or organization member'):
            restarted.set_project_member(bob, beta['id'], acme_launch, member, present=present)
    restarted.set_project_member(bob, beta['id'], beta_launch, member, present=True)
    restarted.set_project_member(bob, beta['id'], beta_launch, member, present=True)
    assert restarted.list_projects(alice, beta['id']) == [{'id': beta_launch, 'name': 'Launch'}]
    assert restarted.membership(alice, beta['id'])['project_ids'] == [beta_launch]
    assert restarted.membership(alice, acme['id'])['project_ids'] == []
    restarted.set_project_member(bob, beta['id'], beta_launch, member, present=False)
    assert restarted.membership(alice, beta['id'])['project_ids'] == []
    restarted.remove_member(bob, beta['id'], member)
    assert restarted.list_organizations(alice) == [acme]
    with pytest.raises(PermissionError):
        restarted.membership(alice, beta['id'])
    with pytest.raises(PermissionError):
        restarted.accept_invitation(alice, invite['code'])


def test_expired_invite_and_revoked_inviter_cannot_grant_access(relay, monkeypatch):
    owner, admin, employee = relay.token('owner'), relay.token('admin'), relay.token('employee')
    organization = relay.store.create_organization(owner, 'Acme')['id']
    admin_invite = relay.store.invite(owner, organization, 'admin@example.test', role='admin')
    admin_id = relay.store.accept_invitation(admin, admin_invite['code'])['member_id']
    with pytest.raises(PermissionError):
        relay.store.invite(admin, organization, 'employee@example.test', role='admin')
    owner_id = relay.store.membership(owner, organization)['id']
    with pytest.raises(PermissionError):
        relay.store.remove_member(admin, organization, owner_id)
    expired = relay.store.invite(owner, organization, 'employee@example.test')
    monkeypatch.setattr(memberships, 'time', SimpleNamespace(time=lambda: expired['expires_at']))
    with pytest.raises(PermissionError):
        relay.store.accept_invitation(employee, expired['code'])
    revoked = relay.store.invite(admin, organization, 'employee@example.test')
    relay.store.remove_member(owner, organization, admin_id)
    with pytest.raises(PermissionError):
        relay.store.accept_invitation(employee, revoked['code'])
    assert {member['role'] for member in relay.store.list_members(owner, organization)} == {'owner'}


def test_owner_can_change_roles_and_demote_with_immediate_revocation(relay):
    owner, employee, admin = (relay.token(name) for name in ('owner', 'employee', 'admin'))
    store = relay.store
    organization = store.create_organization(owner, 'Pine')['id']
    other = store.create_organization(owner, 'Other')['id']
    project = store.create_project(owner, organization, 'Launch')['id']
    owner_id = store.membership(owner, organization)['id']
    code = store.invite(owner, organization, 'employee@example.test', project_ids=[project])['code']
    employee_id = store.accept_invitation(employee, code)['member_id']
    code = store.invite(owner, organization, 'admin@example.test', role='admin')['code']
    admin_id = store.accept_invitation(admin, code)['member_id']

    for actor, org, target in (
        (employee, organization, employee_id),
        (admin, organization, employee_id),
        (owner, organization, owner_id),
        (owner, other, employee_id),
    ):
        with pytest.raises(PermissionError):
            store.set_member_role(actor, org, target, role='admin')
    with pytest.raises(ValueError, match='Choose Admin, Manager, Employee, or Intern'):
        store.set_member_role(owner, organization, employee_id, role='owner')

    store.set_member_role(owner, organization, employee_id, role='admin')
    store.set_member_role(owner, organization, employee_id, role='admin')
    assert store.membership(employee, organization) == {'id': employee_id, 'role': 'admin', 'project_ids': [project]}
    assert len(store.list_members(employee, organization)) == 3
    pending = store.invite(employee, organization, 'new@example.test')['code']
    accepted = store.invite(employee, organization, 'joined@example.test')['code']
    joined = relay.token('joined')
    store.accept_invitation(joined, accepted)
    owner_invite = store.invite(owner, organization, 'approved@example.test')['code']

    store.set_member_role(owner, organization, employee_id, role='member')
    assert store.membership(employee, organization) == {'id': employee_id, 'role': 'member', 'project_ids': [project]}
    assert store.membership(joined, organization)['role'] == 'member'
    assert store.accept_invitation(relay.token('approved'), owner_invite)['role'] == 'member'
    with pytest.raises(PermissionError):
        store.list_members(employee, organization)
    with pytest.raises(PermissionError):
        store.set_project_member(employee, organization, project, admin_id, present=True)
    new_member = relay.token('new')
    with pytest.raises(PermissionError, match='Invitation unavailable'):
        store.accept_invitation(new_member, pending)
    store.set_member_role(owner, organization, employee_id, role='admin')
    with pytest.raises(PermissionError, match='Invitation unavailable'):
        store.accept_invitation(new_member, pending)


def test_invitation_management_and_member_levels(relay):
    store = relay.store
    owner, admin, manager, intern = (relay.token(name) for name in ('owner', 'admin', 'manager', 'intern'))
    organization = store.create_organization(owner, 'Pine')['id']
    other = store.create_organization(owner, 'Other')['id']
    project = store.create_project(owner, organization, 'Launch')['id']
    store.create_project(owner, organization, 'Restricted')

    admin_signup = store.invite(owner, organization, 'admin@example.test', role='admin')
    admin_id = store.accept_invitation(admin, admin_signup['code'])['member_id']
    pending_admin = store.invite(owner, organization, 'spare-admin@example.test', role='admin')
    manager_signup = store.invite(admin, organization, 'manager@example.test', role='manager', project_ids=[project])
    intern_signup = store.invite(admin, organization, 'intern@example.test', role='intern')
    pending = {invite['role']: invite for invite in store.list_invitations(admin, organization)}
    assert set(pending) == {'admin', 'manager', 'intern'}
    assert pending['manager'] == {
        'id': pending['manager']['id'],
        'email': 'manager@example.test',
        'role': 'manager',
        'project_ids': [project],
        'expires_at': manager_signup['expires_at'],
    }
    assert pending['manager']['id'] != hashlib.sha256(manager_signup['code'].encode()).hexdigest()
    with pytest.raises(PermissionError):
        store.revoke_invitation(owner, other, pending['intern']['id'])
    with pytest.raises(PermissionError):
        store.revoke_invitation(admin, organization, pending['admin']['id'])
    store.revoke_invitation(owner, organization, pending['admin']['id'])
    with pytest.raises(PermissionError):
        store.accept_invitation(relay.token('spare-admin'), pending_admin['code'])

    manager_member = store.accept_invitation(manager, manager_signup['code'])
    store.accept_invitation(intern, intern_signup['code'])
    assert not store.list_invitations(admin, organization)
    assert store.list_organizations(manager)[0]['role'] == manager_member['role'] == 'manager'
    assert store.list_projects(manager, organization) == [{'id': project, 'name': 'Launch'}]
    assert store.list_projects(intern, organization) == []
    for bearer in (manager, intern):
        with pytest.raises(PermissionError):
            store.list_invitations(bearer, organization)
        with pytest.raises(PermissionError):
            store.revoke_invitation(bearer, organization, pending['manager']['id'])
        with pytest.raises(PermissionError):
            store.set_project_member(bearer, organization, project, admin_id, present=True)
        with pytest.raises(PermissionError):
            store.add_drive_folder(bearer, organization, 'SyntheticFolder')

    store.set_member_role(owner, organization, manager_member['member_id'], role='intern')
    assert store.membership(manager, organization)['role'] == 'intern'
    assert store.membership(manager, organization)['project_ids'] == [project]
    admin_pending = store.invite(admin, organization, 'new@example.test', role='manager')
    store.set_member_role(owner, organization, admin_id, role='manager')
    with pytest.raises(PermissionError):
        store.accept_invitation(relay.token('new'), admin_pending['code'])


def test_existing_preview_database_keeps_membership_and_pending_invitation(relay, tmp_path):
    owner, employee = (relay.token(name) for name in ('owner', 'employee'))
    path = tmp_path / 'legacy.sqlite'
    code = 'x' * 43
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(memberships.SCHEMA)
        db.execute("INSERT INTO organizations VALUES ('org', 'Legacy')")
        db.execute("INSERT INTO memberships VALUES ('org', 'owner-id', ?, 'owner', 'owner', NULL)", (ISSUER,))
        db.execute("INSERT INTO projects VALUES ('org', 'project', 'Launch')")
        db.execute(
            "INSERT INTO invitations VALUES (?, 'org', 'owner-id', 'employee@example.test', 'member', ?, ?, NULL)",
            (hashlib.sha256(code.encode()).hexdigest(), json.dumps(['project']), int(time.time()) + 3600),
        )

    pending = RelayMemberships(path, relay.verifier).list_invitations(owner, 'org')
    assert len(pending) == 1
    assert len(pending[0]['id']) == 32
    restarted = RelayMemberships(path, relay.verifier)
    assert restarted.list_invitations(owner, 'org') == pending
    assert restarted.accept_invitation(employee, code)['role'] == 'member'
    assert restarted.membership(employee, 'org')['project_ids'] == ['project']


def test_organization_preview_over_https(relay, tls_files):
    cert, key = tls_files
    owner, member, outsider = relay.token('owner'), relay.token('member'), relay.token('outsider')
    preview = PreviewConnections(None, None, validator=relay.verifier)
    with requests.Session() as session, LocalConsentCallback(cert, key, port=0, preview=preview) as server:
        session.trust_env = False
        endpoint = f'https://127.0.0.1:{server._port}{PREVIEW_PATH}'

        def call(bearer, operation, status=200, **fields):
            headers = {'Origin': PREVIEW_ORIGIN, 'Host': f'localhost:{server._port}'}
            if bearer:
                headers['Authorization'] = 'Bearer ' + bearer
            request = (
                {'action': 'check_history'}
                if operation == 'check_history'
                else {
                    'action': 'organizations',
                    'operation': operation,
                }
            )
            response = session.post(
                endpoint,
                json={**request, **fields},
                headers=headers,
                verify=str(cert),
                timeout=10,
            )
            assert response.status_code == status
            assert response.headers['Cache-Control'] == 'no-store'
            if status == 200:
                return response.json()['result']
            assert response.json() == {}
            return None

        call(owner, 'list_organizations', status=503)
        call(owner, 'preview_chat', status=503, organization_id='unused', question='Draft a Pine launch update.')
        preview._organizations = PreviewOrganizations(
            relay.store, relay.path.with_name('uploads.sqlite'), sample_sources=True
        )
        call(None, 'list_organizations', status=401)
        call('invalid-token', 'list_organizations', status=401)
        call(owner, '_database', status=400)
        call(owner, 'create_organization', status=400, name='Acme', issuer='spoofed-issuer')
        organization_id = call(owner, 'create_organization', name='Acme')['id']
        scope = {'organization_id': organization_id}
        project_id = call(owner, 'create_project', name='Launch', **scope)['id']
        invite = call(owner, 'invite', email='member@example.test', role='member', project_ids=[project_id], **scope)
        revoked = call(owner, 'invite', email='outsider@example.test', role='intern', project_ids=[], **scope)
        pending = call(owner, 'list_invitations', **scope)
        assert {item['role'] for item in pending} == {'member', 'intern'}
        invitation_id = next(item['id'] for item in pending if item['role'] == 'intern')
        call(outsider, 'revoke_invitation', status=403, invitation_id=invitation_id, **scope)
        call(owner, 'revoke_invitation', invitation_id=invitation_id, **scope)
        call(outsider, 'accept_invitation', status=403, code=revoked['code'])
        call(outsider, 'accept_invitation', status=403, code=invite['code'])
        member_id = call(member, 'accept_invitation', code=invite['code'])['member_id']
        call(member, 'accept_invitation', status=403, code=invite['code'])
        call(member, 'set_member_role', status=403, **scope, member_id=member_id, role='admin')
        call(owner, 'set_member_role', **scope, member_id=member_id, role='admin')
        assert any(row['id'] == member_id and row['role'] == 'admin' for row in call(member, 'list_members', **scope))
        call(owner, 'set_member_role', **scope, member_id=member_id, role='member')
        call(member, 'list_members', status=403, **scope)
        assert call(member, 'list_projects', **scope) == [{'id': project_id, 'name': 'Launch'}]
        roster = call(owner, 'list_members', **scope)
        assert next(row for row in roster if row['id'] == member_id)['project_ids'] == [project_id]

        for sample in ('schedule', 'coordination', 'runbook'):
            call(owner, 'add_preview_source', **scope, sample_key=sample, project_id=None)
        call(owner, 'add_preview_source', **scope, sample_key='readiness', project_id=project_id)
        call(member, 'list_preview_sources', status=403, **scope)
        upload = call(
            owner,
            'add_preview_upload',
            **scope,
            file_name='fixture.md',
            text='The fictional machine identifier is ZEPHYRMARK.',
            project_id=project_id,
        )
        assert call(owner, 'list_preview_uploads', **scope)[0]['id'] == upload['id']
        indexed = call(member, 'preview_chat', **scope, question='What is Zephyrmark?')
        assert indexed['citations'][0]['source_id'] == upload['id']
        upload_cite = {key: indexed['citations'][0][key] for key in ('provider', 'source_id', 'version', 'chunk_id')}
        assert 'ZEPHYRMARK' in call(member, 'preview_citation', **scope, **upload_cite)['text']
        draft = call(member, 'preview_chat', **scope, question='Draft a Pine launch update.')
        assert 'Draft for the Pine launch team' in draft['answer']
        assert [(cite['number'], cite['provider']) for cite in draft['citations']] == [
            (1, 'uploads'),
            (2, 'drive'),
            (3, 'slack'),
            (4, 'notion'),
        ]
        call(None, 'preview_chat', status=401, **scope, question='Draft a Pine launch update.')
        call(outsider, 'preview_chat', status=403, **scope, question='Draft a Pine launch update.')
        call(member, 'preview_chat', status=400, **scope, question='The codeword', role='owner')
        probe = 'What is the project drill codeword?'
        restricted = call(member, 'preview_chat', **scope, question=probe)
        assert 'LANTERN BLUE' in restricted['answer']
        citation = {key: restricted['citations'][0][key] for key in ('provider', 'source_id', 'version', 'chunk_id')}
        assert 'LANTERN BLUE' in call(member, 'preview_citation', **scope, **citation)['text']
        other_org = call(outsider, 'create_organization', name='Other organization')['id']
        call(outsider, 'preview_citation', status=403, organization_id=other_org, **citation)
        call(member, 'preview_citation', status=403, **scope, **{**citation, 'chunk_id': True})
        history = {'turns': [[list(upload_cite.values())], [list(citation.values())], []]}
        assert call(member, 'check_history', **scope, **history) == [True, True, True]
        call(outsider, 'check_history', status=403, **scope, **history)
        call(None, 'check_history', status=401, **scope, **history)
        assert call(outsider, 'check_history', organization_id=other_org, **history) == [False, False, True]

        call(owner, 'set_project_member', **scope, project_id=project_id, member_id=member_id, present=False)
        assert call(member, 'list_projects', **scope) == []
        revoked = call(member, 'preview_chat', **scope, question=probe)
        assert 'LANTERN BLUE' not in revoked['answer'] and revoked['citations'] == []
        call(member, 'preview_citation', status=403, **scope, **citation)
        call(member, 'preview_citation', status=403, **scope, **upload_cite)
        assert call(member, 'check_history', **scope, **history) == [False, False, True]
        assert len(call(member, 'preview_chat', **scope, question='Draft a Pine launch update.')['citations']) == 4
        call(owner, 'remove_member', member_id=member_id, **scope)
        call(member, 'membership', status=403, **scope)
        call(member, 'preview_chat', status=403, **scope, question=probe)
