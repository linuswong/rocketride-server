"""Exact-account Token Vault reads for the designated loopback pilot."""

import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from typing import Callable

import requests


@dataclass(frozen=True)
class ProviderRead:
    connection: str
    scopes: tuple[str, ...]
    identify: Callable[[str], str]
    use_login_hint: bool = True


class ProviderBindingUnavailable(RuntimeError):
    """Fixed enrollment diagnostic with provider data removed."""


def google_subject(token):
    response = requests.get(
        'https://openidconnect.googleapis.com/v1/userinfo',
        headers={'Authorization': 'Bearer ' + token},
        timeout=5,
        allow_redirects=False,
    )
    body = response.json() if response.status_code == 200 else None
    subject = body.get('sub') if isinstance(body, dict) else None
    if not isinstance(subject, str) or not re.fullmatch(r'[0-9]{1,255}', subject):
        raise PermissionError('The linked Google account could not be verified.')
    return subject


class PreviewProviderReads:
    """Persist only account bindings. Each read refreshes and verifies its credential."""

    def __init__(self, path, issuer, subject, organization, accounts, vault, providers):
        self._path = path
        self._owner = (issuer, subject, organization)
        self._accounts = accounts
        self._vault = vault
        self.providers = providers
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                'CREATE TABLE IF NOT EXISTS provider_bindings ('
                'issuer TEXT NOT NULL, subject TEXT NOT NULL, organization TEXT NOT NULL, '
                'provider TEXT NOT NULL, account_id TEXT NOT NULL, selector TEXT NOT NULL, '
                'uses_login_hint INTEGER NOT NULL DEFAULT 1, '
                'PRIMARY KEY (issuer, subject, organization, provider))'
            )
            columns = {row[1] for row in db.execute('PRAGMA table_info(provider_bindings)')}
            if 'uses_login_hint' not in columns:
                db.execute('ALTER TABLE provider_bindings ADD COLUMN uses_login_hint INTEGER NOT NULL DEFAULT 1')

    def _authorized(self, principal):
        return (principal.issuer, principal.subject) == self._owner[:2]

    def _binding(self, provider):
        with closing(sqlite3.connect(self._path)) as db:
            return db.execute(
                'SELECT account_id, selector FROM provider_bindings '
                'WHERE issuer = ? AND subject = ? AND organization = ? AND provider = ? AND uses_login_hint = ?',
                (*self._owner, provider, self.providers[provider].use_login_hint),
            ).fetchone()

    def is_bound(self, provider):
        return provider in self.providers and self._binding(provider) is not None

    def forget(self, provider):
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute(
                'DELETE FROM provider_bindings WHERE issuer = ? AND subject = ? AND organization = ? AND provider = ?',
                (*self._owner, provider),
            )

    def observe(self, provider, api, account, account_id):
        """Bind a verified unique My Account link to its provider identity."""
        spec = self.providers[provider]
        binding = self._binding(provider)
        if binding is not None:
            if binding[0] == account_id:
                return
            self.forget(provider)

        def verify_link():
            linked = self._accounts.select_unique(
                api, account, spec.connection, account_id, required_scopes=spec.scopes
            )
            if not spec.use_login_hint and linked.get('access_type') != 'offline':
                raise PermissionError('The connection must have a renewable offline grant.')

        stage = 'connected-account verification'
        try:
            verify_link()
            stage = 'provider identity discovery'
            selector = self._vault.execute(
                api,
                spec.connection,
                lambda _principal, token: spec.identify(token),
                authorize=self._authorized,
                required_scopes=spec.scopes,
            )
            if spec.use_login_hint:
                stage = 'exact-account exchange'
                self._exchange(spec, api, selector, lambda _principal, _token: True, authorize=self._authorized)
            stage = 'connected-account recheck'
            verify_link()
        except Exception:
            raise ProviderBindingUnavailable(stage) from None
        with closing(sqlite3.connect(self._path)) as db, db:
            db.execute(
                'INSERT INTO provider_bindings (issuer, subject, organization, provider, account_id, selector, uses_login_hint) '
                'VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (issuer, subject, organization, provider) '
                'DO UPDATE SET account_id = excluded.account_id, selector = excluded.selector, '
                'uses_login_hint = excluded.uses_login_hint',
                (*self._owner, provider, account_id, selector, spec.use_login_hint),
            )

    def _exchange(self, spec, api, selector, operation, *, authorize):
        def use(principal, token):
            if spec.identify(token) != selector:
                raise PermissionError('The delegated account does not match the verified link.')
            return operation(principal, token)

        return self._vault.execute(
            api,
            spec.connection,
            use,
            authorize=authorize,
            login_hint=selector if spec.use_login_hint else None,
            required_scopes=spec.scopes,
        )

    def execute(self, provider, api, operation, *, expected_account=None):
        binding = self._binding(provider)
        if binding is None or (expected_account is not None and binding[0] != expected_account):
            raise PermissionError('Verify the linked account before searching this source.')
        account_id, selector = binding
        return account_id, self._exchange(
            self.providers[provider], api, selector, operation, authorize=self._authorized
        )

    def probe_slack(self, api):
        """Check the ordinary Vault exchange and pinned Slack identity without enrolling a link."""
        spec = self.providers['slack']

        def verify_identity(_principal, token):
            spec.identify(token)
            return True

        return self._vault.execute(
            api, spec.connection, verify_identity, authorize=self._authorized, required_scopes=spec.scopes
        )
