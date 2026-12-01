# 5. Separate FGA query and mutation credentials

**Context:** Retrieval checks and permission synchronization have different privilege requirements.

**Decision:** Use a read-only FGA principal for queries and a separately controlled writer for authorized synchronization.

**Alternatives:** One broad service principal or agent-callable tuple mutations gated only by configuration.

**Rationale:** Compromise or misuse of the query surface must not grant relationship-write authority.

**Consequences:** Provision and rotate separate credentials; authenticate and authorize the administrative workflow independently.

**Verification status:** Code separates surfaces and synthetic tests exist; deployed principal separation and live grants/revocations remain unverified.
