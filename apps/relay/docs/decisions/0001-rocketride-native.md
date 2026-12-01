# 1. Prefer RocketRide-native infrastructure

**Context:** Relay needs an app, pipelines, connectors and storage within the existing platform.

**Decision:** Reuse App Builder, supported catalog nodes and RocketRide services first; add reusable platform capabilities where needed.

**Alternatives:** A fully separate app stack or a parallel connector framework.

**Rationale:** Existing tooling and nodes reduce duplicate infrastructure and support reuse.

**Consequences:** New public-store pipelines must use catalog nodes; deployment-specific isolation and support still need evidence.

**Verification status:** Product direction approved; implementation and deployment capabilities remain partially verified. See [progress](../PROGRESS.md).
