# Slack integration compatibility assessment

Assessment date: 2026-11-24. This is a source and provider-documentation review;
no Slack API, Auth0 exchange, login, membership, token refresh, or FGA test was
performed. The user reports an existing demo workspace, administrator/intern
accounts, synthetic data, and earlier live FGA checks; those are not independently
verified here. Slack is now the primary Token Vault demonstration target. Preserve
the [Gmail baseline](gmail-baseline.md), which remains blocked by the recorded
`accessNotConfigured` diagnostic.

## Decision and blockers

**Conditionally compatible, not yet proven.** The existing `SlackClient` passes
an arbitrary nonempty string to Slack's SDK, so a short-lived per-user token is
plausibly reusable without changing the Slack node. The node is documented and
tested as bot-oriented, stores its client in shared node-global state, lacks
private-channel discovery, message search and thread retrieval, and exposes a
posting tool. It is not an employee authorization boundary. A trusted Auth0-local
adapter can instantiate a fresh client for one verified user and operation;
whether the provider flow supplies the required token remains a blocking live
question.

Auth0's [Slack integration guide](https://auth0.com/ai/docs/connections/slack)
explicitly supports Connected Accounts for Token Vault and documents a Slack app
and a Sign in with Slack connection. Its [Connected Accounts example](https://auth0.com/blog/ai-assistant-langgraph-nextjs-slack-github/)
requests `channels:read` and `groups:read` and lists channels. However, the
guide does not establish how this tenant's connection obtains a **Slack Web API
user token** with public and private history scopes. Slack says its standard
installation flow uses `user_scope` for a user token and places it under
`authed_user`, while Sign in with Slack scopes cannot be combined with non-SIWS
scopes in the same OAuth flow. Slack also documents a separate `v2_user` flow.
See [Slack OAuth installation](https://docs.slack.dev/authentication/installing-with-oauth/).
Do not assume an OIDC identity token, a top-level bot token, or a successful
Slack login is the needed delegated token. Confirm the exact Auth0 connection
strategy, scope propagation, token extraction and refresh support with Auth0 for
this tenant before relying on it; if unsupported, stop and request a supported
provider path rather than invent a broker or substitute a bot.

## Existing RocketRide source

- [`services.json`](../../../nodes/src/nodes/tool_slack/services.json) exposes
  secure `slack.token` (labeled bot token) and `slack.webhookUrl`. Exactly one
  must be configured. [`IGlobal.py`](../../../nodes/src/nodes/tool_slack/IGlobal.py)
  resolves explicit config or `ROCKETRIDE_SLACK_TOKEN` /
  `ROCKETRIDE_SLACK_WEBHOOK_URL` fallback and creates one `_slack` client in
  node-global state. A webhook only posts to its fixed destination.
- [`SlackClient`](../../../nodes/src/nodes/tool_slack/slack_client.py) accepts a
  nonempty string, strips whitespace, and constructs `WebClient(token=token)`;
  it does not check `xoxb-`, `xoxp-`, or rotated `xoxe.*` prefixes. The webhook
  URL has an HTTPS format check. `validateConfig` checks configuration
  presence, not token identity or scopes. Labels and error hints call it a bot
  token; that wording is not runtime token-type enforcement. Slack's
  [token documentation](https://docs.slack.dev/authentication/tokens/) describes
  token families; do not use prefix as the only proof of ownership or type.
- [`IInstance.py`](../../../nodes/src/nodes/tool_slack/IInstance.py) exposes
  `check_connection`, `channels_list`, `channel_history`, and `message_post`.
  `check_connection` calls `auth.test`, returning workspace `team_id`, `user_id`
  and optional `bot_id`. Compare the expected workspace and the Slack user ID
  to a trusted, verified account mapping; `auth.test` proves the token's
  reported identity, not its relationship to the Auth0 subject, its scopes, or
  permission to read a particular channel. Do not infer token type solely from
  a missing `bot_id`. Slack documents [auth.test](https://docs.slack.dev/reference/methods/auth.test/)
  as requiring no additional scope.
- `channels_list` explicitly requests `public_channel`, capped at 1,000, so it
  does not discover private channels. `channel_history` calls
  `conversations.history` with the supplied channel ID and caps output at 200;
  it does not independently authorize the calling Relay user. Its cleaned
  messages contain text, timestamp and selected fields; it does not reconstruct
  all thread replies. `message_post` can send or reply to a thread; it must not
  be made accessible in this read-only demonstration. No node operation performs
  Slack message search or `conversations.replies`. A future adapter requiring
  those capabilities would need a separately reviewed SDK call or supported
  interface; neither is implemented here. Use channel IDs, not display names,
  for policy checks and API calls.

## Minimum Slack scopes for the proposed operations

These are Slack **user-token** scopes for the stated operation and channel
type, not proof that Auth0 grants them. Request only needed scopes. For the
initial five-channel read using known IDs, history scopes alone may suffice;
listing adds read scopes. Workspace policy and channel access still apply.

| Operation | Existing node | Minimum user scope for this use |
| --- | --- | --- |
| Verify workspace and user, `auth.test` | `check_connection` | None beyond a valid token. |
| List public channels, `conversations.list` | `channels_list` | `channels:read`. |
| List private channels | Not exposed by node; Slack API can request `private_channel` | `groups:read`. Public plus private listing needs both read scopes. |
| Read public-channel history | `channel_history` | `channels:history`. |
| Read a private channel's history | `channel_history` given its ID; not live verified | `groups:history` and access for that user. |
| Search messages, `search.messages` | Not exposed | `search:read`; evaluate Slack's current [real-time search guidance](https://docs.slack.dev/apis/web-api/real-time-search-api/) before implementing legacy search. |
| Read thread replies, `conversations.replies` | Not exposed | `channels:history` for public, `groups:history` for private. |
| Post a message or thread reply, `chat.postMessage` | `message_post` | `chat:write` and applicable channel rights. **Do not request or use for this baseline.** |

Sources: Slack's [conversations.list](https://docs.slack.dev/reference/methods/conversations.list/),
[conversations.history](https://docs.slack.dev/reference/methods/conversations.history/),
[conversations.replies](https://docs.slack.dev/reference/methods/conversations.replies/),
[search.messages](https://docs.slack.dev/reference/methods/search.messages/), and
[chat.postMessage](https://docs.slack.dev/reference/methods/chat.postMessage/).
DM and group-DM scopes are not needed for the test matrix. Slack documents that
a user token with the relevant history scope can read public conversations and
private conversations of which that user is a member. Public access therefore
must not be modeled as requiring channel membership; Relay's FGA decision may
still be stricter. Slack pagination and deployment-specific rate limits must be
handled; the wrapper's caps can truncate results and must not be treated as a
complete ingestion or permission inventory.

## Proposed trusted adapter and lifecycle

Follow the established Auth0-local pattern in
[`token_vault/gmail.py`](../../../nodes/src/nodes/tool_auth0/token_vault/gmail.py)
and [`token_vault/client.py`](../../../nodes/src/nodes/tool_auth0/token_vault/client.py),
without changing Slack or engine code. This is a design, not an implemented API:

1. At a protected host, validate the Relay API bearer and obtain a same-subject
   My Account token through a supported flow. Select the intended connected
   account and workspace, enforce ownership and approved scopes, and reject
   missing or ambiguous account selection. The existing Connected Accounts
   helper requires a unique account for a connection before exchange; verify its
   actual response and scope contract for Slack.
2. Exchange inside trusted code, verify that the returned credential is a
   delegated Slack **user** token for the chosen account, and create a fresh
   `SlackClient('tool_slack', {'token': provider_token}, {})` for that operation.
   Never put a user credential in a shared node global, pipeline config, env,
   model prompt, log, browser, or ordinary tool result. The wrapper is internal
   code, not a demonstrated stable per-user public interface.
3. Call `check_connection`, compare returned `team_id` and `user_id` with a
   trusted account binding, and fail closed on mismatches, unverifiable type,
   missing scopes, absent membership evidence, Slack/FGA errors, stale bindings,
   or expired/revoked tokens. `auth.test` alone cannot establish those checks.
4. Authorize the exact resource through FGA before fetching or releasing content;
   use the same user's delegated token so Slack also applies that user's access.
   Never fall back to a shared administrator or bot credential. Keep read-only
   operations explicitly allowlisted and do not expose `message_post`. Bound
   time, size, pagination and output; protect even channel names and message
   metadata. Sanitize exceptions and dispose of per-call clients and references.

Auth0 describes storing provider tokens and managing refresh through Token Vault;
the host must request a fresh delegated credential when needed and fail closed
on exchange or reconnect errors. Slack's [rotation documentation](https://docs.slack.dev/authentication/using-token-rotation)
says rotating user tokens expire after 12 hours and refresh tokens rotate; without
rotation Slack tokens do not expire by default. Auth0's Slack guide recommends
enabling rotation; Slack states it cannot be turned off once enabled. Confirm
that the **specific** Connected Accounts strategy handles Slack user-token
refresh and rotation before enabling it or claiming persistence. Concurrent
refresh, expiry, revocation, reconnect, and user/account isolation have not
been tested. Never implement an independent refresh store as a workaround.

## Developer dashboard steps — prepare only

These are instructions for the developer; no dashboard changes are made by this
assessment. Reuse existing resources where suitable.

1. In Slack's app management, identify whether an existing Slack **app** (not
   merely the workspace) is controlled by the team and suitable for this Auth0
   integration. A Slack OAuth app/client is required by Auth0's documented
   setup; a **new** one is needed only if no appropriate app can be reused. Do
   not reuse a bot token as an employee credential. Obtain workspace admin
   approval if required. Before changing an existing app, assess effects on its
   installations and grants.
2. In Auth0 **Authentication → Social**, inspect existing Slack connections.
   Auth0's guide says **Create Connection → Sign in with Slack**, supply the
   Slack app client ID and secret, enable **Connected Accounts for Token Vault**
   under Purpose, create, then enable the appropriate Relay application on its
   **Applications** tab. Prefer an existing compatible connection. Because the
   SIWS versus Web API scope distinction above is unresolved, confirm with
   Auth0 that this exact connection can request and return the needed delegated
   user token before creating or changing one. Keep the client secret in the
   Auth0 dashboard, never in chat or a pipeline.
3. In Slack app **OAuth & Permissions → Redirect URLs**, register the exact
   Auth0 callback from the chosen connection and actual Auth0 domain, following
   Auth0's guide (`https://<actual-Auth0-domain>/login/callback`, including the
   actual custom domain if used). Do not use a guessed tenant domain. This
   Slack→Auth0 OAuth callback is distinct from the Relay host's Connected
   Accounts consent-return callback: the latter must come from the implemented,
   deployed HTTPS trusted host and is currently unknown. Do not register a
   guessed host URL or reuse the SPA callback.
4. In Slack **OAuth & Permissions → User Token Scopes**, plan
   `channels:history` and `groups:history`; add `channels:read` and
   `groups:read` only when listing is required. Do not add posting, DM, search,
   or administrative scopes for this baseline. Confirm how the chosen Auth0
   strategy transmits these as user scopes and extracts the user token; do not
   assume a UI entry proves the grant. Slack scopes can accumulate across
   reauthorization and cannot simply be removed from an existing grant.
5. Auth0 **Applications → APIs → Auth0 My Account API**: use the existing
   activation and authorize the intended application for
   `read:me:connected_accounts` and `create:me:connected_accounts`; do not grant
   delete unless separately needed. Follow the selected supported My Account
   token flow; if using the documented MRRT route, configure its My Account
   target for that application. Under the existing Relay API, reuse or configure
   the documented Custom API Client with the Token Vault grant, keeping its
   secret server-side. Confirm actual tenant entitlement and application access.
   See [Connected Accounts](https://auth0.com/docs/secure/call-apis-on-users-behalf/token-vault/connected-accounts-for-token-vault)
   and [Token Vault setup](https://auth0.com/docs/secure/call-apis-on-users-behalf/token-vault/configure-token-vault).
6. Review Slack token rotation with the app owner. Auth0's guide recommends it,
   but it is irreversible and its compatibility with this exact user-token flow
   has not been established. Do not toggle it merely to proceed. Implement and
   deploy the protected Connected Accounts host and get its actual HTTPS callback
   before registration or consent testing. Do not weaken MFA or consent.

## Proposed later authorization tests

After the host, connector capability and both users' explicit consent are ready,
run a separately authorized, read-only live test using only the demo workspace.
Resolve immutable workspace, Slack user and channel IDs through a trusted setup;
do not let the model choose a principal. Use separate administrator and intern
sessions and credentials. Independently check FGA first and verify Slack's access
in a controlled harness without returning denied content. Do not retrieve
unauthorized private content as the intern, even to prove denial.

| Channel | Administrator | Intern | Synthetic positive check for an allowed user |
| --- | --- | --- | --- |
| Engineering (public) | Allow | Allow | `220 kg` |
| Mechanical (private) | Allow | Allow | `RELAY-MECH-4821` |
| Electrical (private) | Allow | Deny | `RELAY-ELEC-7392` |
| Sponsorship (private) | Allow | Deny | `RELAY-SPON-8264` |
| Leadership (private) | Allow | Deny | `RELAY-LEAD-9153` |

Check allowed code matches only after identity, FGA and provider authorization.
For denials, assert fail-closed behavior and absence of content in results,
traces, model input and caches; a provider denial or metadata-only membership
check may be used if supported without fetching private content. Verify wrong
workspace/user, invalid or bot token, missing scope, FGA outage, revoked channel
membership, revoked consent, stale caches and cross-user substitution. Revoke
or reconnect only with separate authorization. Separately test pagination,
thread coverage and refresh only after their implementations exist. Existing
reported FGA checks do not establish this end-to-end boundary.
