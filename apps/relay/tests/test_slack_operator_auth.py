"""Offline tests for the local operator's two-audience identity binding."""

from types import SimpleNamespace

import pytest

from slack_operator_auth import ACCOUNT_SCOPES, RELAY_AUDIENCE, _authorization_params, acquire_same_user_tokens


def test_only_first_audience_forces_login():
    assert _authorization_params('spa', RELAY_AUDIENCE, 'openid', 'state', 'challenge')['prompt'] == 'login'
    assert 'prompt' not in _authorization_params(
        'spa', 'https://tenant.us.auth0.com/me/', ACCOUNT_SCOPES, 'state', 'challenge'
    )


def test_acquires_distinct_audiences_and_matches_subjects():
    calls = []
    issuer = 'https://tenant.us.auth0.com/'

    def sign_in(domain, client_id, audience, scopes):
        calls.append((domain, client_id, audience, scopes))
        return 'api' if audience == RELAY_AUDIENCE else 'account'

    def validator(_issuer, audience):
        assert _issuer == issuer
        return SimpleNamespace(verify=lambda token: SimpleNamespace(subject='user', issuer=issuer))

    assert acquire_same_user_tokens('tenant.us.auth0.com', 'spa', validator, sign_in=sign_in) == ('api', 'account')
    assert calls[0][2] == RELAY_AUDIENCE
    assert calls[1][2:] == (issuer + 'me/', ACCOUNT_SCOPES)


def test_rejects_different_users_and_invalid_domain():
    issuer = 'https://tenant.us.auth0.com/'

    def validator(_issuer, audience):
        return SimpleNamespace(verify=lambda token: SimpleNamespace(subject=token, issuer=issuer))

    def sign_in(domain, client_id, audience, scopes):
        return 'admin' if audience == RELAY_AUDIENCE else 'intern'

    with pytest.raises(ValueError, match='do not match'):
        acquire_same_user_tokens('tenant.us.auth0.com', 'spa', validator, sign_in=sign_in)
    with pytest.raises(ValueError):
        acquire_same_user_tokens('tenant.us.auth0.com.attacker.example', 'spa', validator, sign_in=sign_in)
