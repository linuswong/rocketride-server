"""Exercise local upload publication, retrieval and removal with signed memberships."""

from unittest.mock import AsyncMock

import pytest

from memberships import RelayMemberships
from relay_organizations_preview import PreviewOrganizations
from slack_operator_callback import PreviewUnavailableError
from test_memberships import relay as relay


def test_general_preview_uses_only_the_question_and_checks_membership(relay, tmp_path, monkeypatch):
    owner = relay.token('owner')
    organization = relay.store.create_organization(owner, 'General chat fixture')['id']
    model = AsyncMock(return_value='Please send the update when you have a chance.')
    preview = PreviewOrganizations(relay.store, tmp_path / 'uploads.sqlite', generate_general=model)
    retrieve = AsyncMock(side_effect=AssertionError('General answer must not retrieve uploads.'))
    monkeypatch.setattr(preview._chat.uploads.knowledge, 'retrieve', retrieve)
    question = 'Rewrite this politely: Send the update now.'
    body = {
        'action': 'organizations',
        'operation': 'preview_general_chat',
        'organization_id': organization,
        'question': question,
    }

    with pytest.raises(PermissionError):
        preview.request(body, relay.token('employee'))
    model.assert_not_awaited()
    assert preview.request(body, owner)['result'] == {'answer': model.return_value, 'citations': [], 'unavailable': []}
    model.assert_awaited_once_with(question)
    retrieve.assert_not_awaited()

    model.side_effect = RuntimeError('Synthetic confidential provider details.')
    with pytest.raises(PreviewUnavailableError, match=r'^General answers are temporarily unavailable\.$'):
        preview.request(body, owner)
    retrieve.assert_not_awaited()


def test_admin_uploads_use_the_preview_chat_and_current_project_access(relay):
    owner, employee = relay.token('owner'), relay.token('employee')
    org = relay.store.create_organization(owner, 'Fixture')['id']
    project = relay.store.create_project(owner, org, 'Fictional project')['id']
    other = relay.store.create_organization(employee, 'Other')['id']
    code = relay.store.invite(owner, org, 'employee@example.test')['code']
    employee_id = relay.store.accept_invitation(employee, code)['member_id']
    preview = PreviewOrganizations(relay.store, relay.path.with_name('uploads.sqlite'))

    def request(bearer, operation, organization=org, **fields):
        return preview.request(
            {'action': 'organizations', 'operation': operation, 'organization_id': organization, **fields}, bearer
        )['result']

    data = {
        'file_name': 'fixture.md',
        'text': 'The fictional machine identifier is ZEPHYRMARK [77].',
        'project_id': project,
    }
    with pytest.raises(PermissionError):
        request(employee, 'add_preview_upload', **data)
    with pytest.raises(PermissionError):
        request(employee, 'list_preview_uploads')
    saved = request(owner, 'add_preview_upload', **data)
    assert request(owner, 'list_preview_uploads') == [{**saved, 'title': 'fixture.md', 'project_id': project}]
    question = {'question': 'What is Zephyrmark?'}
    assert request(employee, 'preview_chat', **question)['citations'] == []
    assert request(employee, 'preview_upload_chat', **question)['citations'] == []
    relay.store.set_project_member(owner, org, project, employee_id, present=True)
    reply = request(employee, 'preview_chat', **question)
    assert 'ZEPHYRMARK' in reply['answer'] and len(reply['citations']) == 1
    assert request(employee, 'preview_upload_chat', **question) == reply
    cite = {key: reply['citations'][0][key] for key in ('provider', 'source_id', 'version', 'chunk_id')}
    assert cite['source_id'] == saved['id'] and cite['provider'] == 'uploads'
    preview = PreviewOrganizations(RelayMemberships(relay.path, relay.verifier), relay.path.with_name('uploads.sqlite'))
    assert 'ZEPHYRMARK' in request(employee, 'preview_chat', **question)['answer']
    assert request(employee, 'preview_citation', **cite) == {'text': data['text']}
    assert request(employee, 'preview_chat', question='What is the project drill codeword?')['citations'] == []
    with pytest.raises(PermissionError):
        request(employee, 'preview_citation', other, **cite)
    relay.store.set_project_member(owner, org, project, employee_id, present=False)
    with pytest.raises(PermissionError):
        request(employee, 'preview_citation', **cite)
    assert request(employee, 'preview_chat', **question)['citations'] == []
    assert request(employee, 'preview_upload_chat', **question)['citations'] == []

    remove = {'document_id': saved['id'], 'expected_version': saved['version']}
    with pytest.raises(PermissionError):
        request(employee, 'remove_preview_upload', **remove)
    with pytest.raises(ValueError, match='version'):
        request(employee, 'remove_preview_upload', other, **remove)
    with pytest.raises(ValueError, match='version'):
        request(owner, 'remove_preview_upload', **{**remove, 'expected_version': 'stale'})
    relay.store.set_project_member(owner, org, project, employee_id, present=True)
    request(owner, 'remove_preview_upload', **remove)
    assert request(owner, 'list_preview_uploads') == []
    assert request(employee, 'preview_chat', **question)['citations'] == []
    with pytest.raises(PermissionError):
        request(employee, 'preview_citation', **cite)


@pytest.mark.parametrize(
    'name,text',
    [('sample.pdf', 'text'), ('sample.txt', 'é' * 5000), ('sample.txt', '\0unsafe'), ('sample.md', ' \n\t ')],
)
def test_preview_rejects_unsupported_uploads(relay, name, text):
    owner = relay.token('owner')
    org = relay.store.create_organization(owner, 'Fixture')['id']
    preview = PreviewOrganizations(relay.store, relay.path.with_name('uploads.sqlite'))
    with pytest.raises(ValueError, match='8 KiB'):
        preview.request(
            {
                'action': 'organizations',
                'operation': 'add_preview_upload',
                'organization_id': org,
                'file_name': name,
                'text': text,
                'project_id': None,
            },
            owner,
        )
