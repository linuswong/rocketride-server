"""Offline authorization boundary tests; no provider or engine calls."""

from types import SimpleNamespace

import pytest

from authorization import AuthorizationUnavailable, AuthorizationWorkflow


class Verifier:
    def verify(self, token):
        if token not in ('manager-token', 'intern-token'):
            raise ValueError('invalid token')
        return SimpleNamespace(subject=token.removesuffix('-token'))


class Fga:
    def check(self, *, subject, relation, resource):
        assert relation == 'can_view'
        return resource == 'document:engineering-handbook' or subject == 'user:manager'


@pytest.fixture
def workflow():
    return AuthorizationWorkflow(
        Verifier(),
        Fga(),
        {'manager': 'user:manager', 'intern': 'user:intern'},
        {
            'compensation': ('can_view', 'document:compensation'),
            'engineering': ('can_view', 'document:engineering-handbook'),
        },
    )


@pytest.mark.parametrize(
    ('token', 'resource', 'expected'),
    [
        ('manager-token', 'compensation', True),
        ('intern-token', 'compensation', False),
        ('manager-token', 'engineering', True),
        ('intern-token', 'engineering', True),
    ],
)
def test_decisions(workflow, token, resource, expected):
    assert workflow.check(token, resource) is expected


def test_no_subject_parameter_or_unconfigured_resource(workflow):
    with pytest.raises(TypeError):
        workflow.check('intern-token', 'compensation', subject='user:manager')
    with pytest.raises(AuthorizationUnavailable):
        workflow.check('intern-token', 'document:compensation')
    with pytest.raises(AuthorizationUnavailable):
        workflow.check('forged', 'compensation')


def test_errors_and_malformed_decisions_fail_closed(workflow):
    workflow._fga.check = lambda **kwargs: None
    with pytest.raises(AuthorizationUnavailable):
        workflow.check('manager-token', 'compensation')

    def fail(**kwargs):
        raise RuntimeError('sensitive provider error')

    workflow._fga.check = fail
    with pytest.raises(AuthorizationUnavailable, match='^Authorization could not be established\\.$'):
        workflow.check('manager-token', 'compensation')


def test_mapping_is_copied():
    mapping = {'intern': 'user:intern'}
    workflow = AuthorizationWorkflow(
        Verifier(), Fga(), mapping, {'compensation': ('can_view', 'document:compensation')}
    )
    mapping['intern'] = 'user:manager'
    assert workflow.check('intern-token', 'compensation') is False
