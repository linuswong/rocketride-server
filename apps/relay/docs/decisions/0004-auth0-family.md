# 4. Extend the reusable Auth0 node family

**Context:** Relay requires Auth0 authentication, FGA, Vault and asynchronous authorization; the existing node covers read-only Management API operations.

**Decision:** Build reusable Auth0 integration capabilities under the existing node family, preserving its original service and read-only restrictions.

**Alternatives:** A Relay-only Auth0 adapter or weakening the original Management API node.

**Rationale:** Reusable platform capabilities benefit other applications while maintaining established security behavior.

**Consequences:** Agent-callable tools and trusted internal operations need separate surfaces and documented lifecycle/packaging boundaries.

**Verification status:** FGA descriptor and trusted helpers exist and are mock-tested; complete native workflows and live verification remain open.
