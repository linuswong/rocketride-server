# Implementation progress

## Live sources in the demo

Organizations now displays the live Slack channel picker and Uploads in
place of the built-in sample catalog. Find and Ask use live providers, and
Chat can use uploaded files without an implicit sample handbook. Saved
answers backed by a retired sample follow the existing unavailable-answer
behavior. The automated permission fixtures opt in to sample evidence.

## Chat tab switching and visible outlines

Leaving Chat for another Relay section or browser tab no longer cancels a
submitted turn. Returning to Chat rechecks older saved answers and keeps
the composer available while that check runs. A newly completed reply is
scrolled into view when Chat is visible. The workspace now applies concrete
border colors from the active RocketRide palette. This repaired a build
transformation that left borders and surfaces with invalid runtime colors.
Sidebar controls use fills for selection and hover and retain a keyboard
focus ring. Chat, Find, and the other workspace panels retain their borders.

Local Gemini requests pin `gemini-3.8-flash`. The previous moving alias
resolved to the same model in a live probe. Relay uses low thinking for
general replies and initial routing, and medium thinking for cited answers
with retrieved evidence. Live Gemini checks covered text, the bounded
workspace search call, and a cited response. See the
[test record](TESTING.md#chat-tab-switching-and-outlines).

## Juniper Quay two-account demo

The local Juniper Quay Logistics organization is connected to the live Slack,
Notion, and Google Drive demo sources. The selected Harbor project material
and the Leadership-only material use separate Relay audiences. In a real
owner session, Find matched all three providers for `18400 contingency
reserve` and Ask cited the private Slack decision. In a separate real employee
session, that query produced zero results in both modes. The same employee
found the shared Harbor rollout plan and got a cited December 8 decision using
their own Google connection.

The demo uses explicitly selected channels, pages, folders, and files. Slack
and Notion are available in the owner session. Google may request approval for
viewer reads and for the checks before Relay releases a result. See the
[demo handoff](HANDOFF.md#juniper-quay-demo) and
[verification record](TESTING.md#juniper-quay-live-permission-check).

## Responsive layout follow-up (2026-11-30)

The 768 px browser review showed an off-center sign-in column and an isolated
end-date field in Find. Two stylesheet changes center the single-column
landing and let the filters use four, two, or one column based on form width.
The local Chromium fixture passed at 1440, 768, 390, and 320 px with synthetic
accounts and provider data. The onboarding, Find, sidebar, citation, and
package checks listed below also passed. All 33 frontend tests passed.

```powershell
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-design-qa/taste-check.mjs
apps/relay-ui/node_modules/.bin/esbuild.cmd apps/relay-ui/test/relay-markdown.test.tsx --bundle --platform=node --format=cjs --outfile=apps/relay-ui/node_modules/.cache/relay-markdown-test.cjs
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test apps/relay-ui/test/*.test.mjs apps/relay-ui/node_modules/.cache/relay-markdown-test.cjs
```

## Interface refresh (2026-11-30)

Relay's landing, onboarding, Chat, Find, Sources, Organizations, and Account
now share a visual system with shell-aware light and dark workspace colors.
New Chat has editable example prompts and groups search scope with the
composer. Find gives the answer evidence and search results distinct panels.
The compact sidebar keeps keyboard focus inside
while open and returns it to the opening button when closed. Long saved-chat
titles and profile names truncate inside the sidebar, while account and
organization details wrap on narrow screens.

The production frontend build, the source package check, the docs build and
export check, and 33 frontend unit tests passed. Chromium fixture coverage
included sign-in and invite screens, saved-chat actions, original citation
links, Find filters, provider states, and the refreshed screens at desktop
and phone widths. The design fixture also checked reduced motion, the shell
palette switch, long names, prompt editing, and mobile drawer focus and
resize behavior. Fixtures used synthetic identities and provider responses.

```powershell
npm --prefix apps/relay-ui run build
node apps/relay-ui/node_modules/rocketride/dist/cli/packages/client-typescript/src/cli/rocketride.js app verify ./apps/relay-ui
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test apps/relay-ui/test/*.test.mjs
node --test apps/relay-ui/node_modules/.cache/relay-markdown-test.cjs
node build/relay-sidebar-smoke.cjs
node build/relay-chat-original-links-smoke.cjs
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-find-qa-M39pp1/check.mjs
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-onboarding-qa/check.mjs
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-design-qa/check.mjs
node scripts/build.js docs:check
node scripts/build.js docs:build
```

The Markdown npm wrapper built its test bundle, then Node 22 on Windows
could not resolve the wrapper's relative path under `node_modules`. Running
the generated bundle directly from the repository root passed both tests.
The onboarding fixture needed to wait for enabled controls after session
restoration. It passed after that adjustment.
The obsolete `build/relay-saved-chat-ui-smoke.cjs` fixture stopped during
module loading. The current sidebar fixture exercised saved-chat create,
reopen, rename, delete, and navigation. Physical-device checks and fresh live
authentication and provider verification for this refresh remain open.

## Live Find and Ask verification (2026-11-30)

The signed-in local organization preview reached Find, but Search displayed
an Auth0 verification error. The HTTPS listener was still running a version
from before the Find and Ask routes. A preflight on an ephemeral loopback
port opened the same approved test state and decrypted the existing Notion
grant. Restarting only the listener on port 3702 with the current code and
the same state and operator flags resolved the error in the existing browser
session.

- Find returned the approved **Rule Changes** Drive document and **Relay
  Notion Pilot Test** page from the actual providers, with original URLs on
  their expected domains.
- Slack Chat retrieved the exact approved test marker from `#mechanical`.
  Reopening the citation rechecked access and showed the original Slack link.
- The running local app used three explicitly selected fictional sources in
  the onboarding QA organization. Ask paired the older Pine rehearsal
  decision with plan evidence. Source, type, and date filters returned just
  the September 2025 decision. Switching to the separate test organization
  cleared the result, and repeating the query there returned no matches.
- Ask initially selected the runbook even though the decision explicitly
  named the launch schedule. A regression test reproduced the selection.
  Ask now prefers an exact title reference to a qualifying plan. After the
  next listener restart, the same live query showed the named schedule.
  The signed-in preview and Find also reopened after a browser reload.

With `build/relay-slack-deps` prepended to the `PYTHONPATH` below, the full
Relay suite passed 206 tests. The optional packaged upload test skipped
because no disposable engine runtime was selected. Ruff passed on the Ask
implementation and regression test.

The existing member session was used throughout. Fresh sign-in and local
invite redemption with a second approved Auth0 account still need a separate
session. A Slack Real-time Search connection was not configured on this
listener, so the historical query used fictional data.

## Find and Ask on localhost (2026-11-30)

Find and Ask now share a signed localhost lookup across selected Slack, Drive,
and Notion sources. Find ranks and filters current results. Ask points to a
matching decision and plan when the evidence supports them and calls out
different explicit dates. Both paths keep provider evidence in memory for the
current request and stay separate from saved chats. Chat offers the original
Drive or Notion link after an authorized citation reopen. Auto chat with an empty workspace
search returns a no-evidence answer.

The nested Drive test identified that Token Vault refuses tuples in delegated
results. Relay now passes the checked folder path as a JSON array and reruns
the ancestry check before releasing a hit. The historical Slack path and the
Notion date filter passed provider fixtures. The listener now uses the same
optional Auth0 settings as App Builder and rejects incomplete or confused
audiences. A disposable HTTPS startup verified the configured issuer and
audience with synthetic identities. The live provider paths remain unverified.

The complete Relay backend suite passed 205 tests. One optional packaged
engine upload test skipped because no disposable runtime was selected. The
frontend build, source pack, 31 unit tests, and local browser fixtures passed.
The live localhost check reached the running engine but its workspace key was
rejected. See the [handoff](HANDOFF.md#find-and-ask-on-localhost) for the next
live check.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -B -m pytest apps/relay/tests --noconftest -p no:cacheprovider -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short -q
npm --prefix apps/relay-ui run build
node apps/relay-ui/node_modules/rocketride/dist/cli/packages/client-typescript/src/cli/rocketride.js app verify ./apps/relay-ui
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test apps/relay-ui/test/*.test.mjs
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-find-qa-M39pp1/check.mjs
node build/relay-chat-original-links-smoke.cjs
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-onboarding-qa/check.mjs
```

The browser checks used simulated identities and source results. Fresh Auth0
sign-in, provider approval, historical relevance in a live Slack workspace,
and pilot usage are still open.

`node scripts/build.js docs:check` passed. The first
`node scripts/build.js docs:build` found a broken link from the Auth0 node
page to its nested FGA README. The node README now links to its own FGA
section. The node README validator and full docs rebuild passed. The root
docs check refreshed the workspace lockfile during dependency setup. The
prior lockfile content was recovered and restored. This Relay change adds
no package dependencies.

## Local preview verification (2026-11-30)

The next Relay milestone is the free localhost preview. A protected shared
deployment becomes relevant when Relay moves beyond the local machine.

With Windows loopback access, the local backend suite passed 186 tests. It
covered the HTTPS organization listener, invitations, organization isolation,
saved chat persistence, and source access revocation. One optional upload
test skipped because no disposable packaged engine runtime was selected.
All 26 frontend unit tests passed. The headless Chrome fixture passed with
simulated Auth0 and membership responses. It tested sign-up and logout,
organization creation, invitation
reload and expiration, and recovery from signing in with the wrong account.
Live sign-in and invitation acceptance with two approved Auth0 test accounts
remain open.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -B -m pytest apps/relay/tests --noconftest -p no:cacheprovider -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short -q
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test apps/relay-ui/test/*.test.mjs
node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-onboarding-qa/check.mjs
```

## Protected pilot deployment verification (2026-11-30)

The current App Builder package passed the offline precheck. It would package
44 files (230,696 bytes). The `local.relay` ID still needs the staging
organization's developer namespace. A local production build generated
`remoteEntry.js` and retained the disabled sign-in screen. The Auth0 config,
`/relay/connections` proxy and invite entry are wired for loopback development.

The workspace's development and deployment targets both point to loopback.
No listener was running on ports 3701, 3702 or 5565 at the time of the check.
The stock engine has no registered Relay operation. The OSS account provider
uses a single local administrator identity, and a team app publish controls
bundle visibility. It does not establish a private service principal or
app-private storage. The [protected deployment decision](HANDOFF.md#protected-deployment-decision)
still needs a RocketRide-approved staging target and supported service boundary.

Verification from the repository root:

```powershell
node apps/relay-ui/node_modules/rocketride/dist/cli/packages/client-typescript/src/cli/rocketride.js app verify ./apps/relay-ui
npm --prefix apps/relay-ui run typecheck
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -B -m pytest apps/relay/tests/test_authorization.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator_callback.py nodes/test/tool_auth0/test_trusted_primitives.py --noconftest -p no:cacheprovider -p pytest_timeout --timeout=25 -q
```

The first Python attempt without the HTTPS callback tests timed out opening an
asyncio loopback socket in the Windows sandbox. The full command above with
loopback access passed all 53 synthetic tests, including two HTTPS listener
tests, with one existing pytest `asyncio_mode` warning. The offline pack
check and type-check passed. The production check loaded the App Builder
config with `loadConfig({ envMode: 'production' })`, used
`createRsbuild` with a temporary `output.distPath.root`, and checked the
generated JavaScript for the disabled sign-in message. No remote deployment
or live identity and storage isolation tests ran.

## Landing and onboarding (2026-11-29)

Relay now presents its product and two entry actions in the signed-out view.
Create an organization opens Auth0 sign-up and then the organization name
form. Returning members, new owners, and people who accept an invite enter
Chat with the intended organization selected. The new local invite entry
preserves the code through a reload and clears it after acceptance.

The UI build, browser fixture, and membership tests passed. A fresh browser
on the running OSS preview still encountered the shell's API key screen.
Live sign-up and invitation acceptance through the RocketRide shell remain
open, along with the public catalog entry, production Auth0 configuration,
and protected organization deployment. See [verification](TESTING.md#landing-and-onboarding-2026-11-29).

## Workspace sidebar (2026-11-29)

The sidebar now lists saved chats for the selected organization alongside the
workspace navigation. Selecting a saved chat from Sources, Organizations, or
Account opens Chat. New chat starts a blank composer and saves the conversation
when the user sends the first message. Narrow layouts use a drawer with
keyboard dismissal and focus return. The workspace keeps visited screens
mounted. The sidebar now loads saved chat titles on workspace startup,
including when the initial screen is Organizations, and reloads the list
when the selected organization changes. Relay fetches conversation content
when Chat opens. See [sidebar verification](TESTING.md#workspace-sidebar-2026-11-29).

## Markdown answers (2026-11-29)

Both Relay chat views render model answers as Markdown, including nested lists,
headings, emphasis, tables and code. Raw HTML is skipped and remote images are
not loaded. Copying retains the original answer and source controls are unchanged.
This adds Relay UI dependencies on react-markdown and remark-gfm, plus esbuild
for the renderer test; no shared package or lockfile was changed.

Verification: `npm --prefix apps/relay-ui run build` passed (including TypeScript).
The renderer tests passed (2 tests) when bundled with esbuild 0.25.12 from the
existing checkout; `node --experimental-strip-types --test apps/relay-ui/test/organization-chat.test.mjs`
passed (10 tests, with Node's module-type warning). Dependencies were linked from
the existing checkout because the new worktree's offline npm cache was missing
react-markdown. No browser or live source verification was performed.


## Saved chats in the organization preview (2026-11-29)

Relay saves chats and completed turns in the preview membership database.
A new authenticated session lists the same account's chats in the selected
organization. The UI can create, reopen, rename, and delete chats and load
earlier turns. The server captures the sources used to generate answers,
including uncited model inputs, and withholds turns whose current access
cannot be established. Drive and Notion revalidate persisted references
without relying on the old issued-citation cache. Slack can look up a saved
message outside its recent history window.

A persistent preview state directory keeps this data through listener
restarts. Cross-device production use still requires a shared protected
RocketRide host and an isolated persistent database. The localhost listener
is restricted to the development machine. See [verification](TESTING.md#saved-chats-in-the-organization-preview-2026-11-29)
and [first-release deployment requirements](ROADMAP.md#first-release-checklist).

## Automatic chat search (2026-11-28)

Auto now sends the question to the trusted local preview operation. It can
answer directly, search the enabled sources, or widen a thin search. Relay
checks each lookup against the current scope and rechecks evidence before
using it. The focused Python suite and Relay UI build passed. In an isolated
signed-in browser run with synthetic work and live Gemini, the work question
returned a task with an openable citation and the general backlog question
made no search calls. [Verification record](TESTING.md#automatic-chat-search)

## Signed-in workspace screen cache (2026-11-28)

The local development checkout includes the workspace screen cache. Relay
opens each screen on first visit and retains its state for the signed-in tab.
Chat, Organizations, and Account share the organization directory. Automatic
membership checks preserve cached layouts and protected answers still require
fresh access checks. The existing provider verification selects the providers
actually present in each conversation.
[Verification record](TESTING.md#signed-in-workspace-screen-cache)

## Background Slack reads restored in the local preview

The operator reconnected Slack after the live disconnect check. The listener
enrolled the unique offline grant using the opt-in connection-level Slack
read path. A live engineering search and a citation check passed without
My Account lookup or an extra prompt. Slack remained Connected in a new tab.
The pilot sources were unavailable from the other organization. Repeat the
checks after Slack provider token expiry and with live channel permission
loss before widening access.
[Verification](TESTING.md#background-slack-reads-after-reconnect)

## Live Slack disconnect acceptance

The authorized loopback disconnect established that Auth0 had an offline
Slack grant and identified the designated workspace and member before
disconnecting it. Auth0 removed the link. A connection-level exchange using
only the same Relay session was then rejected. Relaunching Slack connection
reached the operator's Auth0 approval prompt. Reconnect, post-reconnect live
search, and provider token expiry were the remaining checks at that stage.
[Live test record](TESTING.md#live-slack-disconnect-and-token-vault-denial)

## Slack single-account exchange probe

The Auth0 dashboard confirmed Slack is dedicated to Connected Accounts for
Token Vault and is enabled for the Relay SPA and Relay API client. An opt-in,
one-use loopback probe exchanged the normal Relay API token while My Account
verification was paused. Auth0 returned a rotating Slack user token, and
Slack confirmed the expected workspace and member. The configured read
scopes were present. The probe used no account selector and enrolled no link.

Live refresh of the Slack token and removal of a disposable Slack connection
are pending. Regular Slack reads still use the existing verification route.
[Verification](TESTING.md#slack-exchange-without-an-account-selector)

## Exact-account background reads

The local preview has an opt-in server-side path for the designated owner.
An existing My Account link must be unique and have the needed read scopes.
The server verifies the provider identity, tests an exact Token Vault
exchange, and stores the binding. Sources and Chat can then request a fresh
delegated read under the regular Relay session. Current membership, provider
identity, required scopes, FGA, and resource access still gate content.

The upgraded loopback listener started using the existing state and Notion
grant. After approval, a legacy diagnostics wrapper rejected the exact
exchange options before making a request. Fixed the wrapper and added
regressions for both providers. The existing approval then enrolled Drive.
After browser source verification became unavailable, a fresh tab kept Drive
Connected and Chat returned live citations and reopened a Drive excerpt
without a My Account lookup or popup.

Slack verified the expected workspace and member with the existing linked
grant. Auth0 returned `federated_connection_refresh_token_not_found` on the
exact exchange, so Relay did not enroll Slack for background reads. The
legacy Slack link is still available through explicit verification. Confirm
the Slack grant's offline access and exact selector before changing app
credentials or testing a renewed Slack grant.
[Handoff](HANDOFF.md#exact-account-background-reads-in-the-local-preview)

## Slack and Drive after session restoration

The operator reported persistent Relay sign-in working after enabling offline
access. The Codex browser opened the signed-in organization preview, and a
reload restored the workspace. Slack and Drive still needed a separate My
Account verification. The browser reached Auth0 via the existing Google
account. One attempt timed out, and a retry reached the consent screen,
which the operator then approved. Slack and Drive both returned cited
answers, and both citation access rechecks passed live. Sources recovered all
three providers on page reload without a second interactive prompt while
the My Account grant was current. Silent renewal after expiry remains open.

Sources now remembers the last confirmed linked state for the same signed-in
test identity. A paused check displays **Previously linked** after a prior
successful check. A confirmed unlink clears that state. The display hint
never authorizes a read. The explicit verification popup now has three
minutes for completion. A timeout keeps the verification action available
in Sources and Chat. [Verification record](TESTING.md#provider-verification-after-session-restoration)

## Session renewal readiness (2026-11-27)

The loopback sign-in and Account screens now open Relay settings. Switching
accounts or signing out invalidates the saved session even in memory-only
mode. Turning off persistence clears existing saved tokens and prevents
older tabs from writing them back. In the opt-in My Account renewal mode,
Relay surfaces a missing read scope directly so a consent fallback cannot
hide a failed refresh.

The acceptance gate is one valid sign-in through a browser restart and a
fresh Slack and Drive search after the original access token expires. The
tenant's rotation, offline access, and read-only My Account policy still
need confirmation by its owner. The production plan requires a private
RocketRide host with server-held grants and a single browser session.
[Acceptance gate](TESTING.md#session-renewal-acceptance-gate)
[Production session design](ARCHITECTURE.md#session-and-connection-renewal)

## Live provider follow-up (2026-11-27)

After the operator completed Auth0 consent, Slack, Drive, and Notion all showed
Connected. A repeat check used the existing browser session without a popup.
Drive returned two citations from the approved document and reopened a cited
excerpt. Slack's documented engineering-channel and task queries produced
citations and next steps. Reopening the Slack link exposed a bug in the local
listener's delegation boundary.

The Slack history adapter returned a Python set through Token Vault, which
accepts JSON values only. It now returns string pairs as lists inside Token
Vault and restores the set before comparing current evidence. The same
authorization, version checks, and fail-closed behavior apply. All 33 focused
fixture tests passed. The local listener restarted with the same protected
Notion grant and local databases. Notion returned another live citation after
restart. Slack citation recheck after the fix still needs a fresh My Account
read token. A separate fresh browser tab still reached localhost consent.
[Updated acceptance record](TESTING.md#live-provider-follow-up)

## Live polish acceptance (2026-11-27)

The live All sources test returned a cited Notion answer while Slack and
Drive needed Auth0 verification. Relay listed both skipped sources and
reopened the Notion excerpt. A second organization under the same account
could not retrieve the pilot page. Account showed the Owner role in both
organizations.

A fictional upload indexed through Organizations. Upload-only Chat returned
the marker and reopened its citation. After removal, the retained answer and
citation were withheld and a new upload-only search returned no evidence.
Auto also kept an ambiguous draft request on its question card and returned a
source-free answer when General answer was selected.

The routine Auth0 sign-in reused the same Google account. Automatic browser
review rejected accepting the separate Auth0 **Authorize App** prompt because
it did not display the requested scope. Slack and Drive live renewal, the
tenant's browser-reopen configuration, and a second live role remain open.
[Browser coverage](TESTING.md#live-polish-acceptance)

## Reuse Auth0 source access (2026-11-27)

Sources and Chat now try the existing read grant and silent renewal first,
including when the user requests verification. Explicit verification reuses
Auth0 SSO and asks for a fresh login only when Auth0 reports that recent
authentication or MFA is required. Sources silently rechecks a paused status
when reopened. The optional My Account renewal policy can use the SDK memory
cache without opting into persistent browser storage.

In the signed-in browser, Notion reported Connected. An All sources query
showed the Notion search indicator after Drive and Slack could not acquire a
My Account token. A dev reload interrupted that run before the final answer.
The rebuilt preview reached the localhost **Authorize Relay** prompt. Live
Slack and Drive renewal still depends on the tenant's approved My Account
policy and its assurance requirements. [Test record](TESTING.md#reuse-of-auth0-source-access)

## Polish acceptance follow-up (2026-11-27)

Sources and Chat now distinguish an Auth0 verification requirement from a
temporary provider check failure. Chat keeps the question ready to retry and
continues an All sources search with the remaining providers. The fallback for
older listeners also reports the preview sources as skipped if their search
fails. Auto answers general questions about provider products directly and
recognizes team decisions and explicit requests to search company sources.

All 17 frontend tests and 100 focused Python tests passed. The frontend build,
App Builder verification, and documentation export check passed. The existing
engine and Relay listener were reachable on ports 5565 and 3702. A restart
attempt rejected the workspace CLI credential. A local IPv4 bridge and a fresh
browser tab reached the existing IPv6 preview on port 3701 using the browser's
own RocketRide session. Live acceptance paused at the required interactive
Auth0 confirmation.

[Regression details](TESTING.md#polish-acceptance-follow-up)
[Preview recovery and remaining acceptance](HANDOFF.md#resume-polish-acceptance)

## General answers activated locally (2026-11-27)

The previous listener lacked model wiring for general questions. Relay now
uses its existing Gemini integration to answer the submitted prompt on
loopback without retrieving organization data. Membership is checked before
and after generation. Failed generation returns a retryable response and
keeps the draft. The private RocketRide task remains the release path.

The operator approved a listener restart. Relay reused the existing
databases and prepared a Windows DPAPI-protected key for the next Notion
link. A real rewrite returned in the open Chat after restart. The Notion
connection needs one-time consent, and live refresh remains unverified.

[Test evidence](TESTING.md#general-answers-after-local-restart)

## Chat and Drive recovery (2026-11-27)

The running preview used a listener from before the new Chat routes. A
plain `hello` hit its unknown-operation response. The UI now reads the
listener's capabilities, replies to greetings locally, and uses the
existing scoped organization search for **All sources** on older listeners.
General model answers show an explicit message when no model task is wired.

Drive's status check hit Auth0 My Account HTTP 429. A later check showed
Drive connected, and the browser retrieved the approved Drive document and
reopened a cited excerpt. The updated listener checks Slack and Drive from
one same-user My Account response and reports rate limiting separately.
The currently running listener has not loaded that change.

## Relay preview polish (2026-11-27)

- Refreshed sign-in, Account, Organizations, Sources, and Chat with Relay's
  charcoal, green, and white palette. Account reads the verified member's
  organization names and roles from the existing membership endpoint. The
  organization admin controls continue to use the current role and projects.
- Sources checks links after sign-in. Ordinary checks use silent Auth0 token
  acquisition. The explicit verification and link actions open popups.
  Temporary failures retain the last known linked state for that signed-in
  tab. Drive errors distinguish My Account acquisition, account lookup and
  scope, Token Vault exchange, Relay authorization, MCP connection, and file read.
- The opt-in Auth0 cache isolates browser sessions by tenant, client, audience,
  and generation. Other tabs discard stale session state after a switch or
  logout. Interactive Connected Accounts create scope stays in memory. The
  pilot still needs the test tenant's refresh settings verified.
- Notion can renew the pinned MCP grant and store an encrypted refresh token
  using the preview listener's protected operator key. The fixture covers
  restart, rotation, temporary outage, and a revoked grant. Notion's public
  MCP discovery advertises refresh tokens. The live callback has yet to prove
  it issues one for this registration.
- Chat Auto routes company questions, explicit source requests, and general
  requests before retrieval. Ambiguous prompts get a choice card. All sources
  retains cited answers from successful requests and lists skipped sources.
  Upload-only and general-answer routes are separate. Slack citations now
  recheck delegated access before exposing the link. The existing model
  selection is unchanged. The general-answer route needs an existing private
  model task on the local engine.

The Codex browser showed the pilot's two live owner memberships, background
source states, keyboard-driven clarification, retained Drive retry, and a
390-pixel composer without horizontal overflow. The current failure for
Drive reproduced at Auth0 My Account verification, before delegation.
The approved folder read and citation reopen in the earlier run stand
as historical evidence. Current provider renewal, Drive reread, a second live
identity, and session persistence through browser reopen remain open.

[Browser and fixture details](TESTING.md#relay-polish-preview-acceptance)
[Pilot setup and remaining owners](HANDOFF.md#relay-polish-preview)

## Private Notion page pilot

Created **Relay Notion Pilot Test** in the private area of **Relay Local
Test** and saved a synthetic verification code. The loopback listener now
has an owner-only Notion Chat route for the exact approved page. It binds the
verified Relay member, Notion workspace and person, and checks FGA and
current page access before releasing citation content. The listener started
with the existing Drive and Slack setup. The first attempt to reconnect was
blocked by browser approval review because the provider consent also allows
workspace member information and actions as the connected user. The owner
approved reconnecting. The first authenticated Chat request returned no
evidence. Relay now accepts native `app.notion.com` page references and
legacy HTTP references from the authenticated Notion MCP response and emits
canonical HTTPS citations. The live retry returned the exact code and
handoff time, and reopened the citation after an access check. The same
owner saw no live Notion content in the second organization.

## Local pilot smoke retest

Notion's live connection check passed after reconnection. In the signed-in
browser, the same owner got a fresh **Rule Changes** Drive answer and opened
its citation in **Relay QA Pine**. The same question in **test1** showed that
live Drive search was unavailable. Returning to **Relay QA Pine** rechecked
access and restored the cited answer. The Notion and membership regression
run passed 37 tests. Live Notion retrieval from Chat and a second signed-in
user remain pending.

## Approved-folder Drive pilot (2026-11-26)

- The linked Google account opened **Relay Test**, the user-approved folder.
  Local organization Chat now retrieves from this single folder for the
  designated owner. The listener binds both Auth0 tokens, checks current
  membership and FGA, and delegates to Google's read-only MCP tool set.
- The browser returned a live answer with numbered **Google Drive · Rule
  Changes** citations. The first citation reopen hit a My Account HTTP 429.
  Drive now checks the current linked account once per delegated read, and
  history checks each cited file version once. Failed live citation checks
  withhold affected turns while preserving the remaining conversation.
- After the fix, the live citation opened an excerpt. Temporarily clearing
  the approved folder hid the excerpt and the affected answer. Restoring the
  approval produced fresh live citations. This exercised Relay's local
  folder approval. Actual Google-side sharing revocation is still untested.

## Local Drive Chat acceptance (2026-11-26)

Asked organization Chat for the verification code in the synthetic **Relay
Integration Test** Drive document. The current preview searched samples and
uploads, then fell back to live Slack and returned the Slack marker with
Slack citations. Fixed explicit Drive requests to show that live Drive
search is unavailable in this preview and confirmed the corrected chat turn
in the signed-in browser. Nine frontend tests, typechecking, Rsbuild and
App Builder packaging passed.

Enabled the separate Google Drive MCP service in `rrTest` and verified its
dashboard status. The linked pilot Google account got **You need access**
when opening the exact Drive fixture in Google Docs. The protected
`DriveKnowledge` adapter still needs to be wired into organization Chat with
the member's account token and approved sources. Drive acceptance requires a
fixture the pilot account can read. The preview listener was kept running.

## Local Google Drive account setup (2026-11-26)

Local pilot account linking passed. Sources displayed **Connected** for
Google Drive, Slack, and Notion. The listener recorded HTTP 201 for Auth0
Connected Accounts initiation and completion, followed by HTTP 200 with a
valid accounts response. Drive retrieval from organization Chat remains
unverified. The existing listener was kept running.

The signed-in browser showed Slack and Notion **Connected** while Google
Drive showed **Status unavailable** after **Check connections**. The
running listener recorded Auth0 My Account HTTP 200 for Slack and HTTP
400 for Google. Auth0's Google social connection is assigned to the Relay
SPA, uses Auth0 development keys, has **Authentication** as its only
purpose, and has **Drive.ReadOnly** unchecked. Live Drive linking is blocked
on an approved Google OAuth web client and the tenant owner configuring
Connected Accounts and the read-only scope. The listener was left running
to preserve the verified Notion link.

Found the test Google Cloud project and
enabled its Google Drive API. The owner completed the OAuth consent screen.
Verified External/Testing status and saved `drive.readonly` as the only
declared scope. The test user list is empty. The prepared web client uses
the Auth0 callback and has the AI agent option selected for Drive MCP.
Browser approval review initially rejected submitting the form. The owner
then explicitly authorized agent-enabled client creation and Google confirmed
it. The handoff is for manual credential transfer to Auth0 and adding the
designated Google test user. Drive linking is still unverified.

On the next retry, the Auth0 dashboard showed the combined Authentication
and Connected Accounts purpose and **Drive.ReadOnly** enabled. Google Cloud
still had zero test users. The browser signed into Relay, displayed Notion
**Connected**, and opened a new Auth0 login from **Check connections**.
The designated owner must complete My Account verification and add the
Google test user before Google consent can be tested.

Google returned `403 access_denied` for the pilot account while the allowlist
was empty. With the owner's approval, added that account under **Test users**
in `rrTest` and verified the saved row. The OAuth app remains in Testing.
A fresh retry reached Google's unverified-app warning after selecting the
approved account. The owner must review and complete consent to finish
validating the Drive link.

[Google Drive setup](HANDOFF.md#google-drive)
[Live test record](TESTING.md#local-drive-status-after-verification)

## Auth0 verification for connected accounts (2026-11-26)

The existing SSO session was insufficient for Auth0 My Account when checking
Google Drive. **Check connections** now requests a fresh Auth0 login when it
needs a My Account token and retains read-only scope for status checks.
Ordinary Relay sign-in and background checks still use the existing session
when permitted. The signed-in local browser showed Notion **Connected** and
opened a fresh Auth0 login from **Check connections**. Completing the login
and any MFA challenge is required before verifying Google Drive status.

## Local Auth0 and provider connections (2026-11-26)

- Restored the public Auth0 settings in the Codex browser. The ordinary
  sign-in popup reused the existing account and displayed **Authorize Relay**.
  Auth0's localhost confirmation still requires interaction. Relay keeps
  tokens in memory and has an explicit **Use another account** control.
- Restarted the verified localhost listener with `--link-drive`, its
  existing Slack pilot, and the existing SQLite directory. It bound port
  3702 and rejected a credential-free request. The Google link still needs
  the test member's live consent.
- Implemented optional Notion OAuth linking in Sources, including the
  loopback callback, PKCE and verified workspace/person checks. Created
  **Relay Local Test**, saved its workspace ID in the ignored state directory,
  and restarted the listener with Notion enabled. The callback returned
  HTTP 200 and an anonymous status request returned HTTP 401. The signed-in
  Codex browser showed **Connect Notion** and reached Notion's live consent
  screen with **Relay Local Test** selected. Provider consent and token
  exchange are pending. Drive and Notion linking do not enable live
  organization Chat by themselves.
- All 142 Relay tests, including the packaged disposable engine, passed.
  Frontend typechecking, seven tests, Rsbuild, App Builder packaging and
  the direct docs export check passed.

[Local setup](HANDOFF.md#local-sign-in-and-source-connections)
[Connector test record](TESTING.md#local-auth0-and-connector-checks)

## Source selection and retained answer checks (2026-11-25)

- Organization Chat rechecks saved source references when users return to
  Chat, switch organizations, or bring the browser tab back into view. A
  denied turn keeps the user's question and loses its answer, citations,
  and copy control. A temporary verification failure hides the affected
  answer until the next check. The preview retains the latest ten turns per
  organization and keeps composer drafts in the signed-in tab.
- The opt-in Slack picker uses the designated owner's current delegated
  Slack workspace. An owner or admin can select a visible channel, assign
  Everyone or a project, and update or remove the selection. Slack search
  and history apply current Relay selection and project access, FGA, and
  delegated Slack access. Reopening checks the cited message version among
  recent provider results. Stored FGA grant synchronization is still a
  production dependency.
- Drive now has trusted admin methods for folder discovery and selection.
  Notion can verify and save a native page link as the current admin and
  reopen a citation under a member's current page grant. These methods
  have fixture coverage and need a protected host for live setup.
- All 140 Relay tests passed, including the disposable RocketRide engine.
  The frontend passed seven tests, TypeScript, build, and App Builder
  packaging. The in-app browser opened the actual Relay sign-in screen and
  reported `consent_required` on silent restoration. The new features were
  exercised with fixtures, and signed-in browser acceptance is still open.

The next available live check requires the configured listener restart and
an interactive sign-in with the designated test accounts. Production still
requires the protected RocketRide host, approved provider setup, and email
delivery. See [pilot steps](HANDOFF.md#continue-the-local-pilot) and
[test evidence](TESTING.md#retained-chat-and-source-setup-regression).

## Release verification and organization controls (2026-11-25)

- The running RocketRide engine and App Builder preview responded on
  localhost. The HTTPS listener returned HTTP 401 with an empty JSON object
  for an organization request without a bearer. The Windows browser tool
  stopped when it could not verify the active Chrome URL. This session has no
  new signed-in browser or live-provider results.
- Owners and admins can list and revoke pending invites. The server enforces
  Admin, Manager, Employee, and Intern access, while keeping the existing
  Employee role value and project assignments on older SQLite files. The
  preview can change a sample source's audience in place. A former audience
  loses access to the excerpt and to new answers about it.
- Sources reports connection status for Slack and optionally Google Drive.
  An existing Google link that lacks Drive consent can ask for read-only
  access. Notion shows that linking is unavailable in this localhost setup.
  Organization Chat and regular Chat keep a pending question when Relay API
  verification is required and open Auth0 only from the retry button.
- The trusted Drive adapter now reopens a versioned citation under the
  member's current linked account and the selected folder's current Relay and
  FGA grants. Its tests deny the excerpt after access loss, trashing, a folder
  move, a content update, a disconnect, project removal, or a change of
  organization. The preview does not expose live Drive citation excerpts.
- The full Relay suite passed 127 tests with a disposable RocketRide engine.
  That run used signed synthetic users, a temporary HTTPS listener, and
  provider and model fixtures. The frontend typecheck, six tests, build, and
  App Builder packaging check passed. See [the test record](TESTING.md#release-regression-run).

The release remains blocked on RocketRide approval of the protected route,
service-only task and credential access, and private persistent storage. The
remaining live pilot requires approved provider configurations, administrator
pickers and grant synchronization, email delivery, and two signed-in test
users across two organizations. The current browser history rechecks
organization membership on return, but release acceptance still needs fresh
checks for retained source-derived answers. Connected-provider embeddings
remain a separate follow-on after safe synchronization is verified.
[Protected deployment handoff](HANDOFF.md#protected-deployment-decision)

## Chat layout and answer controls (2026-11-25)

The organization preview has a fixed organization and Sources toolbar,
a scrollable conversation, and a separate composer. Answers show a labeled
copy icon with a confirmation state. Citations appear as compact links or
buttons, and suggested next steps have a distinct panel.

The local browser verified a live Slack answer, keyboard-operated copy, a
connected Slack account in Sources, and the retained conversation on return.
[Test record](TESTING.md#chat-layout-and-answer-controls)

## Chat history across workspace navigation (2026-11-25)

Chat stays mounted during workspace navigation. The organization preview
keeps completed turns and composer drafts in memory for each organization in
the current browser tab. Returning to Chat refreshes organization membership
before showing the conversation. A removed organization is dropped from the
session history. Refreshing the browser or signing out clears the history.

The browser preserved two completed answers, their citations, and an unsent
draft after a round trip to Sources. Switching organizations showed the
separate conversation and restored the original one on return.
[Test record](TESTING.md#chat-history-across-workspace-navigation)

## Cited next steps in live Slack Chat (2026-11-25)

Live Slack Chat now condenses relevant messages and shows up to two cited
next steps when it finds pending work. Task questions prioritize missing
deliverables and explicit open work. For work in progress, Relay can suggest
offering to help the person handling it. This preview uses rules on the
authorized messages and suggests follow-ups in Chat.

The browser verified “what’s a task I can do” against live development Slack.
It identified the missing weight table, suggested helping with the alternate
routes, and cited both posts. [Test record](TESTING.md#cited-next-steps-in-live-slack-chat)

## Chat session verification on demand (2026-11-25)

Both Chat previews request their source access token silently when a message
is sent. If Auth0 requires verification, the user can click a button to open
the Auth0 prompt and retry the pending question. The browser verified that
sending a Slack question opened no new tab, the explicit verification retried
that question, and the next Slack question returned a cited answer in place.
[Test record](TESTING.md#chat-session-verification-on-demand)

## Slack organization selection in Chat (2026-11-25)

Chat identifies the organization with live Slack in its picker. A Slack
request from a different organization displays a switch button when the
member can access the configured organization. The member switches explicitly
and sends the preserved draft. The channel search recognizes shorthand such
as “mechanical slack message” and returns recent cited posts from that
channel. The browser verified the full flow from `test1` to `Relay QA Pine`.
[Test record](TESTING.md#slack-organization-selection-in-chat)

## Automatic connection status in Sources (2026-11-25)

Sources now checks the signed-in member's linked accounts when it opens. It
uses the existing read-only My Account scope and same-subject validation.
When Auth0 needs an interactive session check, the member can select
**Check connections**. A failed check shows **Status unavailable**.

The local preview showed **Slack — Connected** after navigation without
opening a popup or asking for Slack consent. TypeScript, the production
frontend build, and all six frontend tests passed.
[Test record](TESTING.md#automatic-connection-status-in-sources)

## Permission-aware Slack Chat in the local preview (2026-11-25)

The authorized test member can ask about channels in the verified Slack
workspace through the regular Chat composer. Relay uses the member's delegated
Slack token to discover channels and read recent history. For each request,
Relay checks organization membership and passes the verified channel
relationship to FGA as a contextual tuple. Slack must also allow the history
read. The preview creates no permanent FGA grants for Chat.

The signed-in browser answered the exact engineering question with a citation
to an engineering design update. The request-local index splits messages
into chunks and ranks them by matching terms. A named channel uses up to 50
recent top-level messages. An unnamed search checks up to six channels. The
preview excludes archived channels, direct messages and externally shared
channels. It has no Slack history sync, thread ingestion, saved Slack
embeddings or production rollout. The protected deployment and admin source
selection remain release work. [Test record](TESTING.md#permission-aware-slack-chat)

## Live Slack in the organization Chat preview (2026-11-25)

The approved `Relay QA Pine` member can ask about `#mechanical` from the
regular Chat composer. The opt-in listener checks the verified Auth0 user,
the selected organization and its current membership before Slack retrieval.
The same Token Vault, FGA and Slack identity checks used by Sources still
apply. The listener checks organization membership again before returning
the answer. It returns the fictional test marker with a live Slack citation
and does not use a model for this check.

The signed-in browser sent the Slack question with Enter and received
`RELAY-MECH-4821` with a real message link. A second organization denied the
live question, and the sample handbook answer still worked in the same
composer. Production Chat and the other live connectors remain release
work. [Test record](TESTING.md#live-slack-in-organization-chat)

## Mechanical Slack acceptance setup (2026-11-25)

The user designated the saved `#mechanical` fixture for the live Slack test.
The initial read-only FGA client check denied access. After user approval,
one `viewer` tuple was added in `relay-dev` for the mapped test identity and
channel. The configured reader verified `can_view` for that identity and a
denial for an unrelated test identity. The local, ignored source map points
only at this fixture. Relay loaded the supplied Token Vault credential and
enabled the marker check. After the user authorized their Google sign-in,
the local mapping moved the single test grant to that verified Auth0
subject. The live check reached connected-account scope validation and
reported missing Slack channel-read permissions. Sources now offers a
separate read-consent flow for the test account. The user completed it, and
Token Vault exchanged the user token. The first read stopped at a stale
Slack member binding. Relay verified the current member in the same approved
workspace and updated the local binding. The next browser check read the
approved Slack channel and returned the fictional `RELAY-MECH-4821` marker
with a message citation. This was the explicit Sources check. Organization
Chat still uses sample data, and the protected employee host and production
channel picker remain open.
[Test record](TESTING.md#mechanical-slack-acceptance-setup)

## Slack linking in the organization preview (2026-11-25)

**Sources** now exposes Slack account linking through the existing Auth0
Connected Accounts flow. Preview Chat continues to use fictional content.
After the user completed authorization, Relay's **Check connections** showed
**Slack — Connected** in the signed-in preview. The Auth0 dashboard confirms
the Slack connection is enabled for Relay.
The FGA development store contains the handbook tuples and still needs an
approved Slack resource mapping before live retrieval. Eight focused tests
passed. [Test record](TESTING.md#slack-account-linking-in-the-organization-preview)

## Preview scrolling and source visibility (2026-11-25)

Relay now scrolls within the RocketRide client area. The Chat composer stays
in view while answers scroll. Chat and Organizations keep the same selected
organization when switching views. The Sources page explains the available
fictional sources and the live connection limit. Chat submits with Enter and
offers sample questions again after an unmatched query.

Browser checks confirmed the scroll fix in the standard and narrow layouts,
the four-source draft, and the selected organization across navigation.
Live provider linking and production chat remain release work.
[Test record](TESTING.md#preview-layout-and-chat)
[First-release checklist](ROADMAP.md#first-release-checklist)

## Signed-in organization preview (2026-11-25)

The local App Builder preview ran against the existing RocketRide engine and
the organization test listener. After interactive Auth0 sign-in, the owner of
a new fictional organization created a project and selected sample Drive,
Slack and Notion sources. Chat returned a draft with all three citations and
the seeded admin upload, and opened the cited Drive excerpt. The project-only
Slack note appeared in Chat after the owner joined the project and became
unavailable after project access was removed.

The preview used fictional source content, a test embedder and simulated FGA.
Silent Auth0 restoration in the embedded localhost browser still returned
`consent_required` before interactive sign-in. The protected employee host,
live provider access, and verified FGA mappings remain release checks.
[Test record](TESTING.md#local-release-verification)

## Organization roles in the local preview (2026-11-25)

The **Members** roster now lets the organization owner promote a member to
Admin or return an admin to Member. Relay checks the acting owner and the
target membership inside the same database transaction. Role changes keep
project assignments. Demotion revokes the admin's unused invitations, and
the redemption path checks the issuer's current authority.

The signed-token test covered owner-only changes, cross-organization denial,
immediate loss of admin access with the same token, and invite revocation
that persists after re-promotion. All 17 Python and five frontend tests
passed. The preview remains the local test path.
[Test record](TESTING.md#local-preview-member-roles)

## Milestone 6 — indexed uploads in the local preview (2026-11-25)

Owners and admins can index fictional UTF-8 text and Markdown files under
**Organizations → Uploads**. Each upload is shared with Everyone or assigned
to a project. The local listener uses the existing `UploadKnowledge` index
with a deterministic test embedder and simulated FGA. Chat combines matched
file excerpts with eligible sample sources and rechecks permissions when a
member opens a citation. The upload index is cleared when the listener stops.

Admins can list uploaded files and remove the current file version. Tests
verified cross-organization and project isolation, invalid file rejection,
and denial of an earlier citation after access revocation or removal. All
26 Python tests, five frontend tests, and the packaged engine test passed. The
protected RocketRide host and live permissions are still required for
employee uploads. [Test record](TESTING.md#milestone-6-preview-uploads)

## Milestone 6 — source management in the local preview (2026-11-25)

Owners and admins can add or remove fictional Drive, Slack, and Notion
sources from **Organizations**. Each selection can be shared with Everyone
or assigned to a project. The fictional readiness note requires an
explicit project. A new organization starts with the shared sample upload.
Chat reads the connected-source selections from the same organization and
project tables used by the trusted source adapters.

Tests verified that ordinary members cannot manage sources, a project from
another organization cannot receive access, and source removal blocks the
next answer and earlier citations. Re-adding the source creates a new
selection. All 16 Python and four frontend tests passed. Live provider
pickers and grants still need the protected
RocketRide deployment. [Test record](TESTING.md#milestone-6-preview-source-management)

## Milestone 6 — combined chat in the local preview (2026-11-25)

The organization preview now includes Chat for signed-in members. The view
lists the member's organizations, shows a copyable sample draft with
numbered citations, and requests each citation excerpt separately. Switching
organizations clears the answer and aborts any pending request. The fixture
uses fictional content from all four sources and a deterministic sample
answer. The organization preview disables the live connector operations.

The HTTPS test exercised a four-source draft, citation access, cross-org
denial, and a project revocation that blocked both the next answer and the
earlier citation. All 15 Python tests and four frontend tests passed. A
React interaction smoke test with simulated responses verified copy,
citation denial, and cancellation of a late response on organization switch.
TypeScript and the Rsbuild production build passed. Live Auth0 browser
acceptance and the production chat route are still pending.
[Test record](TESTING.md#milestone-6-local-organization-chat-preview)

## Milestone 6 — combined organization chat (2026-11-25)

`OrganizationChat` verifies organization membership, then collects evidence
from uploads, Drive, Slack, and Notion. Each adapter contributes up to three
ranked excerpts to one tool-free RocketRide model call. The prompt identifies
each provider and asks for citations and useful next steps or a draft when
the question calls for it. If a source is unavailable before generation,
the response identifies that provider and can cite the remaining evidence.

Relay rechecks all the material sent to the model, including uncited
excerpts. It withholds the answer if a source's access, link, or content
changes during the request. A repeat question starts from fresh retrieval.
The four adapters and individual answer paths share the same generation and
recheck code. [Test record](TESTING.md#milestone-6-combined-organization-chat)

All 84 focused tests passed, along with the packaged engine test and the
24-case citation follow-up. The engine read a native indexed upload and a
synthetic Drive excerpt and passed both to one loopback model request.

This is the trusted chat implementation. The employee chat route, provider
linking and source selection UI, production grants, and live mixed-source
acceptance still depend on the protected RocketRide deployment.
[Native host review](native-trusted-execution-proposal.md)

## Milestone 5 — member-scoped Notion retrieval (2026-11-25)

Owners and admins can register exact Notion pages for Everyone or an
assigned project. The adapter checks Relay membership and FGA, then uses
`notion-get-self` to match the connected workspace and person against the
member's verified grant. It fetches only selected page IDs with
`notion-fetch`, ranks their checked excerpts for generation, and re-reads
the pages used in the answer before returning citations. Provider content
stays in memory for the request. This first pass considers up to four exact
pages and skips truncated responses.
[Notion tool reference](https://developers.notion.com/guides/mcp/tools-search-reference)

All 78 focused tests passed, including 17 Notion cases and the organization
HTTPS fixture. The packaged MCP client ran against simulated Notion responses
with signed synthetic Relay identities. Tests covered workspace and member mismatch,
provider and project revocation, editing, token rotation, relinking, and
cross-organization selection isolation. The same MCP transport also passed
the Drive regression cases. [Test record](TESTING.md#milestone-5-notion-retrieval)

Live validation still needs a protected RocketRide host that owns the Notion
OAuth callback and token refresh. A test workspace must confirm the hosted
MCP page result format and member-level revocation using actual test grants.
The admin page selector, member linking flow, and combined chat route remain
open. [Notion MCP OAuth](https://developers.notion.com/guides/mcp/build-mcp-client)

## Milestone 5 — member-scoped Slack retrieval (2026-11-25)

Owners and admins can register or remove specific Slack channels through
the trusted membership service. Selections apply to Everyone or one project.
The Slack adapter checks Relay membership and FGA, the caller's single
connected Slack account, and the verified workspace and user binding. It
searches approved channels using Slack Real-time Search. Only matches from
those workspace and channel IDs reach the model. Relay repeats the search
for the messages used in the answer and withholds citations if access or
message text has changed. Each turn retrieves fresh evidence.
[Slack Real-time Search](https://docs.slack.dev/apis/web-api/real-time-search-api/)

All 61 focused tests passed, including 18 Slack cases and the organization
HTTPS fixture. The synthetic tests cover edited or deleted messages, denied searches,
revoked project and channel grants, and missing or mismatched connections.
No Slack message content or embeddings are stored. Live testing needs a
Slack app with Real-time Search scopes, verified per-user linking through
Auth0, and approved test channels. The earlier Slack history preview does
not establish those grants. Production still needs the protected RocketRide
host, live FGA grant synchronization, and the Slack selector and linking UI.
[Test record](TESTING.md#milestone-5-slack-retrieval)

## Milestone 4 — member-scoped Drive retrieval (2026-11-25)

Organization owners and admins can register or remove an explicit Drive
folder through the trusted membership service. A selection applies to
Everyone or to one project. Relay checks the current membership and FGA
grant, then searches the folder with the same employee's linked Google
account using Drive MCP. It verifies the parent before reading each file,
uses the checked excerpts to generate citations, and re-reads used files
before returning a cited answer. Each question starts with fresh retrieval.
Relay stores folder selections and their project assignments. Retrieved
content stays in memory for the request. The first pass searches direct
children with bounded text retrieval.
[Drive MCP tools](https://developers.google.com/workspace/drive/api/reference/mcp)

The focused suite passed 42 tests, and the organization HTTPS test passed
separately. The Drive suite used signed synthetic Auth0 tokens,
the packaged MCP client, and simulated Google MCP, FGA, and model responses.
The tests discarded answers when Drive denied a re-read, the file moved or
changed, or Relay revoked the folder or project grant. A follow-up after
revocation could not use the earlier answer's context.
[Test record](TESTING.md#milestone-4-drive-retrieval)

Live validation requires a designated Google Workspace test organization,
an agent-enabled OAuth client connected through Auth0, and access to Drive
MCP file metadata. The protected host, admin folder selector, employee
consent and organization chat routes, and FGA grant synchronization are
still open. Google currently labels `get_file_metadata` as Developer
Preview. Production model and transport handling also need to meet Google's
prompt and response screening and data-handling requirements.
[Drive setup](https://developers.google.com/workspace/drive/api/guides/configure-mcp-server)
[File metadata reference](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/get_file_metadata)
[Workspace AI Tools Addendum](https://workspace.google.com/terms/ai-tools/)

## Milestone 3 — packaged-engine upload and RAG fixture (2026-11-25)

The current upload and RAG adapters ran against a disposable RocketRide
engine. The packaged parser and chunker processed two fictional Markdown
files. The catalog embedding and model nodes used a loopback fixture for
deterministic vectors and answers. The SDK returned a cited answer for the
project member. Both FGA denial and project revocation stopped model calls
for the restricted source. After revocation the direct citation was denied,
and the shared handbook still produced an answer. The final focused suite
passed 30 tests, including the packaged-engine check.

The fixture installed the missing constrained chunker dependencies into the
disposable copy. It uses `RR_SUBPROCESS_ENV` to pass just the loopback
embedding URL to its workers. An earlier engine attempt returned a connection
error before that test-only opt-in. [Engine test and setup](TESTING.md#milestone-3-packaged-engine-fixture)

The fixture used synthetic Auth0 and FGA responses and a local model
simulator. The protected deployment, real FGA grant synchronization,
production encoder, and employee upload and citation routes remain open.

## Milestone 3 — authorized upload and RAG core (2026-11-25)

`trusted/upload_rag.py` accepts local plain text and Markdown uploads from
organization owners and admins. It binds returned chunks to the server's
upload object ID and keeps the current version in a private SQLite fixture.
Replacement is atomic. A stale replacement or citation fails when the
document version has changed.

`trusted/rocketride_uploads.py` builds private catalog pipelines for upload
parsing and embedding and for question embedding. It also calls a private,
tool-free model task with the checked excerpts. The workflow rechecks the
signed-in member's organization, project, FGA access, and document version
before generation and before returning citations. Each new question starts
with fresh context.

The focused suite passed 29 tests with disposable storage, signed synthetic
Auth0 tokens, and stubbed RocketRide and FGA responses. The source check
found that the earlier Relay MiniLM fixture and engine embedding dependency
were unavailable in this checkout's inspected runtime. The packaged-engine
fixture above uses a catalog HTTP embedding node and a loopback simulator.
[Testing](TESTING.md#milestone-3-upload-and-rag-core)

## Milestone 2 — organization preview (2026-11-25)

The App Builder preview now opens an Organizations workspace with organization
creation and switching, project management, an admin roster, invitation
links, and membership removal. It reuses the existing loopback HTTPS listener
and the signed Relay API bearer. The listener requires the
`--organization-preview` flag and stores membership in a disposable SQLite
file. The invitation code travels in the link fragment and is removed from
the browser URL when Relay opens it.

Validated the complete organization flow at the HTTPS endpoint with synthetic
signed tokens. A wrong email or used invite was denied, a member saw only
their assigned project, and project and organization removal took effect on
the next read. The offline suite, TypeScript check, production build, and
Ruff checks passed. See [testing](TESTING.md#milestone-2-organization-preview).
Live browser acceptance with Auth0, email delivery, private production
storage, and the native hosting review remain open.

## Milestone 2 — local membership core (2026-11-25)

`trusted/memberships.py` implements organization creation, owner and member
lookups, admin rosters, project groups, invitations, and membership removal.
It reuses the Auth0 token verifier and keys memberships by organization,
issuer, and subject. Invitation acceptance checks the matching, verified
email from the same Auth0 subject through `/userinfo`. A single database
transaction consumes the seven-day invite and applies the starting project
groups. Only owners can grant the admin role or remove other admins.
[Auth0 UserInfo guidance](https://support.auth0.com/center/s/article/troubleshooting-issues-with-utilizing-the-userinfo-endpoint)

The local SQLite tests exercised concurrent redemption, expiry, revoked
inviters, restart persistence, cross-organization project denial, and immediate
membership removal. The focused run passed 41 tests. Live Auth0 email
verification and invitation delivery still need integration.
[Testing](TESTING.md#milestone-2-membership-core)

## Milestone 1 — protected RocketRide execution (2026-11-25)

The local preview now verifies the caller before connection status, consent
state, chat dispatch, or a prepared-document response. Connection and live
chat requests require matching verified Relay API and My Account identities.
Prepared documents use the verified Relay identity and the configured owner.
The HTTPS listener returns an empty HTTP 401 for failed verification.

The app-side gate passed signed synthetic token tests for a matching caller,
mismatched subjects, a wrong audience, an expired token, invalid credentials,
and a verification outage. Rejected requests never reach the provider or chat
handler. The callback integration passed over loopback HTTPS with synthetic
certificates. See [testing](TESTING.md#milestone-1-preview-authentication).

The preserved experimental runtime passed two listening-engine tests. Its
test-injected authorization route accepted a signed synthetic employee token,
rejected missing, invalid, wrong-audience, expired and unmapped credentials,
and rejected a request that tried to supply a subject. The route stayed
unavailable across two normal restarts. The test supplied a fake FGA decision
and exercised no organization storage.

Milestone 1 still needs an approved native host and deployment role model.
App Builder ships frontend code. The stock engine has no registered Relay
authorization operation, and its OSS key maps to a shared administrator. The
[native proposal](native-trusted-execution-proposal.md) needs an operator-only
credential source, a supported way to give only Relay access to private
storage, and a deployment test showing employees cannot reach privileged
engine routes directly. The experimental engine work remains isolated.
The [published platform documentation check](native-trusted-execution-proposal.md#platform-documentation-check-2026-11-25)
found run-scoped managed storage and the browser-based app deployment model.
The app-private route and storage deployment still require platform review.

Parallel provider checks are at configuration review. Drive needs an approved
user-scoped Google OAuth and Drive MCP setup for the intended launch. Slack's
existing identity and history preview still needs eligibility and member grants
for Real-time Search. The current Notion node uses an integration credential.
Relay needs to verify member-scoped Notion reads against approved pages. This
session used synthetic credentials and made no provider calls.

## Prepared rules document in regular Chat

The local listener loads six rule-numbered chunks from the user-provided
Rules Change.docx. Regular Chat sends the overview question using the
signed-in employee's Relay API token. The listener verifies the token and
the saved demo employee's subject before returning the prepared summary and
six expandable citations. The attached copy has four unavailable comparison
figures. The chunks preserve the textual change notes and flag those gaps.

## Local Relay chat for Slack and Drive

The local preview opens Chat after employee sign-in. The existing Relay
listener validates same-subject Relay API and My Account tokens, applies
trusted source mappings and current FGA checks, and reads approved sources
with the employee's delegated credentials. It sends authorized excerpts to
Gemini and returns source links. The App Builder preview proxies the local
request to the HTTPS listener with Windows certificate trust.

The local route returned the expected HTTP 401 for an unauthenticated request.
The browser reached the Relay sign-in screen. The existing
`ROCKETRIDE_GEMINI_KEY` passed a live probe, and the chat generation code returned
both citations and both expected facts when supplied two fictional excerpts.
The SDK smoke returned a provider error, so the chat uses the verified Gemini
REST request. TypeScript and Rsbuild checks passed. The focused suite passed 40 tests
after a retry of an HTTPS callback test that disconnected during the first run.
The chat tests exercise source authorization and reads with mocks.

The current FGA reader and model responded live. The standard FGA user derived
from the saved administrator's verified Auth0 subject has zero viewable
documents. The local listener still needs the approved source mappings and
the Custom API Client secret. Google needs a Drive-capable Auth0 Connected
Account. Live answers from Slack and Drive remain unverified. See
[the local chat handoff](HANDOFF.md#run-the-local-chat-preview).

## Slack and Google Drive linking in the local Relay preview

Relay opens Knowledge after employee sign-in and offers Slack and Google Drive
account linking through Auth0. The loopback listener reuses the registered
HTTPS callback and Auth0 Connected Accounts helpers. It checks the two token
audiences and subjects, claims each callback once, and returns connection
status. Auth0 retains the provider credentials.

The TypeScript check and Rsbuild build passed. The account, state and HTTPS
endpoint tests passed (32 tests) with localhost access. After adding
`http://localhost:3701` to Relay SPA's Allowed Web Origins, live Auth0 sign-in
opened the two connection controls. The in-app browser rejected the mkcert
certificate on port 3702, so the app's live connection check stopped there.
Retest in the Windows browser that trusts the certificate.

The administrator previously linked Slack and passed live Slack identity
verification through the operator. Google Drive reads passed through the
editor's OAuth flow. The Auth0 dashboard shows `google-oauth2` using development
keys with Authentication as its sole purpose. Live Drive linking through Relay
needs an approved Google OAuth client, the Connected Accounts purpose, and
employee consent.

## Local Slack operator continuation (2026-11-24)

The administrator confirmed the operator reached the FGA subject prompt. That prompt runs after the same-subject and Connected Accounts checks, verification of the four channel scopes, a live Token Vault exchange, and Slack `auth.test` matching the configured workspace and member. This confirms the administrator's delegated credential works for Slack identity verification. The run paused before the FGA check and channel history request. Message retrieval and administrator-versus-intern isolation remain unverified.

The configured live FGA model defines `user`, `team` and `document`. The reader retrieved all five stored tuples by omitting the empty tuple filter that failed in the initial request. None names the fixture administrator `user:admin`, the verified Auth0 administrator subject or the configured mechanical Slack channel. Live `list_objects` returned zero viewable documents for the fixture administrator and for the Auth0 subject formatted as an FGA user. The saved operator settings have no trusted FGA subject or resource mapping. The Slack history check remains blocked until those mappings can be verified.

An earlier live retry discovered exactly one user-owned connected Slack account and reported all four channel scopes. The Auth0 dashboard confirmed account creation and recorded that attempt's `Unauthorized` exchange for the intended Custom API Client. The dashboard showed Token Vault enabled and Client Secret (Post) selected. Added allowlisted HTTP and error diagnostics and Slack `auth.test` stage reporting. Twenty-three focused tests and Ruff passed. The later Vault and Slack identity result is recorded above.

The latest live identity-only attempt reached Slack consent, local callback, and `POST complete` HTTP 201, but the helper incorrectly rejected that success status before parsing the response. The account may have been created; this has not yet been confirmed by discovery. Updated the Auth0 helper to accept 200 or 201 for completion while retaining response, identity and replay validation. The operator now checks account ownership and reports missing channel scopes separately, permits a read-only Vault/auth.test diagnostic before scope-based channel access, and still blocks history unless all four scopes are confirmed. Thirty focused tests and Ruff passed, with two configuration warnings. Live rediscovery and exchange are pending.

After the separate identity-scope retry, the user reported a generic local HTTP 400 page. The exact request path and source of the 400 were not captured. The localhost callback had required a query-free path; updated it to accept callback parameters in either query or fragment, remove them from the browser URL, and preserve same-origin POST, single-use state and workflow validation. An operator already running uses the previous code and must be restarted. Twenty-six HTTPS callback, identity and Connected Accounts tests passed on a dynamically allocated port outside the sandbox, with two configuration warnings; Ruff passed. An earlier test on fixed port 3702 encountered the user's existing listener and failed TLS verification; the test now uses an exclusive ephemeral port and does not interfere with the live session. Live outcome after the fix is pending.

The next live retry yielded a more specific provider error: Slack returned `missing_scope`, needing `identity.basic`, while reporting `identify` and the four channel scopes. The Auth0 dashboard shows `sign-in-with-slack` configured for Connected Accounts. Slack documents that legacy identity and non-sign-in scopes must be requested in separate OAuth flows and that previous app grants can be additive. The operator now requests only `identity.basic` during Connected Accounts consent and still requires all four channel scopes in the connected account before any read. This is an unverified compatibility experiment, not proof the returned Vault token will carry the grants. Twenty-eight focused tests and Ruff passed; live retry pending.

To reduce repeated operator input, saved the user-provided non-secret administrator test IDs and endpoint configuration in ignored `build/relay-slack-operator.json`; the client secret and bearer credentials are never saved there. The operator uses those trusted local defaults, then verifies the signed-in Auth0 subject and Slack identity as before. Five focused tests and Ruff passed. The defaults are for the administrator only; remove or replace them with an independently verified mapping before an intern test. The Auth0 missing-session cause is not established, and a fresh consent run is pending.

After the HTTP 201 fix, the operator reached the Slack consent screen for the configured workspace. The user reported clicking Allow and then received Auth0's missing-session error instead of the localhost callback. The error does not identify whether an expired transaction, browser session/cookies, or a configuration issue caused it. Consent completion, exchange and retrieval remain unverified. The user was asked for only the sanitized Auth0 error details and operator state.

The operator reported an unexpected Microsoft sign-in error dialog over the Auth0 page during the second token request. The operator previously forced `prompt=login` for both requests; it now forces it only for the first and permits Auth0 to reuse that session for My Account, while retaining independent validation and same-subject checks. The second browser navigation and any required consent can still occur. Five focused sign-in/operator tests passed (two configuration warnings); Ruff passed. A later attempt reached Slack consent but ended in Auth0's `invalid_request` missing-session error; the underlying cause is not yet known.

The corrected live retry obtained and validated same-subject tokens, and My Account account discovery returned HTTP 200 with a valid response shape. The My Account connect request returned HTTP 201; the helper incorrectly accepted only 200 and stopped before opening consent. Updated only the Auth0 Connected Accounts helper to accept 201 for initiation while retaining 200 compatibility and all response/state checks. Focused Connected Accounts and operator tests passed 24 tests (two configuration warnings); Ruff passed. A further live retry is pending.

The user reported a subsequent run matched the Relay and My Account subjects, then stopped with `ConnectedAccountsError` before any consent or exchange result. The input also combined workspace and channel IDs and selected a leadership marker, so the operator now validates the ID shapes before calling Auth0. Added sanitized My Account endpoint/status/response-shape diagnostics without response bodies or credentials. Focused operator, identity and Connected Accounts tests passed 24 tests (two pytest configuration warnings); Ruff passed. A corrected mechanical-channel retry is pending.

On the subsequent live run the user reported `Relay and My Account identity match: PASS`, after signing in separately for each audience. The operator is waiting for the administrator's trusted Auth0 user ID and Slack identity/channel inputs. Connected Accounts consent, token exchange and Slack reads have not yet been reported.

The first operator attempt reached Auth0 `/authorize` and the user reported a callback URL mismatch before sign-in. The operator uses the existing Relay SPA sign-in callback `http://localhost:3701/?appid=local.relay&rrdev=1`; the newly registered HTTPS Connected Accounts callback on port 3702 is a separate entry. The user was asked to check that both callbacks are registered on the exact SPA whose client ID was entered. No Connected Accounts or Token Vault result was obtained from that attempt.

Added a local interactive Slack operator, a two-audience PKCE token-acquisition helper that verifies issuer/audience and same subject, and a temporary loopback HTTPS Connected Accounts callback. The operator checks account ownership/scopes, exchanges through Token Vault, checks Slack identity, checks an operator-supplied trusted FGA mapping, and uses the Auth0-local Slack adapter for a bounded channel history and synthetic marker check. The operator is not a protected application boundary; identity/resource mappings are supplied by the trusted operator, and token-family format plus account scopes and `auth.test` are evidence rather than a complete token-type attestation. No live Slack result is claimed yet.

The user reports registering `https://localhost:3702/connected-accounts/callback` in the Relay SPA. With user authorization, installed mkcert 1.4.4 and its local root CA, and created an ignored localhost certificate and private key under `build/relay-slack-tls`. Installed the existing Slack SDK dependency into ignored `build/relay-slack-deps`; the adapter loads the existing Slack client without starting the engine node lifecycle. Auth0 acceptance of the local callback is not yet verified. No shared RocketRide infrastructure or Slack node was changed.

Offline checks: 26 operator, same-subject, Connected Accounts and Slack adapter tests passed, with two pytest configuration warnings. The actual local HTTPS callback test plus the two sign-in guard tests passed outside the sandbox; the sandbox itself denied the loopback connection. An earlier isolated OpenSSL test process exited abnormally before Python-generated test certificates were used. Ruff passed. The live operator run is awaiting the user's private input.

## CIBA live verification attempt (2026-11-24)

**Live self-approval passed after the form encoding fix.** The operator reported `Auth0 diagnostic: backchannel request accepted` and `CIBA outcome: token_received; expected outcome matched`, and confirmed Guardian received the notification. The existing runner verifies the returned access token's signature, issuer, audience, expiry and subject against the initiating administrator. This is operator-reported sanitized output, not a captured token or an independent action execution. Denial, expiry, separate administrator approval, live FGA eligibility and protected action execution were not tested.

The operator's sanitized retry reported `/bc-authorize` HTTP 400 `invalid_request` and no Guardian notification. The user reported Auth0 logs identified an incorrect content type. Fixed the Auth0 CIBA transport to send form-urlencoded initiation and polling requests, with JSON-encoded `login_hint` and optional `authorization_details` form fields. Prepared-request regression tests verify both actual encoded bodies and client-secret-post fields. `python -m pytest nodes/test/tool_auth0/test_trusted_protocols.py nodes/test/tool_auth0/test_approval_workflow.py --noconftest -q`, with `PYTHONPATH=dist/server/Lib/site-packages` and plugin autoload disabled, passed 27 tests (two configuration warnings); Ruff passed. The subsequent live retry passed as reported above.

Earlier, the operator completed SPA sign-in and reported the existing runner returned `Live check failed (AuthorizationError); provider details withheld.` The runner output did not distinguish initiation from polling, so that attempt did not establish backchannel acceptance or Guardian delivery. Added an operator-only diagnostic wrapper that emits endpoint, HTTP status and an allowlisted OAuth error category while suppressing response bodies, token values and pending-poll noise. Ruff and Python compilation passed; the subsequent retry is recorded above.

Prepared an interactive, loopback-only operator helper in `apps/relay/tests/ciba_operator.py`: it uses the existing Relay SPA's documented local callback and OAuth authorization code with PKCE, then supplies the resulting API token and privately prompted confidential-client credentials to the existing CIBA runner in a child process. No credential is written to a pipeline or file. The helper passed Ruff and Python compilation. An attempted private interactive process exited before input, and the computer-use application policy blocked launching PowerShell; the operator must launch it in their own terminal. At that point no CIBA request had been sent; the operator then ran it and the later outcome is recorded above. The dashboard configuration was reported by the user. This tests self-authorization only, not separate approver eligibility, FGA or action execution.

## Slack adapter continuation (2026-11-24)

Added an unhosted Auth0-local, read-only Slack adapter. It checks a unique same-user account and four requested scopes, requires trusted resource authorization and identity verification, and constructs a fresh existing Slack client for each read. It is not wired to Relay or live verified. A verified user-token type and account-to-Slack identity mapping, protected session and host, My Account token acquisition, callback endpoint, and channel/FGA mappings remain missing. Do not expose the adapter until those are supplied. No provider token or Slack message was obtained in this session.

Offline verification: with `PYTHONPATH=dist/server/Lib/site-packages` and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `python -m pytest nodes/test/tool_auth0/test_slack_vault.py nodes/test/tool_auth0/test_connected_accounts.py --noconftest -q` passed 23 tests (two pytest configuration warnings). System Python without that path lacked pytest. Ruff check and format passed for the two new Python files. Mock tests do not establish administrator/intern isolation in Slack.

## Slack Token Vault demonstration pivot (2026-11-24)

Slack replaces Gmail as the primary Token Vault demonstration target; preserve the Gmail baseline and its blocked status. [Slack compatibility assessment](slack-integration-assessment.md) records source inspection and official provider documentation only: arbitrary token strings reach the bot-oriented Slack SDK wrapper, but delegated user-token issuance, private access, tenant configuration, refresh and employee isolation remain unverified. The node lacks private channel listing, search and thread retrieval. No Slack API call, Auth0 dashboard change, adapter, or live test was made. Previously reported FGA checks are not independently reverified here.

## Local models and native embeddings (2026-11-24)

Downloaded and checksum-verified the user-approved MiniLM embedding model and a small Qwen2.5 0.5B CPU generation model outside the repository; both model cards state Apache 2.0. No paid model inference or live Auth0 calls were made. The machine had 11.7 GiB total RAM but less than 1 GiB free when checked, and no discrete NVIDIA GPU. Installed CPU-only embedding dependencies only in the disposable runtime. MiniLM loaded offline in ordinary Python with remote code disabled, then the native parser/chunker/embedding pipeline returned three 384-dimensional vectors for the three fixture documents. A separate full native ingestion into isolated Qdrant wrote the three documents twice without duplicate IDs, and the fixture verified application-enriched source, resource and version payload fields. Mock manager/intern and outage checks ran over stored records. Native query embedding and retrieval ranked the expected compensation and engineering documents first for their corresponding test questions. See [synthetic knowledge](synthetic-knowledge.md).

The local Qwen model subsequently answered the compensation question through RocketRide's LLM node. A resumed synthetic collection test combined semantic query, mocked FGA filtering and actual local generation: manager compensation passed with a citation; intern compensation and an FGA outage prevented generation; manager and intern engineering produced explicitly labeled source-excerpt fallbacks because Qwen's paraphrases failed the source check. The unsupported fixed scenario produced no citations. Relay has a loopback development-only view of the recorded fictional results, not a live query interface. An initial all-in-one run timed out under memory pressure; a later fresh-collection run with a longer startup allowance completed native ingestion, native query retrieval, mocked authorization, local generation and replay recording in one invocation. See [synthetic knowledge](synthetic-knowledge.md).

Final local regression evidence for this continuation: `python -m pytest apps/relay/tests/test_synthetic_knowledge.py apps/relay/tests/test_authorization.py --noconftest -q` passed 18 tests with `PYTHONPATH=dist/server/Lib/site-packages;apps/relay/trusted` and pytest plugin autoload disabled (two configuration warnings). `node --test apps/relay-ui/test/synthetic-demo.test.mjs` passed, and the installed `tsc --noEmit` and `rsbuild build` binaries passed. Ruff format and lint passed on the changed Python files. An initial UI build was interrupted to reduce memory contention during inference; the later build passed. No live Auth0 or paid inference call was made.

## Gmail baseline (2026-11-24)

The credential-free Gmail pipe validates on the local engine, but the live `check_connection` returns `accessNotConfigured`; no mailbox search, body verification or successful restart is claimed. The original authenticated pipe was preserved under an ignored local filename. The credential's recorded Gmail scope is readonly; its plaintext storage and live refresh remain concerns. Two offline MIME decoder tests passed. See [Gmail baseline](gmail-baseline.md) for commands, evidence, the client body limitation and Token Vault handoff.

## Google Drive baseline (2026-11-24)

The isolated direct-tool pipeline validated on the local development engine and two live runs listed the demo folder, retrieved the test document's metadata, and verified its exported bytes contain the expected code. The second run reread the saved credential and started a new task. An earlier unconnected-tool attempt failed and a timed-out startup left a task that was explicitly stopped; neither is a live retrieval success. The final command, exact evidence, scope discrepancy, credential handling, and limits are in [Google Drive baseline](google-drive-baseline.md). Broker refresh is implemented but was not observed. The saved OAuth grant includes full Drive access despite readonly node configuration. This does not establish FGA, source ACL synchronization, or ingestion.

## Synthetic runtime continuation (2026-11-24)

Added a fixed-corpus SDK upload helper and a fail-closed native candidate-to-fixture mapping. In a disposable copy of the packaged engine, `/version` and SDK authentication succeeded; after copying the required sibling node archive, task creation failed with `Task has already completed`. Debug tracing identified an outdated packaged SDK missing `AnswerError`; staging the current source SDK in the disposable copy let tasks start. Existing Qdrant and chunker requirements were installed into that copy from the Python package registry. The native parser returned the fictional engineering handbook, and a parse/chunk pipeline returned three chunks for all three fixture documents with their supplied object IDs intact. Separately, the native Qdrant node stored all three fixture object IDs in a checksum-verified local Qdrant store using manually supplied test vectors. No model-generated embeddings or answers were produced, and local generation and configured embedding models were absent. See [synthetic knowledge](synthetic-knowledge.md) for the exact boundary and follow-up. The synthetic UI remains disconnected and employee privileged execution remains disabled.

In the Qdrant fixture, a second write left three chunks with matching IDs and no duplicates, and a direct vector query returned the expected fixture. Actual stored records passed through the existing authorization helper with mocked manager/intern FGA and a mock model callback: three versus two authorized citations, with the restricted fixture excluded for the intern; a simulated FGA outage prevented the callback. These were fixed test vectors and mocked checks, not semantic search, live FGA, real LLM generation or an employee boundary.

`python -m ruff format` and `python -m ruff check` passed for the new/changed Python files. With `PYTHONPATH=dist/server/Lib/site-packages;apps/relay/trusted`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `python -m pytest apps/relay/tests/test_synthetic_knowledge.py apps/relay/tests/test_authorization.py --noconftest -q` passed **17 tests** outside the sandbox; two pytest configuration warnings resulted from disabled plugin autoload. The sandboxed run was interrupted when Windows asyncio socket-pair creation stalled. The tests use mocked SDK/FGA and are not a completed RAG demonstration.

## Synthetic knowledge milestone (2026-11-24)

Added three fictional Markdown documents and source metadata, two isolated RocketRide pipeline designs, an offline synthetic catalog and authorized-record citation resolver, and a Relay knowledge screen plus chat/source placeholders. Retrieval and document management remain disabled in the UI. The candidate design returns unfiltered content and must never be exposed to employees or connected directly to a model. `tests/test_synthetic_knowledge.py` exercises the existing trusted Auth0 retrieval helper with mock identities, FGA and model callbacks; no deployed identity or enforcement boundary, vector ingestion, real FGA or model call is claimed. See [synthetic knowledge](synthetic-knowledge.md).

Validation: with `PYTHONPATH=dist/server/Lib/site-packages;apps/relay/trusted` and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `python -m pytest apps/relay/tests/test_synthetic_knowledge.py apps/relay/tests/test_authorization.py --noconftest -q` passed **14 tests**, including static lane checks against service definitions. Ruff format and check passed on the new Python files. From `apps/relay-ui`, direct `node_modules/.bin/tsc.cmd --noEmit` and `node_modules/.bin/rsbuild.cmd build` both passed. The normal `pnpm --filter local-relay run build` wrapper failed while fetching pinned pnpm metadata because registry DNS was unavailable; direct installed binaries provided the separate successful checks. Initial pytest attempts failed due missing pytest and then a missing `apps/relay/trusted` import path; both were corrected for the passing run. No provider, engine pipeline, vector store or live test was run.

The user has limited current development to Auth0 and Relay. The [scope audit](scope-audit-2026-11-24.md) categorizes existing changes, including isolated experimental engine work and shared catalog/lockfile changes. Preserve them; do not modify shared engine, SDK, authentication or execution infrastructure further without explicit RocketRide team approval. See [decision 10](decisions/0010-development-scope.md).

Connected Accounts and native FGA batch continuation: see the [worktree implementation report](auth0-worktree-implementation-report.md) for code, test commands, packaging evidence and outstanding engine/live checks. The new consent workflow and Gmail adapter are trusted-only; employee-facing execution remains disabled.

An isolated synthetic engine test was attempted with a writable temporary uv cache; dependency resolution proceeded, but the engine did not start within the test's startup wait. See the worktree report. This is an unresolved local integration failure, not evidence of a working pipeline.

The follow-up identified the sandboxed startup hang in Windows asyncio socket-pair creation. Outside the sandbox, the server started and accepted a WebSocket, but the synthetic SDK session timed out before an observed pipeline result. A fresh node archive was digest-checked and unpacked in isolation; the shared runtime archive remains stale. [Setup checklist](auth0-live-setup-checklist.md); no live tests were performed.

## Auth0 audit and approval hardening (2026-11-24)

Added [the capability matrix](auth0-capability-matrix.md), separating provider-supported flows, registered services, trusted helpers and deployment evidence. The SQLite approval workflow now derives its message through a trusted description callback from the persisted proposal, isolates policy callbacks from that proposal, and checks expiry again after policy revalidation. It remains a trusted backend helper, not an execution boundary. Connected Accounts discovery, consent and ownership integration, native FGA batch compatibility, and packaged execution remain open. No live calls or tuple modifications were made.

With `PYTHONPATH=dist/server/Lib/site-packages` and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `python -m pytest nodes/test/tool_auth0/test_approval_workflow.py nodes/test/tool_auth0/test_trusted_primitives.py nodes/test/tool_auth0/test_trusted_protocols.py nodes/test/tool_auth0/test_integrated_workflows.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout` passed **49 tests**. An initial invocation failed before collection due to duplicate plugin autoload; an intermediate run had one assertion failure caused by canonical JSON key ordering and was corrected. Ruff check and format check passed on the changed Python files; `python scripts/validate-node-readme.py nodes/src/nodes/tool_auth0` passed. Full builder, packaging and live tests were not run in this pass.

Last reconciled: 2026-11-24. This file is the canonical status summary; the [handoff](HANDOFF.md) identifies the immediate next task. Status labels describe evidence, not a percentage: **Not started**, **In progress**, **Implemented**, **Mock-tested**, **Integration-tested** and **Live-verified**; **Blocked** identifies a missing prerequisite and can coexist with an earlier stage.

| Capability                    | Status and source                                                                                                                           | Evidence and remaining work                                                                                                                                                                                                                                                                                                                               |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Relay app and pipelines       | **In progress.** Supported scaffold at `apps/relay-ui/`; chat disabled.                                                                  | Source packaging verification passed; employee sign-in and trusted deployment remain blocked.                                                                                                                                                                                                                                                                       |
| Existing Auth0 Management API | **Implemented; mock-tested; partially live-verified.** `nodes/src/nodes/tool_auth0/`                                                        | Read-only protocol remains intact. Sanitized nonproduction checks for logs, blocks and token reuse are recorded in `nodes/test/tool_auth0/LIVE_TESTING.md`; other checks there remain pending or inconclusive.                                                                                                                                            |
| Auth0 JWT verification        | **Implemented; mock-tested.** `tool_auth0/authentication/token_validator.py`                                                                | Synthetic signed-token tests cover several failure cases. The API audience must differ from the ID-token audience; Auth0-to-RocketRide identity binding and live verification are unresolved.                                                                                                                                                             |
| Auth0 FGA                     | **In progress; mock-tested.** `tool_auth0/services.fga.json`, `fga/`                                                                        | Read-only service and trusted tuple-write and retrieval helpers exist. The user reports successful read-only live FGA checks via the development engine; the sanitized run details were not available for independent verification here. The engine registry saw the descriptor; full packaged pipeline execution is unverified. `nodes/test/tool_auth0/live_test.py` and `live-test.pipe` describe synthetic live checks, but no sanitized FGA result is recorded. Separate reader and writer privileges remain mandatory. |
| Deterministic retrieval       | **In progress; mock-tested.** `fga/workflow.py`                                                                                             | Synthetic model-input tests filter and recheck content. It is a backend callback workflow, not a mandatory engine lane or deployed boundary. Source ACL freshness and direct-engine bypass need enforcement.                                                                                                                                              |
| Token Vault and Gmail         | **In progress; mock-tested.** `token_vault/client.py`, `token_vault/gmail.py`                                                               | Two-user synthetic per-call tests exist. Ownership registry, actual Google dependencies, production-safe hosting and live exchange are unverified.                                                                                                                                                                                                        |
| Asynchronous authorization    | **In progress; mock-tested.** `async_authorization/client.py`, `binding.py`, `workflow.py`                                                  | SQLite tests cover binding, denial, expiry, revalidation, concurrency and uncertain results. Durable deployment, exact approval display, policy, crash recovery and live CIBA are unverified.                                                                                                                                                             |
| Shared knowledge and storage  | **Blocked / not started.** Relevant existing nodes: `rocketride_sql`, `rocketride_vector`, `store_postgres`, `chunker`, `embedding_openai`. | Managed provisioning, per-app isolation, backend access and persistence remain unverified; no Relay schema or synchronized source exists.                                                                                                                                                                                                                 |
| Drive, Notion and Slack sync  | **Not started.** Existing connector nodes are in `nodes/src/nodes/tool_google_workspace/drive/`, `tool_notion/`, `tool_slack/`.             | Source ACL inheritance, identity/group mapping, permission freshness and synchronization need provider-specific implementation and tests.                                                                                                                                                                                                                 |

Latest recorded focused tests: 227 Auth0 tests passed under direct Python with engine-installed dependencies; 23 synthetic protocol/workflow tests passed; Google connector tests recorded 195 passed and 6 skipped for missing `googleapiclient`. The direct runs excluded the engine conftest and are not full engine integration. The engine has also exited abnormally with Windows `0xc0000008`; results from an abnormal-exit run are incomplete. Details and historical checks: [TESTING.md](TESTING.md), [Auth0 deliverables](auth0-integration-deliverables.md).


## Foundation session — 2026-11-24

- **Implemented, offline mock-tested:** App Builder scaffold `apps/relay-ui/`; navigation and a disabled chat workspace. `apps/relay/trusted/authorization.py` provides deterministic, explicit-subject-mapped checks using injected existing verifier and FGA client interfaces. No HTTP endpoint or engine access controls have been implemented.
- **Tests:** `python -m pytest apps/relay/tests --noconftest -q` with `apps/relay/trusted` and `dist/server/Lib/site-packages` on `PYTHONPATH`, plugin autoload disabled: **7 passed**, two pytest config warnings. These are fakes, not Auth0 or engine tests. `python -m ruff check apps/relay/trusted apps/relay/tests`: passed. The 227-test Auth0 primitive, node, Management API, schema and packaging batch described in TESTING.md passed again with direct Python, existing engine site-packages, `--noconftest`, `pytest_asyncio` and `pytest_timeout`; mocked, not engine execution.
- **Packaging:** `node packages/client-typescript/dist/cli/packages/client-typescript/src/cli/rocketride.js app verify ./apps/relay-ui`: passed, 11 files. This verifies source packaging, not a running app. Offline `pnpm install --offline --ignore-scripts --lockfile=false --filter local-relay` failed because the pinned pnpm package was unavailable in the sandbox cache. Typecheck without app dependencies failed to resolve shell/rsbuild; build and runtime preview were not verified. A junction to existing dependencies was denied by the environment.
- **Live evidence:** The user reports live read-only FGA checks through the local RocketRide engine and development store. No sanitized output, command, exact case results or independent authenticated-user test was provided in this session. No live provider or engine call was made in this session and no relationships were changed.
- **Blockers:** Existing SPA tenant/client/API identifiers and an actual frontend origin/callback are not available in the supplied project; shell authentication is not an Auth0 access token. No verified private service hosting, server-owned mapping provisioner or enforceable service-only engine access is identified. Therefore login/logout, protected employee routes, profile, real identity propagation, actual FGA workflow and bypass tests remain incomplete. The mock workflow is not proof of those controls.


## Native boundary investigation — 2026-11-24

**Decision:** Native RocketRide is a core requirement; an external server requires explicit developer approval. The reviewable [native trusted execution proposal](native-trusted-execution-proposal.md) identifies engine module registration, route authentication, account identity, tasks, secrets and storage, and proposes an opt-in engine-owned operation using the existing Auth0 primitives. It specifies scope, security, compatibility and regression tests. This is not implemented and approval is required before substantial shared-engine changes.

**Important evidence:** `ai/account/oss/__init__.py::authenticate` returns a shared local administrator and accepts a nonempty credential when no API key is configured. `cmd_task.py::on_execute` accepts a caller pipeline after `task.control` and uses server-side account identity; a task's private identity is not evidence of an Auth0 subject. The FGA tool accepts subject/relation/resource as arguments. Therefore neither the current OSS account mode nor adding a token-validation node establishes the requested bypass protection. Actual deployment controls and server-only credentials must be tested.

**Dependency and preview:** `pnpm install --filter local-relay --ignore-scripts --lockfile=false` failed resolving pinned pnpm 10.33.0 because DNS for registry.npmjs.org was unavailable. Existing local pnpm package is 12.16.1; no Auth0 SDK package was found in the workspace cache. A direct `tsc --noEmit -p apps/relay-ui/tsconfig.json --baseUrl apps/hello-ui/node_modules` failed with missing React declarations and resulting shell type errors; it is not a valid workspace build. No engine was listening on `127.0.0.1:5565`; the app could not be built, so an actual App Builder preview, shell URL and callback could not be verified. No browser login or user session was fabricated. Login/logout, protected routes, profiles and authenticated FGA remain unimplemented.

**Verification:** Source-only review; no shared engine code or provider relationships changed. Earlier mock results still apply. Next obtain an approved pnpm 10.33.0/package cache containing the Auth0 React SDK and the existing nonsecret SPA domain, client ID, API audience and actual shell deployment URL. Do not send secrets in chat.


## Frontend authentication session — 2026-11-24

- Restored registry access via an approved elevated pnpm invocation. `pnpm --version` returned 10.33.0; `pnpm --filter local-relay add @auth0/auth0-react` succeeded and installed version 2.30.0. pnpm updated the existing modified lockfile, including workspace peer-resolution changes, and ran the workspace prepare hook; no existing changes were intentionally reset.
- Relay now declares nonsecret Auth0 shell settings and uses the Auth0 React SDK for popup sign-in, in-memory session state, logout, account profile, loading/error states and client-side gating. The FGA and chat paths stay disabled. A full-page redirect callback is not supported by this implementation: the shell consumes generic OAuth codes before Relay mounts. No shared-engine infrastructure was modified.
- A local engine was already listening on 127.0.0.1:5565. A second engine startup failed with address-in-use and was stopped. `rocketride app dev relay --no-install --no-auth` started the preview on `http://localhost:3701`; browser inspection reached the RocketRide API-key sign-in screen, not Relay itself. No credentials were entered and no live Auth0 authentication was attempted. The exact popup redirect and logout return URLs generated by the app are recorded in SETUP.md, but their operation with Auth0 remains unverified.
- `pnpm --filter local-relay run build` passed typecheck and production bundling after the popup adjustment (exit 0). App Builder source verification passed. The Auth0 tenant, SPA client ID and dedicated audience were supplied in chat and should be entered in local shell settings; they were not hard-coded.


## Local configuration experience — 2026-11-24

The Relay settings schema was already registered in the shell; the missing piece was a discoverable entry point from the app. `Open Relay settings` now opens the native settings overlay directly at Relay's section. The browser preview on localhost:3701 showed all three fields. The user-provided nonsecret tenant domain, SPA client ID and API audience were saved through that overlay, after which Sign in appeared and remained visible after reloading. No employee login or FGA call was performed.

Native workspace settings are per-user overrides, not an administrator-controlled production configuration source. Relay now consumes them only in a development build on a loopback `rrdev=1` preview. Production builds show an unavailable state until a separately established administrator-controlled source is implemented. This is a fail-closed restriction, not an assertion that the production configuration mechanism exists. FGA and chat remain disabled.

`pnpm --filter local-relay run build` passed typecheck and production bundling. The resulting production app chunk contained the administrator-configuration-required message and did not contain the local settings shortcut. `rocketride app verify ./apps/relay-ui` passed. The extra preview started for testing on port 3702 was stopped; the existing 3701 preview was preserved.


## Browser and Auth0 diagnosis — 2026-11-24

The actual Codex embedded preview at `http://localhost:3701/?appid=local.relay&rrdev=1` displayed Connected/Ready. The generated local App Builder proxy wrapper targets `http://127.0.0.1:5565` and sets WebSocket proxying on; the shell source uses its page origin for the RocketRide connection. The preview process was listening on IPv6 `::1:3701` only, whereas the engine listened on IPv4 and IPv6 port 5565. Read-only local WebSocket upgrade checks to `/task/service` succeeded via `localhost` and `[::1]` and failed with `ECONNREFUSED` via `127.0.0.1` on port 3701; they did not authenticate or execute a task. IPv4-only browser resolution is a plausible contributor, not a demonstrated explanation of the reported regular-browser 8-second timeout. External-browser session state and actual WebSocket frames were not inspected. A screenshot of the existing Firefox window was rejected by automatic approval review because it was an unrelated private page; managed Chrome was unavailable. Do not infer a regular-browser fix from the socket probes.

The embedded preview reproduced the popup failure. Relay's allowlisted SDK diagnostic identified `invalid_request` and `client_not_authorized_for_configured_api`, comparing the returned error description to the configured audience in memory. Raw provider descriptions and tokens are not displayed. The Auth0 administrator must inspect the Relay API's Application Access policy and authorize the Relay SPA for user-delegated access; do not loosen machine-to-machine access or assume a grant alone proves Relay authorization. This has not yet been confirmed or retested following an Auth0 configuration change. A Retry control was added for SDK initialization errors.

`node --experimental-strip-types --test apps/relay-ui/test/authDiagnostics.test.mjs` passed (1 test; Node emitted MODULE_TYPELESS_PACKAGE_JSON warning). `pnpm --filter local-relay run build` passed typecheck and bundling after the diagnostics change. Existing FGA and chat restrictions remain in place. No Auth0 credentials or relationships were changed.


### Auth0 user-delegated access follow-up

The user supplied a screenshot of the Relay API's User-Delegated Access panel with a green status and Revoke Access button; it showed 0/0 defined permissions. After that, the embedded preview's Retry and Sign in reached the Auth0 `Log in | Relay` page instead of returning the prior client-not-authorized error. Employee credential entry and a completed session have not yet been verified. The regular-browser timeout investigation remains open.

After the user completed the Auth0 popup login, the embedded browser displayed Relay navigation and the disabled Chat workspace. This verifies the frontend session in that browser, not server-side JWT enforcement or FGA authorization.

The user subsequently reported that the regular Firefox preview still times out and loads slowly. Firefox inventory showed the Relay tab in the same window previously blocked from screenshot inspection because of unrelated private content, so no Firefox session or WebSocket details were inspected. The IPv6-only finding remains a hypothesis, not a proven cause.


### Intermittent regular-browser follow-up

The user supplied a Firefox screenshot of the RocketRide shell's Session expired dialog and reported that sign-in with the local engine key sometimes times out after 8000 ms, although it sometimes succeeds. This dialog precedes Relay employee Auth0 sign-in and is not evidence that the Auth0 session expired. In the checked-in `packages/shell/src/connection/connection.ts`, `handleStoredTokenFailure` can relabel a network failure as session expiration when the same-origin `/version` probe succeeds; the actual served shell bundle was not independently matched to source.

Eight concurrent unauthenticated WebSocket upgrades succeeded through the preview IPv6 loopback in 63–102 ms and directly to the engine in 28–46 ms. Five `RocketRideClient.getServerInfo` probes per endpoint passed; their end-to-end times included SDK disconnect/cleanup and should not be treated as server response times. Three subsequent stage-timed SDK probes per endpoint all succeeded: preview attachment 12–161 ms and public response 435–490 ms; direct engine attachment 5–8 ms and response 472–584 ms. These checks do not authenticate and did not reproduce the intermittent failure, so its cause remains open. The IPv6-only preview listener remains a possible difference, not an established cause.

No engine settings, credentials or app code were changed during this follow-up. Firefox automation was unavailable because its Windows browser surface could not enforce URL policy. A sanitized Firefox Network/Console capture during a failing retry, with no credentials or tokens, is needed to distinguish the failed WebSocket, authentication request, or monitor subscription.


## Authentication checklist — 2026-11-24

In the embedded local preview, the user completed Auth0 sign-in with the manager account; Relay displayed `relay-manager@example.com`. After browser reload Relay returned to the sign-in screen rather than restoring the manager session: session persistence **failed** in this browser. The user signed the manager in again; sign-out returned to the employee sign-in screen without showing the Account or Chat UI. The user then signed in as intern and Relay displayed `relay-intern@example.com`, with no manager profile visible. An initial attempt described as manager sign-in actually displayed the intern profile; after explicit logout and another sign-in the manager profile was confirmed.

These are live browser/UI observations, not verified token validation or server enforcement. The current app has client-side views rather than independently protected server routes, so hiding Account/Chat after logout is not a direct-route or API bypass test. No manager conversation or application data existed to test isolation; inspecting the visible profile alone does not prove all manager session data, SDK state or storage was cleared. FGA and chat remain disabled. Investigate refresh/session restoration in the Auth0 SPA configuration and browser privacy context before calling the checklist complete.


## Authentication session hardening — 2026-11-24

Relay explicitly uses the Auth0 SDK memory cache and makes one explicit `getAccessTokenSilently` restoration attempt after provider initialization, reporting only allowlisted diagnostics. In the live embedded localhost preview, a manager login displayed the correct manager profile, but refreshing still produced `consent_required`; silent restoration is **not complete**. The user confirmed the Relay API's Allow Skipping User Consent setting was already enabled. An Auth0-managed tenant domain on localhost is cross-site, and Auth0 documents restrictions for non-verifiable localhost callback URLs; the observed consent error is concrete, but the exact tenant policy and browser-cookie contributions are not independently isolated. Do not mark refresh persistence as working.

Interactive popup sign-in now requests `prompt=login` so Auth0 asks for reauthentication instead of silently reusing an existing SSO session. The original manager/intern mismatch was consistent with reuse of an existing SSO session but its exact cause was not proven. Logout hides the employee UI immediately and clears SDK state; errors offer recovery. Same-origin Relay tabs use a nonsecret BroadcastChannel invalidation signal on interactive sign-in and sign-out. Receiving tabs hide the previous UI, clear their local SDK session and require another sign-in; unavailable channels fail closed. The active page resets on identity changes. No employee-specific requests, chat data or application cache are implemented, so their future cancellation/isolation is not established by this change.

Live browser test: manager popup login and profile succeeded; refresh returned `consent_required`. In two embedded tabs, the user signed in as manager in one and intern in the other; the second showed the intern profile and the first showed Employee session changed, not the manager profile. Intern logout returned to sign-in. A signed-out retry returned `login_required`. This is UI-level evidence only; message delivery under suspended tabs, simultaneous sign-ins, actual token expiry, persistent data and server-side authorization have not been verified. The popup was handled by the user, with no credentials or tokens captured. FGA and chat remain disabled.

`pnpm --filter local-relay run build` passed typecheck and bundling after the final channel-availability guard. `node --experimental-strip-types --test apps/relay-ui/test/authDiagnostics.test.mjs` passed one test with Node's MODULE_TYPELESS_PACKAGE_JSON warning. App Builder source verification passed. No shared-engine changes, Auth0 dashboard modifications or FGA operations were performed.

The two-tab identity-switch browser test preceded the final channel-availability and pending-popup guards; after those guards the signed-out screen was checked, but the complete two-tab scenario was not repeated. The administrator-confirmed API consent setting is already enabled, and no further dashboard change is verified to fix the localhost consent response.

## Frontend visual refresh (2026-11-24)

Redesigned the Relay sign-in and signed-in workspace with responsive dark surfaces and green accents. Existing Auth0 and cross-tab session behavior was retained; secure chat and ingestion remain disabled pending the reviewed native boundary. The separate local synthetic playback continues to replay recorded fictional results, not live employee data. No shared infrastructure was changed.

Verification: `node --test test/synthetic-demo.test.mjs test/authDiagnostics.test.mjs` passed both tests (Node emitted a module-type warning). `node_modules/.bin/rsbuild.cmd build` passed. Two standalone `tsc --noEmit` attempts produced no diagnostics and were interrupted after extended waits; typechecking is therefore unverified. Browser layout, keyboard and screen-reader checks were not performed in this session; verify desktop and mobile in the actual shell before release. No live Auth0 or backend integration was tested.
