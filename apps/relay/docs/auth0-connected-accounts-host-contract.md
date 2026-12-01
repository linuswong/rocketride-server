# Connected Accounts host contract

This is an integration contract for the native trusted execution worktree, not an implemented or approved HTTP API. No backend, callback URL, or browser route is currently registered. The reusable provider code is `nodes/src/nodes/tool_auth0/token_vault/{connected_accounts,coordinator,gmail}.py`.

## Trusted identity and token acquisition

The host authenticates every request using an Auth0 API access token with a dedicated audience and validates signature, issuer, expiry and authorization at the trusted boundary. It supplies the actual bearer to `ConnectedAccountCoordinator`. Its `account_token_for(principal)` callback receives the **verified** identity, never a caller-supplied subject, and returns a short-lived My Account API access token for that same user, issuer and `https://<tenant>/me/` audience. The host is responsible for obtaining that token through an Auth0-supported user-delegated flow, enforcing `read:me:connected_accounts` for discovery and `create:me:connected_accounts` for connection, and keeping refresh and access tokens in protected storage. The coordinator and `ConnectedAccounts` independently revalidate both tokens and reject mismatched issuer or subject. Token acquisition and its authorization are not implemented by the coordinator. If the host cannot securely supply and independently verify a My Account token, fail closed.

`ConnectedAccountCoordinator` has trusted Python calls `list_accounts(api_token, connection)`, `initiate(api_token, connection, scopes)`, and `complete(api_token, state, connect_code)`. `initiate` returns a one-time Auth0 consent URL; `complete` returns account ID and connection. The application configures the connection, provider scopes and exact HTTPS callback from trusted configuration rather than unrestricted agent input. Policy must authorize each operation. Only safe account metadata and sanitized errors may reach an authenticated user; API tokens, provider tokens, refresh tokens and `auth_session` must not reach an LLM, ordinary tool response or logs. The consent URL and one-time callback code/state are sensitive browser-flow values; prevent tracing, referrer leakage and logging and never expose them to agents.

## Browser-flow requirements

The trusted host needs three operations; exact route paths and transport are decisions for that worktree:

| Operation | User input / output | Required host behavior |
| --- | --- | --- |
| List | Configured connection → user-owned account metadata | Verify user, acquire a same-user My Account bearer, enforce policy and call `list_accounts`; do not accept a subject from the browser. |
| Start | Selected allowed connection → Auth0 consent redirect | Verify user and policy; call `initiate` with an allowlisted connection and scopes. Persist random state, subject, Auth0 session and expiry in protected durable storage. Redirect only to the provider-validated URL. |
| Callback | Returned `state` and `connect_code` → safe completion status | Require the same authenticated user; atomically claim the stored state, enforce expiry and exact configured redirect URI, then call `complete`. Reject replay, cross-user callbacks, missing state and malformed input. Never retry a claimed request after an uncertain provider response; reconcile or start again. |

The callback must be an actual HTTPS endpoint owned by the host and registered in Auth0; no exact URL exists yet. Auth0's connected-account flow is separate from Relay's existing SPA sign-in callback. Whether the native host uses a session cookie, same-site protections, PKCE, DPoP, or a same-device binding must be specified and verified by the host. The current provider implementation does **not** implement PKCE or DPoP; a deployment requiring either cannot use it unchanged. Use a confidential My Account token mechanism and protected session storage appropriate to the deployment, and verify the provider's same-device requirements end to end.

## Gmail handoff and authorization

Before using `search_connected`, the host revalidates current user permission and passes the real API token and a same-user My Account token, a user-selected connected-account ID and an allowed query. The helper verifies ownership and Gmail read-only scope, rejects ambiguous multiple accounts on the same connection, exchanges inside trusted code and uses the existing Gmail connector. Mailbox output needs its own authorization and data-handling policy. This is not a general agent-callable execution interface. Direct engine or helper bypass must be blocked by the trusted boundary before employee-facing use.

The synthetic contract tests in `nodes/test/tool_auth0/test_connected_accounts.py` check verified-principal token acquisition, cross-user rejection, consent state ownership, replay, and uncertain completion. They do not prove a deployed route, real Auth0 token format, browser callback, secure storage or native engine identity propagation.
