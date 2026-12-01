# 8. Introduce a backend only when justified

**Context:** Native app and pipeline interfaces have not yet demonstrated all identity, credential, state and isolation requirements.

**Decision:** Prefer RocketRide-native infrastructure; use a separate protected service only for capabilities that cannot be securely provided natively.

**Alternatives:** Mandate an independent FastAPI service immediately, or force security-sensitive operations into untrusted tools.

**Rationale:** The smallest verified trust boundary should determine deployment, without assuming unsupported platform features.

**Consequences:** Current backend helpers are prototypes; hosting, engine delegation, storage isolation and durable recovery must be decided from evidence.

**Verification status:** Conditional principle approved; FastAPI and other hosting are proposals, not final deployment decisions. The Phase 0 recommendation is recorded in [the investigation](../architecture-investigation.md).


**Foundation follow-up (2026-11-24):** A protected service boundary is now concretely required for the current implementation: the shell exposes no verified Auth0 API bearer delegation into node execution, and the documented App Builder artifact is a browser micro-frontend rather than a private request handler. The authorization core is implemented as a host-independent module, but no hosting product or deployment is selected. A native server-owned identity and secret channel with enforceable private engine access could satisfy the same requirement. A standalone deployment must prove those controls before use.


**Superseding directive (2026-11-24):** RocketRide-native is a core requirement. Do not introduce a standalone backend or external application server without explicit developer approval. The earlier independent-service recommendation is not authorization. Before substantial shared engine changes, obtain approval of the [native proposal](../native-trusted-execution-proposal.md), including scope, compatibility, security and tests.
