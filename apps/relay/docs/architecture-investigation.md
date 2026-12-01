# Relay: architecture and infrastructure investigation

> Historical investigation: this report preserves findings from its investigation period. For current architecture, status and next steps, see [ARCHITECTURE.md](ARCHITECTURE.md), [PROGRESS.md](PROGRESS.md) and [HANDOFF.md](HANDOFF.md).

Date: 2026-11-24. Status: investigation and design recommendation; no Relay application or live integration has been built.

**Phase 0B update:** The built engine contains pytest; the earlier system-Python failure below is historical. Local mocked connector tests now pass, but managed storage, live identity and FGA remain unverified. See the Phase 0B results at the end of this report before using this document for implementation decisions.

## Executive findings

RocketRide supplies useful app, pipeline, Google Workspace, parsing, embedding and PostgreSQL/pgvector building blocks. They do **not** establish Relay's end-to-end identity, source-permission, private-mailbox or action-approval guarantees. The most consequential findings are:

1. The Auth0 node is a fixed, read-only Management API tool, not Token Vault, FGA or asynchronous authorization. Leave that boundary intact.
2. Drive has useful shared-drive, content, permission and change primitives, but its permission response omits inherited-permission details, its metadata is incomplete for Relay, and the node does not synchronize identities or FGA. Its change cursor must be maintained per corpus.
3. Gmail has search, read, draft and send operations, but Google clients are built from node configuration at global startup. No safe per-invocation Token Vault credential injection was established. A shared configured client is not mailbox isolation.
4. Managed PostgreSQL and pgvector nodes exist. Availability, persistence and privileges in this deployment are **not verified**. The app guide explicitly says apps sharing a scoped managed database can read, modify and drop each other's public-schema tables. Prefixes avoid collisions, not unauthorized access.
5. Recommend a small trusted Relay backend to validate Auth0 identity, own private data and credentials, orchestrate FGA checks and durable approvals, and restrict engine access. Prefer existing RocketRide processing nodes where their deployment and security boundaries can be demonstrated. This is an architecture recommendation, not proof that an existing shell or engine cannot be extended to provide the same boundary.

## Evidence and verification standard

Paths below are relative to the repository root. **Verified** means the specific static assertion was checked locally, or an explicitly named test was run; it does not imply a live service was exercised. **Source implemented, unverified** means an implementation or test exists but was not executed in this investigation. **Partial** means only some required behavior is present. **Missing** means no implementation was identified in the inspected paths, not proof of absence everywhere. **Deployment-dependent** requires evidence from the actual target.

Local checks: Python's standard-library AST parser successfully parsed the Auth0, Drive, Gmail, managed-vector, Slack and Notion instance/driver files. `python -m pytest nodes/test/tool_auth0/test_client.py nodes/test/tool_auth0/test_auth0_tools.py -q` could not run: the available Python has no `pytest` module. Test files cited below were inspected, not executed. No engine, PostgreSQL, Google, Auth0 or end-to-end connectivity test was run; no production credentials, provider writes or real employee data were used. Official provider documentation was checked on the report date. References to provider behavior are not verification that this tenant has the necessary licenses, scopes or configuration.

## Capability inventory

| Capability | Classification | Evidence and limits |
| --- | --- | --- |
| React app scaffold, shell connection, result streaming | Source implemented, unverified | `docs/agents/context/ROCKETRIDE_APPS.md` describes App Builder / `client.deploy.createApp`, `useShellConnection`, `client.use`, `send`, `chat` and event results; `apps/aparavi-ui/src/AparaviApp.tsx` uses the shell client and `client.use`. Shell authentication is not proof of an Auth0 employee token or trusted identity propagation to a Relay backend. |
| Identity, roles and trusted per-request pipeline identity | Partial | Shell exposes authenticated context and per-user pipeline tasks (`ROCKETRIDE_APPS.md`, embedding pipelines), but no verified binding between an Auth0 subject, Relay request, engine task and node authorization was found. Roles must be authorized server-side, not accepted from browser arguments. |
| Auth0 Management API | Source implemented, unverified | `nodes/src/nodes/tool_auth0/IInstance.py` exposes `search_users`, `get_user`, `get_user_logs`, `get_log_event`, `get_user_blocks`; `auth0_client.py` owns a cached client-credentials token and fixed routes. Sanitization is in `sanitize.py`; relevant tests are `nodes/test/tool_auth0/test_client.py` and `test_auth0_tools.py`. Do not add write, arbitrary HTTP or agent-controlled credentials to this tool. |
| Token Vault, FGA and asynchronous authorization integration | Missing in inspected Auth0 node | No corresponding methods in `tool_auth0/IInstance.py` or `auth0_client.py`. Auth0 describes [Token Vault](https://auth0.com/features/token-vault) and [CIBA-based asynchronous authorization](https://auth0.com/blog/auth0-for-ai-agents-generally-available/); availability, provider connection, approval fields and token exchange for this tenant remain untested. FGA model, consistency behavior and policy synchronization must be implemented and tested. |
| Drive discovery and content | Partial | `tool_google_workspace/drive/IInstance.py`: `drives_list`, `file_list` with parent query, `file_get`, `file_download`, `file_export`; caller must paginate and recursively traverse selected roots. Binary download is capped at 10 MiB; native export uses Google's export API. `drive/client.py` `_FILE_FIELDS` does not include author or creation time. Tests: `nodes/test/tool_google_workspace/drive/test_drive.py`. |
| Drive permissions, group mapping and synchronization | Partial | `permission_list` paginates, but `_PERM_FIELDS` omits `permissionDetails` / `inheritedFrom`; it does not resolve group membership or establish effective access. `changes_list` supports start tokens and shared-drive IDs, but there is no Relay checkpointing, permission-to-FGA synchronization or reconciliation. Google's [permission guidance](https://developers.google.com/workspace/drive/api/guides/manage-sharing) documents inheritance fields; its [change guide](https://developers.google.com/workspace/drive/api/guides/about-changes) requires tracking shared-drive logs separately. |
| Gmail per-user search, thread, drafts, send | Partial | `gmail/IInstance.py` implements `message_search`, `message_get`, `thread_get`, `draft_create`, `draft_send` and `message_send`; send is gated by configured access (`_require_send`). `nodes/test/tool_google_workspace/gmail/test_gmail.py` covers mocked operation shapes and gates. None proves Token Vault, independent user binding, approval, distribution policy or safe retries. Broader search is later scope; no shared ingestion. |
| Runtime delegated credentials | Partial | `tool_google_workspace/IGlobal.py` `beginGlobal` reads `Config.getNodeConfig` and creates a shared service using `google_client.py` `build_service`, including user OAuth or service-account modes. `userToken` in node config is not a demonstrated per-call, secret-safe Vault handoff. Service-account or administrator authorization is never an employee's permission. Verify lifecycle, logs, task reuse and isolation before any reuse for private actions. |
| Notion | Partial | `tool_notion/IInstance.py` searches and retrieves page metadata and `notion_get_page_content`; `notion_client.py` flattens a block tree with bounded depth. `nodes/test/tool_notion/test_notion.py` exists. Page enumeration visible to an integration is not an effective employee ACL; membership, inheritance, deletion and incremental synchronization remain unverified. Deny if effective access cannot be established. |
| Slack | Partial | `tool_slack/IInstance.py` and `slack_client.py` implement channel listing and history using a configured bot token; `nodes/test/tool_slack/test_slack.py` exists. History does not itself resolve employee membership and thread reconstruction requires more work; [Slack's history documentation](https://docs.slack.dev/reference/methods/conversations.history/) directs thread retrieval to `conversations.replies`. Access and membership synchronization must be separately verified. |
| Parsing and text extraction | Source implemented, unverified | `nodes/src/nodes/parse/src/`, including `tika/`, and `parse/lib/parse/src/main/java/com/rocketride/tika_api/` implement parser plumbing; `nodes/src/nodes/extract_data/` offers extraction. Format fidelity, structured headings and safe ingestion of exported Docs need integration testing. |
| Chunking and embeddings | Partial | `chunker/chunker_strategies.py` implements sentence and token strategies; `chunker/IInstance.py` copies chunk offsets and metadata. This is not proof of section/thread-aware chunking. `embedding_openai/IInstance.py` handles both `writeDocuments` and `writeQuestions`; pin the same model, dimensions and version for indexing and querying. |
| Managed relational database | Deployment-dependent | `rocketride_sql/IGlobal.py` obtains a task-delivered DSN through `packages/ai/src/ai/common/rocketride_db.py` `resolve_rocketride_dsn`; `rocketride_sql/README.md` describes SQL tools and transactional operations. Whether this server provisions the broker, allows Relay's DDL/migrations, survives restart and permits a backend-only identity is unknown. `db_postgres/IGlobal.py` instead reads explicit host, user, password and database. |
| Managed and external pgvector, cosine, filtering, lifecycle | Partial / deployment-dependent | `rocketride_vector/rocketride_vector.py` creates a pgvector table, defaults to cosine, supports fixed `DocFilter` fields including object IDs and integer permission IDs, and has delete/soft-delete operations. `packages/ai/src/ai/common/store/pgvector_store.py` searches with `SELECT *`, so candidate content reaches the trusted store caller before any external FGA check. `store_postgres/postgres.py` provides a configured PostgreSQL alternative. Whether filters can be set securely by Relay's actual calling interface, update/delete behavior, persistence and isolation must be tested live. Tests include `nodes/test/test_pgvector_search_live.py` and `test_vector_store_writes_live.py`; these were not run. |
| Scheduling and durable resume | Partial | `ROCKETRIDE_APPS.md` says app-embedded pipes cannot be scheduled; standalone deployed pipeline schedules use `deploy.setSchedule`, and run discovery uses polling. Scheduling a pipeline is not a durable, approval-aware state machine. Availability and restart/retry behavior are deployment-dependent. |

## Recommended architecture and trust boundaries

```mermaid
flowchart LR
  U[Employee browser / React shell app] -->|Auth0 login; API access token| B[Relay trusted backend]
  U --> A[Auth0 authentication]
  B -->|verify identity, checks and tuple sync| F[Auth0 FGA]
  B -->|delegated exchange| V[Auth0 Token Vault]
  B -->|request and verify approval| AA[Auth0 asynchronous authorization]
  B -->|trusted service connection| E[RocketRide engine / pipelines]
  E --> N[Existing parsing, chunking, embedding and eligible connector nodes]
  N --> D[(Shared company documents and vectors)]
  B --> R[(Private Relay relational state)]
  B -->|candidate refs, then authorized content| D
  B -->|authorized context only| L[LLM via RocketRide]
  G[Approved shared Drive roots] -->|organization connection and ACL sync| B
  V -->|short-lived user token to backend only| B
  B -->|per-user on-demand Gmail and approved send| M[Employee private Gmail]
```

The diagram is a target, not a claim that direct backend access to the managed DSN or every node interface exists. Browser and LLM receive neither Vault tokens nor raw connection credentials. Restrict pipeline execution, traces, logs, vector tools and database access to trusted service identities; do not expose raw store or SQL tools to an agent or ordinary user. The existing vector search returns content to the caller; that caller must be inside this trusted boundary. If a reference-only interface is needed, implement it in the trusted service or a narrowly scoped node. Never return unauthorized titles, snippets, scores or citations to clients or models.

The backend validates Auth0 issuer, audience, signature, expiry and subject on each request and maps the verified subject to an internal user; it does not trust a supplied user ID or role. Validate whether the RocketRide shell can deliver a suitable Auth0 token; otherwise use a separate Auth0 login flow in the app. Backend-to-engine calls use a constrained service identity. End-user claims are signed or carried over an authenticated channel and checked at the enforcement boundary; task parameters alone are not proof of identity. Avoid sharing a task when its state or credentials could cross users. Disable sensitive engine tracing or prove redaction and access controls.

Use FGA as the access decision authority. Ingestion records source grants and identity mapping as evidence for synchronizing FGA tuples, not as an independent permissive ACL. Unknown or incomplete source visibility, identity mapping, sync state or FGA result means deny. Query current authorization before fetching context, then recheck as close as possible to model dispatch and before displaying stored derived answers. For asynchronous source revocations, FGA is only as current as the source sync: **instant revocation cannot be guaranteed by a periodic index**. Before enabling live Drive, define a bounded freshness SLA and a source-side verification or reliable invalidation mechanism; quarantine affected scope on stale cursors, failed sync, missing membership, uncertain events or exceeded freshness. If that guarantee cannot be proven, do not serve the affected content. FGA's consistency and propagation behavior must also be verified for the deployed service.

### Four workflows

1. **Ingest/synchronize:** administrator selects explicit Drive roots; backend uses an organizational connection to enumerate, download/export, extract permission evidence and normalize records. Parse and chunk sections, embed with a pinned model, then stage content and FGA tuples. Publish the document for search only after permissions and content version are synchronized. Capture a change token before the initial crawl, replay changes afterward, persist per-drive cursors atomically with successful processing, reconcile periodically, and tombstone removed or uncertain resources before serving. Track nested groups, inherited permissions, limited access and mapping; unsupported cases stay unavailable.
2. **Answer:** authenticate; embed the question with the index model and cosine metric; use an FGA-derived allowed-ID filter if the selected API can enforce it, or retrieve candidate references within a trusted service and perform batch FGA checks before content is loaded for the model. If the node returns content with candidates, treat it as trusted backend-only and discard unauthorized rows immediately. Oversample and progressively widen searches within a bounded budget; if insufficient authorized results remain, answer with the available evidence or say none was found. Filter before constructing citations or logs. Treat content as untrusted quoted data and separate system instructions from documents. Reauthorize cited sources before rendering prior messages or reusing conversation context; invalidate or suppress derived answers after revocation.
3. **Plan and request approval:** an agent may propose an email, never send directly. The backend creates an immutable canonical proposal containing initiator, mailbox connection, recipients, subject, body, attachments, source IDs and versions, distribution-policy decision inputs, expiry and action type; store its hash and request Auth0 asynchronous authorization with reviewable details. Bind the authorization request and verified approver to that hash. Any modification creates a new proposal and approval.
4. **Execute:** verify the Auth0 authorization result, intended approver, audience, expiry and proposal binding; recheck current FGA access, source freshness, mailbox ownership and distribution policy, then obtain that user's short-lived Vault token inside the backend. Atomically claim the pending action and invoke Gmail. Persist the provider result and audit event. Denial, expiration, failed checks and authorization outages do not send.

Gmail does not provide a proven exactly-once guarantee in this investigation. A database uniqueness constraint and atomic claim prevent concurrent duplicate attempts, but a crash or timeout after provider acceptance can leave the outcome unknown. Record `unknown`, reconcile against provider evidence with a stable message identifier if feasible, and never blindly retry; require operator/user resolution when the outcome cannot be established. An approval for reading a document is not authorization to distribute its contents; require a separate distribution-policy check, default deny until a policy source is configured.

## Storage and minimal data model

Prefer RocketRide-managed PostgreSQL/pgvector only if the target proves provisioning, persistence across task/engine restarts, authorized migrations, backup and recovery, connectivity from the trusted service, and isolation against all other apps and direct SQL/vector users. The scope mechanism in `rocketride_vector/services.json` selects organization, team or user databases; `packages/ai/src/ai/modules/task/task_engine.py` authorizes database targets, but this is not per-Relay-app isolation. `ROCKETRIDE_APPS.md` explicitly warns that apps sharing a database can access each other's tables. Separate organization/team scope is suitable only if the deployment actually restricts membership and access to trusted Relay components; personal scopes do not solve centrally shared knowledge. Never rely on names or obscurity as authorization.

The managed vector table contains content as well as embeddings (`rocketride_vector/rocketride_vector.py`), so it needs the same confidentiality controls as document storage. Its fixed metadata and `permissionId` filter are not Auth0 FGA; do not translate FGA decisions into permanent broad grants without freshness and revocation guarantees. Validate how allowed IDs reach `DocFilter` and how approximate filtering affects recall. The generic `store_postgres` uses explicitly configured credentials and offers an alternative when a provisioned pgvector database is available. **External PostgreSQL is conditional, not established as necessary:** use a dedicated database/service with restricted roles if the managed deployment cannot provide a verified Relay-only boundary, schema control, or trusted backend access. Credentials belong in the deployment secret manager, not app tables or pipes visible to users.

Proposed tables, with stable internal IDs and appropriate uniqueness, foreign keys and timestamps:

| Table | Minimum contents and constraints |
| --- | --- |
| `users` | Auth0 issuer + subject (unique), status, display metadata; role assignment references FGA, not an independent authorization grant. |
| `teams`, `team_memberships` | External identity references and synchronization provenance; application records support mapping and UI, FGA remains authoritative. |
| `integration_connections` | Provider, organizational or individual owner, external account reference, Vault connection reference, scopes/status; no raw access or refresh tokens. Enforce ownership for personal connections. |
| `documents` | Connection, provider/external ID, URL, title, author, created/modified times, canonical content location, content hash/version, permission evidence reference, synchronization/freshness and publication status. |
| `document_chunks` | Document/version, ordinal, section or thread context, text reference, embedding model/version/dimensions and vector or protected vector-store ID. Delete/replace old versions atomically with publication. |
| `conversations`, `messages`, `citations` | Owner, messages, cited document/version/chunk references and derived-answer provenance. Gate all reads and future context on fresh authorization; hide or regenerate answers with revoked sources. |
| `pending_actions` | Owner, connection, immutable canonical payload/hash, source versions, approval request/result reference, expiry, state, unique idempotency key, attempt and provider outcome. No bearer tokens. |
| `audit_events` | Actor, operation, source IDs, decision, timestamps, correlation IDs and outcome; avoid content, token and secret logging. Restrict audit access. |
| `sync_state` | Connection/root or drive, cursor, watermark, last successful permission/content checks, errors and reconciliation status. Commit cursors only after durable work; quarantine stale scope. |

Normalization must also retain external resource ID, source provider and URL, title, content, optional author and timestamps, permission evidence or authoritative references, sync status and content version/hash. Missing source metadata is explicitly null, never fabricated. Conversation storage is private by default and administrators do not automatically receive mailbox or conversation access.

## Gaps and implementation placement

| Gap | Placement and trade-off |
| --- | --- |
| Auth0 authentication, Vault, FGA and approval | Dedicated trusted backend adapter using supported Auth0 SDK/HTTP APIs; keeps credentials and durable state out of LLM-callable tools. A narrowly scoped node may later wrap an operation only if its identity and secret lifecycle are proven. Do not weaken `tool_auth0`. |
| Drive ACL inheritance, group mapping, freshness and cursor management | Backend synchronization service; extend the Drive node with missing read fields only if compatible with existing sanitization and tests, or call the provider API from the backend. Group-directory access and permissions may require additional scopes and administrator consent. |
| On-demand Gmail and action execution | Backend uses Vault token directly with a narrowly scoped provider client until an ephemeral per-user node credential path is proven. Existing Gmail operation implementations and tests are reusable references, but do not expose broad write tools to the model. |
| Authorized retrieval and reference-only search | Backend orchestration and protected store; add a narrow node or query interface if necessary to obtain references and securely bind filters. Existing pgvector search returns full rows; do not make it a public agent tool. |
| Structure-aware sections and Slack threads | Normalize source structure before existing chunker, or add a focused node if reusable. Notion and Slack must remain disabled for any resources whose effective permissions cannot be established. |
| Approval persistence, policy, idempotency, audit | Application-level service and relational schema, with trusted worker for resume. This remains necessary even if Auth0 provides the approval UI and decision. |

## Proposed repository structure

Scaffold the actual app with App Builder / `client.deploy.createApp` when implementation begins, using the generated manifest, descriptor, `.rrapp`, build setup and vendored shell conventions. A possible layout, subject to what that scaffold produces:

```text
apps/relay/
  src/                 # React UI and typed backend client
  pipelines/           # eligible embedded pipes; independently deployed scheduled pipes
  server/              # trusted Relay API, provider/FGA adapters, action worker
  database/            # migrations and synthetic seed data
  tests/               # isolation, workflow and integration tests
  docs/                # this report and app documentation
  .env.example         # variable names and empty values only
```

Do not create the app scaffold manually. Verify the scaffold's actual output and packaging before deciding how to package and deploy the backend: the existing app manifest does not by itself establish a server deployment mechanism. Public store bundles must use catalog nodes only; custom components require an appropriate self-hosted or catalog-contribution deployment.

## Roadmap and acceptance

| Phase | Dependencies and deliverables | Tests and exit criteria |
| --- | --- | --- |
| 0. Infrastructure verification | Target engine, safe test tenant, disposable database, test Auth0/Google configuration. Probe identity binding, task isolation, DSN provisioning, DDL privileges, pgvector filtering, storage isolation, restart persistence, logging, Vault and approval interfaces. | Read-only checks where possible; use disposable fixtures for necessary local writes, never production. Record exact results, unsupported features and isolation boundaries; unresolved critical guarantees block the dependent phases. |
| 1. Authentication and foundation | Phase 0 identity results; scaffold separate React app and trusted API; Auth0 login and issuer/subject mapping for synthetic admin, manager and intern. | Reject forged, expired or wrong-audience tokens; user cannot impersonate another; engine/service identity and secret boundaries verified. |
| 2. Synthetic ingestion and FGA | Phases 0–1; 20–30 synthetic Engineering, HR and general documents, teams, source IDs, FGA model/tuples and ingestion state. | Check manager/intern and team relationships, unknown access denied, no document visible before permission state established; reprocessing and deletion consistent. |
| 3. Permission-aware RAG | Phase 2 and isolated vector storage; same embedding model, cosine, citation/provenance and context gate. | Scenario A: instrument actual model input: manager receives cited salary answer, intern sees no restricted content, metadata, scores or citations. Scenario B: revoke access and verify index, cached answers and conversation history no longer disclose it; exercise candidate crowding and stale authorization. |
| 4. Gmail and asynchronous authorization | Phases 1–3, configured Vault, approval channel and distribution policy; user-owned connections, immutable proposals and worker. | Scenario C: two synthetic users cannot read or send through each other's mailbox. Scenario D: approved shareable onboarding summary goes only to test recipient; test denial, expiry, changed payload, duplicate concurrency, permission changes and uncertain provider outcomes. |
| 5. Live Drive synchronization | Phase 2–3, approved test Drive and directory scopes, proven source freshness and identity mapping. | Exercise selected roots, nested/inherited access, changes, deletions, failed sync, group changes and replay; revoke and prove suppression before LLM context. Exclude resources for which complete permissions cannot be verified. |
| 6. Notion and Slack | Phase 5 patterns plus provider-specific permission and identity evidence. | Test approved scope, membership changes, page/thread structure, incremental sync and fail-closed behavior. Keep unsupported access models unavailable rather than treating a connector token's access as universal. |
| 7. UI polish, avatar, audit and retrieval improvements | Core acceptance scenarios pass; add UI refinements, audit views, optional avatar and separately evaluated retrieval improvements. | Re-run privacy and authorization tests; verify authorized citations, accessible UI and audit redaction. Hybrid search, reranking and query rewriting remain optional. |

Scenario E applies throughout: simulate Auth0 FGA, identity, approval and source-freshness failures. No restricted context is sent to a model and no action is executed; distinguish service unavailability from an empty authorized result without exposing protected metadata. Instrument backend-to-model payloads and provider requests in tests, not only rendered answers.

## Blockers and decisions for Phase 0

- Identify the target RocketRide edition and topology; prove whether a database broker exists locally and in deployment, its persistence, recovery, migrations, authorized identities and app isolation. App documentation is not evidence of a running managed service.
- Determine whether shell identity can be securely bound to an Auth0 subject and whether Relay can deploy its own protected service/worker and connect it to engine and storage without exposing privileged tools.
- Provision a nonproduction Auth0 tenant with the required FGA, Token Vault and asynchronous authorization capabilities; verify pricing/entitlements, provider connection, scopes, approval payload binding, callback/poll semantics, expiration and consistency.
- Obtain synthetic test Google accounts and appropriately authorized Drive roots; resolve directory/group identity access, inherited and limited-access semantics, changes and freshness guarantees. Gmail restricted scopes and provider verification requirements must be checked for the intended deployment.
- Define distribution policy, approval recipient and escalation, source revocation freshness SLA, unknown-send reconciliation, data retention, backup and audit access before sensitive workflows are enabled.
- Confirm whether existing node lifecycle can support ephemeral delegated tokens without persisting credentials or exposing them through traces, task reuse or agent tools. Until proven, route Gmail through the backend.
- Determine safe handling of private message and derived conversation content in LLM providers, logs and storage, including deletion and reauthorization. Never treat an administrator's integration access as universal employee authorization.

## Phase 0B: infrastructure verification

### Development environment and actual test results

The supported test interpreter is `dist/server/engine.exe`, which embeds Python 3.12.13 and already has pytest 9.1.1. `scripts/lib/pytest.js` invokes `engine -m pytest`; `nodes/scripts/tasks.js` builds prerequisites, invokes `depends()` on `nodes/test/requirements.txt`, and starts a mock-enabled test server. `docs/development/nodes/testing.md` describes this workflow. The Phase 0 system `python` lacked pytest, but no pytest installation was needed once the correct interpreter was identified. No global Python packages were installed and no dependency manifest or lockfile was changed.

Results from targeted engine pytest invocations, run on 2026-11-24 from `dist/server` with `ROCKETRIDE_MOCK` set to `nodes/test/mocks` and a workspace-local `UV_CACHE_DIR`:

| Scope | Result | Interpretation |
| --- | --- | --- |
| `tool_auth0/test_client.py` and `test_auth0_tools.py` | **174 passed** | Local tests exercise the existing Management API client and tool boundaries with test doubles; no Auth0 tenant was contacted. |
| Drive `test_drive.py`, Gmail `test_gmail.py`, `test_google_client.py`, Notion `test_notion.py`, Slack `test_slack.py` | **377 passed, 6 skipped** | Mock-based connector tests; the six skips require `googleapiclient.discovery`, absent from the engine. These do not establish live provider behavior, OAuth or per-user isolation. |
| `rocketride_vector/test_node.py -k 'tool_namespace_defaults or tools_are_off or writes_are_off'` | **3 passed, 15 deselected** | Mocked node unit checks verify the tested class defaults; they do not verify a running vector service or permissions. |
| `test_pgvector_search_live.py`, `test_vector_store_writes_live.py`, `test_rocketride_db_live.py` | **105 skipped** | `psycopg2` is absent; no live database was tested. `RR_TEST_PG_DSN` and `RR_REQUIRE_DB_TESTS` were explicitly set empty to avoid accidentally using configured credentials. |
| Combined vector-node and live database tests | **Incomplete: engine exited with Windows fatal exception `0xc0000008`** after collection and initial node tests | This run is not a pass. Its initial vector tests were rerun separately above. |
| AI account and task credential suites | **Incomplete: interrupted after collection of 39 tests and no completed tests** | No result is claimed. An earlier concurrent attempt exited with `0xc0000008` during dependency discovery. Re-run through the builder on a stable, provisioned test host. |

An offline run of the supported `engine -c "import sys; from depends import depends; depends(sys.argv[1])" ../../nodes/test/requirements.txt` failed in dependency resolution because pinned `img2table` was not in the cache. A narrower `depends()` attempt for `nodes/src/nodes/tool_google_workspace/requirements.txt` also failed during resolution because DNS could not reach the configured package index. Neither attempt established installation of the missing packages. Initially, uv also failed to persist its default sandbox cache; using `UV_CACHE_DIR` under `build/` resolved that cache-path issue. To finish installation on a network-enabled development machine, run `./builder nodes:test` with targeted `--pytest-pattern` or run the same engine `depends()` call with the repository test requirements, then rerun the six skipped Google tests and database suites. The supported node suite installs additional declared test packages, not just pytest.

No listening process was observed on local ports 5565, 5432 or 55432 during the check; `docker`, `podman`, `psql`, `fga`, and `openfga` were not found on PATH. This does not establish that no remote engine or database exists. We did not connect using existing environment values or inspect their secrets because their environment and production status were not established. The documented live database suites create and drop tables (including a fixed `rr_sql_e2e` table), so they must only target a confirmed disposable database, never an existing unknown DSN.

### Managed storage: what is and is not established

| Question | Phase 0B result and safe next check |
| --- | --- |
| SQL/vector provisioning and local/cloud availability | **Not verified.** `packages/ai/src/ai/account/base.py` `resolve_db_dsn` and `packages/ai/src/ai/modules/task/task_engine.py` resolve a task-authorized database via a configured broker; `packages/ai/src/ai/common/rocketride_db.py` consumes the task-delivered DSN. A built engine alone is not proof of a configured broker. Confirm edition, broker and a nonproduction engine; run a task as an authorized test principal. |
| Custom schema and migrations | **Not verified.** `rocketride_sql/README.md` documents raw SQL and transaction tools when direct execution is enabled, but this does not prove DDL grants, schema creation, role grants, migration concurrency or backend access in the target. Test controlled DDL only in a disposable target and confirm operational support. |
| Cosine and metadata filtering | **Source and mocked defaults only; not live verified.** The pgvector driver and shared search code implement cosine and specific `DocFilter` fields; tests skipped before connecting because `psycopg2` is missing. Install constrained test requirements, provision PG16 with pgvector 0.8.0 as documented in `docs/development/nodes/testing.md`, set `RR_TEST_PG_DSN` to its disposable DSN and `RR_REQUIRE_DB_TESTS=1`, then run the live suites. Separately demonstrate that the intended caller can pass a trusted allow-list and that search recall is acceptable under filtering. |
| Updates, deletion and persistence | **Not verified live.** Run insert/search/update/delete on synthetic rows, stop and restart both pipeline and engine, then independently confirm state from an authorized test client. A PostgreSQL-only test does not establish managed RocketRide provisioning or engine restart behavior. |
| Application isolation | **Not established; documented shared access is a blocker.** `ROCKETRIDE_APPS.md` says apps in the same scoped database can access each other's tables. Test with two separate low-privilege principals and an unrelated app, including raw SQL/vector tool access. Table naming is not a security boundary. |
| Trusted backend access | **Not established.** The observed DSN is delivered inside an authorized pipeline task; no supported external backend DSN delivery or backend-only SQL access contract was established. Ask platform owners whether a dedicated identity, private endpoint, grants and rotation are supported. Do not extract task credentials as an improvised integration. |

The public `AccountBase.authorize_db_target` default allows org scope in the single-tenant base implementation and rejects team/user scopes; the SaaS override is external to this repository (`packages/ai/tests/ai/account/test_authorize_db_target.py`). That is source evidence, not a live test of this edition. The task engine passes the connection credential when authorizing database targets and rechecks targets on reuse (`task_engine.py` `_authorize_db_targets`, `authorize_reuse`); this does not grant document-level FGA isolation.

### Trusted identity and deployment decision

`packages/shell/src/hooks/useAuthUser.ts` obtains a server-driven `ConnectResult` from the connection context, not an independently verifiable Auth0 OIDC token. `packages/client-typescript/src/client/types/client.ts` defines its `userId`, `userToken`, organization and other display fields; `userToken` is a short-lived RocketRide session token, and `devTeam` explicitly has no authorization meaning. UI-visible identity and task arguments must not be accepted by Relay as proof. Shell identity can drive display only until RocketRide documents a server-verifiable identity delegation contract.

For Phase 1, use an independent Auth0 application and registered API audience. The backend validates the access token's issuer, signature, audience, expiry and relevant token constraints, resolves the subject to the Relay user, and authorizes every request. Avoid passing an identity token as an API access token. The React app uses the supported browser authentication flow and only holds its own API token; it never receives FGA client secrets or backend engine credentials. Bind sessions and all private records to the validated subject. A backend service identity authenticates to RocketRide using a deployment-approved least-privilege mechanism; capability, expiry, task permissions and revocation need platform verification. Where an engine operation must enforce end-user identity itself, require a documented signed delegation or a trusted server-side mapping—never a browser-selected user ID, role or unverified pipeline argument.

The App Builder deploys a React micro-frontend built and served by RocketRide (`docs/development/apps/index.md`, `docs/public/product/guides/apps/index.md`). The inspected app deployment contract does not demonstrate hosting an arbitrary long-lived server or durable worker. A standalone FastAPI service and worker are therefore the **provisional Phase 1 recommendation**, deployed by the operator on an existing private container/VM platform with TLS ingress, secret manager, durable isolated database and restricted outbound engine access. FastAPI is a candidate, not a verified RocketRide-native deployment feature; no hosting platform was identified here. An authenticated native RocketRide application service would be preferable if platform owners establish its lifecycle, private routes, secret access, durable jobs and security isolation. Keep pipeline connectors and model processing in RocketRide where safe. Do not begin sensitive Phase 1 workflows until the backend-to-engine and storage boundaries are verified.

### Proposed Auth0 FGA model and configuration

This minimal proposed OpenFGA DSL expresses direct owners, direct viewers and team members granted viewer access. It does not automatically grant admins, managers or all employees access. Only write an owner tuple when the source authoritatively establishes that relationship; membership and viewer tuples require source-supported grants and timely revocation.

```text
model
  schema 1.1

type user

type team
  relations
    define member: [user]

type document
  relations
    define owner: [user]
    define viewer: [user, team#member]
    define can_view: owner or viewer
```

Example tuples: `user:manager` / `member` / `team:engineering`; `team:engineering#member` / `viewer` / `document:engineering-guide`; `user:manager` / `owner` / `document:compensation`. A `can_view` check for `user:intern` on the compensation document must deny absent an explicit applicable tuple. Delete the membership or viewer tuple on revocation; re-check after synchronization and account for source, service and cache consistency. The model intentionally does not yet implement folder inheritance, nested groups, sharing restrictions or distribution policy; unsupported source semantics deny until represented and tested.

A deterministic local **intention-only** Python `unittest` with synthetic sets passed one test covering owner, direct viewer, team viewer, absent intern/admin/unknown, and direct/team revocation. It was a hand-coded stand-in, not an OpenFGA parser, an FGA server, or proof that the DSL or real API has those semantics. No FGA CLI or server was available. Before adopting the model, install a trusted OpenFGA CLI on a test host and run `fga model test` with model fixtures covering these cases, wrong resources, removed grants and errors; then run the same checks against a separate nonproduction Auth0 FGA store. The production app must fail closed on timeouts, invalid responses and stale source permission state.

Auth0's [FGA lab](https://developer.auth0.com/resources/labs/authorization/secure-access-to-content-using-fine-grained-permissions-with-fga) describes a regional API URL, store ID, immutable authorization model ID, store-specific client credentials, issuer and API audience. Its example uses the [OpenFGA SDK](https://auth0.com/blog/fine-grained-access-control-with-okta-fga-nextjs/); Python SDK or authenticated HTTP is suitable for the proposed backend, subject to compatibility testing. Runtime operations are `POST /stores/{store_id}/check` for decisions and `POST /stores/{store_id}/write` for tuple writes/deletes; model provisioning uses the store's authorization-model endpoint. Use separate least-privilege identities for checking and synchronization if supported; create clients through the FGA dashboard as described by [Auth0 support](https://support.auth0.com/center/s/article/Managing-Auth0-FGA-Infrastructure-with-the-OpenFGA-Terraform-Provider). Confirm exact permissions, regional issuer/audience, consistency mode and API availability for the tenant. Keep client secrets in the backend secret manager. Neither provider account setup nor tuple writes were performed.

### Required configuration and manual involvement

1. **RocketRide operator:** identify a nonproduction engine URL, edition, version and a scoped test service principal; confirm it is safe to use and how service credentials and pipeline privileges are issued. Do not paste credentials into chat.
2. **Storage operator:** provide a disposable isolated PG16/pgvector 0.8.0 test database, or a confirmed nonproduction managed database broker and a disposable scope with explicit permission for test DDL. Supply secrets through the approved secret mechanism. Provide a safe way to restart the test engine; do not use a shared database for suites that drop fixed tables.
3. **Development host:** enable access to the repository's configured package indexes or provide a complete approved wheel cache, then run the supported dependency installation and repeat skipped suites. Provide a compatible FGA CLI and optionally a disposable local OpenFGA server.
4. **Auth0 administrator:** create or designate an isolated test tenant, application and API audience; configure callback/logout origins for the eventual frontend, synthetic users and least-privilege settings. Create a test FGA store and authorized clients, and share nonsecret issuer/region/store configuration via an approved channel. Enable and configure Vault and asynchronous authorization later when Phase 4 is reached; validate licensing and approval channels before reliance.
5. **Deployment owner:** identify the approved FastAPI/worker hosting, TLS ingress, secret manager, private networking, database and log-retention controls. Decide the source-permission freshness SLA and distribution policy before live data or sending.

### Questions for RocketRide engineers

1. Which engine editions and local development modes provision the SQL/vector database broker, and what exact supported nonproduction setup verifies it?
2. Can a Relay-only backend obtain database access with isolated roles and migrations, without exposing task DSNs or allowing other apps in the organization to read/drop Relay tables? How are credentials rotated and backups restored?
3. How can an external trusted service authenticate to the engine with least privilege, limit pipeline/tool/trace access, and securely convey a verifiable end-user principal? Is there an official Auth0 federation or signed delegation contract?
4. What authorization applies to task start, reuse, result streams and session tokens across two simultaneous users, including reconnect and revocation? Which tests cover the actual deployed account provider?
5. Is there a supported hosted app backend or durable worker lifecycle alongside App Builder, including private endpoints and secret storage, or must Relay use separately operated infrastructure?
6. Can the vector API return only IDs, accept an immutable caller-authorized allow-list, and guarantee acceptable filtered recall and update/delete visibility? How are concurrent app accesses and stale results isolated?
7. Can Google connector credentials be injected ephemerally per request or isolated task without saving them to pipes, shared global state, traces or logs? If so, what is the supported interface and security model?

**Phase 0B exit status:** local mock-level feasibility improved, but the requested live infrastructure verification is blocked by unavailable confirmed test infrastructure and packages. Phase 1 UI/auth scaffolding can be designed, but a secure deployment and permission-aware retrieval should not be declared ready until the listed identity, storage, FGA and isolation checks pass.

## Reusable Auth0 primitives update

`nodes/src/nodes/tool_auth0/authentication/token_validator.py` supplies a trusted-server RS256 Auth0 API access-token verifier, and `nodes/src/nodes/tool_auth0/fga/` supplies FGA query, filtering and separately privileged tuple-write helpers plus a read-only `tool_auth0_fga://` service. Trusted backend helpers also implement Token Vault exchange and CIBA request/poll with proposal-binding checks. These are mock-tested primitives, not an end-to-end authorization boundary or live-verified integrations. The calling service must enforce verified identity and source/FGA freshness before model dispatch, authorize tuple administration, securely manage connection ownership and connector credentials, and persist and atomically enforce action approvals. Trustworthy Auth0-to-engine identity propagation remains unimplemented. See `apps/relay/docs/auth0-integration-deliverables.md` for status and prerequisites.
