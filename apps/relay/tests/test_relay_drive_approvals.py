"""Exercise provider permission prompts without holding an HTTP request open."""

import asyncio

import pytest

from relay_drive_approvals import DriveSearchApprovals

_PROMPT = {
    'title': 'Allow reading this file?',
    'message': 'Read the rollout plan.',
    'options': [{'value': 'ALLOW_ONCE', 'label': 'Allow once'}],
}


def test_drive_search_waits_for_the_same_member_and_single_use_choice():
    flow = DriveSearchApprovals()
    actor = ('organization', 'viewer')

    async def run(ask):
        assert await ask(_PROMPT) == 'ALLOW_ONCE'
        assert await ask(_PROMPT) is None
        return {'results': [], 'unavailable': []}

    first = flow.start(actor, lambda ask: asyncio.run(run(ask)))
    approval_id = first['approval']['id']
    assert first['results'] == []
    with pytest.raises(PermissionError):
        flow.resolve(('organization', 'other-member'), approval_id, 'ALLOW_ONCE')
    with pytest.raises(ValueError):
        flow.resolve(actor, approval_id, 'ALLOW_OWNER_ALWAYS')

    second = flow.resolve(actor, approval_id, 'ALLOW_ONCE')
    with pytest.raises(PermissionError):
        flow.resolve(actor, approval_id, 'ALLOW_ONCE')
    assert flow.resolve(actor, second['approval']['id'], 'DENY_ONCE') == {'results': [], 'unavailable': []}
