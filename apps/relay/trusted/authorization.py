"""Deterministic authorization core for a future protected Relay boundary.

This module is not an HTTP server and does not protect direct engine access.
Only trusted server configuration may supply the identity mapping and resources.
"""

from types import MappingProxyType


class AuthorizationUnavailable(RuntimeError):
    """Authentication or authorization could not be established."""


class AuthorizationWorkflow:
    """Verify a bearer, resolve its configured identity, and check FGA."""

    def __init__(self, verifier, fga, subjects, resources):
        if not subjects or not resources:
            raise ValueError('Trusted subject and resource mappings are required.')
        if any(
            not isinstance(k, str) or not k or not isinstance(v, str) or not v.startswith('user:') or len(v) <= 5
            for k, v in subjects.items()
        ):
            raise ValueError('Invalid subject mapping.')
        if any(
            not isinstance(k, str)
            or not k
            or not isinstance(v, tuple)
            or len(v) != 2
            or any(not isinstance(x, str) or not x for x in v)
            for k, v in resources.items()
        ):
            raise ValueError('Invalid resource mapping.')
        self._verifier = verifier
        self._fga = fga
        self._subjects = MappingProxyType(dict(subjects))
        self._resources = MappingProxyType(dict(resources))

    def check(self, bearer, resource_key):
        """Return only an explicit boolean; all uncertainty raises an error.

        The caller must not accept a subject, relation, or FGA object from the
        request. Resource keys are resolved against trusted configuration.
        """
        try:
            identity = self._verifier.verify(bearer)
            subject = self._subjects[identity.subject]
            relation, resource = self._resources[resource_key]
            result = self._fga.check(subject=subject, relation=relation, resource=resource)
            if type(result) is not bool:
                raise ValueError('Invalid decision.')
            return result
        except Exception:
            raise AuthorizationUnavailable('Authorization could not be established.') from None
