# Native trusted execution: review proposal

Status: **proposed, not implemented or security-verified**. This design requires approval before substantial changes to shared engine infrastructure. The existing Relay frontend and authorization core remain disabled for privileged work.

## Platform documentation check (2026-11-25)

The published app deployment model ships shell UI and starts user-owned
pipeline instances. The Shell API documents public pages for specific platform
apps and reserves API paths to the engine. I found no documented App Builder
extension for a third-party app to register the protected Relay operation.
[RocketRide apps](https://docs.rocketride.ai/concepts/apps/) ·
[Shell public pages](https://docs.rocketride.ai/guides/apps/#public-pages-platform-apps)

RocketRide Vector documents Organization, Team and Personal databases. Storage
access is approved at run scope, so any node in an approved run can use it.
Self-hosted engines support Organization scope. A dedicated cloud team may be
worth testing if the platform can limit its runs and credentials to the Relay
service. That restriction and denial from employee runs need live evidence.
[RocketRide Vector database scopes](https://docs.rocketride.ai/nodes/rocketride_vector/#database)

Milestone 1 needs RocketRide confirmation of a supported Auth0-verifying
operation and a service-only deployment role. Verify that employees cannot use
another authorized run or route to read Relay data and that the storage
credential is unavailable to those runs. The synthetic engine tests in
[TESTING.md](TESTING.md#milestone-1-preview-authentication) verify the staged
route's decision behavior and disabled default.

## Concrete extension points and limits

- `packages/ai/src/ai/eaas.py` registers engine-owned modules via `WebServer.use`; `packages/ai/src/ai/modules/__init__.py` is an explicit allowlist, and `packages/ai/src/ai/web/server.py` loads `initModule`. These are platform integration points, not a mechanism for an arbitrary App Builder package to register an HTTP handler.
- `packages/ai/src/ai/web/middleware.py` calls `authenticate_request` for non-public HTTP routes. `server.py::_authenticate_credential_inner` tries registered authenticators, then the account provider. A general Auth0 authenticator could accidentally turn an API token into a broad RocketRide account credential. The OSS provider in `ai/account/oss/__init__.py` returns the same local administrator identity for accepted credentials; if no API key is configured, it accepts any nonempty credential. Neither behavior establishes per-employee identity or least privilege. The proposed route must enforce its own bearer validation regardless of this fallback.
- `modules/task/commands/cmd_task.py::on_execute` verifies team `task.control`, accepts a caller-supplied pipeline and merges approved secrets; `task_server.py::start_task` stores account-derived identity and manages ownership, and `task_engine.py` writes that identity into the private task file. These are useful task isolation mechanisms, but the account user ID is not proven to be an Auth0 subject, and task ownership does not restrict equivalent caller-supplied pipelines. `get_task_control` applies run permission checks when passed an account and required permission; the `tk_` and `pk_` paths in `task_server.py::authenticate` are task credentials, not Auth0 access tokens.
- `nodes/src/nodes/tool_auth0/fga/IInstance.py::fga_check` accepts subject, relation and resource as tool arguments. It correctly labels itself an administrative query, not caller authentication. The existing `authentication/token_validator.py` and `fga/client.py` are reusable server-side primitives; a tool call alone is not a mandatory enforcement boundary.
- `ai/common/rocketride_db.py` delivers a task-authorized DSN for org/team/user scope. Shared org/team scopes do not in themselves give Relay per-application isolation. `rocketride_vector` documents org scope as shared. No SQL/vector storage is needed for this read-only milestone; mapping source, administration and credential isolation still need a protected server configuration contract.
- App Builder packages a React module federation remote; it does not register server-side code. Shell login and profile are platform account information, not proof of an Auth0 API bearer. The SDK task API and custom nodes expose execution capabilities but are not a trust boundary against a caller who can launch alternate pipelines.

## Smallest proposed first slice

Add an **opt-in engine-owned protected authorization operation** (not a general-purpose pipeline launcher). It verifies a bounded `Authorization: Bearer` Auth0 access token on every request using the existing verifier, creates an immutable request-scoped verified principal in memory, resolves `(issuer, subject)` through operator-controlled configuration, resolves a requested opaque resource key through server-controlled configuration, and calls the existing FGA client synchronously from trusted server code. The input schema accepts no FGA subject, relation, store, model, endpoint or credentials. No bearer, principal, mapping or service credential is forwarded through an LLM, tool arguments, task environment, debug event or response. Explicit false is denial; invalid tokens, unknown mappings, malformed provider responses, timeout or configuration errors fail closed. The operation returns a bounded decision or sanitized error, and must use nonblocking execution or a bounded worker pool for blocking network calls.

The server-side FGA service identity must come from a server-only secret mechanism inaccessible to employee-launched tasks. A server-owned route does **not** make other paths private: before enabling the feature, the deployment must enforce network and account permissions that prevent employee access to engine launch/debug/tool/secret/store/model paths and any equivalent privileged pipeline; the service's FGA credentials must not be exposed through org/team/user pipeline variables. Where the chosen account/deployment cannot enforce this, disable the feature. For this first slice no pipeline is launched, avoiding the need to forward a user-selected identity into task files. Future workflows requiring task execution need a separately reviewed immutable server-internal principal delegation and a restricted execution capability; ordinary pipeline arguments, task env, or a signed but reusable browser-provided field do not suffice.

## Proposed code scope

1. A new reusable engine module under `packages/ai/src/ai/modules/` and opt-in registration in `packages/ai/src/ai/eaas.py` and `packages/ai/src/ai/modules/__init__.py`; route registration through `WebServer.add_route` with explicit route-local Auth0 verification and no reliance on general account fallback. Decide whether a narrowly public middleware route with mandatory local bearer validation or a route-specific middleware policy is safer after route-order and denial tests; do not accidentally bypass validation.
2. A server-only configuration/secret loading interface for pinned issuer, API audience, allowlisted mapping, resource policies and read-only FGA credentials. Establish a supported packaging/import contract for the existing Auth0 helper modules; do not import a stale runtime copy or copy the implementation. No write credentials.
3. Native integration and regression tests in the relevant `packages/ai` tests and existing `nodes/test/tool_auth0` suites. Add public-contract docs under the repository's applicable docs tree if an API is exposed.
4. Relay's React application uses the Auth0 React SDK for login/session/logout and passes its API access token only to the same-origin protected operation. Client-side route gating is UX only. Do not expose arbitrary engine credentials to the SPA.

These are design targets, not proof that the existing platform secret store or deployment can meet the restriction. If that cannot be demonstrated, implement no publicly reachable authorization route and keep Relay disabled. Exact files and route/config schemas must be finalized against the test harness and platform owners before implementation.

## Compatibility and security review

The module is disabled unless explicitly configured; existing HTTP routes, authentication chains, task launches, node and Management API contracts remain unchanged. Opt-in configuration must validate at startup and fail closed rather than fall back to OSS account authentication. CORS/origin, CSRF implications for bearer-only requests, TLS/proxy trust, request size and rate limits, JWKS rotation and outage, provider timeouts, issuer/audience pinning, mapping lifecycle, logs/traces, server credential access and cross-tenant isolation require review. Do not use the generic account-authenticator chain to grant Auth0 users existing RocketRide permissions without a separate account-mapping policy and review.

Regression tests must cover missing/forged/expired/wrong issuer/wrong audience/ID tokens and key rotation; immutable mapping, cross-issuer collisions, spoofed JSON fields and cross-user concurrent requests; explicit denial, unknown resource/subject and FGA outages; no secrets in logs or task data; route middleware/fallback and disabled configuration; restrictions on alternate task launches, secret reads and direct tool access under the actual deployment account provider; existing HTTP/WebSocket, task ownership, SDK and Management API behavior; packaging, restart and actual engine lifecycle. Then use two authorized synthetic employee sessions for all four live read-only FGA scenarios and bypass attempts. Mocks and source inspection cannot demonstrate deployment isolation.
