# Relay handoff

## Local demo walkthrough

Open the [local organization preview](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1)
in the existing signed-in browser. Open **Find**, select **Juniper Quay
Logistics**, and ask “What did we decide about the Harbor rollout?” with
**All sources** and **All types**. Open the Slack approval, Notion runbook,
or Drive plan from the live results. Follow the
[two-account walkthrough](#juniper-quay-demo) to show project access.

The normal preview searches live connected sources and indexed uploads in
their respective workflows. The built-in Pine sources and sample handbook
are enabled only in tests that construct the fixture preview explicitly.
Saved turns based on those samples now show as unavailable.

## Interface refresh (2026-11-30)

The sidebar uses borderless navigation and saved chat controls. Keyboard
focus still draws a ring. Chat, Find, and the rest of the workspace retain
their outlines.

At 768 px the sign-in column is centered, and Find displays the two dates
side by side. These layouts were checked in the local Chromium fixture.

Use the Relay App Builder Preview to inspect the updated landing, onboarding,
and workspace in both shell modes. In a new chat, an example prompt fills the
composer. Edit it, change **Search scope** if needed, and send it when ready.
In the phone layout, open the sidebar and check that Tab stays inside it and
Escape returns focus to the opening button. Use a long organization name and
saved chat title to check the picker and history at narrow widths.

The refresh was exercised in desktop Chromium and phone-size emulation with
synthetic accounts and provider responses. Check touch, the software keyboard,
and native pickers on a physical phone during the local pilot. The existing
[protected deployment requirements](#protected-deployment-decision) still apply.

## Find and Ask on localhost

Open **Find** in the local organization preview. Try a fictional project whose
selected sources include a Slack decision and a Drive or Notion plan. Search
with and without a date filter, then select **Ask Relay**. Switch to a second
organization or remove the member's project grant and rerun the search.
The restricted project must stay hidden. Ask results stay in the Find view.
Use the [project search setup](SETUP.md#local-project-search)
for the optional live sources and the dedicated Slack history connection.

The signed-in localhost tab verified Find and Ask after the HTTPS listener
was restarted with the existing `RELAY_PREVIEW_STATE_DIR`, operator flags,
and protected Notion key. The RocketRide engine and App Builder preview
stayed running. The previous cold browser still needed its RocketRide
connection to reach Relay. Verify a second approved Auth0 account in a
separate browser session, and test older Slack messages when the approved
Real-time Search connection is configured.
[Live Find and Ask results](PROGRESS.md#live-find-and-ask-verification-2026-11-30)

### Juniper Quay demo

Open the [local Relay preview](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1), choose **Juniper Quay Logistics**, and open **Find**.
Use Linus Wong for the owner and Simmer Space for the employee viewer. Use
separate browser profiles to present both sessions side by side. The owner is
assigned to **Leadership** and the employee can access the shared Harbor
Drive folder through their own Google connection.

1. Ask `What did we decide about the Harbor rollout?` to show the December 8
   pilot decision and the source links. The owner can search Slack, Notion, and
   Drive. The viewer's answer cites the shared Google Drive plan.
2. Search and ask `18400 contingency reserve` to show the access boundary. The
   owner gets three Leadership matches and a cited decision. The viewer gets
   zero results and no Leadership excerpt or citation.

Google may present **Allow once** for the viewer's metadata and content reads,
including release rechecks. The test approved only reads of the shared Harbor
rollout plan. Slack and Notion require the designated owner in this preview.
The selected provider IDs and startup helpers live under ignored local
preview state. See [setup](SETUP.md#selected-live-sources-for-a-local-demo)
and the [live verification record](TESTING.md#juniper-quay-live-permission-check).

## Current target

Keep the free Relay preview on localhost. The next live check uses two
approved Auth0 test accounts in separate browser profiles on the same machine.
Use the [local organization preview](#milestone-2--organization-preview) and
verify sign-in, invitation redemption, and project access. Use an explicit
local state directory to verify that membership and history survive a listener
restart. The [2026-11-30 fixture results](PROGRESS.md#local-preview-verification-2026-11-30)
cover these behaviors with synthetic identities. Keep the protected deployment
gate for a future shared host.

## Landing and onboarding preview

Configure the approved nonproduction Auth0 tenant through the [preview operator settings](SETUP.md#frontend-url-and-auth0-configuration), then start the App Builder preview and the local organization listener. Use [Relay on localhost](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1) in a fresh browser profile. Choose **Create an organization**, complete Auth0 sign-up, name a test organization, and confirm it opens in Chat. Sign out and use **Log in** to reopen Chat as an existing member. A new member without an organization sees the creation form and invite guidance.

In **Organizations**, copy a new invite for a second approved test account. New links open Relay's `/relay/invite` entry on `localhost:3701`. That entry runs before the shell and stores the pending code for the current tab until acceptance or expiry. Open the link while signed out, reload the landing, sign in with the invited, verified email, and select **Accept invitation**. Confirm Chat opens in the joined organization. Use a fresh copied link for this check if you have an older preview link.

Restart a running App Builder preview to load the new invite middleware. The existing OSS shell showed an API key screen in a cold browser profile. Use a staged public RocketRide entry to verify that the landing opens before shell authentication.

Public launch requires a published RocketRide app entry, a stable same-origin invite entry, production Auth0 settings, and an [approved protected Relay deployment](#protected-deployment-decision). Verify sign-up, login, and invitation acceptance in a fresh browser session at the staged site before publishing.

## Markdown answers

Both chat views render Markdown using Relay's local react-markdown and remark-gfm
dependencies. Copy still returns the original Markdown, and citations continue
through the existing source controls. Run `npm --prefix apps/relay-ui run
build` and `npm --prefix apps/relay-ui run test:markdown` after installing the
app dependencies. Check the formatted answer in a signed-in browser with
synthetic sources; that live check has not yet been performed.


## Saved chats

Restart the loopback listener with its existing preview flags and
`RELAY_PREVIEW_STATE_DIR` so it keeps its `organizations.sqlite`. Within the
signed-in organization preview, use **New chat** in the sidebar to start
a conversation. Relay saves it when you send the first message. Start a
second chat and reload to check that both appear in the sidebar as soon as
the workspace loads. Select either from Chat, Sources, Organizations, or
Account to reopen it. Use
the active chat's actions button to rename or delete it. **Load earlier
messages** appears in the conversation when there are more than ten turns.
On narrow screens, use the top bar to open the sidebar drawer.

To simulate a second device, sign in to the same account in a fresh browser
profile connected to the same preview listener. The listener defaults to a
temporary database when no state directory is configured. In that mode the
history survives a page reload and lasts until the listener exits.

For physical devices, both clients need the same protected Relay deployment
and private persistent database. The current listener intentionally binds to
loopback and the app uses the local development origin. Follow the
[protected deployment handoff](#protected-deployment-decision) for the
approved host needed to expose the operations to both devices.

## Automatic chat search

Restart the existing loopback listener with its usual preview flags and
state. Auto uses the configured `ROCKETRIDE_GEMINI_KEY` in the listener.
Reopen Chat with **Auto**, send “What work can I do today?” against synthetic
work records, and open the returned citation. A general backlog question
should answer directly. The protected deployment still needs its own
verification. [Verification record](TESTING.md#automatic-chat-search)

## Workspace screen cache

The local Relay development checkout contains the screen cache. The existing
localhost preview is the test target. Visit Chat, Organizations, Account,
and Sources, then return to each to check that drafts, organization inputs,
and connection labels stay in place. Account switches start a fresh workspace.
[Verification record](TESTING.md#signed-in-workspace-screen-cache)

## Background Slack reads in the local preview

Slack is reconnected and enrolled. Start the existing loopback listener with
its normal organization, Slack, Drive, and Notion flags plus
`--background-provider-reads --slack-single-account-reads`. Preserve its
existing state directory and protected Notion key. Both provider bindings
live in `provider-bindings.sqlite`. The Slack opt-in is for the designated
pilot and the dedicated Connected Accounts connection. Keep the test-only
disconnect flag off outside an authorized disconnect test.

The approved engineering query and reopened citation passed without an
extra Auth0 prompt. A fresh tab showed Slack and Drive Connected. The
controlled test proved Auth0 immediately denied exchange after disconnect.
Repeat live search and citation checks after the Slack provider token expires
and after channel permission loss. Keep the protected RocketRide deployment
gate for wider rollout. [Verification](TESTING.md#background-slack-reads-after-reconnect)

## Slack revocation and reconnection record

The authorized Slack-only disconnect test passed. Auth0 reported the old
Slack grant as `offline`, then removed it. The immediate server exchange
without `login_hint` refused the disconnected grant with HTTP 401. The
listener's one-use disconnect action is consumed. The preview still uses
the existing state directory and Drive binding.

The operator completed the Auth0 and Slack reconnect approvals. The listener
confirmed that the restored grant retained its read scopes. For a future
reconnect, use **Sources → Connect Slack** and complete **Authorize Slack
reads** if Sources requests the read scopes.
[Live result](TESTING.md#live-slack-disconnect-and-token-vault-denial)

## Slack exchange without an account selector

The designated loopback owner passed the one-time `--probe-slack-background`
test with a valid Relay session while the My Account check was paused. Auth0
returned a rotating Slack user token and the existing Slack verifier matched
the expected workspace and member. The connection is configured solely for
Connected Accounts for Token Vault and is enabled for the Relay SPA and the
Relay API client. The dashboard does not show the link's `access_type`.

The probe checks identity and scopes and saves no binding. To run it again,
start the same loopback listener with `--background-provider-reads` and
`--probe-slack-background`, then use **Sources → Check connections** as the
designated owner. Verify the provider renews the rotating token and rejects
exchange after the test grant is disconnected. Use an explicitly disposable
Slack grant for that test. Verify approved-channel search and citation access
with a disconnected or permission-revoked account before routing normal
Slack queries through the new path.
[Verification](TESTING.md#slack-exchange-without-an-account-selector)

## Exact-account background reads in the local preview

The preview listener is running with `--background-provider-reads` and its
existing state and protected Notion key. Preserve `provider-bindings.sqlite`
under that state directory. It contains the verified Drive binding. The
browser showed Drive Connected in a fresh tab while Slack needed Auth0
verification. Live Drive search and citation reopening passed with the Relay
session alone. Live Drive permission revocation still needs an authorized
disposable fixture.

Slack's existing grant produced a valid token for the expected workspace
and member. Auth0 rejected the exact account exchange with HTTP 401 and
`federated_connection_refresh_token_not_found`. Auth0's Connected Accounts
dashboard listed the required Slack scopes but did not show a renewable
grant or a provider selector. The listener now logs only whether My Account
reports `online` or `offline` access and whether a provider user ID is present.
Confirm those facts and the exact selector with the owner of the Slack test
app. A rotating grant may require a separate disposable app because Slack's
token rotation setting is irreversible. Keep the verified Relay and provider
checks in place. [Acceptance](TESTING.md#exact-account-background-read-pilot)
[Slack rotation guidance](https://docs.slack.dev/authentication/using-token-rotation/)

## Resume Slack and Drive verification

The operator enabled persistent Relay sign-in, and the organization preview
restored its signed-in workspace on reload. The operator completed Auth0's
**Authorize App** prompt for the existing links. Slack and Drive searches and
both citation rechecks passed live. The Sources page restored all three
Connected states on an ordinary reload while the My Account grant was still
current. [Verification record](TESTING.md#provider-verification-after-session-restoration)

The local preview remembers a prior confirmed link and labels it as such
when current verification pauses. This does not establish background access.
With My Account **Require 2FA** enabled, Auth0 can require step-up on renewal
after 15 minutes. Verify a protected Token Vault read using only the Relay
API token and a trusted exact provider identity before replacing the present
lookup. Auth0 documents `login_hint` for an exact identity. Record behavior
after disconnect, ambiguity, and permission loss for both providers before
using the alternative for content or citations.
[Auth0 verification policy](https://auth0.com/docs/manage-users/my-account-api#default-policy)
[Token Vault access-token exchange](https://auth0.com/docs/secure/call-apis-on-users-behalf/token-vault/access-token-exchange-with-token-vault#step-3-backend-api-performs-access-token-exchange)

## Resume polish acceptance

The existing local engine (5565) and Relay listener (3702) are reachable.
The preview is listening on IPv6 loopback port 3701. A temporary bridge
extends it to IPv4 loopback without changing the registered localhost origin.
A fresh Codex browser tab showed RocketRide Connected/Ready and Relay's
interactive Auth0 confirmation. Complete that confirmation with the
designated test account and return to that tab for browser acceptance.

An App Builder restart attempt reached the engine, which rejected the saved
CLI credential. If the existing dev server stops, reauthenticate the
workspace to the development engine using the normal RocketRide login
workflow before starting it again. Keep credentials out of browser URLs,
logs, and chat.

The ignored local preview state contains an encrypted Notion grant. Start with
**Check Notion connection** to verify that existing link. Reconnect the test
workspace only if Relay reports that it needs authorization. Continue with the
tenant-owner settings and browser matrix below for session restoration, silent
provider renewal, live revocation, and a second user role.

Sources uses one **Verify source access** action for Slack and Drive when
Auth0 needs interaction. Relay first attempts silent reuse and then ordinary
SSO. It asks for fresh credentials only when Auth0 requires recent
authentication or MFA. An existing provider link remains in place. When the
tenant has enabled the My Account renewal policy, `auth0ConnectedAccountRenewal`
can use in-memory refresh tokens independently of `auth0PersistentSession`.
The persistent option is still needed to use the preview's SDK cache across
browser restarts. [Auth0 My Account assurance](https://auth0.com/docs/manage-users/my-account-api)

Live acceptance now covers the All sources fallback and reopened Notion
citation, denial in the other organization, both Owner memberships, and
upload indexing, retrieval, removal, and post-removal withholding. Continue
with **Sources → Verify source access** for Slack and Drive. The existing
Google account reached Auth0's **Authorize App** consent. Automated approval
was rejected because the screen did not show the exact scope. The account
owner must handle this consent before live renewal and delegated retrieval
can be tested. [Live checks](TESTING.md#live-polish-acceptance)

The owner subsequently completed consent. In the same signed-in tab, Slack
and Drive status checks became silent and Drive citations reopened. Slack
returned cited answers. Its citation recheck had a JSON type mismatch that
is fixed and loaded in the restarted listener. Notion survived that restart.
Retest Slack citation reopening after obtaining a fresh My Account read token.
A new browser tab still required localhost consent, so follow the tenant and
preview session settings below before claiming session persistence. [Follow-up test record](TESTING.md#live-provider-follow-up)

## Current local Relay status

The restarted listener generates free-form replies through Relay's existing
Gemini integration, pinned to `gemini-3.8-flash`. The browser verified a
rewrite and a reply after switching to another Chrome tab. Older turns may
briefly recheck source access on return. The composer stays available during
that check. The listener loads the sandboxed loopback operator's `ROCKETRIDE_GEMINI_KEY`
from the environment or `dist/server/.env`. A configured
`RELAY_PREVIEW_MODEL_TASK` still takes precedence. The current RocketRide
development credential was rejected by the native engine during the smoke
check. Release must use the protected host's private, tool-free model task.

The listener now uses one My Account lookup for Slack and Drive. Their linked
state stayed visible through restart. The browser's My Account token needs
verification for a fresh check. Notion requires a one-time reconnect. Reuse
the DPAPI-protected key in ignored local operator state when starting the
listener again. A live reconnect has yet to confirm a renewable Notion grant.

[General answer test record](TESTING.md#general-answers-after-local-restart)
[Protected deployment decision](#protected-deployment-decision)

## Relay polish preview

The running [Relay app](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1)
is open in the Codex browser with the updated listener.

1. **Session persistence — Auth0 tenant owner.** In
   **Applications → Applications → Relay → Settings**, verify the
   **Refresh Token** grant under **Advanced Settings → Grant Types** and
   enable **Refresh Token Rotation** with approved finite inactivity and
   absolute lifetimes. In **Applications → APIs → Relay API → Settings →
   Access Settings**, verify **Allow Offline Access** for the Relay API.
   Preserve `http://localhost:3701` under **Allowed Web Origins** and the
   exact callback and logout URLs. Use **Open Relay settings** on the login
   or Account page. In the loopback Relay settings, enable
   `local.relay.auth0PersistentSession` after configuring Auth0. The opted-in browser
   keeps SDK session tokens in local storage. The Auth0 owner must check
   the tenant settings and approve this test-profile change. Browser
   approval review denied opening the privileged dashboard in this session.
2. **Provider verification — Auth0 tenant owner.** Verify the **My Account
   API → Applications** user grant for Relay and **Allow Offline Access**
   in that API's access settings. Confirm the existing first-party consent
   configuration required by Auth0 for My Account MRRT. In **Relay → Settings → Multi-Resource
   Refresh Token → Edit Configuration**, allow the My Account audience
   `https://<auth0-tenant-domain>/me/` and
   `read:me:connected_accounts` for renewal. Enable
   `local.relay.auth0ConnectedAccountRenewal` in local Relay settings after
   verifying the policy. In this mode Relay reports missing MRRT scopes
   directly instead of falling back to a hidden iframe. Keep
   `create:me:connected_accounts` interactive. The pilot currently needs
   Auth0 verification before Drive or Slack can do a delegated read.
   If refresh returns an assurance requirement, preserve the tenant policy
   and evaluate the protected read path in [Architecture](ARCHITECTURE.md#session-and-connection-renewal).
   Retry **Rule Changes** with the same pilot and reopen its citation.
   Confirm a Google-side removal using the approved test file when the
   operator can restore access.
3. **Notion — local pilot operator.** Reuse
   `RELAY_PREVIEW_STATE_DIR`. Supply a Fernet key from protected operator
   storage as `RELAY_NOTION_GRANT_KEY` before starting with `--link-notion`.
   Keep the same key across restarts. The listener writes the encrypted
   refresh grant to `notion-grant.fernet`. Reconnect the approved pilot,
   check whether Notion issues a refresh token, and restart with the same
   state after linking. Confirm status, page retrieval, citation reopening,
   and revocation.
4. **Browser acceptance — pilot operator.** After configuring Auth0, sign
   in once, refresh, and reopen the browser with the same profile. After
   the original access token expires, run the Slack engineering and Drive
   Rule Changes searches and reopen a citation from each. Repeat the
   source checks silently without new consent while the session is valid. Check
   logout across tabs, expiry, switching to the authorized second identity,
   and the project controls for its role. Test each provider, upload search,
   all three clarification choices, and a partial outage in the two existing
   organizations. The release still requires the protected deployment below.

[Auth0 SPA SDK and token rotation](https://auth0.com/docs/libraries/auth0-single-page-app-sdk#use-rotating-refresh-tokens)
[Auth0 My Account API](https://auth0.com/docs/manage-users/my-account-api)
[Notion MCP OAuth discovery](https://mcp.notion.com/.well-known/oauth-authorization-server)

## Local sign-in and source connections

Open the [Relay organization preview](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1)
and choose **Continue with Auth0**. Relay uses the browser's existing Auth0
session when available. If **Authorize Relay** appears, complete the localhost
confirmation in Auth0. **Use another account** explicitly asks Auth0 to
authenticate again. Workspace navigation keeps Relay's React session in
memory by default. Follow the preview settings above to test explicit SDK
session persistence. The Auth0 dashboard session is separate from Relay.
[Auth0 localhost consent behavior](https://auth0.com/docs/get-started/applications/third-party-applications/user-consent-and-third-party-applications#skip-consent-for-first-party-applications)

### Google Drive

On 2026-11-26 the pilot tenant's `google-oauth2` connection was enabled
for the Relay SPA, but used Auth0 development keys. Its purpose was
**Authentication** and **Drive.ReadOnly** was unchecked. My Account
returned HTTP 400 for Google after the same session successfully checked
Slack. Repeating Auth0 verification cannot configure the Google connection.

The existing Google Cloud project is the designated test project. The Drive
API is enabled. **Relay Local Test** is configured as External and Testing,
with `drive.readonly` saved under Data Access and the approved pilot account
listed under **Test users**. The
agent-enabled web OAuth client was created with the owner's explicit
approval. After the owner updated Auth0, the dashboard showed the combined
Authentication and Connected Accounts purpose and **Drive.ReadOnly** enabled.
The signed-in pilot has completed Google consent. On 2026-11-26 local
Sources showed **Connected** for Google Drive, Slack, and Notion. The live
Auth0 connection and read scope passed. The Google Drive MCP API is enabled
in the test project. The pilot uses the supplied **Relay Test** folder and its
**Rule Changes** document. Put the approved folder ID in `drive-folder-id.txt`
inside the existing `RELAY_PREVIEW_STATE_DIR`. The running loopback listener
uses this exact folder with `--organization-preview --verify-mechanical
--link-drive` and its existing Token Vault and FGA test configuration. It
only exposes Drive Chat to the designated owner in the designated organization.
Ask an explicit Google Drive question for the local acceptance test. In this
pilot answers use cited excerpts, with a current delegated read before release.
Remove the folder ID file to disable reads immediately. Restoring it makes the
folder eligible for new questions. Restarting the listener clears the in-memory
Notion grant.

1. Use the designated Google account from **Audience → Test users**. The
   web client uses `https://<auth0-tenant-domain>/login/callback`
   as its redirect URI. Keep Google Drive MCP enabled for live provider reads.
2. In the Auth0 tenant's Google connection settings,
   verify the saved Google client and its settings. Set
   **Purpose** to **Authentication and Connected Accounts for Token Vault**
   and check **Permissions → Drive → Drive.ReadOnly**. This connection also
   serves Google sign-in in the test tenant. Enter the secret in Auth0 only.
3. Start a new attempt from the existing Relay tab after an old Google
   `403 access_denied` page. Choose **Sources → Check connections**,
   then **Connect Google Drive** or **Authorize Drive reads**. Complete
   Google's consent with the designated test account and verify **Connected**.
   Keep the listener running to preserve the active Notion grant.

[Google OAuth client and Auth0 callback](https://developer.auth0.com/resources/labs/authentication/google-social-connection-to-login)
[Drive API OAuth scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

The running listener was restarted with `--organization-preview`
`--verify-mechanical` and `--link-drive`, using the saved pilot state.
In **Sources**, choose **Check connections** if Drive asks you to verify
your Auth0 session. Use the same Relay test account in the Auth0 pop-up and
complete its MFA challenge if prompted. This is the My Account verification
step. It is independent of the Notion link.

If Google consent fails, check the test tenant's **Authentication → Social →
Google** connection and the Relay app's My Account API grant. The test app
needs `read:me:connected_accounts` and `create:me:connected_accounts`,
`http://localhost:3701` as an allowed web origin, and
`https://localhost:3702/connected-accounts/callback` as an allowed callback.
The **Connected** badge records the Auth0 link and scope. Live Drive MCP
folder and file reads require the Drive MCP service enabled for the test
project and are a separate local integration check.
[Auth0 My Account API](https://auth0.com/docs/manage-users/my-account-api)
[Drive MCP client setup](https://developers.google.com/workspace/drive/api/guides/configure-mcp-server)

### Notion

The **Relay Local Test** workspace is configured in the running listener.
Its Workspace ID is saved in the ignored pilot state directory. In Relay,
open **Sources → Connect Notion** and choose **Relay Local Test** in the
Notion pop-up. The callback is `https://localhost:3702/notion/callback`.
If the workspace restricts MCP clients, the workspace owner must approve
that callback. Use **Check Notion connection** to verify the link.
The local pilot now uses the private **Relay Notion Pilot Test** page. Its
ID is in `notion-page-id.txt` inside the existing `RELAY_PREVIEW_STATE_DIR`.
The listener exposes that page to the designated owner only. An explicit
Notion question in Chat runs the read-only page and identity tools. Notion
OAuth still presents its standard consent, which covers actions and member
information in the designated workspace. The local browser verified the live
link, the Notion Chat answer and its reopened citation in **Relay QA Pine**.

For a later restart, keep the existing `RELAY_PREVIEW_STATE_DIR` and start
with `--organization-preview --verify-mechanical --link-drive --link-notion`.
To use a different designated test workspace, copy its **Workspace ID**
from Notion **Settings** and set `RELAY_NOTION_TEST_WORKSPACE_ID` before
starting the listener.

The local link is available to the designated Relay pilot member. Relay
keeps the Notion access token in listener memory for at most one hour and
checks the workspace and person returned by Notion. The listener can renew a
refresh grant and store it using an operator key, as described above. The
earlier live run verified the approved page and citation using the in-memory
access token.
[Find the Notion workspace ID](https://www.notion.com/help/remove-a-workspace-from-your-organization-or-contract)
[Notion MCP setup](https://developers.notion.com/guides/mcp/build-mcp-client)

## Continue the local pilot

Restart the Relay loopback listener with its existing test configuration
and the same `RELAY_PREVIEW_STATE_DIR` to use the current history checks.
To try selection-scoped live Slack, start it with
`--organization-preview --verify-mechanical --select-slack-sources` and the
existing designated workspace, test account, and organization mapping.
Supply the approved Token Vault credential through the original operator
setup. The app starts with an empty live channel selection when there are
no saved selections for that workspace.

1. Open the [local organization preview](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1).
   Select **Continue with Auth0** and sign in as the designated test owner.
   The in-app browser may require interactive sign-in after `consent_required`.
2. In **Organizations → Live Slack channels**, load the channel list, select
   a designated fixture channel, and choose **Everyone** or a test project.
   Assign the owner to that project if you choose project access. **Sources**
   shows if the Slack account needs linking or delegated read consent.
3. Ask about the selected channel in Chat. Confirm the cited answer, then
   return via Sources with an unsent draft. The approved answer and draft
   should return. Restrict or remove the selection, then return to Chat.
   The old answer and copy control should disappear, and a new question
   should yield no excerpts from that channel. The remembered question stays.
4. With a second authorized Auth0 test user, redeem a single-use invitation
   for their verified email in an independent browser session. Check that
   a second redemption fails, the user cannot manage projects, and a restricted
   upload vanishes from answers and history after the owner removes their
   project grant. In a second organization, check that the upload, source
   selection, invitation, and conversation from the first are inaccessible.

The Slack picker is limited to the pinned preview user and workspace. The
local invitation link is shared manually. The full live pilot still needs
two approved users with independent provider grants, a test Drive folder,
a Notion workspace and native page, and the protected deployment below.

## Protected deployment decision

The 2026-11-30 verification passed App Builder packaging, the type-check,
the local production build, and 53 synthetic auth tests. The production UI
still gates sign-in to loopback development. Both configured engine targets
are local. See [verification results](PROGRESS.md#protected-pilot-deployment-verification-2026-11-30).

When Relay moves to a shared pilot, ask the RocketRide platform owner for a staging
environment with a stable HTTPS Relay origin, a team-scoped app release,
and a supported app-private service boundary. Get the assigned developer
namespace and the nonsecret Auth0 issuer, client ID, and API audience. Use
two ordinary synthetic employees and a separate Relay service principal to
verify sign-in, invite acceptance, allowed and denied source access, and that
employee accounts cannot access private tasks, provider and FGA secrets, or
Relay storage. Prove state survives an approved staging restart before inviting
the pilot team.

RocketRide needs to approve an engine-owned, app-private Relay operation or
identify a supported equivalent. It must verify the Relay Auth0 API bearer
at ingress and run with a service principal that alone can start or attach
to Relay's ingestion and model tasks, use provider and FGA credentials, and
read or write private membership and index storage. Ask for a disposable
deployment with separate employee and service identities to demonstrate
those denials and storage persistence across restarts. A per-user App
Builder run uses the shell identity. A team deployment attaches through the
team and does not establish the Relay Auth0 subject or app-private storage.
The local OSS key and the loopback listener cannot prove that isolation.
After the host is approved, configure the production app's Auth0 issuer,
SPA client ID, and API audience through a trusted deployment source and
register a RocketRide developer namespace for publishing beyond the workspace.
[RocketRide app execution](https://docs.rocketride.ai/concepts/apps/)
[Native proposal](native-trusted-execution-proposal.md)

For this checkout, restart the existing loopback listener through the same
operator setup when ready to try pending invitation management, Manager and
Intern roles, or changing a sample source's audience in place. If test data
should survive the restart, use the same existing `RELAY_PREVIEW_STATE_DIR`
under `build`. The integrated preview uses a temporary database by default.
Use **Organizations → Pending invitations** to revoke an unused invite.
Create a new link and share it with the invited test user to verify redemption.
Email delivery still needs an approved service. The roles and grant rules are
defined in [Architecture](ARCHITECTURE.md#target).

To try Google account linking only, add `--link-drive` to the existing
`--organization-preview` listener command. In the designated Auth0 test
tenant, open **Authentication → Social → Google** and verify the SPA is
enabled for the approved Google OAuth connection. In **Applications → APIs →
My Account API**, verify the Relay SPA grant includes `read:me:connected_accounts`
and `create:me:connected_accounts`. Verify the SPA lists
`http://localhost:3701` under **Allowed Web Origins** and
`https://localhost:3702/connected-accounts/callback` under **Allowed Callback
URLs**. In Relay, use **Sources → Connect Google Drive**, or **Authorize
Drive reads** if an existing Google account is missing `drive.readonly`.
Verify that revisiting Sources shows **Connected**. This option enables
account linking. Live Drive retrieval still needs a configured member-scoped
MCP connection. The optional Notion setup is covered in [local source
connections](#local-sign-in-and-source-connections). [Auth0 My Account API](https://auth0.com/docs/manage-users/my-account-api)

## Milestone 6 — local organization chat preview

Use **Sources → Connect Slack** to link the signed-in member's Slack account
through Auth0. Sources checks link status automatically when opened. If Auth0
needs interactive verification, select **Check connections**. Choose
**Chat → Relay QA Pine** and ask “What's going on in the engineering
channel?” to verify live Slack Chat. The listener needs
`--verify-mechanical` and the matching `mechanical_organization_id` in the
local source map. Chat is pinned to the approved test account, organization,
and Slack workspace. The Chat picker labels that organization **Live Slack**.
If a Slack question is entered in another organization, Chat offers a switch
to the configured organization and keeps the draft for the user to send.
Name a channel to search its recent messages using the
member's current Slack access. Relay checks FGA for each request using the
verified channel relationship and creates no channel grants. Ask “What’s a
task I can do?” to see **Suggested next steps** from current Slack results.
Use the numbered citations to open the supporting posts. The separate
**Verify Slack test message** button in Sources still checks the configured
mechanical marker. Chat also searches fictional sources and test uploads.
**Open Organizations** takes admins to that setup.
When Auth0 asks, sign in with the same test user and complete any required
second factor. Slack consent is part of linking or adding read access.
Chat checks Auth0 silently on send. If interactive verification is needed,
choose **Verify Slack access and retry** to resume the pending question.
Completed Chat turns and drafts remain available in the same signed-in
browser tab as you move between pages. Each organization has its own
conversation. A browser refresh or sign-out clears this preview history.
Use the copy icon below an answer to copy its text and suggested next steps.
Source chips open Slack posts or expand a preview excerpt.
Chat preserves that organization selection, keeps the composer in view when
answers scroll, and submits with Enter. The [first-release checklist](ROADMAP.md#first-release-checklist)
tracks the protected host, live connectors, production Chat, and pilot.

The signed-in browser check passed for organization and project creation,
the four-source draft, opening a citation, and changing the owner's access to
a fictional project. The embedded localhost browser still required
interactive sign-in after `consent_required` during session restoration.
[Test record](TESTING.md#local-release-verification)

Start the [organization preview listener](#milestone-2--organization-preview)
with `--organization-preview`. Open
the [local Relay organization preview](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1),
sign in to the designated test tenant, and create or join a fictional
organization. The [Juniper Quay walkthrough](#juniper-quay-demo) covers
live project sources and answers with citations.

To try an indexed upload, create a fictional UTF-8 `.txt` or `.md` file under
8 KiB with a distinctive word such as **Zephyrmark**. Use **Organizations →
Uploads**, select the file, choose Everyone or a project, and click **Upload
and index**. An eligible member can ask about Zephyrmark in **Chat** and open
the file citation. Remove the file in **Uploads** to test that a new question
and the earlier citation can no longer retrieve its contents. The preview
uses a deterministic test embedder. Uploads persist across restarts when
the operator uses a persistent preview state directory.

To try revocation, upload a fictional readiness note with a pretend codeword
to a project and assign the second test member to that project. Ask
**What is the project drill codeword?** as that member. Remove their project
assignment in **Organizations**. As the member, reopen the saved chat and
ask the question again. The earlier answer should become unavailable and the
new answer should omit the codeword.

## Milestone 6 — combined organization chat

Bind `OrganizationChat` to the private membership service, all four trusted
adapters, and `rocketride_uploads.generate_answer` using a service-owned
model task. The authenticated route passes the Relay API bearer, selected
organization ID and question. Drive and Slack also receive the same session's
My Account token when linked. Keep connector bindings and provider tokens
server-side. Clients receive the answer, cited records with their provider
and reference number, and the names of unavailable providers.

An upload citation contains an upload ID, version, and chunk number. Send
those through the protected `UploadKnowledge.read_citation` route for fresh
authorization. Use `DriveKnowledge.read_citation` for an inline Drive
excerpt with the current member's access and exact version, and
`NotionKnowledge.read_citation` for a versioned native page excerpt. Slack
citations open at Slack. These excerpt operations need the
protected route before Relay can serve them to employees.
Each combined request checks current source access and builds fresh context.
For deployment, test two members across all four sources and revoke a grant
while an answer is in flight. Check that the browser presents partial results
and handles link and authorization failures without exposing provider errors.
[Protected host proposal](native-trusted-execution-proposal.md)

## Milestone 5 — Notion retrieval

Use `NotionKnowledge.select_page` to verify the current admin and delegated
Notion workspace before saving a native page link. Use
`RelayMemberships.remove_notion_page` and `notion_pages` for saved page
selection management. The FGA reader checks `can_view` on
`document:<Relay page selection ID>` for `user:<Relay member ID>`. Bind
`NotionKnowledge` to the private tool-free RocketRide model callback. Its
trusted grant resolver receives the organization and verified Relay member
ID, and returns a `NotionGrant` containing the connection ID, Notion
workspace and person IDs, and a current MCP access token. Use a new
connection ID on relink and keep it stable across refresh. Do not put
provider credentials in the membership database or expose the resolver
to browser or pipeline callers.

The live host needs Notion's interactive OAuth code flow with PKCE. Bind
callback state to the initiating Relay session, validate the Notion user
and workspace from the token response and `notion-get-self`, and rotate
credentials through protected storage. Enterprise workspaces can approve
an MCP client by redirect URL. The adapter accepts a native page result
with a matching Notion URL, a title, and text. Verify this result format
against the designated workspace before enabling employee chat. Run the
same question with two test members, revoke one member's page access, and
verify a later question cannot reuse the content. Confirm that model and MCP
logs and chat history do not retain the provider text or credentials.
[Notion MCP OAuth and identity](https://developers.notion.com/guides/mcp/build-mcp-client)
[Notion admin controls](https://www.notion.com/help/notion-mcp)

## Milestone 5 — Slack retrieval

Use `RelayMemberships.add_slack_channel`, `remove_slack_channel`, and
`slack_channels` for the administrator's selections. FGA uses
`document:<Relay channel selection ID>` and `user:<Relay member ID>` with
`can_view`. `SlackKnowledge` accepts an FGA reader and the private RocketRide
model callback. The host supplies a current `SlackBinding` for each verified
organization member after consent. The binding joins the Connected Accounts
ID to the provider's Slack workspace and member IDs. Resolve it on the
server from verified linking evidence.

Set up an approved nonproduction Slack app and private and public test
channels. Confirm Auth0 can return the delegated Slack search grant and
`auth.test` agrees with the recorded workspace and member IDs. The adapter
requires `search:read.public` and adds private channels when the account has
`search:read.private`. Slack also requires the individual private-channel
consent. Verify the intended plan and installation, test two members against
the same channel and check deletion, editing, unlinking and access revocation.
The adapter queries up to three channels per turn and repeats the search for
channels whose content reached generation. Check interactive rate limits and
confirm that app and model logs and chat history do not retain retrieved data.
[Slack scope and data guidelines](https://docs.slack.dev/apis/web-api/real-time-search-api/)
[Search filters and limits](https://docs.slack.dev/reference/methods/assistant.search.context/)

## Milestone 4 — member-scoped Drive retrieval

The protected host can use `RelayMemberships.add_drive_folder`,
`remove_drive_folder`, and `drive_folders` to manage selected folder IDs.
Store and synchronize `can_view` for each folder using
`document:<Relay folder selection ID>` and `user:<Relay member ID>`. Pass
only an FGA reader to `DriveKnowledge` and bind generation to the existing
private, tool-free RocketRide model task. A missing FGA grant denies access.
Each answer uses the Relay API and My Account tokens from the same signed-in
session, with one Google account on `google-oauth2` and `drive.readonly`.

Use the designated Google Workspace test organization with an agent-enabled
OAuth client, Drive MCP enabled, and access to the Developer Preview file
metadata tool. Validate the self-mode endpoint, which returns items accessible
without interactive approval. Have two test members link Google once and try
the same question with different Drive grants. Test file revocation, removal
from the approved folder, and the next question after each change. Confirm
Google's tool schemas, consent and token refresh behavior using the real
test tenant before connecting employee chat.
[Drive setup](https://developers.google.com/workspace/drive/api/guides/configure-mcp-server)
[Drive MCP endpoints](https://developers.google.com/workspace/drive/api/reference/mcp)

The adapter searches the first page of up to eight eligible folders and
uses excerpts from up to three direct-child text, Markdown, PDF, or Google
Docs files.
`DriveKnowledge.list_available_folders` and `select_folder` implement the
trusted admin picker backend. The host still needs to expose the picker,
establish the live consent and Token Vault setup, synchronize FGA grants,
and protect the organization-scoped chat route. Before sending live
documents to the model, verify Google-required prompt and response screening
and that MCP, worker, and model logging or traces do not retain questions,
provider results, or credentials.
[Drive screening guidance](https://developers.google.com/workspace/drive/api/guides/configure-mcp-server#important_security_consideration_indirect_prompt_injection)

## Milestone 3 — authorized upload and RAG core

The [packaged-engine fixture](TESTING.md#milestone-3-packaged-engine-fixture)
starts the private `upload_pipeline` and `query_pipeline` with the same
embedding profile, and a tool-free `llm_ollama` task. It binds their SDK
tokens to `RocketRideUpload`, `embed_question`, and `generate_answer`.
`UploadKnowledge` uses the authenticated membership service, a synthetic FGA
reader, and a disposable SQLite index. Keep the model and task tokens in the
operator process.

The FGA check uses `user:<organization member ID>` and
`document:<upload ID>` with `can_view`. The fixture implements these
decisions in memory. Verify the real model and its grant synchronization
before enabling employee retrieval. Wire the upload and citation operations
through the reviewed native host and verify them using the intended worker
profiles and isolated storage.

## Milestone 1 — protected RocketRide execution

The local preview verifies API and My Account credentials before using chat
or consent state. Run the [focused tests](TESTING.md#milestone-1-preview-authentication)
when changing that boundary. The prepared-document path uses the verified API
identity and the configured owner.

The existing experimental runtime passed the synthetic HTTP decision checks
and two disabled-mode restarts. Use the [test record](TESTING.md#milestone-1-preview-authentication)
for the validation command and limits.

Take the [native operation proposal](native-trusted-execution-proposal.md) to
RocketRide platform review. Confirm the supported route and server-only
credential source, then validate private Relay storage and the employee versus
service access model in a disposable deployment. Provider setup can proceed
in parallel on designated test accounts. The [accepted build milestones](https://chatgpt.com/space/page_870315f30700819196324298f23684ce)
define the release checks.

## Milestone 2 — organization preview

With the existing App Builder preview running, launch its HTTPS listener from
the repository root using the designated Auth0 test tenant and localhost TLS
files described below. Use synthetic organization names and identities.

```powershell
$env:PYTHONPATH = 'dist/server/Lib/site-packages;dist/server'
python -u apps/relay/tests/relay_connections.py --organization-preview
```

Open the [Organizations preview](http://localhost:3701/?appid=local.relay&rrdev=1&relay-org-preview=1)
and sign in. Create an organization and a project. Create an invite for the
second test user's verified email, copy the link, and open it as that user.
Accept the invite and check the assigned project. Removing the project or
member should change what the second account sees after **Refresh**. The
listener clears the membership database when it stops.

In **Organizations → Members**, an owner can change an existing member's role
with the **Role** selector. Sign in as the second member or refresh their
open organization to see the current role. Demotion removes their admin
access on the next request and revokes any unused invites they created.
Project assignments are independent of role changes.

The [HTTPS test](TESTING.md#milestone-2-organization-preview) covers this
sequence with signed synthetic tokens. Confirm in the live test tenant that
the Relay API token permits `sub`, `email`, and `email_verified` from Auth0
`/userinfo`. Production still needs the reviewed host and storage boundary,
request limits, and email delivery.

## Demo question in regular Chat

Sign in to the [local preview](http://localhost:3701/?appid=local.relay&rrdev=1)
using the saved demo employee and ask **What are the rule changes?** in Chat.
The localhost listener preloads `build/Rules Change chunks.json` and returns
the prepared source summary with six numbered citations. The listener uses
the trusted Auth0 subject in `build/relay-slack-operator.json` to restrict the
document to that demo employee. Start it with the listener command below.

## Run the local chat preview

The ignored `build/relay-chat-sources.json` is staged for the approved
`#mechanical` test channel and the saved single administrator test identity.
The development model derives `can_view` from `viewer`. The approved tuple
`user:relay-slack-mechanical-test`, `viewer`, `document:slack-mechanical`
was added in the development store. The live reader confirmed the allow
and an unrelated identity's denial. The local server has the Relay Token
Vault credential configured. The organization preview uses fictional Chat.
Start the listener with `--organization-preview --verify-mechanical` to
enable **Verify Slack test message** in **Sources** after checking the link.
Use the designated Google-backed Auth0 identity for this fixture. If Sources
shows that the link needs read access, choose **Authorize Slack reads** and
complete Slack consent. The separate flow requests channel read and history
scopes. The live check verified Token Vault exchange, the user's mapped
Slack member identity, live channel history, and a message citation for
`RELAY-MECH-4821`. Use the Sources check or the configured organization's
Chat composer for the local fixture. Production organization Chat still
needs the protected provider and model wiring.

Relay Chat reads recent messages from approved Slack channels and exports
approved Google Docs and plain-text Drive files. It checks the signed-in
employee's FGA grants and uses that employee's unique Auth0-connected provider
accounts. Gemini receives authorized excerpts and the question. Relay renders
links to cited excerpts.

The listener reads `ROCKETRIDE_GEMINI_KEY` and the existing FGA reader settings
from the process environment or `dist/server/.env`. The Custom API Client ID
comes from `AUTH0_TEST_CLIENT_ID` or the saved Slack operator settings. Supply
the corresponding secret privately as `AUTH0_TEST_CLIENT_SECRET` in the
listener's process environment or through the hidden startup prompt:

```powershell
$env:PYTHONPATH = 'build/relay-slack-deps;dist/server/Lib/site-packages;dist/server'
python -u apps/relay/tests/relay_connections.py --prompt-vault
```

Provide the approved source mappings in ignored `build/relay-chat-sources.json`.
Use verified Auth0 subjects, existing FGA user and document identifiers and
the actual authorized Slack channel and Drive file identifiers. This example
illustrates the shape:

```json
{
  "subjects": { "VERIFIED_AUTH0_SUBJECT": "user:EXISTING_FGA_USER" },
  "sources": [
    {
      "provider": "slack",
      "id": "CEXAMPLE",
      "resource": "document:EXISTING_SLACK_DOCUMENT",
      "title": "Mechanical Slack"
    },
    {
      "provider": "drive",
      "id": "DRIVE_FILE_ID",
      "resource": "document:EXISTING_DRIVE_DOCUMENT"
    }
  ]
}
```

The configured FGA relation defaults to `can_view`. Supply `relation` for a
source if the pinned model uses a different approved relation. The existing
Slack operator binding supplies the administrator's workspace and member.
For other approved employees, `slack_members` maps each exact Auth0 subject to
trusted `workspace` and `member` IDs. Each employee grants Google Drive access
through the Auth0 connection described below.

Start the existing App Builder preview on port 3701, sign in, and open Chat.
The preview's same-origin route forwards chat and link-status requests to the
HTTPS listener using Windows trust roots. Provider authorization still
returns through the registered HTTPS callback on port 3702.

## Run the account-linking preview

Keep the local RocketRide engine and App Builder preview running on ports
5565 and 3701. Start the HTTPS listener from the repository root in a separate
PowerShell window:

```powershell
$env:PYTHONPATH = (Resolve-Path 'dist/server/Lib/site-packages').Path
python -u apps/relay/tests/relay_connections.py
```

The listener uses the trusted localhost certificate in `build/relay-slack-tls`
and the Auth0 tenant domain from the local operator settings. The Relay SPA
uses the registered `https://localhost:3702/connected-accounts/callback` and its
existing login and logout settings in [Setup](SETUP.md). The preview origin
`http://localhost:3701` is registered in **Allowed Web Origins**. Open the
preview in a Windows browser that trusts the mkcert CA. Codex's in-app browser
rejected the certificate. The existing terminal Slack operator also uses
these ports, so close it before starting the preview.

Sign in to Relay and choose **Connect Slack** or **Connect Google Drive** under
**Sources**. **Check connections** checks both existing links for the signed-in
employee. Approve provider access in the popup when prompted. Slack uses the
existing `sign-in-with-slack` connection.

Auth0's `google-oauth2` connection is currently set to **Authentication** and
uses Auth0 developer keys. Configure it with an approved Google OAuth web client,
enable **Authentication and Connected Accounts for Token Vault**, and confirm
**Relay SPA** is enabled for the connection. The Google client needs the Auth0
social callback URL displayed on the connection page and a consent configuration
that permits `https://www.googleapis.com/auth/drive.readonly` for the demo account.
Enter Google credentials in Auth0. The editor's earlier Google OAuth grant is
separate. See [Auth0 Connected Accounts](https://auth0.com/docs/secure/call-apis-on-users-behalf/token-vault/connected-accounts-for-token-vault)
and [Google Drive OAuth scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).

The local preview reports account status from Auth0.

## Local Slack operator (2026-11-24)

The administrator reached the FGA subject prompt on a live run. The operator reaches that prompt after exchanging the verified administrator's Relay API token through Vault, matching the resulting Slack identity to the expected workspace and member, and confirming the four channel scopes in Connected Accounts. FGA and Slack channel history remain gated on the missing mappings. The mechanical marker and administrator-versus-intern isolation have yet to be verified.

The configured live FGA store returned all five stored tuples. None names the fixture subject `user:admin`, the verified Auth0 administrator subject or the configured mechanical Slack channel. The operator has no saved FGA subject or resource mapping. Verify both mappings before running the Slack channel history check.

The Auth0 dashboard confirmed Slack Connected Account creation, the Token Vault grant and Client Secret (Post). It recorded an earlier `Unauthorized` exchange for the intended Custom API Client. The later run reached the FGA prompt after a successful exchange and identity check.

Latest live test reached `POST complete` HTTP 201 after Slack consent and the local callback. The helper initially rejected 201; it now accepts 200/201 with the same validation. The account may already exist; the operator first rediscovers a unique account on retry. It can test Vault/auth.test without channel scopes, but refuses channel history if account scope evidence is missing. Thirty focused tests passed; account creation, exchange and read still need live confirmation.

Latest reported result after identity-only consent is a generic HTTP 400 page; the request path was not captured, so its cause is not confirmed. The local HTTPS callback now handles query and fragment parameters and still enforces the existing workflow's same-user, state, expiry and replay checks. Local HTTPS tests passed on an isolated ephemeral port; the user must restart the operator for the new code. Connected Accounts completion and Slack access remain unverified.

Most recent live error: Slack reported `missing_scope`, needed `identity.basic`, with `identify` and the four channel scopes present. Auth0's selected Slack connection is configured for Connected Accounts. Slack requires Sign in with Slack identity scopes and channel scopes in separate authorization requests, and documents additive grants in its legacy flow. The operator now requests `identity.basic` separately and still fails closed unless Connected Accounts reports all four channel scopes. This approach is experimental and has not passed live consent, exchange or read; do not add both scope types to one request or assume additive grants without evidence.

Ignored `build/relay-slack-operator.json` now contains only the user's non-secret administrator test settings, so the local operator does not repeatedly ask for those fields. It still prompts privately for the Custom API Client secret and later FGA reader settings, and enforces subject and Slack identity matches. Replace or remove this administrator-specific file before an intern run. The first consent attempt ended in a generic Auth0 missing-session error; a fresh attempt is needed.

Latest live attempt reached Slack consent after the connect-status fix. The user selected Allow, then Auth0 returned `invalid_request` with its generic missing-session description before the localhost callback. No Connected Accounts completion, Vault exchange or message retrieval has been verified. A fresh retry in one browser session, with Slack signed in first and no reused tabs, was requested; the cause remains unconfirmed.

The operator's second token request no longer forces a new login; it can reuse the first Auth0 session, but still navigates the browser and compares independently verified subjects. The user saw a Microsoft error dialog over the Auth0 page in an already-running attempt and was asked to dismiss it and continue with the same account. Focused tests passed; the outcome of that run is pending.

The operator reported successful same-user authentication, GET accounts HTTP 200, and POST connect HTTP 201. The helper previously rejected 201 before opening the browser. It now accepts 201 for initiation, with focused regression tests passing. Retry live consent; this observation does not yet verify completed consent, Vault exchange, or Slack access.

Latest run verified same-subject tokens but failed with a sanitized `ConnectedAccountsError` before consent or exchange. The entered workspace value combined a workspace and channel ID, and the marker was leadership rather than mechanical. The operator now validates ID shapes and prints safe My Account HTTP and response-shape diagnostics. Retry using the workspace ID alone, the mechanical channel's ID and `RELAY-MECH-4821`; record sanitized stage diagnostics. No live Slack access was demonstrated in that run.

The latest operator run acquired Relay API and My Account tokens and reported verified same-subject identity. The user is entering the administrator's Auth0 user ID and Slack IDs privately; consent, exchange, FGA and Slack history results remain pending.

The first run stopped at an Auth0 callback URL mismatch during SPA sign-in. Verify the same Relay SPA's Allowed Callback URLs contains **both** `http://localhost:3701/?appid=local.relay&rrdev=1` (PKCE sign-in) and `https://localhost:3702/connected-accounts/callback` (Connected Accounts), and verify the entered SPA client ID. The first failed attempt did not reach Slack consent or Vault exchange.

Run from the repository root in an operator-owned PowerShell: `$env:PYTHONPATH='build/relay-slack-deps;dist/server/Lib/site-packages;apps/relay/tests'; python apps/relay/tests/slack_operator.py`. The user reports the Relay SPA callback `https://localhost:3702/connected-accounts/callback` is registered; the separate Slack-to-Auth0 callback remains unchanged. A locally trusted mkcert CA and an ignored certificate/key were created, and the existing Slack SDK was installed into an ignored build directory. The operator prefers Edge on Windows because mkcert reports no Firefox trust-store support on this platform. The live callback, consent, exchange and Slack results are pending. No MRRT is used: two interactive PKCE sign-ins obtain independently verified same-subject tokens.

The operator requests the Auth0 tenant, SPA client ID, Custom API Client credentials, trusted Auth0/Slack identity mapping, channel ID and a fixed synthetic marker. After connected-account ownership/scope checks and Token Vault plus `auth.test` preflight, it requests FGA reader credentials and trusted subject/relation/resource mapping. It fails closed on an FGA denial; do not invent mappings. Matching a token family, granted scopes and `auth.test` is evidence, not definitive independent proof of provider token type. This is an operator-only diagnostic and does not establish a deployed trust boundary, automated mappings or intern isolation. Never print credentials, bearer tokens, consent URLs, callback fragments or raw Slack content.

## CIBA operator test (2026-11-24)

**Latest result: successful live self-approval.** After the form encoding fix, the operator reported that Auth0 accepted the backchannel request, Guardian received the notification, and the runner printed `CIBA outcome: token_received; expected outcome matched`. The runner validates signature, issuer, audience, expiry and matching subject. Denial and expiry remain untested, as do a distinct administrator approver, live FGA eligibility and protected action execution. No token or credentials were captured in the record.

Earlier failure: `/bc-authorize` HTTP 400 `invalid_request`, with no Guardian push; the user reports Auth0 logs said the content type must be form-urlencoded. The CIBA transport now sends form bodies on initiation and polling, with JSON-encoded structured fields. Prepared-request tests and workflow tests passed (27 tests); the subsequent live retry passed as described above.

The operator later reported successful SPA sign-in followed by `Live check failed (AuthorizationError); provider details withheld.` The point of failure and Guardian delivery were unknown for that initial run. `apps/relay/tests/ciba_runner_diagnostic.py` now wraps the same runner with endpoint/status and strictly allowlisted OAuth error diagnostics; the subsequent retry is recorded above. It prints no response bodies or tokens. The subsequent retry passed.

The user reports Relay CIBA is configured as a regular web client, CIBA and Guardian Push are enabled, and the administrator is enrolled. The API audience is `https://relay-api.example.com`, and the request uses `openid` with no custom scope. `apps/relay/tests/ciba_operator.py` provides a private local interactive PKCE sign-in and launches the existing CIBA live runner. It uses the previously documented exact `http://localhost:3701/?appid=local.relay&rrdev=1` SPA callback and requires port 3701 to be free, the SPA callback to remain registered, and operator-supplied tenant domain, SPA client ID, and CIBA client credentials. These values and the resulting token are not saved. The interactive process exited before input and computer-use policy blocked opening PowerShell; run the helper in an operator-owned terminal. That initial launch sent no request; the subsequent operator-run result is recorded above. Do not treat dashboard configuration or local compilation as a successful CIBA test. The runner is self-approval and does not verify FGA or execute an action.

## Slack Token Vault continuation (2026-11-24)

The Auth0-local `token_vault/slack.py` is an unhosted, mock-tested read-only adapter; Connect Slack UI, live consent, exchange, identity binding, FGA enforcement and retrieval remain incomplete. Do not substitute a shared token or infer user-token type from `auth.test`. Implement the approved protected Relay host and same-user My Account token acquisition, establish an authoritative account-to-workspace/user binding and exact channel authorization, then run the administrator/intern matrix on actual Slack responses. The host needs its own HTTPS callback registered in Auth0; Slack's redirect to Auth0 is separately `https://<actual Auth0 domain>/login/callback`. Verify the exact granted scopes and token rotation live.

For the existing local operator runner only, `AUTH0_TEST_CLIENT_ID` and `AUTH0_TEST_CLIENT_SECRET` are the Custom API Client credentials, supplied privately in the operator process environment; see `nodes/test/tool_auth0/LIVE_RUNNERS.md` for its other requirements. Relay has no supported host environment settings for these credentials yet. Never place them in shell UI settings, a pipeline, or browser code. Official Auth0 Connected Accounts documentation specifies `connection`, `redirect_uri`, `state`, and provider `scopes` for initiation; consent returns `connect_code` in the fragment, and completion sends `auth_session`, `connect_code`, and the exact original `redirect_uri`. Runtime scopes replace dashboard scopes. See https://auth0.com/docs/secure/call-apis-on-users-behalf/token-vault/connected-accounts-for-token-vault.

Slack is now the primary Token Vault demonstration. Read [the compatibility assessment](slack-integration-assessment.md) before configuration or implementation. Confirm with Auth0 that the chosen Slack Connected Accounts strategy can issue and refresh a Slack Web API user token with the required history scopes: Slack separates SIWS scopes from non-SIWS scopes. Use the actual Auth0 callback for Slack and wait for the trusted host's real Connected Accounts callback. Reuse a suitable Slack OAuth app if one exists; a workspace alone is not an app. No live Slack call or dashboard change was made. Preserve the existing blocked Gmail baseline.

Latest synthetic RAG continuation: native parsing, chunking, MiniLM embeddings, Qdrant storage and native query retrieval were verified in isolated runs. A resumed collection test and a subsequent fresh-collection single-command run used mock identity/FGA and the native LLM node with local Qwen; manager compensation produced a cited model answer, intern compensation and an FGA outage stopped generation, and both engineering scenarios used labeled exact-source fallbacks after Qwen's paraphrase failed validation. The loopback-only `relay-demo=1` view replays a generated fictional artifact; it is not live employee retrieval. An earlier all-in-one run timed out during model startup under low available memory; the passing retry used a longer allowance. Source/version/resource payload enrichment is application-side. See [synthetic knowledge](synthetic-knowledge.md) before extending this work. No live Auth0 or paid inference calls were made.

Gmail baseline: the local engine validates the pipe but its Gmail diagnostic returns `accessNotConfigured`; ask the owner of the existing OAuth project's broker/client to check Gmail API availability and restrictions, then rerun [the baseline](gmail-baseline.md). The original editor credential is preserved in ignored `pipelines/gmail-authenticated.local.pipe` and is plaintext. No message or body was retrieved and refresh was not verified. The node cleans MIME bodies from tool responses; the runner's existing-client read path remains unverified live. Do not infer Token Vault or Connected Accounts readiness from the offline adapter.

Google Drive baseline: [the runbook](google-drive-baseline.md) records two successful live direct-tool reads and the credential and security limitations. Preserve the ignored editor-saved OAuth pipeline; it contains plaintext credentials and currently has a broad Google Drive grant despite the readonly node setting. Verify least-privilege consent and actual refresh with the OAuth owners, and establish trusted source ACL synchronization, revocation and pre-model FGA enforcement before shared ingestion. No Drive node or shared authentication infrastructure was changed.

Synthetic runtime continuation: a disposable engine copy accepted an SDK connection but the ingestion task initially exited before running with `Task has already completed`: debug output identified an outdated packaged SDK missing `AnswerError`. The sibling node archive and current SDK source were staged only in the copy; existing Qdrant and chunker requirements were installed there from the Python package registry. Native parsing and chunking returned three chunks for three fixture documents with matching object IDs. A separate native Qdrant node task stored three fixtures with fixed test vectors in a checksum-verified local Qdrant executable; this did not use model embeddings or the parse pipeline. No MiniLM or local generation model was available. The upload helper is mock-tested; candidate mapping was also exercised with the stored fixture records. Preserve the disabled UI and do not mistake these checks for end-to-end ingestion, authorization or citations. See [synthetic knowledge](synthetic-knowledge.md) and [progress](PROGRESS.md) for evidence and next steps. No Auth0 or model provider calls were made.

The store fixture was written twice with no duplicate chunks, and a controlled vector lookup returned the expected fixture. Stored records were also mapped and checked by the existing retrieval helper with mock FGA and a mock model callback, including outage behavior. The parse/chunk and store probes remain separate; source versions and FGA mappings remain application-side rather than verified Qdrant payload fields.

Synthetic knowledge continuation: see [the fixture and pipeline notes](synthetic-knowledge.md). Validate the ingestion and candidate pipeline designs only against a disposable local engine/store, verify metadata mapping and ingestion lifecycle, and establish trusted identity, isolated candidate access and deterministic pre-model enforcement before enabling any employee retrieval. Current UI controls remain disabled. Do not modify shared infrastructure or unrelated nodes.

Current scope is Auth0 integration and Relay only; see [decision 10](decisions/0010-development-scope.md) and the [scope audit](scope-audit-2026-11-24.md). Do not modify unrelated connector implementations or further modify shared engine, SDK, authentication or execution infrastructure without explicit RocketRide team approval. Preserve the existing experimental engine work in its separate worktree and do not merge it. Continue independent Auth0/Relay work and document missing public interfaces.

The latest provider implementation and test evidence are in the [worktree report](auth0-worktree-implementation-report.md). Next verify packaged execution in an isolated local engine, obtain a verified My Account token in the host, and validate consent, exchange, account ambiguity and CIBA against an explicitly authorized nonproduction tenant. Do not expose trusted helpers to unrestricted agents.

Latest diagnostic: outside the sandbox the engine starts and accepts a WebSocket, but the synthetic SDK session stalls. Investigate the handshake/task request and use an isolated current node archive; do not overwrite the shared `dist/nodes` archive. The [setup checklist](auth0-live-setup-checklist.md) separates reuse of existing tenant resources from missing callback and host implementation.

Auth0 follow-up: consult [the capability audit](auth0-capability-matrix.md). Continue provider-level Connected Accounts discovery and consent with authenticated user ownership and account selection, verify Auth0 FGA native batch support and response contracts, then verify packaging and node execution. The approval workflow constructor now requires a trusted description callback; callers must derive an accurate, user-understandable description from every material proposal field. No production execution is established. See [progress](PROGRESS.md) for test results and remaining boundaries.

Last updated: 2026-11-24. Current milestone: **Phase 0 infrastructure and Auth0 integration foundation**, with synthetic backend workflows in progress. The Relay frontend scaffold now exists in `apps/relay-ui/`; see the foundation session below. Current branch at this handoff: `feat/RR-3120-tool-auth0`; inspect the current branch and `git status --short` at the start of every new session because the working tree contains uncommitted work and may have changed.

Most recently, a read-only FGA service, trusted Auth0 identity/Vault/CIBA helpers, synthetic authorization/retrieval/Gmail workflows and a SQLite approval workflow were added. Focused mock-oriented tests passed through direct Python; the engine registry saw the FGA descriptor, but packaged runtime execution did not complete. The existing Management API has separate partial live evidence in `nodes/test/tool_auth0/LIVE_TESTING.md`.

An opt-in FGA test script and pipe now exist at `nodes/test/tool_auth0/live_test.py` and `nodes/test/tool_auth0/live-test.pipe`. **No sanitized result for that script is recorded here.** Preserve these files and all existing user changes. Do not inspect or print local secret values from `.env` files. See [PROGRESS.md](PROGRESS.md) for the authoritative status and [TESTING.md](TESTING.md) for test evidence.

## Recommended next task

Establish a protected Auth0-subject-to-RocketRide execution boundary and verify the FGA service in a disposable, current engine. Start by confirming whether a sanitized live FGA result already exists; do not rerun against an unknown target. Inspect the engine task identity in `packages/ai/src/ai/modules/task/task_engine.py`, its account provider and the current Auth0 verifier. Use the existing synthetic workflows as tests rather than rebuilding the architecture investigation.

Acceptance: authenticated requests cannot substitute another subject; direct access to privileged pipeline/model/store paths is restricted; authorization happens before any restricted model input; packaged FGA node discovery, initialization and synthetic allow/deny behavior succeed; an authorization outage fails closed. Record commands, environment and actual exit codes without secrets. If a provider-specific delegation or deployment boundary is unavailable, record the exact missing interface and keep sensitive flows disabled.

## Developer involvement

Provide or identify a disposable nonproduction engine, its supported packaging/deployment path, isolated storage and a test Auth0/FGA setup through approved secret channels. Confirm authorization before any live external write or email. Restore access to the constrained dependency indexes or provide an approved package cache; `googleapiclient` and `psycopg2` were previously missing. No credentials should be pasted into chat. See [SETUP.md](SETUP.md) and [SECURITY.md](SECURITY.md).


## Foundation session handoff (2026-11-24)

The supported SDK scaffold created `apps/relay-ui/` as `local.relay`. It has navigation and disabled chat, not employee authentication. The trusted authorization core in `apps/relay/trusted/authorization.py` needs a protected host to inject the existing `AccessTokenValidator` and `FgaClient`, plus operator-managed subject and resource mappings. Its passing synthetic tests do not establish a deployed boundary. Preserve all existing uncommitted integration work.

Next: obtain the nonsecret Auth0 tenant domain, SPA client ID, API audience, actual shell URL and approved private hosting/deployment topology; never put secrets in chat. Install the pinned workspace dependencies using the approved package cache, build and preview the app. Implement the Auth0 SPA flow and validate the API token at the protected server, configure a trusted identity mapping, restrict the engine and sensitive pipeline access to that service, and test two real employee sessions and direct bypass attempts. Verify all four FGA scenarios and an outage through that actual boundary; document sanitized command/results. See SETUP.md for URL configuration limitations. The user's report of successful read-only FGA engine checks is evidence of a prior run, but its detailed results were not available for review here.


## Native-first investigation handoff (2026-11-24)

Read the [review proposal](native-trusted-execution-proposal.md) and updated Relay agent instructions. It proposes an opt-in engine-owned, route-local verified bearer to read-only FGA operation, with no generic authenticator grant and no task launch in the first slice. The route still requires enforceable protection of alternate engine/task/secret paths in the target deployment. Do not implement substantial shared-engine changes until the developer approves the proposal; do not introduce a standalone server without explicit approval.

Pinned pnpm 10.33.0 could not be fetched due DNS and the Auth0 React SDK is absent locally. Restore approved package access/cache, install with pnpm without overwriting unrelated lockfile work, then implement and test the SPA flow against the actual shell with the configured tenant and dedicated audience. The local engine was not listening on port 5565; no preview or callback URL was verified. Preserve the existing FGA relationships and all other uncommitted work.


## Frontend authentication handoff (2026-11-24)

Registry access and pinned pnpm were restored; Auth0 React SDK 2.30.0 is installed. Relay has popup sign-in, logout, session/profile UI and nonsecret shell settings. FGA and chat are intentionally disabled pending approval and implementation of the native trust boundary. A RocketRide engine was already listening on 5565; an App Builder preview was started on localhost:3701. Browser inspection stopped at the shell's API-key sign-in. Follow SETUP.md for the generated Auth0 allowlist values and enter the tenant domain, SPA client ID and API audience provided by the user into shell settings. Then test a real employee login, reload/session restoration, popup failures and logout. Do not treat client-side auth as server identity.

The shell processes generic OAuth codes before Relay mounts, so the implementation uses popup login; an ordinary Auth0 full-page redirect to the shell is not a verified callback. Verify popup and logout behavior on the actual browser and tenant, including popup blockers and third-party cookie restrictions. The pnpm install updated the already-modified lockfile and recalculated some peer resolutions; review its changes without discarding prior user work.


## Local settings handoff (2026-11-24)

Relay's setup screen now opens the RocketRide native settings overlay at the Relay authentication section. On the existing localhost:3701 browser preview, the supplied nonsecret domain, client ID and API audience were saved; Sign in appeared and survived reload. The local preview settings are per-user; they are deliberately honored only in development builds on a loopback `rrdev=1` preview. A production build does not accept those overrides and remains unavailable until an administrator-controlled production configuration mechanism is designed and verified. Do not mistake the browser session for trusted server identity.

The local Auth0 popup itself was not opened or verified in this session. The native authorization boundary remains under review, and FGA and chat remain disabled. Build/typecheck and source packaging verification passed.


## Browser/Auth0 diagnosis handoff (2026-11-24)

The embedded Relay preview connected and reproduced Auth0 SDK `invalid_request`, classified without exposing provider text as `client_not_authorized_for_configured_api`. The user was asked to authorize the Relay SPA for user-delegated access under the configured Relay API's Application Access policy and retry. The tenant has not yet been changed or verified by this session. Auth0 popup login, session and logout remain unverified; FGA remains disabled.

The preview proxy points to the local engine and tunnels WebSockets. Its listener was IPv6-only (`::1:3701`); unauthenticated WebSocket upgrades passed via `localhost` and `[::1]`, while `127.0.0.1:3701` was refused. This could affect a browser that selects IPv4 but does not establish the cause of the reported timeout. The existing Firefox window contained an unrelated private page and automatic approval review rejected its screenshot; a managed Chrome browser was unavailable. Ask the user to open Relay in a separate Firefox window, then compare its actual URL, shell session and WebSocket behavior without exposing credentials. No listener or engine settings were changed.


The user's screenshot now shows Relay API user-delegated access granted (0/0 permissions defined). A subsequent embedded preview retry reached the Auth0 login page; complete the employee sign-in personally and verify the resulting session. This is not an FGA or trusted-boundary test. The regular-browser timeout remains unresolved.

The user subsequently completed Auth0 login, and the embedded preview displayed Relay navigation and disabled chat. This verifies only the browser session; the native trust boundary, FGA enforcement and regular-browser timeout still need verification.

The user reported the regular Firefox preview still times out and loads slowly. The available Firefox window had the same ID as the window whose screenshot automatic approval review rejected because it contained unrelated private content. Obtain a separate Relay-only browser window or a sanitized Relay-only screenshot before inspecting that browser; do not claim the timeout cause is established.


Intermittent Firefox follow-up: the user showed the RocketRide shell Session expired dialog and reports the local-key sign-in sometimes times out but sometimes succeeds. Current shell source can reclassify a stored-token network failure as session expiry after `/version` responds, so do not treat the dialog as proof of invalid credentials. Anonymous WebSocket and public SDK probes passed through both preview and engine with subsecond attach/response in the latest stage-timed samples; no authenticated or Firefox-specific failure was captured. Firefox Computer Use stopped because URL policy enforcement is not supported for that Windows browser. Collect sanitized Firefox Network/Console evidence during an actual failure; never request or record tokens or API keys.


## Authentication checklist handoff — 2026-11-24

The local embedded preview showed manager and intern profiles correctly after explicit logout and account switching. After manager refresh, however, Relay returned to Sign in, so session persistence failed. Manager logout hid the client-side Account/Chat views. Visible intern profile contained no manager profile, but no manager data existed to establish comprehensive session or storage isolation; protected server routes and direct API bypass have not been tested. Keep FGA/chat disabled. Investigate Auth0 session restoration before repeating the complete checklist.


## Session hardening handoff — 2026-11-24

Relay's SDK remains memory-backed. Provider initialization now attempts the SDK's silent restoration explicitly, surfaces a sanitized reason, and fails back to interactive sign-in. Live refresh still returns `consent_required` in the localhost preview; the user says Allow Skipping User Consent is already enabled on Relay API. Do not claim refresh persistence. Investigate first-party app classification, localhost non-verifiable callback behavior and browser cookie policy with the Auth0 administrator. A same-site HTTPS custom-domain test or native trusted server session may be needed; the current validator accepts Auth0-managed domains only, and no standalone backend is authorized. Rotating refresh tokens held only in memory disappear on reload; enabling rotation alone is not a persistence fix. Do not write tokens into browser localStorage.

Popup sign-in now requests `prompt=login`. Browser test verified a manager session, an intern login in another tab, and manager-tab invalidation; intern logout returned to sign-in. BroadcastChannel carries only invalidation and clears local SDK state, but tests do not establish behavior for suspended tabs, races, expiration, unseen storage, or future employee requests. FGA and chat remain disabled. Production configuration remains closed pending an admin-controlled source.

Final build and typecheck passed after the channel-availability and pending-popup guards; App Builder source verification and the existing diagnostic unit test passed. The full two-tab login scenario was observed before those last guards and should be repeated afterward. The signed-out screen was observed after the final changes.

## Frontend visual refresh (2026-11-24)

Relay's sign-in, chat, knowledge and account surfaces have a responsive dark and green design. The existing Auth0 session logic remains in place. The composer and document controls remain disabled pending the protected RocketRide boundary; example prompts are illustrative and the loopback synthetic playback remains separate. No live retrieval, FGA check or new authentication capability is claimed. See the current build/test results in PROGRESS.md.

Verification follow-up: the production bundle and existing two offline tests passed; standalone typechecking stalled without diagnostics and was interrupted. Run `node node_modules/typescript/bin/tsc --noEmit` in `apps/relay-ui`, then inspect both layouts and keyboard accessibility in the actual shell. Live chat remains blocked on the reviewed trusted boundary and deployment isolation.
