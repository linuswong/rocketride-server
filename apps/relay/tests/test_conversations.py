"""Conversation storage is private, persistent and fail-closed on revalidation."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from conversations import ConversationStore
from memberships import RelayMemberships


class Verifier:
    def verify(self, bearer):
        if bearer not in ('alice', 'bob'):
            raise ValueError('Invalid token')
        return SimpleNamespace(issuer='https://example.test/', subject=bearer)


@pytest.fixture
def store(tmp_path):
    memberships = RelayMemberships(tmp_path / 'memberships.sqlite', Verifier())
    organization = memberships.create_organization('alice', 'Example')['id']
    return memberships, ConversationStore(memberships), organization


def test_restart_isolation_and_revalidation(store):
    memberships, chats, organization = store
    chat = chats.create('alice', organization)['id']
    chats.append_trusted('alice', organization, chat, 'turn-1', {'answer': 'private answer'}, [{'source': 'A'}])
    restarted = ConversationStore(RelayMemberships(memberships._path, Verifier()))
    assert restarted.list('alice', organization)[0]['id'] == chat
    assert restarted.read('alice', organization, chat, lambda refs: refs == [{'source': 'A'}]) == [
        {'id': 'turn-1', 'payload': {'answer': 'private answer'}}
    ]
    assert restarted.read('alice', organization, chat, lambda _: False) == [{'id': 'turn-1', 'unavailable': True}]
    assert restarted.read('alice', organization, chat, lambda _: None) == [{'id': 'turn-1', 'unavailable': True}]

    def offline(_):
        raise RuntimeError('provider offline')

    assert restarted.read('alice', organization, chat, offline) == [{'id': 'turn-1', 'unavailable': True}]
    with pytest.raises(PermissionError):
        restarted.read('bob', organization, chat, lambda _: True)
    with pytest.raises(PermissionError):
        restarted.list('bob', organization)
    restarted.delete('alice', organization, chat)
    assert restarted.list('alice', organization) == []
    with pytest.raises(PermissionError):
        restarted.read('alice', organization, chat, lambda _: True)


def test_retry_conflict_and_concurrent_append(store):
    _, chats, organization = store
    chat = chats.create('alice', organization)['id']
    chats.append_trusted('alice', organization, chat, 'same', {'answer': 'one'}, [])
    chats.append_trusted('alice', organization, chat, 'same', {'answer': 'one'}, [])
    with pytest.raises(ValueError):
        chats.append_trusted('alice', organization, chat, 'same', {'answer': 'changed'}, [])
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda n: chats.append_trusted('alice', organization, chat, str(n), {'n': n}, []), range(8)))
    rows = chats.read('alice', organization, chat, lambda _: True)
    assert len(rows) == 9
    assert {row['id'] for row in rows} == {'same', *(str(n) for n in range(8))}


def test_membership_checked_again_after_source_check(store):
    memberships, chats, organization = store
    chat = chats.create('alice', organization)['id']
    chats.append_trusted('alice', organization, chat, 'turn', {'answer': 'secret'}, ['ref'])

    def revoke(_):
        with memberships._database(write=True) as db:
            db.execute('DELETE FROM memberships WHERE organization_id = ?', (organization,))
        return True

    with pytest.raises(PermissionError):
        chats.read('alice', organization, chat, revoke)


def test_other_member_cannot_list_or_open_chat(store):
    memberships, chats, organization = store
    with memberships._database(write=True) as db:
        db.execute(
            "INSERT INTO memberships (organization_id, id, issuer, subject, role) VALUES (?, ?, ?, ?, 'member')",
            (organization, 'bob-member', 'https://example.test/', 'bob'),
        )
    chat = chats.create('alice', organization)['id']
    chats.append_trusted('alice', organization, chat, 'turn', {'answer': 'private'}, [])
    assert chats.list('bob', organization) == []
    with pytest.raises(PermissionError):
        chats.read('bob', organization, chat, lambda _: True)
    with pytest.raises(PermissionError):
        chats.delete('bob', organization, chat)


def test_capture_includes_every_model_input_and_rejects_missing_identity():
    from knowledge_answer import Evidence, evidence_dependencies

    records = [
        {
            'resource': f'doc-{i}',
            'source_id': f'doc-{i}',
            'version': 'v1',
            'chunk_id': 0,
            'title': f'Document {i}',
            'content': f'Content {i}',
        }
        for i in (1, 2)
    ]
    batches = [('uploads', Evidence(records, lambda: True))]
    assert evidence_dependencies(batches) == [['uploads', 'doc-1', 'v1', 0], ['uploads', 'doc-2', 'v1', 0]]
    del records[1]['version']
    with pytest.raises(ValueError):
        evidence_dependencies(batches)
