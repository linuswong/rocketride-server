# 3. Separate shared and private knowledge

**Context:** Company integrations and employee mailboxes have different ownership and access rules.

**Decision:** Ingest approved shared sources centrally with source permissions; keep personal integrations isolated by authenticated employee.

**Alternatives:** A common unrestricted index or using an administrator's ingestion access for all users.

**Rationale:** Central ingestion must not expand access to source content or personal data.

**Consequences:** Identity mapping, resource authorization and private storage boundaries are required; administrators do not automatically see private mail.

**Verification status:** Product requirement approved; effective isolation and deployment are not live-verified.
