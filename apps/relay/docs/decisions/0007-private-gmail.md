# 7. Retrieve personal Gmail on demand

**Context:** Employees connect individual mailboxes and may eventually approve email actions.

**Decision:** Keep mailbox access per user through delegated credentials and initially retrieve on demand, without shared email ingestion.

**Alternatives:** Organization-wide mailbox ingestion or a shared persistent email index.

**Rationale:** Minimizes stored personal data and prevents using organizational ingestion credentials as employee grants.

**Consequences:** A trusted connection-ownership registry, ephemeral connector credentials and action approval are required; search scope is initially limited.

**Verification status:** A per-call backend adapter has mocked concurrent-user tests; live ownership, Vault and Gmail integration are unverified.
