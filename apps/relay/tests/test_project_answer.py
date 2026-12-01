"""Project Ask presents only evidence already returned by Find."""

from project_answer import answer_from_find


def test_project_answer_points_to_decision_and_plan_and_surfaces_date_conflict():
    result = {
        'results': [
            {'type': 'message', 'title': 'Slack message', 'excerpt': 'Atlas launch is a topic for next week.'},
            {'type': 'message', 'title': 'Slack message', 'excerpt': 'We decided to ship Atlas on 2026-10-23.'},
            {'type': 'page', 'title': 'Atlas rollout plan', 'excerpt': 'Launch is scheduled for 2026-11-03.'},
        ],
        'unavailable': ['drive'],
    }

    answer = answer_from_find(result, 'Why did we move the Atlas launch and where is the current plan?')

    assert answer['results'] == result['results']
    assert answer['unavailable'] == ['drive']
    assert answer['answer'] == {
        'decision': 1,
        'plan': 2,
        'note': 'The decision and plan mention different dates. Check both sources for the latest schedule.',
    }


def test_project_answer_qualifies_missing_evidence_without_inventing_a_plan():
    answer = answer_from_find({'results': [], 'unavailable': ['notion', 'drive']}, 'Atlas launch')

    assert set(answer['answer']) == {'note'}
    assert 'could not find a decision or plan' in answer['answer']['note']


def test_project_answer_can_cite_an_approved_decision_in_the_viewers_plan():
    plan = {
        'type': 'document',
        'title': 'Harbor rollout plan',
        'excerpt': 'Maya Chen approved the December 8 pilot at Breakwater and Seaview.',
    }
    result = {'results': [plan], 'unavailable': []}
    answer = answer_from_find(result, 'What did we decide about the Harbor rollout?')
    assert answer['answer'] == {'decision': 0, 'plan': 0}
    draft = answer_from_find({**result, 'results': [{**plan, 'title': 'Harbor rollout plan draft'}]}, 'Harbor rollout')
    assert 'decision' not in draft['answer']


def test_project_answer_does_not_pair_a_plan_from_another_project():
    result = {
        'results': [
            {'type': 'document', 'title': 'Mercury rollout plan', 'excerpt': 'Mercury rollout begins Monday.'},
            {'type': 'message', 'title': 'Slack message', 'excerpt': 'We agreed to move the Atlas launch to Friday.'},
        ],
        'unavailable': [],
    }

    answer = answer_from_find(result, 'What did we decide about the Atlas launch and where is the rollout plan?')

    assert answer['answer']['decision'] == 1
    assert 'plan' not in answer['answer']


def test_project_answer_prefers_the_plan_named_in_the_decision():
    result = {
        'results': [
            {'type': 'page', 'title': 'Pine launch runbook', 'excerpt': 'Record the rehearsal result in this runbook.'},
            {
                'type': 'message',
                'title': 'Pine rehearsal timing decision',
                'excerpt': 'We moved rehearsal to Tuesday. Use the Pine launch schedule for the current time.',
            },
            {'type': 'document', 'title': 'Pine launch schedule', 'excerpt': 'The rehearsal starts Tuesday.'},
        ],
        'unavailable': [],
    }

    answer = answer_from_find(result, 'What did we decide about the Pine rehearsal and where is the rollout plan?')

    assert answer['answer'] == {'decision': 1, 'plan': 2}
