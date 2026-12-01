# Reusable Auth0 integration deliverables

> Historical implementation work log: individual entries capture evidence available when written. [PROGRESS.md](PROGRESS.md) is the current project status; [HANDOFF.md](HANDOFF.md) records the next task. Do not interpret an older statement about live verification as current without checking recorded evidence.

Status: **partial implementation; significant deliverables remain open**. All new capabilities are unverified live. The existing `tool_auth0://` Management API remains read-only and backward compatible. No production credentials or external write actions were used.

The current [capability audit](auth0-capability-matrix.md) separates registered services, trusted helpers, provider-supported gaps and deployment evidence. The approval workflow now requires a trusted proposal-description callback and isolates policy callbacks from the saved action; this changes its internal constructor and `propose` interface. The description must accurately communicate material action details. Connected Accounts discovery, consent and ownership remain unimplemented.

Dependency order: verify provider contracts and trust boundaries; implement independently testable trusted primitives; integrate only where the engine offers a provable invocation boundary; run regression and packaging checks; document remaining deployment and live-test prerequisites.

## Final implementation pass

- [ ] Verify FGA node discovery and initialization; determine safe registration of Vault and CIBA services. **Partial:** engine registry sees FGA; source import and class construction work with a source path, and lifecycle is mock-tested. Packaged pipeline execution is unverified. Vault and CIBA remain trusted-backend APIs because their credential-bearing operations cannot safely be invoked as unrestricted tools.
- [ ] Implement and test a trusted identity and mandatory retrieval workflow. **Partial:** `fga/workflow.py` verifies the bearer and filters and rechecks candidate references before a model callback, with synthetic tests. This is a trusted-backend interface, not a RocketRide documents-lane node; deployment must prevent direct bypass.
- [ ] Wire privileged FGA synchronization through an authenticated administrative boundary. **Partial:** `AuthorizedTupleSync` verifies the bearer and requires a trusted authorization callback before invoking a separately credentialed writer. Tests cover denial and failures; a deployed administrative endpoint and provider synchronization remain unverified.
- [ ] Integrate per-user Vault credentials with an isolated Gmail execution and test concurrent users. **Partial:** `token_vault/gmail.py` checks a trusted ownership callback and uses the existing connector builder with per-call credentials; synthetic concurrent-user tests pass. Live Google dependency and connection ownership registry are unavailable.
- [ ] Exercise a durable approval workflow with immutable binding, replay and concurrency safeguards. **Partial:** `async_authorization/workflow.py` persists the proposal in SQLite before CIBA, verifies the response, rechecks policy and claims execution atomically; synthetic approval, denial, expiration, revocation, concurrency, changed proposal and uncertain result tests pass. It is a backend workflow, not a hosted application or registered node, and its SQLite operational security and live CIBA are unverified.
- [ ] Run supported tests, investigate the engine crash, and update status and exact blockers. **Partial:** results and limitations below; actual engine pipeline execution and example-model integration remain unverified.

## D1 — Fine-Grained Authorization

- [ ] Verify official check, batch check, list, read, model and write contracts, pagination and errors.
- [ ] Register a service only if its exposure does not let untrusted callers bypass authorization.
- [ ] Implement fail-closed deterministic decisions and separately authorized administrative mutation; a configuration flag alone is insufficient.
- [ ] Test grants, revocations, outages, malformed responses and cross-store boundaries using synthetic data. A trusted single-check client and local allow/deny, error and cross-store injection tests exist; provider-side revocation and store isolation remain unverified.
- [ ] Establish deterministic pre-LLM enforcement with a trusted subject, or document the precise missing boundary.
- [ ] Document nonproduction live setup and independently verify it. Live status: not run.

## D2 — Token Vault

- [ ] Verify exchange, provider connection, revocation, offline access and reconnection contracts against official documentation.
- [ ] Establish server-authenticated ownership for personal and organizational connections.
- [ ] Implement a trusted per-execution credential handoff without exposing bearer credentials to agents, logs or configuration, or document the exact blocker.
- [ ] Test cross-user isolation, substitution, revocation and leakage. Live status: not run.

## D3 — Asynchronous authorization

- [ ] Verify supported CIBA initiation, polling, token validation, expiry and denial contracts.
- [ ] Implement trusted request and result primitives without exposing authorization credentials.
- [ ] Demonstrate immutable proposal binding, expiration, replay prevention, revalidation and concurrent execution safeguards at the application boundary.
- [ ] Document uncertain provider outcomes and nonproduction live setup. Live status: not run.

## D4 — Trusted identity

- [x] Implement JWT/JWKS verification using PyJWT with issuer, audience, signature, expiry and key rotation checks, for a dedicated API audience and Auth0-managed domain.
- [ ] Test malformed, forged, expired and wrong-issuer/audience tokens and spoofed subjects. Forgery, expiry, issuer, audience and key rotation are covered locally; a trusted engine identity propagation test is still missing.
- [ ] Establish trusted invocation identity propagation, or document the exact engine boundary preventing it. Live status: not run.

## D5 — Integration and packaging

- [ ] Validate service descriptors, credentials, node discovery and packaging for each registered service.
- [x] Preserve existing Management API protocol, read-only security and targeted regression tests.
- [ ] Run relevant connector, formatting, lint and pre-commit checks; identify environment blockers.

## D6 — Examples

- [ ] Provide synthetic FGA, permission-aware retrieval, Gmail delegation and approved-action examples.
- [ ] Label each example as functioning, mock-tested, proposed or blocked; do not imply live verification.

## D7 — Documentation and verification

- [ ] Complete node documentation and setup guidance, update the architecture investigation, and record tests, blockers and manual setup.
- [ ] Provide a final inventory, security-boundary explanation and remaining live verification steps.

## Known prerequisites and blockers

- Phase 0B found no established authenticated Auth0-to-node subject boundary, safe per-user Google credential handoff, isolated managed storage, or disposable Auth0/Google test infrastructure.
- The engine contains pytest. Some dependencies are absent and the constrained dependency installer could not resolve its package index. Do not install globally or silently replace missing infrastructure with mocks.

## Current implementation and evidence

| Component | Implemented and local verification | Outstanding work |
| --- | --- | --- |
| Trusted API identity | `tool_auth0/authentication/token_validator.py`: RS256, JWKS, pinned Auth0-managed issuer, dedicated audience, expiry and subject; actual RSA-signed synthetic test tokens and mocked JWKS, including rotation and outage. | Not registered as a node. The API audience must differ from the login client's ID-token audience. Custom domains and opaque tokens are unsupported. No trustworthy identity binding into engine invocations or live Auth0 test. |
| FGA decision | `tool_auth0/fga/client.py`: pinned regional endpoint, store/model and client-credentials acquisition. The separate `tool_auth0_fga://` service exposes checks, a bounded sequential batch, object/user lists, tuple reads and model reads. `retrieval.py` filters opaque candidates and aborts on an error. `admin.py` supplies tuple writes to a separate trusted backend process, not an agent tool. | The tools can reveal arbitrary relationships and are only suitable for a trusted pipeline. They are not mandatory engine interception and do not authenticate the subject. The batch is not the native API. The application must enforce administrative authorization and isolate write credentials. No real FGA engine or live verification. |
| Existing node | Original Management API implementation and descriptor untouched. The targeted test batch below includes configuration, UI schema, packaging and existing client/tool regression cases. | Runtime catalog discovery and packaging of the new service have not been demonstrated. |
| Token Vault | `token_vault/client.py` validates the presented user access token, exchanges that same token using the documented federated grant, and calls trusted connector code. Synthetic HTTP and isolation tests exist. | No verified connection ownership or Google node handoff exists. The existing Google connector builds a global client from node configuration; there is no verified user-bound per-execution secret channel. A trusted connector must not leak, log or encode credentials. No live exchange. |
| Async authorization | `async_authorization/client.py` implements CIBA initiation and polling; `binding.py` checks proposal hashes, request identity, expiry and verified approver. Synthetic HTTP and binding tests exist. | A trusted application must persist and associate the Auth0 response with the immutable proposal, recheck policy and atomically prevent replay; these helpers cannot provide durable action enforcement. No live CIBA test. |

Tests executed in the RocketRide engine on 2026-11-24: `pytest` on `test_trusted_primitives.py`, `test_client.py`, `test_auth0_tools.py`, `test_configuration.py`, `test_ui_schema.py`, and `test_packaging.py`: **212 passed**. This includes 23 new synthetic tests and 189 existing tests, including the previous 174 client/tool checks. The tests use mocked HTTP and no real provider calls. A directory-wide run crashed with Windows exception `0xc0000008`; a separate explicit run including `test_example_model.py` was interrupted when the local fake-service integration did not complete, so it is not counted. `python -m ruff check` passed for new files; the existing node README validator passed. New service registration, catalog generation, pre-commit and a live service test were not run.

Subsequent FGA node work: the isolated `test_fga_node.py` run passed **7 tests** with mocked HTTP and node classes. `nodes:credentials-generate` added the new service to the credential catalog, followed by curated required fields; `nodes:credentials-check` passed. The descriptor's protocol and path were checked in the local test, but actual engine discovery was not run. `nodes:docs-generate` skipped because this checkout's branch is not `main`, `stage` or `develop`; its generated schema block remains to be regenerated in a supported environment. A combined regression attempt hit the recurring Windows exception `0xc0000008` before the final report, so it is not counted as a pass. No live Auth0 call was made.

The expanded FGA query tests reported **13 passed**, but the engine exited with Windows fatal exception `0xc0000008` after pytest's summary on two attempts; these runs therefore did not complete successfully. They use mocked provider responses and do not verify live API compatibility.

The trusted Token Vault, CIBA, and proposal-binding tests subsequently completed successfully: **12 passed** with mocked HTTP. After adding trusted tuple writes, the FGA suite reported **14 passed** but again exited with Windows fatal exception `0xc0000008`, so that run is not a successful process result. No tests contacted a live provider.

Final-pass checks: direct `rocketlib.getServiceDefinition('tool_auth0_fga')` returned the service descriptor. The built engine could not import `nodes.tool_auth0.fga` from its stale packaged `dist/server/nodes` copy; after inserting the source node directory into `nodes.__path__`, the real engine imported `IGlobal`/`IInstance` and constructed an uninitialized instance. The unit suite exercises the lifecycle with mocked engine objects. This does **not** demonstrate normal packaging, startup or a running pipeline. `builder.cmd nodes:sync` produced no output and did not finish during the investigation; it was interrupted, leaving the runtime stale.

The built engine's `0xc0000008` exception recurred during collection and after passing pytest summaries; no root cause was established. An alternative direct Python 3.12 invocation using the engine's installed `dist/server/Lib/site-packages`, `--noconftest`, and explicitly enabled `pytest_asyncio`/`pytest_timeout` avoided the engine crash. This is a focused unit-test alternative, not the full engine test harness: **227 Auth0 client, tool, FGA, configuration, schema, packaging and trusted-primitive tests passed**, and **23 trusted protocol, retrieval, Gmail and approval workflow tests passed**. Google Workspace regression tests passed **195**, with **6 skipped** because `googleapiclient` is absent. The local example-model test skipped without `AUTH0_TEST_ENGINE`; the earlier engine-driven attempt was interrupted and is not a pass. No live provider or running pipeline was tested.

`ruff check` and `ruff format --check` passed for the new Python implementation and tests, and the existing Auth0 node README validator passed. `node scripts/build.js docs:check` produced no output and was interrupted after it failed to complete; `docs:build` was not run. The full builder checks remain unverified.

### Exact remaining integration blockers

1. **Engine-to-Auth0 identity binding:** `packages/ai/src/ai/modules/task/task_engine.py` places RocketRide `userId`, `teamId` and `orgId` into `IEndpoint.endpoint.jobConfig['identity']`. It does not establish that its `userId` is the Auth0 JWT subject. The trusted backend validates an actual Auth0 token, but its model callback does not establish a server-enforced identity on the RocketRide task. Mapping a browser or agent parameter would be spoofable. A deployment must establish a verified server-side identity mapping/delegation and restrict direct access to engine pipelines; implement and test that account-provider integration before claiming a native lane enforcement boundary.
2. **Vault/CIBA node registration:** both flows need an authenticated per-user request context, and exchange/poll results contain bearer credentials. Existing tool functions accept agent-controlled arguments and expose their return values; shared node globals cannot securely hold distinct users' credentials. Registered generic tools would violate the requested boundary. The backend interfaces are implemented, but safe native services require a server-owned per-invocation identity and secret channel, with packaging and isolation tests.
3. **Packaged runtime and Google dependencies:** the live engine's stale package lacks the new FGA module, `nodes:sync` did not complete, and `googleapiclient` is absent. Source imports and mocked Google service construction are insufficient to prove deployment. On a network-enabled disposable build host, complete the supported builder sync/build and constrained `nodes/test/requirements.txt` installation, start a test engine and run registered pipeline and Gmail tests.
4. **Durability and policy:** SQLite tests demonstrate an atomic local claim, not operational security of a deployed database, recovery from a process crash in `polling`/`executing`, or global exactly-once external effects. A hosting application must protect durable storage, implement recovery/reconciliation, display the exact action to the approver, and supply real connection ownership, distribution and FGA policies. This cannot safely be replaced with an unrestricted agent-controlled flag.
5. **Live verification:** a disposable Auth0 tenant/FGA store, synthetic Google accounts, approved connection scopes, an enrolled CIBA approver, an isolated RocketRide engine, a safe test recipient and network-enabled package installation are required. No production credentials or external provider writes were used.

```mermaid
flowchart LR
  U[Authenticated user] -->|API access token| B[Trusted application boundary]
  B --> I[Implemented: JWT and JWKS verifier]
  I --> F[Read-only FGA check node and candidate helper]
  F -->|only authorized candidates; caller must enforce| L[LLM through RocketRide]
  V[Token Vault exchange helper] -. trusted backend only .-> B
  C[CIBA transport and binding helpers] -. trusted backend only .-> B
  B -. trusted subject and connector handoff not established .-> R[RocketRide pipelines and storage]
```

## Required configuration and manual setup

- Obtain a nonproduction Auth0 tenant and create an application and separate API resource/audience. Set the exact tenant issuer and API audience in trusted service configuration; use an API audience distinct from the OAuth client ID. Install `authentication/requirements.txt` using the engine's constrained dependency workflow on a machine that can reach the package indexes.
- Create a separate test Auth0 FGA store, model and authorized read-only client; configure regional API URL, store ID, model ID and a trusted short-lived token supplier. Store secrets outside pipeline files and agent-visible configuration. Give any future synchronization service separate write credentials.
- Enable only required Auth0 connections and scopes for synthetic accounts. Verify Google/Gmail and each additional provider's supported connection type and consent flow, then separately configure Token Vault and asynchronous authorization entitlements and channels. No tokens should be sent in chat.
- Provide an authenticated service execution boundary, isolated storage and disposable engine before testing per-user credential delivery, permission revocation and durable approvals. See the Phase 0B infrastructure checklist in `architecture-investigation.md`.

## Remaining implementation order

1. Establish the supported engine/service trust boundary and package the new primitives so a trusted service can consume them without exposing credentials or allowing direct agent bypass.
2. Verify the FGA query APIs against a live nonproduction store and design an independently authenticated relationship synchronization interface. Add a real deterministic pipeline enforcement point only after its subject provenance is proven.
3. Implement and test Token Vault exchange and ownership binding with session-bound credentials and isolated connector calls; keep tokens out of tool outputs and shared node configuration.
4. Implement CIBA with verified Auth0 response contracts, durable request-to-proposal binding, expiry, permission revalidation and replay/concurrency handling. Never claim exactly-once external sends.
5. Run live opt-in tests against explicitly disposable resources and complete node packaging, examples, docs and pre-commit checks. None of the four Relay workflows is currently end-to-end operational.


## Foundation follow-up — 2026-11-24

The user reports the existing FGA node successfully performed read-only live checks via the local RocketRide engine and development store. Detailed sanitized results were not available in this session; do not infer that the authenticated employee workflow or bypass defenses have been live-verified. No FGA writes were performed.

A deterministic host-independent authorization core now exists in `apps/relay/trusted/authorization.py`, with server-supplied mapping and injected existing token verifier and FGA client. Seven synthetic tests cover four intended decisions, rejected subject injection and unknown resources, failures and immutable mapping copies. No protected endpoint, live JWT session, engine identity delegation or direct-access restriction exists yet. The frontend scaffold is separate at `apps/relay-ui/`; its chat remains disabled. See PROGRESS.md and SETUP.md for exact test results, configuration and blockers.


## Native-first review (2026-11-24)

The [native proposal](native-trusted-execution-proposal.md) identifies engine route registration, account middleware, task identity, secret and bypass constraints and proposes an opt-in engine-owned deterministic operation reusing the verifier and FGA client. It is not implemented. A separate backend is not authorized. Existing FGA live execution remains user-reported; no provider write or new live check was made in this session.
