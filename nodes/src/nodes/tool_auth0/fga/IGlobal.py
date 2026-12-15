"""Lifecycle for the read-only Auth0 FGA tool node."""

from rocketlib import IGlobalBase

from .client import ClientCredentials, FgaClient


def build_client(cfg, http):
    """Build a client using one configured store, model and read-only principal."""
    endpoint = cfg.get('apiUrl')
    supplier = ClientCredentials(cfg.get('clientId'), cfg.get('clientSecret'), endpoint, http=http)
    try:
        client = FgaClient(endpoint, cfg.get('storeId'), cfg.get('modelId'), supplier, http=http)
        return client, supplier
    except Exception:
        supplier.close()
        raise


class IGlobal(IGlobalBase):
    """Own a service credential, never an individual employee credential."""

    client = None
    credentials = None
    _http = None

    def beginGlobal(self):
        from ai.common.utils import no_cookie_session

        cfg = self.server.credentials('auth0_fga').fields
        http = no_cookie_session()
        try:
            self.client, self.credentials = build_client(cfg, http)
        except Exception:
            http.close()
            raise
        self._http = http

    def endGlobal(self):
        if self.credentials is not None:
            self.credentials.close()
        self.credentials = None
        self.client = None
        if self._http is not None:
            self._http.close()
            self._http = None
