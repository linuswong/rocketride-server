"""Lifecycle for the read-only Auth0 FGA tool node."""

from rocketlib import IGlobalBase

from .client import ClientCredentials, FgaClient


def build_client(cfg):
    """Build a client using one configured store, model and read-only principal."""
    endpoint = cfg.get('apiUrl')
    supplier = ClientCredentials(cfg.get('clientId'), cfg.get('clientSecret'), endpoint)
    try:
        client = FgaClient(endpoint, cfg.get('storeId'), cfg.get('modelId'), supplier)
        return client, supplier
    except Exception:
        supplier.close()
        raise


class IGlobal(IGlobalBase):
    """Own a service credential, never an individual employee credential."""

    client = None
    credentials = None

    def beginGlobal(self):
        cfg = self.server.credentials('auth0_fga').fields
        self.client, self.credentials = build_client(cfg)

    def endGlobal(self):
        if self.credentials is not None:
            self.credentials.close()
        self.credentials = None
        self.client = None
