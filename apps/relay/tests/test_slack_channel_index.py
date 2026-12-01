"""Exercise preview Slack access and retrieval from synthetic provider snapshots."""

from unittest.mock import Mock, call

import pytest

from slack_channel_index import SlackChannelIndex


@pytest.mark.parametrize(
    ('question', 'channel'),
    [
        ('What’s going on in the engineering channel?', 'engineering'),
        ('mechanical slack message', 'mechanical'),
    ],
)
def test_natural_channel_question_reads_only_the_named_visible_channel(question, channel):
    connector, listing, fga = Mock(), Mock(), Mock(return_value=True)
    connector.check_connection.return_value = {'team_id': 'T123', 'user_id': 'U123'}
    listing.conversations_list.return_value = {
        'ok': True,
        'channels': [{'id': 'C100', 'name': 'other'}, {'id': 'C123', 'name': channel}],
    }
    connector.channel_history.return_value = [
        {'text': 'The interface tests passed.', 'ts': '1795500000.000001'},
        {'text': 'joined the channel', 'subtype': 'channel_join', 'ts': '1795500000.000002'},
    ]
    index = SlackChannelIndex(
        lambda _token: connector, lambda _token: listing, fga, {'workspace': 'T123', 'member': 'U123'}
    )
    answer = index.answer(question, 'xoxp-fixture')
    assert 'The interface tests passed.' in answer['answer']
    assert 'joined the channel' not in answer['answer']
    assert [cite['source_id'] for cite in answer['citations']] == [
        'https://app.slack.com/archives/C123/p1795500000000001'
    ]
    connector.channel_history.assert_called_once_with('C123', limit=50)
    assert [call.args for call in fga.call_args_list] == [('C123',), ('C123',)]


def test_channel_permission_denial_prevents_history_and_long_posts_are_chunked():
    connector, listing, fga = Mock(), Mock(), Mock(return_value=False)
    connector.check_connection.return_value = {'team_id': 'T123', 'user_id': 'U123'}
    listing.conversations_list.return_value = {'ok': True, 'channels': [{'id': 'C123', 'name': 'engineering'}]}
    index = SlackChannelIndex(
        lambda _token: connector, lambda _token: listing, fga, {'workspace': 'T123', 'member': 'U123'}
    )
    assert not index.answer('What changed in #engineering?', 'xoxp-fixture')['citations']
    connector.channel_history.assert_not_called()

    fga.return_value = True
    connector.channel_history.return_value = [
        {'text': 'Earlier status. ' * 170 + 'Zephyrcore needs another review.', 'ts': '1795500000.000001'},
    ]
    answer = index.answer('What needs a review for Zephyrcore?', 'xoxp-fixture')
    assert 'Zephyrcore needs another review.' in answer['answer']
    assert len(answer['citations']) == 1 and answer['citations'][0]['chunk_id'] > 0


@pytest.mark.parametrize('change', ['edited', 'deleted', 'disconnected', 'channel-hidden', 'grant-revoked'])
def test_history_checks_the_current_slack_message_version(change):
    connector, listing, fga = Mock(), Mock(), Mock(return_value=True)
    connector.check_connection.return_value = {'team_id': 'T123', 'user_id': 'U123'}
    listing.conversations_list.return_value = {'ok': True, 'channels': [{'id': 'C123', 'name': 'engineering'}]}
    message = {'text': 'The interface tests passed.', 'ts': '1795500000.000001'}
    connector.channel_history.return_value = [message]
    index = SlackChannelIndex(
        lambda _token: connector, lambda _token: listing, fga, {'workspace': 'T123', 'member': 'U123'}
    )
    citation = index.answer('What’s going on in the engineering channel?', 'xoxp-fixture')['citations'][0]
    reference = (citation['source_id'], citation['version'])
    assert index.history_access({reference}, 'xoxp-fixture') == {reference}
    assert not index.history_access({(reference[0], 'live')}, 'xoxp-fixture')
    connector.channel_history.reset_mock()
    if change == 'edited':
        message['text'] = 'The interface tests were postponed.'
    elif change == 'deleted':
        connector.channel_history.return_value = []
    elif change == 'disconnected':
        connector.check_connection.return_value = {'team_id': 'T123', 'user_id': 'U456'}
        with pytest.raises(PermissionError):
            index.history_access({reference}, 'xoxp-fixture')
        connector.channel_history.assert_not_called()
        return
    elif change == 'channel-hidden':
        listing.conversations_list.return_value['channels'] = []
    else:
        fga.return_value = False
    assert not index.history_access({reference}, 'xoxp-fixture')
    if change in {'channel-hidden', 'grant-revoked'}:
        connector.channel_history.assert_not_called()


def test_task_request_summarizes_open_work_before_suggesting_help_for_an_owner():
    connector, listing, fga = Mock(), Mock(), Mock(return_value=True)
    connector.check_connection.return_value = {'team_id': 'T123', 'user_id': 'U123'}
    listing.conversations_list.return_value = {
        'ok': True,
        'channels': [{'id': 'C123', 'name': 'engineering'}],
    }
    connector.channel_history.return_value = [
        {'text': 'Maya is checking two alternate routes before Dec 10.', 'ts': '1795500000.000002'},
        {
            'text': '6. I put the drawings in the review packet. The weight table is the last missing section. 7.',
            'ts': '1795500000.000001',
        },
    ]
    index = SlackChannelIndex(
        lambda _token: connector, lambda _token: listing, fga, {'workspace': 'T123', 'member': 'U123'}
    )
    answer = index.answer("what's a task i can do", 'xoxp-fixture')
    assert answer['answer'].startswith('The review packet now includes the drawings. The weight table')
    assert 'Dec 10. [2]' in answer['answer']
    assert answer['proposed_actions'] == [
        'Check whether the weight table is still open, then offer to complete it. [1]',
        'Ask Maya if you can help by checking two alternate routes before Dec 10. [2]',
    ]
    assert [citation['source_id'].split('/p')[1] for citation in answer['citations']] == [
        '1795500000000001',
        '1795500000000002',
    ]

    fga.side_effect = [True, False]
    revoked = index.answer("what's a task i can do", 'xoxp-fixture')
    assert revoked['citations'] == [] and 'proposed_actions' not in revoked


def test_history_reopens_a_versioned_message_outside_the_recent_window():
    from hashlib import sha256

    connector, listing = Mock(), Mock()
    connector.check_connection.return_value = {'team_id': 'T123', 'user_id': 'U123'}
    listing.conversations_list.return_value = {'ok': True, 'channels': [{'id': 'C123', 'name': 'engineering'}]}
    message = {'text': 'Previous test status.', 'ts': '1795500000.000000'}
    connector.channel_history.side_effect = [[], [message]]
    index = SlackChannelIndex(
        lambda _token: connector,
        lambda _token: listing,
        lambda _channel: True,
        {'workspace': 'T123', 'member': 'U123'},
    )
    ref = ('https://app.slack.com/archives/C123/p1795500000000000', sha256(message['text'].encode()).hexdigest())
    assert index.history_access({ref}, 'xoxp-fixture') == {ref}
    connector.channel_history.assert_called_with(
        'C123', limit=1, oldest='1795499999.999999', latest='1795500000.000001'
    )


def _scoped_index():
    connector, listing, fga = Mock(), Mock(), Mock(return_value=True)
    connector.check_connection.return_value = {'team_id': 'T123', 'user_id': 'U123'}
    connector.channel_history.return_value = [{'text': 'Harbor pilot starts December 8.', 'ts': '1795500000.000001'}]
    index = SlackChannelIndex(
        lambda _token: connector,
        lambda _token: listing,
        fga,
        {'workspace': 'T123', 'member': 'U123'},
        approved_channels={'C123', 'C456'},
    )
    return index, connector, listing, fga


def _private_channel(channel, name, **fields):
    data = {'id': channel, 'name': name, 'is_channel': True, 'is_private': True, **fields}
    return {'ok': True, 'channel': data}


def test_scoped_discovery_and_search_use_only_approved_current_private_channels():
    from slack_sdk.errors import SlackApiError

    index, connector, listing, _fga = _scoped_index()
    project = _private_channel('C123', 'project', is_member=True)
    denied = SlackApiError('unavailable', {'ok': False, 'error': 'channel_not_found'})
    listing.conversations_info.side_effect = [project, denied, project]
    assert index.list_channels('xoxp-fixture') == ([('C123', 'project')], False)
    assert index.retrieve('When is the Harbor pilot?', 'xoxp-fixture') == []
    rows = index.retrieve('When is the Harbor pilot?', 'xoxp-fixture', selected=lambda: {'C123', 'C999'})
    assert [row['title'] for row in rows] == ['#project']
    assert listing.conversations_info.call_args_list == [
        call(channel='C123'),
        call(channel='C456'),
        call(channel='C123'),
    ]
    listing.conversations_list.assert_not_called()
    connector.channel_history.assert_called_once_with('C123', limit=50)


def test_scoped_private_channel_rechecks_member_and_hides_shared_channels():
    index, connector, listing, _fga = _scoped_index()
    project = _private_channel('C123', 'project')
    shared = _private_channel('C456', 'shared', is_member=True, is_ext_shared=True)
    listing.conversations_info.side_effect = [project, shared, project, project]
    listing.conversations_members.side_effect = [
        {'ok': True, 'members': ['U123']},
        {'ok': True, 'members': ['U123']},
        {'ok': True, 'members': []},
    ]
    assert index.list_channels('xoxp-fixture') == ([('C123', 'project')], False)
    answer = index.answer('When is the Harbor pilot?', 'xoxp-fixture', selected=lambda: {'C123'})
    assert not answer['citations'] and 'December 8' not in answer['answer']
    assert listing.conversations_members.call_args_list == [call(channel='C123', cursor=None, limit=200)] * 3
    connector.channel_history.assert_called_once_with('C123', limit=50)


def test_scoped_search_and_saved_citations_require_current_relay_selection_and_fga():
    from hashlib import sha256

    index, connector, listing, fga = _scoped_index()
    listing.conversations_info.return_value = _private_channel('C123', 'project', is_member=True)
    ref = (
        'https://app.slack.com/archives/C123/p1795500000000001',
        sha256(b'Harbor pilot starts December 8.').hexdigest(),
    )

    def selected():
        return {'C123'}

    assert index.history_access({ref}, 'xoxp-fixture', selected=selected) == {ref}
    connector.channel_history.reset_mock()
    fga.return_value = False
    with pytest.raises(PermissionError):
        index.retrieve('Harbor pilot', 'xoxp-fixture', selected=selected)
    assert not index.history_access({ref}, 'xoxp-fixture', selected=selected)
    connector.channel_history.assert_not_called()
    listing.conversations_info.reset_mock()
    assert not index.history_access({ref}, 'xoxp-fixture', selected=lambda: {'C456'})
    listing.conversations_info.assert_not_called()
