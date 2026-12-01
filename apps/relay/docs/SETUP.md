# Development setup

Read the repository root `AGENTS.md`, `docs/agents/context/ROCKETRIDE_README.md`, and the App Builder guide `docs/agents/context/ROCKETRIDE_APPS.md`. The SDK App Builder scaffold created `apps/relay-ui/` as `local.relay`; install workspace dependencies with pnpm and server-vendored platform packages. Follow `docs/development/apps/index.md` for monorepo conventions.

## Engine and dependencies

Use a confirmed nonproduction local or cloud RocketRide engine and a dedicated test identity. `rocketride init` and `rocketride login` maintain workspace connection settings; do not print, commit or copy credential values. For the monorepo local engine, `./builder server:run-eaas` starts the engine with its working directory at `dist/server`, as described in `docs/development/index.md`; build and configure the development engine first. Do not assume an existing `dist/server` is current. For other installations follow `docs/development/engine/index.md` and `docs/development/builder/reference.md`. Verify the server and deployed node catalog before running tests. App-embedded pipes are not scheduled directly; scheduled ingestion requires a separately deployed pipeline.

Use the built engine's Python and the constrained test requirements as described in [TESTING.md](TESTING.md). The current Windows runtime previously lacked Google API and PostgreSQL client dependencies and could not reach package indexes; fix access or provide an approved cache before running those tests. Do not install into global Python.

## Auth0 and FGA

The local HTTPS preview and its provider tests require the companion Auth0
integration modules under `nodes/src/nodes/tool_auth0/`, including token
validation, connected accounts, and Token Vault. This app snapshot keeps
those integration modules on their own development path. Use a development
checkout with those modules available to run the full preview.

In an isolated Auth0 test tenant, register the employee application and a separate API resource with a dedicated audience. Configure issuer, application callback/logout origins and JWKS-based token verification; do not use an ID token as an API token. Create synthetic admin, manager and intern users and an FGA test store/model. The example model and relationship semantics are in [architecture investigation](architecture-investigation.md) and require verification against the selected service. Configure distinct read-only and separately authorized tuple-writer clients; never place writer credentials in an agent-accessible pipeline.

Configure these **variable names**, with values supplied only through the approved RocketRide environment/secret mechanism:

```text
ROCKETRIDE_FGA_API_URL
ROCKETRIDE_FGA_STORE_ID
ROCKETRIDE_FGA_MODEL_ID
ROCKETRIDE_FGA_CLIENT_ID
ROCKETRIDE_FGA_CLIENT_SECRET
```

The FGA service descriptor uses `auth0fga.apiUrl`, `storeId`, `modelId`, `clientId` and `clientSecret`; the secret field requires a RocketRide variable reference. Keep local `.env` files private and out of logs, commits and chat. Confirm configuration on the engine that actually runs the pipeline; the local live script does not forward the caller's environment.

For future Gmail access, configure Auth0 Token Vault and a nonproduction Google connection with the minimum required scopes; verify how the authenticated user owns the connection. For CIBA, configure the confidential client, API, eligible scopes and enrolled approval channel. See the co-located `nodes/src/nodes/tool_auth0/token_vault/README.md` and `async_authorization/README.md`. No live Token Vault or CIBA result is recorded.

Before using managed SQL/vector storage, verify the target broker, persistence, DDL rights and application isolation. A local or cloud connection alone does not prove those properties. See [SECURITY.md](SECURITY.md).


## Frontend URL and Auth0 configuration

Use the terminal App Builder at `http://localhost:3701` for the local organization preview. The three public SPA configuration values can come from the operator's development environment before the RocketRide workspace loads. Supply the full set before starting the preview:

```text
RELAY_PREVIEW_AUTH0_DOMAIN
RELAY_PREVIEW_AUTH0_CLIENT_ID
RELAY_PREVIEW_AUTH0_AUDIENCE
```

Use the approved nonproduction tenant and enable sign-up for its Relay test connection. A complete operator configuration takes precedence over per-user Relay settings. The [local popup setup](#local-auth0-popup-setup-2026-11-24) lists the exact callback and logout URLs for the preview. Production sign-in requires the administrator-controlled deployment in the [protected deployment handoff](HANDOFF.md#protected-deployment-decision).

Start the App Builder preview and the local HTTPS listener from shells with
the same three settings. The listener rejects incomplete settings and an
audience that matches the SPA client ID or Auth0 My Account API. With none of
the settings supplied, it uses the existing operator configuration. The local
RocketRide shell may ask for its own connection before Relay can start Auth0.

## Local project search

Open **Find** in the [local organization preview](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1).
Use **Search** for ranked links or **Ask Relay** to find a decision and plan
from the available evidence. Selected fictional sources can exercise both
paths without linking real providers. The designated live Drive and Notion
pilot uses the approved folder and page in the local state directory. Drive
search covers selected roots and bounded descendants. Notion search covers
selected native pages.

For older Slack decisions, enable the existing local organization pilot and
source picker. Set `RELAY_SLACK_REALTIME_CONNECTION` to a separately approved
Auth0 Connected Accounts connection for an eligible Slack Real-time Search app.
Link the designated member with `search:read.public` and approve
`search:read.private` only if covered private channels need it. Set up the
local source selection and its `can_view` FGA grant for the member. An eligible
connection and live permissions are required for results. The existing test
Slack connection stays available for recent-channel Chat.
[Slack Real-time Search requirements](https://docs.slack.dev/apis/web-api/real-time-search-api/)

### Selected live sources for a local demo

Add `--selected-project-sources` to the loopback listener together with
`--organization-preview --verify-mechanical --select-slack-sources
--link-drive --link-notion`. In the existing `RELAY_PREVIEW_STATE_DIR`, create
`project-sources.json` with the verified local `organization_id`, an array of
one to six exact `slack_channels` IDs from the pinned test workspace, and a
`drive_folders` object. Each Drive folder ID maps to a Relay project ID or
`null` for Everyone. Use separate provider folders for project and Leadership
documents. This mode reads direct children only. Give each employee their
own linked Google account with current Drive permission. The designated owner
can also use a verified background grant.

For shared documents that Google excludes from unattended search, add an
optional `drive_files` object that maps those same folder IDs to explicit
file ID lists. Find and Ask can request the viewer's Google approval for
those reads. Every read verifies the file's current parent, Relay project
access and the viewer's delegated Google grant. Approval only permits the
provider operation. Relay still checks the same access before showing
results or references.

Select the approved private channels under **Organizations** and assign their
audiences. Relay verifies the pinned Slack account's current private-channel
membership and checks Relay access before retrieval. This preview still uses
the pinned Slack identity and shows recent channel history.

Put one Notion page UUID or an array of up to four page UUIDs in
`project-notion-page-id.txt`. In **Sources**, connect the designated workspace
as the configured owner. Its encrypted grant is stored separately from the
original pilot grant when the operator key is supplied. Only that owner can
read the selected Notion pages through this preview.


## Local Auth0 popup setup (2026-11-24)

The terminal App Builder preview was started at `http://localhost:3701`, proxying the local engine at `http://127.0.0.1:5565`. With the current `local.relay` id and `rrdev=1`, the app constructs the following Auth0 values:

- Allowed Callback URLs: `http://localhost:3701/?appid=local.relay&rrdev=1`
- Allowed Logout URLs: `http://localhost:3701/?appid=local.relay&rrdev=1`
- Allowed Web Origins: `http://localhost:3701`

Enter the tenant domain, SPA client ID and dedicated API audience into the three **Relay authentication** settings in the RocketRide shell. These are public client configuration, not secrets. Do not put client secrets, access tokens or FGA service credentials there. The domain must be an Auth0-managed `*.auth0.com` host, and the API audience must differ from the SPA client ID. If the port, origin, app id or preview mode changes, the generated return URL changes and the Auth0 allowlist must match. The current popup and logout redirect have not yet been verified against the tenant.

The shell consumes ordinary OAuth `code` query parameters during bootstrap (`packages/shell/src/connection/connection.ts`), before the app mounts. Relay therefore uses Auth0's popup login and memory-backed default cache, rather than claiming a working full-page callback. Popup permissions and silent session restoration can depend on browser privacy settings. This flow needs real browser testing after the dashboard configuration. In-app App Builder previews may be framed and have a different origin or popup restrictions; configure and test their actual origin separately. Employee profile display is client-side session UI, not trusted server verification. No API token is sent to an authorization service, and FGA and chat remain disabled.


## Opening local settings

In the localhost development preview, select **Open Relay settings** on the employee sign-in screen. The shell opens the **Relay authentication** section; enter the Auth0 domain, SPA client ID and API audience and choose **Save**. These settings are per-user workspace overrides for local development, not an administrator-managed production source. They are honored only by a development build on a loopback `rrdev=1` preview. Production builds remain unavailable until an administrator-controlled source is implemented and verified. The settings shortcut and display of Sign in after save and reload were verified in the local browser; actual Auth0 popup sign-in was not tested.


## Auth0 session restoration limits

Relay defaults to memory-only SDK storage. Keep the SPA's Allowed Web Origins
set to `http://localhost:3701` for the current preview. The live memory-based
silent request returned `consent_required` even with Allow Skipping User
Consent reported enabled for the Relay API. Auth0 documents that
non-verifiable localhost callback URLs can require confirmation.

The loopback organization preview has an opt-in persistent cache for Auth0
rotation, with the tenant settings documented in the
[preview handoff](HANDOFF.md#relay-polish-preview). Browser storage can expose
SDK tokens to scripts on the origin. Protected hosting needs its own session
design and verification. Keep secrets and tokens out of shell settings.

References: [Auth0 first-party consent](https://auth0.com/docs/get-started/applications/third-party-applications/user-consent-and-third-party-applications), [Auth0 SPA token storage](https://auth0.com/docs/secure/security-guidance/data-security/token-storage).
