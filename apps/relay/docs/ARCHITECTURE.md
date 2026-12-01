# Relay architecture

**Current development scope:** [Decision 10](decisions/0010-development-scope.md) restricts implementation to Auth0 and Relay. Existing experimental shared-engine work stays in its separate worktree for RocketRide team review and is not authorized for merging. See the [scope audit](scope-audit-2026-11-24.md) for current interface gaps.

This is the authoritative architectural overview. [PROGRESS.md](PROGRESS.md) records implementation and verification; [SECURITY.md](SECURITY.md) defines required boundaries. The [Phase 0 investigation](architecture-investigation.md) is historical evidence, not current status.

## Target

Relay is a separate React/TypeScript RocketRide App Builder application, with RocketRide `.pipe` workflows and reusable catalog nodes. Employees authenticate through Auth0. Administrators approve company Drive folders, Notion pages and Slack channels. Admin uploads are ingested, chunked and embedded in a protected organization index. Connected sources use live, member-scoped retrieval for the first release. Relay enforces organization, project and Auth0 FGA grants alongside the provider's current access decision. A user's Gmail remains a separate personal connection accessed on demand through Token Vault.

```mermaid
flowchart LR
  U[Employee] --> UI[App Builder React app]
  UI --> T[Trusted identity and orchestration boundary]
  T --> A[Auth0 user authentication]
  T --> F[Auth0 FGA]
  T --> V[Auth0 Token Vault]
  T --> H[Auth0 asynchronous authorization]
  T --> RR[RocketRide engine and pipelines]
  D[Approved Drive / Notion / Slack] --> T
  RR --> S[(Protected shared documents and vectors)]
  T --> S
  V --> T
  T --> G[Employee private Gmail]
  T --> DB[(Protected relational state)]
```

The trusted boundary must verify bearer tokens and establish the user, authorize resources, control credentials and action state, and restrict direct access to privileged engine, storage and model interfaces. Its final hosting and identity delegation mechanism are unresolved. RocketRide-managed SQL/vector is preferred only if the actual deployment proves persistence, application isolation and required privileges; a dedicated database or backend is conditional on those results.

Relay owns organization roles, project memberships, and invitations.

| Role | Access |
| --- | --- |
| Owner | Admin capabilities, plus changing member roles and inviting, removing, or revoking invitations for admins. |
| Admin | Roster, pending non-admin invitations, project creation and assignments, source audiences, and uploads. Project content still requires the applicable project and source grants. |
| Manager, Employee, Intern | Shared organization content and explicitly assigned projects, subject to current source permissions. These roles do not grant administration or automatic access to another project's content. The API keeps `member` as the stored value for Employee. |

A role change keeps the member's project assignments. Relay revokes an
administrator's unused invites when they lose the role and verifies current
issuer authority at redemption. A code is redeemed once, expires after seven
days, and requires the matching, verified Auth0 email. Relay returns the code
on creation and keeps its hash in storage. Preview admins share links manually.

## Knowledge and actions

1. **Upload ingestion** uses RocketRide to extract and chunk authorized uploads, then stores their embeddings and metadata in the protected index. Publish only after the upload grant is established in FGA.
2. **Retrieval and generation** search the upload index with cosine similarity and fetch live provider results under the employee's own connection. Check organization, project and FGA access before content reaches the model. Recheck access before returning citations. Each provider call uses fresh evidence within the current request.
3. **Personal Gmail:** authenticated employee → owned personal connection → Token Vault → isolated per-call connector. Administrators do not automatically inherit mailbox access.
4. **External action:** persist an immutable proposal → request Auth0 asynchronous authorization → verify approval and action binding → revalidate access and distribution policy → atomically claim → execute once or mark the outcome unknown for reconciliation.

Retrieved material is untrusted data. A source grant or administrator's ingestion credential is never an employee's permission. Revocation must cover stale indexes, cached answers and conversation context; FGA cannot compensate for an out-of-date source-permission feed.

### Project Find and Ask on localhost

Find uses the existing authenticated localhost listener. It searches
selected Slack, Drive, and Notion sources, checks organization membership and
rechecks each source's access before returning titles, excerpts, and original
links. Results are ranked across the three sources. Source, date, and type
filters apply to both Search and Ask. Date filters use UTC Slack message time and
the provider's recorded edit time for Drive and Notion. Results without a
verified date are excluded when a date filter is set.

Ask points to decision messages and plausible plan documents in the current
Find results. It shows conflicting dates when both excerpts provide distinct
explicit dates. It does not infer which plan is authoritative, call a model,
or add a saved chat. Find and Ask return only request-local evidence. The
existing Chat remains available for general questions and saved work.

The Drive pilot checks nested folder ancestry before releasing a match. Notion
fetches explicitly selected pages. Slack Real-time Search is opt-in for the
designated test member with its own approved connection. Without that
connection, Find labels the existing bounded recent history when it uses it.
Fictional selected sources are labeled and carry no original links. See
[local setup](SETUP.md#local-project-search).

### Automatic chat search

In the local preview, Search scope **Auto** sends the turn to Relay's trusted
chat operation. Gemini can answer directly or request a read-only search.
Relay limits each call to enabled work sources for the verified employee and
organization. The existing adapters enforce project, FGA, and provider access.
Relay rechecks the evidence before giving it to the model and before returning
the answer.

A named source is the starting point. Auto can try other relevant sources
when that search is thin. An explicit single-source limit such as “only
Slack” or a source chosen in the picker restricts the search. Relay cites
specific work suggestions and reports sources that it tried but could not
read.

## Session and connection renewal

An employee should be able to sign in once, reopen Relay while their session
is valid, and search previously linked sources through access-token expiry.
The loopback pilot tests this with Auth0 refresh-token rotation and a
multi-resource refresh policy for read-only My Account access. Linking a
provider still requires an explicit action. The pilot does not establish
the production browser or storage boundary.

The production target is one browser session on the approved private
RocketRide host. The browser holds an opaque secure `HttpOnly` session
cookie. The host verifies Auth0 identity, stores and renews the user grants,
enforces session expiry and sign-out, and checks organization membership
and current provider access before using Token Vault for a search or
opening a citation. The resolved Auth0 subject and organization select the
connection. Apply CSRF protections to cookie-authenticated operations.
Separate employee and service identities must prove that browser callers
cannot reach the private tasks, provider grants, or storage directly.

The opt-in loopback pilot supports Token Vault reads for the designated test
organization owner while keeping My Account assurance for link management.
The listener starts from a unique same-user My Account link. It verifies the
provider identity and proves that the exact selector resolves to that identity
before saving the binding. The saved row contains account IDs and the verified
issuer, employee, and organization. Routine status, search, and citation
requests exchange the employee's current Relay API token and verify the
provider identity and scopes on every read. Existing Relay and FGA checks
continue to govern source access. Live expiry, disconnect, and permission-loss
checks are required before this path can serve a wider audience.

The pilot connection-level Slack path requires a unique offline grant at
enrollment, a connection dedicated to Connected Accounts, and a trusted
workspace and member binding. Every background read verifies the current
delegated token and both Slack identities. Auth0 rejected a live exchange
immediately after the test link was disconnected. The alternate path is
opt-in with `--slack-single-account-reads` and limited to the designated
loopback pilot. Drive continues to select its linked account explicitly.
[Protected host proposal](native-trusted-execution-proposal.md)

## Implemented today

The local App Builder preview at `apps/relay-ui/` supports interactive Auth0 sign-in, organization and project management, and cited chat against fictional sources and test uploads. The trusted Relay adapters for Drive, Slack, Notion, and uploads also have synthetic integration coverage. The released app still needs a protected deployment for real provider links, FGA grants and production chat. The reusable Auth0 node family contains a read-only Management API node and an FGA service, plus trusted helpers for JWT validation, FGA checks, Token Vault and asynchronous authorization. See [implementation progress](PROGRESS.md) and the [first-release checklist](ROADMAP.md#first-release-checklist).

The opt-in local Slack preview binds one test account to one organization
and Slack workspace. It checks current membership and uses the delegated
Slack account to discover and read recent channels. A contextual tuple lets
FGA evaluate the verified channel relationship for that request. Relay
chunks and ranks the returned messages in memory. The preview selects
relevant facts, identifies clear open work, and rechecks authorization before
returning a summary and cited suggestions. The release design continues to
require administrator source selection and protected hosting.

The App Builder frontend is a React micro-frontend; platform task identity and Auth0 subject identity are not yet bound. RocketRide-native implementation is a core requirement; a standalone service or external application server requires explicit developer approval. The decisions are recorded in [decisions](decisions/README.md).


## Foundation implementation (2026-11-24)

`apps/relay-ui/` is a `local.relay` shell micro-frontend created by the SDK App Builder scaffold. Shell identity is not Relay employee identity. Authentication and chat remain disabled. `apps/relay/trusted/authorization.py` is a host-independent deterministic workflow: its caller must provide the existing `AccessTokenValidator`, `FgaClient`, trusted subject mapping and resource mapping. It accepts no caller-selected FGA subject or relation and fails closed on uncertainty. It is not a hosted service, an engine pipeline, or a protection against direct engine access.

A protected server-side boundary is required because verified Auth0-to-engine identity delegation and private application-service hosting are not established. Implement it inside RocketRide when the required isolation is demonstrated; standalone hosting requires explicit approval. TLS, credential distribution, mapping administration and engine restrictions remain unresolved; do not deploy the core as a public authorization service until those controls are demonstrated.


## Native boundary directive

The [native trusted execution proposal](native-trusted-execution-proposal.md) identifies a reusable engine-owned operation and the required private deployment controls. It is a proposal, not a deployed trust boundary. A server-only principal and restrictive execution policy must be established before enabling sensitive workflows. Substantial shared engine changes require developer approval.
