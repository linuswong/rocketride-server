"""Check administrator source selection through the preview's signed request boundary."""

import pytest

from relay_organizations_preview import PreviewOrganizations
from test_memberships import relay as relay


def test_sample_management_is_granted_only_by_org_and_project(relay):
    owner, admin, member = [relay.token(name) for name in ('owner', 'admin', 'employee')]
    org = relay.store.create_organization(owner, 'Pine')['id']
    project = relay.store.create_project(owner, org, 'Launch')['id']
    restricted = relay.store.create_project(owner, org, 'Restricted')['id']
    other = relay.store.create_organization(member, 'Other')['id']
    foreign_project = relay.store.create_project(member, other, 'Foreign')['id']
    for bearer, email, role in ((admin, 'admin@example.test', 'admin'), (member, 'employee@example.test', 'member')):
        code = relay.store.invite(owner, org, email, role=role)['code']
        relay.store.accept_invitation(bearer, code)
    member_id = relay.store.membership(member, org)['id']
    uploads_path = relay.path.with_name('uploads.sqlite')
    preview = PreviewOrganizations(relay.store, uploads_path, sample_sources=True)

    def call(bearer, operation, organization_id=org, **fields):
        return preview.request(
            {'action': 'organizations', 'operation': operation, 'organization_id': organization_id, **fields}, bearer
        )['result']

    def add(bearer, key, scope=None):
        return call(bearer, 'add_preview_source', sample_key=key, project_id=scope)

    def draft(bearer):
        return call(bearer, 'preview_chat', question='Draft a Pine launch update.')

    assert [item['provider'] for item in draft(member)['citations']] == ['uploads']
    assert all(item['selection_id'] is None for item in call(admin, 'list_preview_sources'))
    with pytest.raises(PermissionError):
        add(member, 'schedule')
    with pytest.raises(PermissionError):
        call(member, 'list_preview_sources')
    with pytest.raises(ValueError, match='Choose a project'):
        add(admin, 'readiness')
    with pytest.raises(ValueError, match='Unknown project'):
        add(admin, 'schedule', foreign_project)
    with pytest.raises(ValueError, match='Invalid sample'):
        add(admin, 'https://example.test')

    add(admin, 'schedule', project)
    add(owner, 'coordination')
    assert [item['provider'] for item in draft(member)['citations']] == ['uploads', 'slack']
    relay.store.set_project_member(owner, org, project, member_id, present=True)
    answer = draft(member)
    assert [item['provider'] for item in answer['citations']] == ['uploads', 'drive', 'slack']
    cite = {key: answer['citations'][1][key] for key in ('provider', 'source_id', 'version', 'chunk_id')}
    assert 'Tuesday' in call(member, 'preview_citation', **cite)['text']

    catalog = {sample['key']: sample for sample in call(admin, 'list_preview_sources')}
    assert catalog['schedule']['project_id'] == project
    selection = catalog['schedule']['selection_id']
    change = {
        'sample_key': 'schedule',
        'selection_id': selection,
        'expected_project_id': project,
        'project_id': restricted,
    }
    with pytest.raises(PermissionError):
        call(member, 'set_preview_source_access', **change)
    with pytest.raises(ValueError, match='Unknown project'):
        call(admin, 'set_preview_source_access', **{**change, 'project_id': foreign_project})
    call(admin, 'set_preview_source_access', **change)
    with pytest.raises(ValueError, match='selection changed'):
        call(admin, 'set_preview_source_access', **change)
    assert [item['provider'] for item in draft(member)['citations']] == ['uploads', 'slack']
    with pytest.raises(PermissionError):
        call(member, 'preview_citation', **cite)

    with pytest.raises(ValueError, match='selection changed'):
        call(admin, 'remove_preview_source', sample_key='coordination', selection_id=selection)
    with pytest.raises(PermissionError):
        call(member, 'remove_preview_source', sample_key='schedule', selection_id=selection)
    with pytest.raises(ValueError, match='selection changed'):
        call(member, 'remove_preview_source', organization_id=other, sample_key='schedule', selection_id=selection)
    call(admin, 'remove_preview_source', sample_key='schedule', selection_id=selection)
    assert [item['provider'] for item in draft(member)['citations']] == ['uploads', 'slack']
    with pytest.raises(PermissionError):
        call(member, 'preview_citation', **cite)

    add(admin, 'schedule')
    replacement = {sample['key']: sample for sample in call(admin, 'list_preview_sources')}['schedule']
    assert replacement['selection_id'] != selection and replacement['project_id'] is None
    with pytest.raises(PermissionError):
        call(member, 'preview_citation', **cite)
    current = draft(member)['citations']
    assert [item['provider'] for item in current] == ['uploads', 'drive', 'slack']
    reference = [current[1][field] for field in ('provider', 'source_id', 'version', 'chunk_id')]
    assert preview.history(member, org, member_id, [[reference], []]) == [True, True]

    preview = PreviewOrganizations(relay.store, uploads_path)
    with pytest.raises(ValueError, match='Invalid organization request'):
        call(owner, 'list_preview_sources')
    assert draft(member)['citations'] == []
    assert preview.history(member, org, member_id, [[reference], []]) == [False, True]
