# Testing and verification

## Removal of built-in demo sources

After restarting the normal localhost listener, the owner’s Organizations
screen showed live Slack channels, uploads, members, and invitations. The
sample catalog was absent. Searching the older QA organization for `Pine
rehearsal` returned zero results. The live Harbor rollout question returned
the December 8 decision and eight results across Slack, Notion, and Drive.

The [local regression commands](#juniper-quay-live-permission-check) passed
228 Python tests and 34 frontend tests, including upload citations and saved
chat access after reopening. The optional disposable upload engine check
skipped. The targeted fixtures verified that existing sample selections no
longer contribute results or authorize old citations in the normal preview.
Ruff and the production frontend build passed.

## Chat tab switching and outlines

- Sent a rewrite in the signed-in Juniper Quay workspace, switched to Find
  while it was pending, and returned to the completed reply in the same chat.
- In native Chrome, sent a new message while Relay was reopening the saved
  chat. Switched to a separate Chrome tab before generation finished. The
  new answer appeared in view on return while older turns were rechecked.
- Inspected the live dark workspace at desktop and compact widths. The Chat
  composer and answers, Find filters, and individual live Notion result cards
  showed solid outlines. After making the sidebar controls borderless,
  verified the selected section's fill and keyboard focus ring in the live
  drawer. The Find form and the workspace's Open sidebar button retained
  their visible borders.
- With only synthetic text, called the live Gemini API using the configured
  key. The old alias and the pinned endpoint both reported `gemini-3.8-flash`.
  The app adapter passed a general text reply, a bounded Notion function
  call, and a cited answer using trusted sample text.
- The [local Python suite](#juniper-quay-live-permission-check) passed 228
  tests. The optional disposable-engine upload check skipped. The 32 frontend
  tests, two Markdown tests, production frontend build, and Ruff passed.

## Juniper Quay live permission check

The local App Builder preview and live providers were used with two separate
Auth0 accounts. Linus Wong is the organization owner and a Leadership project
member. Simmer Space redeemed the employee invitation and linked their own
read-only Google account. Only the Harbor project folder was shared with that
Google account.

| Session | Query | Live result |
| --- | --- | --- |
| Owner | `What did we decide about the Harbor rollout?` | Find returned Slack, Notion, and Drive matches. Ask cited the Slack decision and Drive plan for the December 8 pilot. |
| Employee | `Harbor rollout plan` in Drive | Find returned the plan from the employee's Google connection. |
| Employee | `What did we decide about the Harbor rollout?` | Ask cited the shared Drive plan for December 8. No Leadership title, amount, excerpt, or link appeared. |
| Owner | `18400 contingency reserve` | Find returned three Leadership matches from Slack, Notion, and Drive. Ask cited the private Slack decision for the $18,400 reserve. |
| Employee | `18400 contingency reserve` | Find and Ask each showed zero results. Ask reported insufficient accessible evidence and displayed no Leadership citation. |

The employee's provider prompt only identified the Harbor rollout plan. The
test used file-specific, one-time reads for metadata, content, and release
checks. The original Finance document also denied the employee in Google
Drive. Slack and Notion reads in this preview use the designated owner. After
restarting the listener, the unauthenticated route returned HTTP 401 and a
fresh signed-in Notion search returned the Harbor launch runbook.

For the Python run, `PYTEST_DISABLE_PLUGIN_AUTOLOAD` was `1` and
`PYTHONPATH` included `packages/client-python/src`, `build/relay-slack-deps`,
the bundled server `site-packages` (including `win32` and `win32/lib`),
`apps/relay/trusted`, and `apps/relay/tests`.

- `python -m pytest apps/relay/tests --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short` passed 227 tests. One optional upload test skipped because it requires an explicitly selected disposable engine runtime.
- `node --experimental-strip-types --test apps/relay-ui/test/*.test.mjs` passed 32 tests.
- `npm --prefix apps/relay-ui run test:markdown` passed both Markdown tests. The script runs the bundled test file directly so Node does not exclude it from discovery under `node_modules`.
- `npm --prefix apps/relay-ui run build` passed TypeScript and the production bundle.
- `node scripts/build.js docs:check` passed.
- `node scripts/build.js docs:build` passed. The builder skipped branch-gated node documentation generation.

## Landing and onboarding (2026-11-29)

- `npm --prefix apps/relay-ui run build` passed, including TypeScript.
- `node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test apps/relay-ui/test/*.test.mjs` passed all 26 tests. The Markdown test bundle passed both tests when built into the local QA directory and run with `node --test build/relay-onboarding-qa/markdown-tests.cjs`.
- `apps/relay-ui/node_modules/.bin/rocketride.cmd app verify apps/relay-ui` passed.
- With the bundled Python packages on `PYTHONPATH`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, and loopback access, `python -B -m pytest apps/relay/tests/test_memberships.py --noconftest -p no:cacheprovider -p pytest_timeout --timeout=30 -q` passed all seven tests with an existing pytest configuration warning.
- `node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON build/relay-onboarding-qa/check.mjs` passed in Chrome with simulated Auth0 and membership responses and the actual invite middleware. It checked 1280 and 390 pixel layouts, keyboard focus, sign-up, logout, existing and empty memberships, an unavailable membership request, and invitation reload, account switching, expiry, and cleanup. The screenshots were inspected.
- In a fresh browser profile, the running OSS shell showed the API key screen before Relay mounted. The running preview returned HTTP 404 for `/relay/invite` with its earlier dev configuration. The fixture results cover the new Relay middleware and UI. Live shell sign-up and invitation acceptance still need verification on a staged RocketRide entry.

The docs export check passed when run directly. The builder command stopped
while fetching pnpm metadata because the package registry did not resolve.

### Live local preview follow-up

- Opened a separate RocketRide browser tab with the existing Relay session. Chat opened with a confirmed organization, and switching between organizations worked.
- Created the empty **Relay Onboarding QA 2026-11-29** organization through the running membership service. Relay opened Chat with the new organization selected.
- Reloaded the App Builder worker's generated configuration. The real `/relay/invite` route returned HTTP 200 with its content security policy and displayed the invalid or expired link message when opened without a code.
- The running membership endpoint returned HTTP 401 to both missing and malformed bearer credentials from the preview origin.
- The live RocketRide SDK probe returned ten public apps. Relay was absent from the anonymous catalog, so the signed-out entry did not reach fresh Auth0 sign-up or login.
- The approval check stopped invite creation, and the test organization showed zero pending invitations afterward. The requester deferred live invite creation and acceptance.

## Workspace sidebar (2026-11-29)

The Relay UI build passed with `npm --prefix apps/relay-ui run build`.
`node --experimental-strip-types --test apps/relay-ui/test/*.test.mjs`
passed all 23 tests. The local DOM smoke harness
(`node build/relay-sidebar-smoke.cjs`) passed with synthetic conversations.
It checked navigation between the four sections, opening a saved chat from
another section, focusing the blank composer, first-message save, rename,
delete, reopening after a fresh mount, and Escape with focus return in the
drawer. Headless Chrome rendered the fixture at 1180 × 820 and 500 × 760
and both screenshots were inspected. The first sandboxed Chrome launch
produced no screenshots. The isolated launch with approval rendered both.
The direct docs export drift check passed.

The sidebar startup regression passed in the local DOM harness
(`node build/relay-sidebar-startup-smoke.cjs`). Fresh workspaces opened
on Organizations, Sources, and Account all loaded saved chat titles before
Chat was opened. The harness also checked a list retry and switching
organizations while an earlier list request was pending. No transcript was
requested before switching to Chat. `npm --prefix apps/relay-ui run build`,
the 23 frontend tests, and the direct docs export drift check passed again.

## Saved chats in the organization preview (2026-11-29)

The Relay suite passed 186 tests with one skip for the optional disposable
engine fixture. Run with the Python path and plugin environment from
[Relay polish preview acceptance](#relay-polish-preview-acceptance) and loopback access.

```powershell
python -m pytest apps/relay/tests --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

The saved chat tests used signed synthetic credentials, a fresh HTTPS
listener and a new client session over the same database. They checked
multiple chats, older turns, create and send retries, deletion, isolation
between accounts and organizations, and withholding an answer when an
uncited upload was removed. A mocked Drive adapter confirmed that saved
citations reopen without the issued-citation cache and disappear when
current access is denied. A synthetic Slack test exercised lookup beyond
the recent history window.

```powershell
npm --prefix apps/relay-ui run build
node --experimental-strip-types --test apps/relay-ui/test/*.test.mjs
```

The build and 23 frontend tests passed. Node emitted module-type warnings.
The local DOM smoke harness (`node build/relay-saved-chat-ui-smoke.cjs`)
passed against a synthetic API. It exercised sending, retrying, renaming,
switching, reopening after remount, withheld answers, and deletion. Ruff
format and lint passed for the changed Python files. The first sandboxed
HTTPS run was blocked by Windows socket permissions. A broader initial
test run needed the repo's documented SDK path and pytest plugins. The
final run used those dependencies and loopback access. Live Auth0, live
providers, and a physical second device were outside these fixture tests.

The Markdown test bundle passed both checks when run directly with
`node --test apps/relay-ui/node_modules/.cache/relay-markdown-test.cjs`.
The package script's first Node invocation did not find the newly emitted
bundle. The direct docs export drift check passed. The standard
`node scripts/build.js docs:check` and `node scripts/build.js docs:build`
commands stopped during the workspace dependency installation step, before
running their docs tasks.

## Automatic chat search

The signed-in localhost HTTPS fixture passed using a synthetic token, upload,
and model. “What work can I do today?” returned an open task with a citation
that resolved to the uploaded excerpt. The suite also checked a general
answer with zero provider calls, widening after a failed Slack lookup,
single-source limits, out-of-scope tool requests, and revoked evidence.
Live Gemini separately selected a tool for the work question and replied
directly to the general backlog question. An isolated Chromium run used the
normal Relay composer, a synthetic signed-in user and upload, and live
Gemini. The work question returned the checklist task and the citation
opened. The general backlog question made no search calls.

The signed-in localhost pilot also passed after the listener restarted with
its saved connector configuration. “What work can I do today?” returned
an open task cited to Slack, and Relay rechecked access before showing the
Slack link. “How do I prioritize a backlog?” returned a general answer
without source activity. Startup loaded the saved Notion grant.

From `apps/relay-ui`, `node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON
--test --test-reporter=dot` passed 23 tests and `npm.cmd run build` passed.
Ruff passed on the changed Python files. The Windows sandbox blocked the
local socket pair used by asyncio. With loopback enabled and the environment
from [the preview acceptance run](#relay-polish-preview-acceptance), this
focused run passed 59 tests:

```powershell
python -m pytest apps/relay/tests/test_auto_chat.py apps/relay/tests/test_organization_chat.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_preview_uploads.py apps/relay/tests/test_relay_notion_preview.py apps/relay/tests/test_slack_channel_index.py apps/relay/tests/test_slack_operator_callback.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

After tightening the model instructions to avoid searches for general
questions, the Auto and live chat suites passed again with 15 tests.
The builder's docs commands stopped at the pnpm registry lookup. The direct
docs export check found no drift. A direct Docusaurus build of the staged
content succeeded with the installed dependencies after the sandbox blocked
redirect generation on the first attempt.

## Signed-in workspace screen cache

The isolated React DOM fixtures held Relay requests open with mock Auth0
responses. They covered all four screens, immediate reuse of the organization
list, retained form input and drafts, cancellation of stale requests,
role downgrade, and a fresh workspace on account switch.

In the signed-in localhost preview, all four screens stayed mounted after
their first visit. Account memberships and the Organizations form were
visible on return without organization-loading banners. Chat retained an
unsent synthetic draft after visiting Sources, Account, and Organizations.
The draft was cleared and the preview returned to Organizations.

From `apps/relay-ui`, all 24 frontend tests passed with
`node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test --test-reporter=dot test/*.test.mjs`.
`node ./node_modules/typescript/bin/tsc --noEmit` and App Builder's
`node ./node_modules/rocketride/dist/cli/packages/client-typescript/src/cli/rocketride.js app verify .`
also passed. The package includes 42 files. The repository docs build and
export check passed in the worktree, and the local checkout's
`exportDocs({ projectRoot: process.cwd(), check: true })` check passed.

## Live Slack disconnect and Token Vault denial

The operator approved temporarily disconnecting the existing Slack pilot
link. The Auth0 profile listed its Slack and Drive accounts and offered a
details view. The loopback-only `--test-slack-disconnect` action used the
existing same-user My Account API workflow to disconnect Slack. It required
the designated Relay owner, a unique Slack link, its read scopes, and a
successful Token Vault probe matching the expected Slack member and workspace
before using the delete grant. The interactive delete grant stays in memory.

The live My Account response reported the original Slack grant as `offline`.
After Auth0 confirmed deletion, a second My Account lookup returned no Slack
link. A fresh server-side exchange without an account selector returned HTTP
401 and `federated_connection_refresh_token_not_found`. Relay displayed
**Not connected** with **Connect Slack**. The operator completed reconnect
and the next My Account lookup confirmed a unique offline Slack grant.
Provider-token expiry and live channel permission loss still need verification.

The focused Windows suite below passed all 86 cases, including the one-use
disconnect guard and its rejection of API-only callers. From `apps/relay-ui`,
`node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test test/*.test.mjs`
passed all 24 cases, including explicit-only disconnect authorization and
keeping the delete grant out of persistent storage. Type checking and Ruff
passed.

## Background Slack reads after reconnect

With `--background-provider-reads --slack-single-account-reads`, the listener
enrolled the restored Slack grant using a current verified account snapshot.
The browser returned a live engineering citation and suggested next steps.
Opening the citation rechecked access and exposed the Slack source link.
Both operations made current Token Vault exchanges and matched the expected
Slack workspace and member. Neither triggered a My Account lookup or popup.
A new browser tab showed Slack and Drive Connected. In the other organization,
the live Slack and Drive options were disabled. This was a single live user
across two organizations. Returning to the pilot and choosing **All sources**
produced two Drive citations to Rule Changes and three Slack citations to
engineering in one response.

The loopback fixtures also check the offline grant, backend identity mismatch,
cross-organization rejection, and separation between bindings enrolled with
and without an account selector. The existing Drive binding survived the
storage update. Full Slack token rotation and live channel permission loss
remain open.

The focused Windows command in the background-read pilot section also ran
`nodes/test/tool_auth0/test_connected_accounts.py` and passed all 112 cases.
All 24 frontend tests, TypeScript checking, Ruff, and the Auth0 node README
validator passed. The builder export check stopped during dependency
bootstrap. Running the same export-check action directly reported that
exports were in sync.

## Slack exchange without an account selector

An opt-in loopback probe ran once under the designated Relay owner. In the
real browser, Slack showed Access check paused while Relay was signed in.
**Check connections** triggered the probe without requesting a My Account
token grant or opening a popup. Auth0 returned HTTP 200 and a rotating Slack
user credential. The server verified the expected workspace, member, and
required scopes. Drive remained Connected. The probe persisted no Slack
binding and kept the ordinary Slack status checks in place.

The probe verifies that the normal Relay session can obtain the current
Slack credential. Slack token renewal through provider expiry and refusal
after live disconnect or channel permission loss remain pending.

The [focused Windows suite below](#exact-account-background-read-pilot)
passed all 85 cases after adding the probe. The two added cases cover
one-time execution, rejection of a different employee, provider identity
mismatch, and a simulated Vault rejection after revocation. A successful
probe leaves the normal Slack connection status and stored bindings alone.
Ruff passed for the three changed Python files.

## Exact-account background read pilot

With `--background-provider-reads`, the listener needs a trusted binding for
each provider. Run **Sources → Verify source access** for existing links. The
loopback listener can then verify the selected account using Token Vault,
without the browser obtaining a fresh My Account token. Confirm both sources
by checking connections, searching the approved pilot content, and reopening
the resulting citations. After the My Account 2FA window expires, reopen the
preview in the same profile and repeat the searches and citation checks. For
a disposable test account or file, check disconnect, provider revocation,
and source access removal. Verify that a second identity or organization
cannot reuse that binding.

The listener started with existing organization, Drive, and Notion state.
After the user approved the Auth0 consent screen, a legacy diagnostics
wrapper initially rejected the new exchange options. After the wrapper fix,
the same approval enrolled a single Drive binding. In the browser, Slack
later showed Access check paused while Drive remained Connected. An approved
Drive query returned two live citations, and opening one displayed the
excerpt without a popup. A newly opened tab showed the same provider states.
The listener recorded successful Vault requests without a My Account lookup
during the expiry check. The Slack test verified the linked workspace and
member, but the exact exchange returned HTTP 401 with
`federated_connection_refresh_token_not_found`. No Slack binding was saved.

The sandboxed Python suite could not open a Windows loopback socket pair.
With Windows loopback enabled and pytest plugin autoload disabled, all 83
focused cases passed. The cases include reopening a persisted binding, wrong
identity and organization, scope loss, revoked credentials, preserving exact
exchange options through diagnostics, and denying both
search evidence and a previously issued Drive citation after simulated
provider permission loss. The frontend fixtures passed all 23 cases. Type
checking, the production build, Ruff, and App Builder verification passed.

```powershell
python -m pytest apps/relay/tests/test_relay_provider_reads.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_slack_channel_index.py apps/relay/tests/test_slack_operator_callback.py apps/relay/tests/test_slack_operator.py nodes/test/tool_auth0/test_trusted_protocols.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

## Live Chat smoke test

In the signed-in organization preview, Auto answered a standalone rewrite
without source citations. Enter sent the message, and **Copy answer** reported
success. Shift+Enter inserted a newline. The unsent text and conversation
survived navigating to Sources and back. Chat temporarily disabled the
source picker while it rechecked the previous Slack citations.

An ambiguous team-update request opened the clarification card with general,
all-source, and individual-provider choices. Choosing Slack showed the
provider's searching indicator. The broad wording returned no matching
messages. A more specific request for a Slack engineering draft returned two
live citations and suggested next steps. It did not produce a draft message
to review or copy.

**All sources** returned two citations from the approved Drive document
while Slack was skipped and offered **Verify source access and retry**.
The search did not open a pop-up on its own. All 23 frontend fixture tests
passed with `node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test
test/*.test.mjs` from `apps/relay-ui`.

## Session renewal acceptance gate

From the pilot sign-in screen or **Account**, open **Relay settings**. After
an Auth0 tenant owner verifies rotation, offline access, and the narrow
My Account read policy, enable session persistence and linked-account renewal
for the approved browser profile. Relay reports a missing renewal scope
directly in this mode. Confirm one valid sign-in survives a browser restart
and both Slack and Drive return live citations after the original access
token expires. Also verify sign-out and account switching invalidate saved
sessions across tabs and a provider revocation immediately denies a read.
The operator reports persistent sign-in works. The local browser restored
the workspace on reload. The full provider renewal and revocation gate is
still open. Browser-session generation cleanup and reporting missing read
scopes have synthetic regression coverage.

## Provider verification after session restoration

In the signed-in browser, a silent Sources check paused for both Slack and
Drive. Notion continued to show Connected. An interactive retry using the
same Google test identity timed out before returning from Auth0. Relay now
allows three minutes for the user-initiated popup and keeps verification
available after a popup timeout. The retry reached Auth0's **Authorize App**
screen. The screen did not show granular permissions and was handed to the
operator.

After the operator approved, Sources showed Slack, Drive, and Notion as
Connected. In the designated pilot organization, Slack returned an
engineering citation and suggested next steps. Opening that citation passed
the live access recheck and exposed the original Slack link. Drive returned
two citations to the approved Rule Changes document. Opening the first
citation rechecked and displayed the excerpt. A manual connection check ran
without a popup, and a normal page reload restored the workspace and all
three Connected states. These checks used the newly approved My Account
access. Automatic renewal after it expires and live revocation remain open.

From `apps/relay-ui`, `node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON
--test test/*.test.mjs` passed all 23 tests. The fixture verifies that saved
link hints survive a remount, are scoped to the current identity, clear on a
confirmed unlink, and tolerate disabled storage. The Auth0 fixture verifies
the popup limit and that background timeouts do not prompt for verification.
The local `tsc --noEmit` and Rsbuild production build passed. App Builder
verification passed with `apps/relay-ui/node_modules/.bin/rocketride.cmd app
verify apps/relay-ui` from the repository root.

## Live provider follow-up

After the operator accepted the read-only source-access flow, the real Sources
page displayed Connected for Slack, Drive, and Notion. A second source check in
the same browser tab returned all three Connected without opening a pop-up.
Drive-only Chat returned two approved document citations and reopened one
after an authorization check. Slack-only Chat returned three engineering
citations and later returned two citations with suggested next steps. The
older mechanical marker question returned no matching messages.

Two Slack citation rechecks withheld the link. The Relay listener was passing
Python sets through Token Vault. A focused regression now runs the Slack
response through the actual Token Vault JSON validator. The same suite
covers denial and version changes. With the documented Windows Python paths:

```powershell
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_slack_channel_index.py apps/relay/tests/test_memberships.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=90 --tb=short
python -m ruff check apps/relay/tests/relay_connections.py apps/relay/tests/test_relay_connections.py
```

All 33 focused tests and Ruff passed. The operator restarted only the Relay
listener with its existing state directory and Windows-protected Notion key.
A fresh Notion query returned a live citation without reconnection. The
next Slack query needed Auth0 My Account verification before dispatch, so
the corrected Slack reopen had not yet passed live. A separate new tab
showed localhost consent instead of restoring the employee session. Live
browser-reopen persistence, live provider-level revocation, and a second
real role remain outstanding.

## Live polish acceptance

The running preview showed the designated pilot account and Notion Connected.
An All sources question about the approved Notion page returned a live cited
answer. It listed Slack and Google Drive as skipped and offered a source
verification retry. Clicking the Notion citation reopened the excerpt. The
same Notion question in the other organization returned no citation and kept
the submitted text available to retry. Account displayed both actual Owner
memberships. This was one live identity across two organizations.

In the pilot organization, the browser indexed a synthetic UTF-8 text upload.
Upload-only Chat returned the expected marker and reopened the citation. The
owner removed that file. A read-only SQLite check counted zero rows matching
the exact fixture title. After returning to Chat, the previous answer was
withheld. A fresh upload-only request returned no evidence or citation. Auto
also opened the clarification card for an ambiguous draft and honored the
General answer choice without citations.

The Slack and Drive **Verify source access** flow reached **Authorize App**
after routine sign-in with the existing Google account. Automatic browser
review rejected clicking Accept because the consent page did not show the
exact requested scope. No external provider permissions were changed. Silent
Slack and Drive renewal, valid-session browser reopen, live provider-level
revocation, and a second live identity still need verification. The last
automated runs covered 21 frontend and 100 focused Python fixture tests.

## Reuse of Auth0 source access

From `apps/relay-ui`, `node --test test/*.test.mjs` passed all 21 tests and
`npm run build` passed. App Builder verification passed from the repository
root. The additional fixtures verify silent token reuse, SSO with recent-login
and MFA escalation, no pop-up during background or temporary failures, and
interactive-only acquisition of a new create grant.

In the active browser, Slack and Drive displayed the My Account verification
state while Notion showed Connected. An All sources query reached the live
Notion search indicator. Dev reload interrupted the run before a combined
answer arrived. After the rebuild, the preview rendered and the existing
Relay sign-in opened **Authorize Relay**, confirming that the current
localhost browser still needs first-party app consent on a fresh load. No
signed-in post-rebuild source renewal or combined answer was observed.

## Polish acceptance follow-up

The frontend suite checks that Auth0 consent and verification requirements
offer interactive recovery while timeouts and temporary failures keep an
ordinary retry. Routing fixtures cover general product questions, implicit
team questions, and explicit requests to search company sources.

From `apps/relay-ui`, `node --test test/*.test.mjs` passed all 17 tests and
`npm run build` passed. App Builder verification passed from the repository
root with `apps/relay-ui/node_modules/.bin/rocketride.cmd app verify apps/relay-ui`.
The documentation export library reported zero drift with `check: true`.

Using the `PYTHONPATH` and plugin settings from the preview acceptance run below:

```powershell
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_relay_notion_preview.py apps/relay/tests/test_notion_knowledge.py apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_memberships.py apps/relay/tests/test_authorization.py apps/relay/tests/test_organization_chat.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_preview_uploads.py apps/relay/tests/test_live_chat.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=90 --tb=short
```

The sandboxed run timed out creating a Windows loopback socket pair. The same
suite with loopback access passed all 100 cases against fixtures. The browser
reload encountered a connection refusal. Local checks found the engine and
listener on ports 5565 and 3702 and the preview on IPv6 loopback port 3701.
App Builder rejected the saved CLI credential on an attempted restart. After
adding a temporary IPv4 loopback bridge to the existing preview, a fresh tab
loaded RocketRide Connected/Ready and Relay's Auth0 confirmation screen. Live
session restore, provider renewal and revocation, and second-role browser
checks remain open. An encrypted Notion grant file was present. A live test
is needed to demonstrate renewal.

## General answers after local restart

On 2026-11-27 a disposable HTTPS listener rejected an anonymous request
with HTTP 401 and a signed user from another organization with HTTP 403.
It passed the signed fixture owner's fictional rewrite to the existing
Gemini model and returned usable text with zero citations. The native
RocketRide connection separately rejected the development credential. No
credential or provider response details were recorded.

After the approved restart on port 3702, the open Relay Chat generated a
polite, one-sentence rewrite about a fictional paper kite report. The composer
cleared and no citations appeared. A fresh Notion check offered **Connect
Notion**, as expected for the previous in-memory link. Slack and Drive kept
their linked state and prompted for a renewed Auth0 verification on check.

With the `PYTHONPATH` and pytest plugin settings below, run:

```powershell
python -m pytest apps/relay/tests/test_live_chat.py apps/relay/tests/test_preview_uploads.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_relay_notion_preview.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=75 --tb=short
```

All 30 focused Python and 16 frontend tests passed. The frontend build,
App Builder verification, and direct docs export check passed.

## Chat and Drive recovery retest

On 2026-11-27 in the current Codex preview, submitting `hello` had failed
with an unknown-operation response. After the compatibility fix, Enter
returned the greeting and cleared the composer. A release-review question
under the second organization returned a reply using the running listener.
Separately, Drive showed **Status unavailable** while the listener recorded
My Account HTTP 429. The next status check showed **Connected**. Selecting
Google Drive returned two **Rule Changes** citations, and opening the first
displayed an excerpt with no access error. The listener stayed running,
which preserved its in-memory Notion link.

Run `node --test test/*.test.mjs` and `npm run build` from `apps/relay-ui`.
From the repository root, set `PYTHONPATH` and pytest plugin settings as in
the preview acceptance instructions below, then run:

```powershell
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_preview_uploads.py nodes/test/tool_auth0/test_connected_accounts.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=75 --tb=short
```

All 16 frontend and 47 focused Python checks passed. The Python fixtures
test one lookup for both providers, same-user isolation and HTTP 429
handling. Live Drive recovery used the older listener.

## Relay polish preview acceptance

On 2026-11-27 in the Codex browser, the running loopback preview reused the
test owner's Auth0 account after the existing localhost consent prompt.
Account showed **Relay QA Pine** and **test1**, both with the Owner role. On
first opening Sources, the background check had already put Slack and Drive
in **Verify your Auth0 session** and reported Notion **Not connected**. In
Chat, submitting `Draft an onboarding checklist` with Enter opened the
question card. Choosing Google Drive kept that exact prompt ready to retry.
An explicit **Rule Changes** Drive question stopped during Auth0 My Account
verification. The verification popup returned from Google without a usable
My Account token. No provider search was dispatched. A hot reload returned
the profile to `consent_required` under its existing memory configuration.
At 390 × 780 the browser reported no horizontal overflow, the composer fit,
and Tab moved from the textarea to Send. Reverse Tab reached the primary
Auth0 action from the account switch control.

The browser approval review blocked opening the Auth0 administration
dashboard and a subsequent consent action. Dashboard settings, silent
provider renewal, browser-process reopen, cross-tab sign-out, a second live
role, and the new listener paths remain pending in the signed-in browser.
Earlier live results below cover Drive and Notion retrieval and reopened
citations under the pilot identity.

Run the focused suites from the repository root with local loopback socket
access. Provider calls, signed identities, and model callbacks in these
suites use synthetic fixtures.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_relay_notion_preview.py apps/relay/tests/test_notion_knowledge.py apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_memberships.py apps/relay/tests/test_authorization.py apps/relay/tests/test_organization_chat.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_preview_uploads.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=90 --tb=short
apps/relay-ui/node_modules/.bin/rocketride.cmd app verify apps/relay-ui
```

From `apps/relay-ui`, use `node --test test/*.test.mjs` and `npm run build`.
All 15 frontend tests passed with Node's module-type warning. The production
build and App Builder verification passed. With the documented `PYTHONPATH`,
all 96 focused Python tests passed. A 31-test provider and upload rerun also
passed. The first Python run omitted the packaged `win32` paths and failed 16
Drive cases. Ruff lint and format checks passed for the changed Python files.
The direct docs export check passed. The builder docs commands entered the
workspace dependency bootstrap, which needed the unavailable pnpm registry.

The Node suite checks cache restoration, stale-tab isolation, the interactive
scope, ten representative Auto prompts, partial results, and citation numbers.
Existing membership integration tests cover two organizations, multiple signed
fixture roles, and project mutation denial for an ordinary employee. The new
preview tests exercise encrypted grant rotation and revocation, upload-only
scope, and a general rewrite with zero retrieval calls. No model was changed.

## Private Notion page pilot

The browser verified the private **Relay Notion Pilot Test** page and its
synthetic code. The new listener reported Notion search enabled for the
designated owner and page. Browser approval review blocked the first OAuth
submit at Notion's consent dialog. The workspace picker selected **Relay
Local Test** and the displayed redirect was `https://localhost:3702/notion/callback`.
After explicit owner approval, the connection check returned **Connected**.
The initial live question returned no evidence. After updating the trusted
adapter to match native Notion page references, a fresh connection and Chat
answer returned the saved code and handoff time from **Relay Notion Pilot
Test**. The citation reopened the excerpt. The same owner tried the question
in **test1**, which returned no live content or citation. Returning to
**Relay QA Pine** restored the answer after another access check.

The following run passed 64 tests with Windows loopback sockets available.
The 11 frontend tests, TypeScript and Rsbuild, Ruff, App Builder packaging,
and the direct documentation export check also passed.

```powershell
python -m pytest apps/relay/tests/test_relay_notion_preview.py apps/relay/tests/test_notion_knowledge.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_drive_knowledge.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

## Local pilot smoke retest

**Check Notion connection** showed Connected. A live Drive question in
**Relay QA Pine** returned two **Rule Changes** citations and reopened an
excerpt. The same account tried the question from **test1**, which showed
that live Drive search was unavailable and returned no Drive citation.
Switching back restored the Drive answer after rechecking source access.
This browser run exercised two organizations under one signed-in account.
The signed fixture tests exercised multiple identities and passed all 37
cases. Live Notion page answers and a second real account remain pending.

```powershell
python -m pytest apps/relay/tests/test_relay_notion_preview.py apps/relay/tests/test_notion_knowledge.py apps/relay/tests/test_memberships.py apps/relay/tests/test_organization_chat.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

## Approved-folder Drive pilot

On 2026-11-26 the linked account opened the user-approved **Relay Test**
folder in Google Drive. It contains **Rule Changes**. The designated owner
asked about it in local Chat. After confirming the existing Auth0 session,
the browser displayed a live answer with two numbered Drive citations. The
first citation reopen saw HTTP 429 from Auth0 My Account and withheld the
excerpt. The Drive adapter now performs one My Account check per delegated
read. Retained turns share one read per file version during history checks.
The retest successfully opened the **Rule Changes** citation excerpt.
Clearing the local approved folder file withheld the citation and hid the
affected answer, and restoring it produced a fresh cited answer. No Google
sharing settings changed. The final focused Python run passed 37 tests,
covering the Drive adapter, pilot folder approval, designated identity and
organization, numbered citations, and denial. The first listener restart
needed the existing `build/relay-slack-deps` Python path. The successful
restarts preserved SQLite data and cleared the in-memory Notion link.

```powershell
python -m pytest apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_relay_connections.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

## Local Drive Chat acceptance

On 2026-11-26, asked the signed-in **Relay QA Pine** Chat for the code in
the **Relay Integration Test** Google Doc and a Drive citation. Before the
fix, Chat displayed the Slack verification marker and Slack citations. After
the UI fix, the running App Builder preview returned **Live Google Drive
search is unavailable in this preview** on an explicit Drive test question.
The regression test covers Drive wording and URLs and ordinary Slack intent.
Google Cloud reported `drivemcp.googleapis.com` enabled for the test project.
Opening the exact synthetic fixture directly in Google Docs as the linked
pilot account returned **You need access**. No delegated file read or Drive
citation passed this test. Use a fixture the linked member can open and the
protected Drive adapter before repeating the acceptance question.

From `apps/relay-ui`, `node --test test/*.test.mjs` passed nine tests and
`npm run build` passed. From the root,
`apps/relay-ui/node_modules/.bin/rocketride.cmd app verify apps/relay-ui` passed.

## Local Drive status after verification

On 2026-11-26, after Google consent, local Relay Sources showed **Connected**
for Google Drive, Slack, and Notion. The existing listener's sanitized
diagnostics recorded `POST connect` HTTP 201, `POST complete` HTTP 201, and
`GET accounts` HTTP 200 with the expected shape. Relay requires a single
listed Google account with `drive.readonly` before marking it connected.
No Drive folder listing, file read, or Chat answer was verified in this flow.

On 2026-11-26, the signed-in Codex browser showed Slack and Notion
**Connected** and Drive **Status unavailable**. **Check connections** ran
without opening an Auth0 prompt. The running localhost listener's sanitized
diagnostics recorded HTTP 200 with the expected accounts shape for Slack,
then HTTP 400 for the Google account lookup. The Auth0 dashboard confirmed
`google-oauth2` was enabled for Relay with development keys, authentication
only, and **Drive.ReadOnly** unchecked. This was a live status check. Google
consent, Token Vault exchange, and Drive retrieval remain unverified. Once
the owner completes [Google setup](HANDOFF.md#google-drive), retry Sources
and record the badge, consent result, and a separate delegated Drive read.
Google Cloud's API details page for the test project showed **Enabled**
after turning on the Google Drive API. The completed OAuth consent screen
showed External, Testing, and zero test users. The Data Access page showed
the saved `drive.readonly` scope. Browser approval review rejected the
initial creation attempt. Following explicit approval the Google dashboard
showed **OAuth client created**. Auth0 credential entry and local Relay
Drive status with the new client remain unverified.
On the next retry, the Auth0 dashboard showed Authentication and Connected
Accounts enabled together and **Drive.ReadOnly** selected. Google Cloud
showed zero test users. The first Relay sign-in confirmation timed out. A
prompt retry signed into the pilot organization and Sources showed Notion
**Connected**. **Check connections** reached live Auth0 Universal Login for
My Account step-up. No new authenticated status or Drive consent was observed.
Google returned `403 access_denied` for the designated account while the
test-user list was empty. The user approved adding that account. Google
Cloud displayed it in the saved **Test users** list with the app still in
Testing. An immediate fresh retry still returned HTTP 403. Compared the
account shown on the new Google error page with the saved tester and the
request's OAuth client ID with the client listed in `rrTest`. Both matched.
A later fresh attempt reached Google's account chooser and then the
unverified-app warning for the allowlisted account. Google consent and
Relay's **Connected** status remain pending.
With the [Windows Python paths](#release-regression-run), 34 focused Drive
and Relay connection tests passed outside the sandbox. The first sandboxed
run timed out creating a Windows loopback socket pair.

```powershell
python -m pytest apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_relay_connections.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

The `node scripts/build.js docs:check` wrapper stalled and was stopped.
The same `docs:check` action run directly from
`docs/docusaurus/scripts/tasks.js` reported `Docs exports in sync`.

## My Account verification retry

On 2026-11-26, the signed-in Codex preview displayed **Connected** for
Notion and **Verify your Auth0 session to check this connection** for
Drive. Clicking **Check connections** opened an Auth0 **Log in | Relay**
popup. No authenticated Google connection status was observed before handing
the sign-in back to the user. App Builder packaging, the direct docs export
check, and the following frontend commands passed from `apps/relay-ui`.
The eight tests include coverage for fresh My Account authorization and
read-only status scope.

```powershell
./node_modules/.bin/tsc.cmd --noEmit
node --test test/*.test.mjs
./node_modules/.bin/rsbuild.cmd build
```

## Local Auth0 and connector checks

On 2026-11-26 the running listener was restarted with its existing pilot
SQLite state and `--link-drive`. It bound to `127.0.0.1:3702`, reported the
Slack test enabled, and returned HTTP 401 for an anonymous request. The
Codex browser saved the public Relay Auth0 settings and opened Auth0's
**Authorize Relay** prompt from the new **Continue with Auth0** flow. Live
Google and Notion consent were outside the verified result.
The second listener restart used the same SQLite state and enabled the new
**Relay Local Test** Notion workspace. The new callback page returned HTTP
200 and anonymous Notion status returned HTTP 401.
In the signed-in workspace, Sources showed **Connect Notion**. Selecting it
registered the preview OAuth client and reached Notion's live consent screen.
The workspace selector contained **Relay Local Test**, and the displayed
redirect was `https://localhost:3702/notion/callback`. No consent was submitted
and no provider token exchange result was observed. The independent Google
and Slack status check requested interactive Auth0 verification.

With the [same Windows Python paths](#release-regression-run) and loopback
socket access, the following command passed 60 tests. The Notion callbacks
use a real disposable HTTPS listener with signed synthetic Auth0 callers
and mocked registration, token exchange, and workspace identity. They cover
PKCE, replay, wrong origin and issuer, wrong Relay member, expired state,
wrong workspace, and changed person. Ruff, seven frontend tests, TypeScript
and Rsbuild passed.

```powershell
python -m pytest apps/relay/tests/test_relay_notion_preview.py apps/relay/tests/test_slack_operator_callback.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_notion_knowledge.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=45 --tb=short
```

The full command in the [release regression run](#release-regression-run)
passed 142 tests with the existing disposable engine. The direct docs export
check and App Builder packaging also passed.

## Retained Chat and source setup regression

On 2026-11-25 the same PowerShell command from the
[release regression run](#release-regression-run) passed **140 tests** with
the disposable engine, synthetic Auth0 identities, and provider fixtures.
TypeScript, seven frontend tests, Rsbuild, Ruff, App Builder verification,
and the direct `docs:check` action passed. The browser reached the actual
localhost Relay sign-in page in the in-app browser. Silent restoration
returned `consent_required`, so no new signed-in provider calls ran.

The signed HTTPS tests recheck a retained indexed upload and a sample source,
then deny both after project removal. The same references fail in a second
organization, and an unauthenticated request gets HTTP 401. Slack fixtures
exercise matching message versions, edits, deleted messages, workspace and
account changes, channel access and FGA revocation. The picker tests verify
admin-only discovery, rejection of unlisted channels, project assignment,
source removal, and a disabled legacy marker route in selection mode.
Drive and Notion fixtures verify admin selection against the delegated
provider and require separate FGA access before the selected content appears
in answers. Notion citation tests deny edited, inaccessible, and unlinked
pages and pages excluded by project removal.

For browser acceptance, follow the [local pilot](HANDOFF.md#continue-the-local-pilot).
Confirm that a denied or unverifiable old answer has no visible answer,
citation, or copy button. In Slack, history rechecks at most six channels
and the latest 50 messages per channel and withholds content outside that
window. The preview retains the latest ten turns and a draft per organization
in the signed-in tab. Production retention and provider rate limits remain
release checks.

## Release regression run

On 2026-11-25 the existing local engine responded at `127.0.0.1:5565`, the
App Builder organization URL returned HTTP 200, and a credential-free POST
to the loopback HTTPS organization endpoint returned HTTP 401 with `{}`.
The browser tool could not verify the active Chrome URL and stopped before
any authenticated flow. Previously recorded live Slack results remain in
their original entries.

From the repository root, use the existing disposable runtime without an
`.env` file and its warmed tokenizer/cache fixtures. The final full run
passed 127 tests with no skips, including the packaged engine, loopback
HTTPS, synthetic Auth0 identities, and simulated providers. Its first
attempt without the packaged PyWin32 paths failed during MCP setup. An
intermediate full run passed 126 tests and hit a Windows TLS disconnect in
the callback test. The HTTPS fixtures now connect to the IPv4 listener
directly and verify the certificate while sending the expected localhost
Host. Preview responses finish reading the bounded request and declare the
response length. Scope and provider decisions in these tests use fixtures.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:RELAY_TEST_ENGINE = (Resolve-Path 'build/auth0-isolated-runtime/server/engine.exe').Path
$env:UV_CACHE_DIR = (Resolve-Path 'build/auth0-test-uv-cache').Path
$env:TIKTOKEN_CACHE_DIR = (Resolve-Path 'build/relay-tokenizer-cache').Path
$relayRunDir = 'build/relay-upload-engine-' + [Guid]::NewGuid().ToString('N')
python -m pytest apps/relay/tests --basetemp $relayRunDir --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=590 --tb=short
```

The membership coverage includes two organizations, a wrong verified email,
single use, concurrent redemption, expiry, admin revocation, demotion,
legacy SQLite reopening, and project access for Manager, Employee, and
Intern. The source and upload checks exercise audience updates, indexing,
removal, a cited draft, and denial after the relevant grant changes. The
member-scoped Drive tests use the MCP SDK and a mock transport to verify
both answer and citation denial. The upload fixture also reopens the upload
and membership databases before retrieving a saved citation.

From `apps/relay-ui`, `./node_modules/.bin/tsc.cmd --noEmit`,
`node --test test/*.test.mjs`, and `./node_modules/.bin/rsbuild.cmd build`
passed. From the root, `apps/relay-ui/node_modules/.bin/rocketride.cmd app verify apps/relay-ui`
passed for `local.relay`. The production build retains the disabled sign-in
screen until a protected deployment and managed Auth0 configuration exist.
Ruff lint and format checks passed on the changed Python files.
The export check passed by invoking the `docs:check` action directly. Both
builder invocations stopped at dependency bootstrap because the registry DNS
lookup for pinned pnpm 10.33.0 failed. The full documentation site build did
not run.

Release acceptance still requires browser sign-in and restoration, actual
email delivery and redemption, provider approvals and pickers, operational
storage and credential isolation, and a two-user, two-organization live
pilot. Verify Drive revocation both by reopening the citation and asking a
new question. Verify search and citation denial after disconnect and project
removal. Recheck retained conversation text when grants change.
[Release checklist](ROADMAP.md#first-release-checklist)

## Chat layout and answer controls

On 2026-11-25, asked “What’s a task I can do?” in **Relay QA Pine** and
verified the updated answer layout with next steps and live Slack citation
chips. Activated **Copy answer** with Enter and observed the checkmark and
**Copied** confirmation. Opened **View sources**, verified Slack displayed
**Connected**, and returned to the existing conversation. Visually checked
the layout in the in-app browser at its existing 614-pixel viewport width.

```powershell
Push-Location apps/relay-ui
try {
    node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

All six frontend tests, TypeScript and Rsbuild passed.

## Chat history across workspace navigation

On 2026-11-25, sent two questions in **Relay QA Pine** through the normal
composer. Both completed answers remained visible with their citations.
Typed a new draft, opened Sources, and returned to Chat. The conversation
and exact draft were restored. Switching to `test1` showed an empty
conversation. Switching back restored both answers and the draft. The
composer was hidden while Sources was open.

```powershell
Push-Location apps/relay-ui
try {
    node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

All six frontend tests, TypeScript and Rsbuild passed.

## Cited next steps in live Slack Chat

On 2026-11-25, asked “what's a task i can do” in **Relay QA Pine** after
reloading the local listener with its existing preview state. The live
summary identified the missing weight table and the ongoing route checks.
**Suggested next steps** displayed the two proposals with the matching
weight table
and alternate routes citations.

The backend test verifies that open work is ranked ahead of ongoing work,
the summary preserves the deadline, and revocation removes both suggestions
and citations. The frontend test verifies proposal citation mapping.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;build/relay-slack-deps;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_slack_channel_index.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=60 --tb=short
python -m ruff check apps/relay/trusted/slack_brief.py apps/relay/trusted/slack_channel_index.py apps/relay/tests/test_slack_channel_index.py
python -m ruff format --check apps/relay/trusted/slack_brief.py apps/relay/trusted/slack_channel_index.py apps/relay/tests/test_slack_channel_index.py
Push-Location apps/relay-ui
try {
    node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

Twenty-one Python tests and six frontend tests passed. Ruff, TypeScript and
Rsbuild passed.

## Chat session verification on demand

On 2026-11-25, sent “mechanical slack message” in the organization preview
when Auth0 required verification. Chat displayed **Verify Slack access and
retry**, preserved the question, and opened no tab on send. Selecting the
button opened Auth0. After the existing account was verified, the mechanical
answer returned with its Slack citation. Sending “engineering slack message”
with Enter immediately afterward returned an engineering citation and opened
no tab. The non-organization preview passed TypeScript and bundling checks.

```powershell
Push-Location apps/relay-ui
try {
    node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

All six frontend tests, TypeScript, and Rsbuild passed.

## Slack organization selection in Chat

On 2026-11-25, opened the signed-in Chat in `test1` and submitted
“mechanical slack message.” Chat stayed in `test1` and offered **Switch to
Relay QA Pine**. Clicking it selected the organization labeled **Live
Slack** and preserved the draft. Pressing Enter returned the recent
mechanical update with a live Slack citation.
The listener was restarted with its existing preview databases before the
check.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;build/relay-slack-deps;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_slack_channel_index.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=60 --tb=short
python -m ruff check apps/relay/trusted/chunk_retrieval.py apps/relay/trusted/slack_channel_index.py apps/relay/tests/test_slack_channel_index.py
python -m ruff format --check apps/relay/trusted/chunk_retrieval.py apps/relay/trusted/slack_channel_index.py apps/relay/tests/test_slack_channel_index.py
Push-Location apps/relay-ui
try {
    node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

Twenty Python tests and six frontend tests passed. Ruff, TypeScript, and
Rsbuild passed.

## Automatic connection status in Sources

On 2026-11-25, navigated from Chat to Sources in the signed-in local preview.
The connection moved from **Checking connection…** to **Connected**, the
Slack verification button appeared, and no popup opened. The local listener
logged a successful My Account status read. It also logged a previous
HTTP 429, which the preview treated as a temporary unavailable status.
Browser verification covered navigation in an existing session.

```powershell
Push-Location apps/relay-ui
try {
    node --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

All six tests passed with existing module-type warnings. TypeScript and
Rsbuild passed.

## Permission-aware Slack Chat

On 2026-11-25, in **Chat → Relay QA Pine**, the verified test member entered
“whats going on in the engineering channel”. The browser displayed an
engineering design update with a live engineering message citation.
The follow-up “What is the target vehicle weight in #engineering?” returned
the target weight with the same citation.
The local listener recorded a successful Token Vault exchange, matching Slack
workspace and member, and a successful history read. A development FGA probe
with a synthetic subject and resource verified that the contextual check
allowed an otherwise denied request and that access was denied again when
the context was omitted. No stored relationship was written.

Nineteen focused Python tests passed, including channel selection, permission
changes, long-message chunk retrieval, and caller/organization restrictions.
Six frontend tests, TypeScript, the production frontend build, and Ruff lint
passed.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;build/relay-slack-deps;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_slack_channel_index.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=60 --tb=short
ruff check apps/relay/trusted/chunk_retrieval.py apps/relay/trusted/slack_channel_index.py apps/relay/tests/relay_connections.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_slack_channel_index.py
Push-Location apps/relay-ui
try {
    node --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

## Live Slack in organization Chat

On 2026-11-25, the existing listener ran with `--organization-preview
--verify-mechanical` and the local source map's `mechanical_organization_id`
set to the verified test member's organization. In the signed-in App Builder
preview, **Chat → Relay QA Pine** accepted “What is the Slack test marker in
#mechanical?” through the normal composer. Relay read live Slack history and
displayed `RELAY-MECH-4821` with the real message citation. The same question
was unavailable in the other organization. The regular sample handbook
question still returned its local upload citation.

The follow-up tests exercise account and organization restrictions, membership
changes during the request, and citation URL validation. All 28 Python tests
passed in 105.49 seconds with local socket access. All six frontend tests,
TypeScript, the production build, and Ruff lint and formatting passed.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;build/relay-slack-deps;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator.py apps/relay/tests/test_memberships.py apps/relay/tests/test_preview_uploads.py apps/relay/tests/test_preview_sources.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=180 --tb=short
ruff check apps/relay/tests/relay_connections.py apps/relay/tests/test_relay_connections.py
ruff format --check apps/relay/tests/relay_connections.py apps/relay/tests/test_relay_connections.py
Push-Location apps/relay-ui
try {
    node --experimental-strip-types --test test/organization-chat.test.mjs test/authDiagnostics.test.mjs test/synthetic-demo.test.mjs
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

## Mechanical Slack acceptance setup

On 2026-11-25, the existing read-only `FgaClient` authenticated to the pinned
development store and model. `list_objects` for the saved Auth0 subject
returned zero viewable documents, `read_tuples` for
`document:slack-mechanical` returned zero direct relationships, and
`check` for `user:relay-slack-mechanical-test` with `can_view` returned
`False`. The local `configure_chat(None, None, None)` readiness probe
reported the missing Token Vault client after staging the one-channel
mapping in ignored `build/relay-chat-sources.json`. No Slack history or
model calls were made.

After approval, the FGA dashboard showed the new development-only tuple.
The first post-write read did not confirm it. A follow-up check compared the
tuple's subject, relation and object and found exactly one direct,
unconditional `viewer` relationship for the resource. `can_view` was true
for the mapped test identity and false for an unrelated test identity. The
Token Vault client secret is still required before the Slack test can run.

Once the user supplied the secret, the loopback listener loaded the
configuration with `--organization-preview --verify-mechanical` and retained
the existing preview databases. **Sources → Check connections → Verify
Slack test message** reached the signed-in route and returned HTTP 403. The
saved mapping uses an Auth0 database identity. The fresh login log showed
`google-oauth2`. The request stopped at the designated identity check, before
Token Vault exchange, Slack history, or citation generation.

The verification action runs only when explicitly enabled. It searches
for the fixed fictional marker in the approved channel and returns a
deterministic citation without calling the model. Fifteen focused Python
tests passed in 3.55 seconds using the command below with the new fixture
and identity gate tests. Ruff, TypeScript, and the production build passed.

The user later approved the Google-backed Auth0 test identity. The next live
check reached connected-account scope validation and reported missing Slack
channel-read permissions before exchange or history. The Sources page now
starts a separate read-scope consent request for that identity. A mock
callback test confirms the second request carries the read scopes only, the
same user must finish it, and an unrelated identity is denied. The expanded
command below passed all 16 tests in 2.78 seconds.

The live read-consent callback returned HTTP 201 at initiation and completion.
The subsequent check received HTTP 200 from Token Vault. Slack reported a
valid delegated user in the approved workspace whose member ID differed
from the saved test binding. The local binding was updated from the verified
provider result for the same Auth0 user and workspace. The next check
verified workspace and member, read channel history, and displayed
`RELAY-MECH-4821` with a real Slack message citation. No model was called.
The expanded command below passed 16 tests in 0.58 seconds after the final
binding change. Ruff lint and formatting passed.

All 13 focused tests passed in 0.71 seconds:

```powershell
$env:PYTHONPATH = 'packages/client-python/src;build/relay-slack-deps;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator.py apps/relay/tests/test_relay_connections.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=60 --tb=short
```

## Slack account linking in the organization preview

The local listener allows Slack account status and linking for the signed-in
employee in organization preview mode. It checks that the Relay and Auth0
My Account tokens identify the same employee, requests `identity.basic`, and
completes only a matching, single-use callback. Live chat and Drive linking
remain disabled in this mode. The FGA store contains handbook tuples, and
the development Auth0 tenant already enables the Slack Connected Accounts
connection for the Relay SPA.

Run from the repository root with loopback socket access:

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_relay_connections.py apps/relay/tests/test_slack_operator_callback.py --noconftest -q -p pytest_timeout --timeout=120 --tb=short
ruff check apps/relay/tests/relay_connections.py apps/relay/tests/test_relay_connections.py
ruff format --check apps/relay/tests/relay_connections.py apps/relay/tests/test_relay_connections.py
```

All eight tests passed in 31.08 seconds with an existing pytest configuration
warning. Ruff lint and formatting passed. The Relay TypeScript check and
Rsbuild production bundle also passed, along with five frontend tests.

The running browser preview showed **Connect Slack** and the restarted
listener loaded the preserved organization and upload databases. The first
live status check reached Auth0 My Account authorization, where the tenant
rejected the existing login for insufficient authentication assurance. The
registered localhost callback and web origin were present. Relay now starts
a fresh interactive Auth0 login when no My Account token is cached and
recognizes the Auth0 assurance error without echoing provider details. The
user completed the interactive flow. A subsequent **Check connections**
request in the signed-in preview showed **Slack — Connected**, confirming
Auth0 account discovery for the same Relay user. This check did not request
Slack messages.

## Preview layout and chat

On 2026-11-25, the original organization page contained 2,326 pixels of
content in a 646-pixel shell with clipped overflow. After the layout change,
wheel input scrolled the Organizations page to its Members roster. The same
check passed at 390 by 640 pixels without horizontal overflow. The browser
verified the Sources page, organization selection across page changes, a
four-citation draft sent with Enter, a visible composer while the answer
scrolled, and sample prompts after an unmatched question.

From `apps/relay-ui`, the typecheck, build, and all five frontend tests passed.
Node reported its existing module-type warnings. From the repository root,
App Builder verified the 29-file Relay package.

```powershell
node .\node_modules\typescript\bin\tsc --noEmit
.\node_modules\.bin\rsbuild.cmd build
node --experimental-strip-types --test test/organization-chat.test.mjs test/synthetic-demo.test.mjs test/authDiagnostics.test.mjs
```

```powershell
.\apps\relay-ui\node_modules\.bin\rocketride.cmd app verify relay
```

## Local release verification

On 2026-11-25, the running App Builder preview served the Relay UI against
the local RocketRide engine. The Relay preview endpoint rejected unsigned
requests both directly and through the App Builder proxy. The user completed
interactive Auth0 sign-in. Silent session restoration in the embedded
localhost browser had returned `consent_required` before sign-in.

In a new fictional organization, the browser check created a project,
selected sample Drive, Slack and Notion sources, and produced a draft with
four numbered citations including the seeded admin upload. Opening the
Drive citation displayed its rehearsal time. The project-only Slack excerpt
was absent before the project grant, appeared with a citation after the
grant, and was absent again after revocation. The live Auth0 session used
the organization test listener with fictional sources and simulated FGA.

Run the local regression checks from the repository root:

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests nodes/test/tool_auth0/test_trusted_primitives.py --ignore=apps/relay/tests/test_upload_engine.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=180 --tb=short
node --experimental-strip-types --test apps/relay-ui/test/organization-chat.test.mjs apps/relay-ui/test/synthetic-demo.test.mjs apps/relay-ui/test/authDiagnostics.test.mjs
ruff check apps/relay/trusted apps/relay/tests
ruff format --check apps/relay/trusted apps/relay/tests
.\apps\relay-ui\node_modules\.bin\rocketride.cmd app verify relay
Push-Location apps/relay-ui
try {
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

Run the packaged upload and mixed-source retrieval fixture separately with a
fresh `--basetemp`. It starts its own loopback engine and simulated model
using the [packaged fixture command](#milestone-6-combined-organization-chat).

All 130 Python regression tests passed in 162.22 seconds without skips. The
packaged engine fixture passed in 87.61 seconds. It covered upload chunking
and embedding, cited answers, mixed upload and Drive retrieval, FGA denial,
and project revocation. All five frontend tests passed with Node's existing
module-type warnings. Ruff lint and formatting, TypeScript, the production
build, and App Builder source verification (29 files) all passed.

## Local preview member roles

Run from the repository root with localhost socket access. The tests use
signed synthetic identities and local TLS. The HTTPS case verifies that
promotion and demotion take effect with the same API token through the
preview route. The direct membership test also checks owner, admin and
cross-organization restrictions and invalidation of pending invitations.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_memberships.py apps/relay/tests/test_preview_sources.py apps/relay/tests/test_preview_uploads.py apps/relay/tests/test_organization_chat.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=180 --tb=short
node --experimental-strip-types --test apps/relay-ui/test/organization-chat.test.mjs apps/relay-ui/test/synthetic-demo.test.mjs apps/relay-ui/test/authDiagnostics.test.mjs
$paths = 'apps/relay/trusted/memberships.py','apps/relay/tests/relay_organizations_preview.py','apps/relay/tests/test_memberships.py'
ruff check @paths
ruff format --check @paths
Push-Location apps/relay-ui
try {
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build --mode development
    rg -l -F 'set_member_role' dist/static/js
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

A jsdom smoke check mounted the Organizations component with simulated
Auth0 and network replies. It verified promotion and demotion, preservation
of the selected project, and role controls visible only to owners. A live
Auth0 browser session was outside these checks.

On 2026-11-25, all 17 Python tests passed in 99.87 seconds and all five Node
tests passed with the existing module-type warning. Ruff lint and formatting,
TypeScript, and both Rsbuild modes passed. The development bundle contained
the role-change operation.

## Milestone 6 preview uploads

Run from the repository root using local socket access. The HTTPS test uses
fictional UTF-8 text, synthetic signed tokens and local TLS. It indexes a
project file, retrieves it through combined Chat, and checks its citation
before and after revocation. The direct preview tests cover removal,
stale versions, cross-organization access, and unsupported files.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_preview_uploads.py apps/relay/tests/test_preview_sources.py apps/relay/tests/test_memberships.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_organization_chat.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator_callback.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=180 --tb=short
node --experimental-strip-types --test apps/relay-ui/test/organization-chat.test.mjs apps/relay-ui/test/synthetic-demo.test.mjs apps/relay-ui/test/authDiagnostics.test.mjs
$paths = 'apps/relay/trusted/upload_rag.py','apps/relay/tests/relay_preview_uploads.py','apps/relay/tests/relay_chat_preview.py','apps/relay/tests/relay_organizations_preview.py','apps/relay/tests/relay_connections.py','apps/relay/tests/test_preview_uploads.py','apps/relay/tests/test_preview_sources.py','apps/relay/tests/test_memberships.py'
ruff check @paths
ruff format --check @paths
Push-Location apps/relay-ui
try {
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build --mode development
    rg -l -F 'Upload and index' dist/static/js
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

An ad hoc jsdom smoke check mounted Organizations with a simulated Auth0
hook and network responses. It verified the file picker, file type rejection,
submission of UTF-8 text and a project ID, the indexed list, versioned
removal, and the member view. The preview checks used a test embedder and
simulated FGA.

The final run passed all 26 Python tests in 121.56 seconds. All five Node
tests passed with the existing module-type warning. Ruff lint and formatting,
TypeScript, and both Rsbuild modes passed.

The initial HTTPS run lost its loopback connection during the
unauthenticated-request check. A standalone retry reached chat and found
that two unrelated words shared an embedding bucket. Preview retrieval now
requires an exact term match before passing an indexed excerpt to Chat. The
regression uses the original unrelated question and uploaded text.

The packaged engine upload fixture also passed in 25.87 seconds after the
upload management changes. It used the disposable engine and loopback model
simulator. See the [packaged fixture command](#milestone-6-combined-organization-chat).

## Milestone 6 preview source management

Run from the repository root using local socket access. The direct request
test uses signed synthetic identities and the scoped SQLite store. The
HTTPS test adds all four connected-source fixtures through administrator
requests before running the draft and project revocation checks.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_preview_sources.py apps/relay/tests/test_memberships.py apps/relay/tests/test_organization_chat.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator_callback.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=150 --tb=short
node --experimental-strip-types --test apps/relay-ui/test/organization-chat.test.mjs apps/relay-ui/test/synthetic-demo.test.mjs apps/relay-ui/test/authDiagnostics.test.mjs
$paths = 'apps/relay/tests/relay_preview_sources.py','apps/relay/tests/relay_chat_preview.py','apps/relay/tests/relay_organizations_preview.py','apps/relay/tests/test_preview_sources.py','apps/relay/tests/test_memberships.py'
ruff check @paths
ruff format --check @paths
Push-Location apps/relay-ui
try {
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build --mode development
    rg -l -F 'Sample sources' dist/static/js
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

On 2026-11-25, all 16 Python tests passed in 110.62 seconds and all four
Node tests passed with the existing module-type warning. Ruff lint and
formatting, TypeScript, and both Rsbuild modes passed. The development
bundle contained the source controls.

An ad hoc jsdom smoke check mounted the actual Organizations component with
simulated Auth0 and network responses. It verified that the project-only
source requires an explicit choice, that add/remove updates its row, and
that a regular member never requests the admin catalog. These suites did
not use real Auth0 browser sign-in or live provider data.

## Milestone 6 local organization chat preview

Run from the repository root. The Python suite needs localhost socket access
and uses synthetic signed tokens and local TLS. The frontend checks use the
installed dependencies in the Relay workspace.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_memberships.py apps/relay/tests/test_organization_chat.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_slack_operator_callback.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=150 --tb=short
node --experimental-strip-types --test apps/relay-ui/test/organization-chat.test.mjs apps/relay-ui/test/synthetic-demo.test.mjs apps/relay-ui/test/authDiagnostics.test.mjs
$paths = 'apps/relay/tests/relay_chat_preview.py','apps/relay/tests/relay_organizations_preview.py','apps/relay/tests/relay_connections.py','apps/relay/tests/test_memberships.py'
ruff check @paths
ruff format --check @paths
Push-Location apps/relay-ui
try {
    node .\node_modules\typescript\bin\tsc --noEmit
    .\node_modules\.bin\rsbuild.cmd build --mode development
    rg -l -F 'Organization preview with fictional sources' dist/static/js
    .\node_modules\.bin\rsbuild.cmd build
} finally { Pop-Location }
```

On 2026-11-25, 15 Python tests passed in 98.96 seconds. The HTTPS fixture
verified the four-source draft, rejection of a caller-supplied role,
cross-org citation denial, and access loss after project or member removal.
All four Node tests passed with the existing module-type warning. Ruff lint
and formatting passed. The `pnpm --filter local-relay run build` attempt
was stopped after producing no output. TypeScript and both Rsbuild modes
passed directly, and the preview component was present in the development
bundle. An ad hoc jsdom smoke test transpiled and mounted the
actual React component with a simulated Auth0 hook and network responses.
It verified copying, citation expansion and denial, and dropping a late
answer after changing organizations. No real browser sign-in, provider,
FGA, or model call was performed in these preview checks.

## Milestone 6 combined organization chat

Run from the repository root with local socket access for asyncio and the
organization HTTPS fixture. The mixed-source tests exercise all four
adapters with signed synthetic identities, disposable storage, fixture
provider data and a simulated response to the private RocketRide SDK call.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_organization_chat.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_slack_knowledge.py apps/relay/tests/test_notion_knowledge.py apps/relay/tests/test_memberships.py apps/relay/tests/test_authorization.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_synthetic_knowledge.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=90 --tb=short
$paths = 'apps/relay/trusted/knowledge_answer.py','apps/relay/trusted/organization_chat.py','apps/relay/trusted/citations.py','apps/relay/trusted/synthetic_answers.py','apps/relay/trusted/upload_rag.py','apps/relay/trusted/drive_knowledge.py','apps/relay/trusted/slack_knowledge.py','apps/relay/trusted/notion_knowledge.py','apps/relay/tests/test_organization_chat.py','apps/relay/tests/test_upload_engine.py'
ruff check @paths
ruff format --check @paths
```

On 2026-11-25, all 84 focused tests passed in 54.11 seconds, including the
organization HTTPS fixture. The combined cases exercised a single tool-free
generation call, provider labels, bounded evidence, authorization and
provider failure, cross-organization denial, and revocation of an uncited
model input followed by a fresh turn. After adding citation numbers, 24
focused cases passed in 3.04 seconds, including an answer that cited sources
out of order. Ruff lint and format checks passed.

```powershell
python -m pytest apps/relay/tests/test_organization_chat.py apps/relay/tests/test_authorization.py apps/relay/tests/test_synthetic_knowledge.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=35 --tb=short
```

The packaged engine check also runs combined chat with a native indexed
upload and a second synthetic source. It uses the existing disposable
runtime and loopback model simulator. Prepare the runtime and public
tokenizer tables using the [engine fixture setup](#milestone-3-packaged-engine-fixture).
The first run passed in 122.22 seconds. The rerun with provider labels
passed in 35.65 seconds. The fixture verified that the model saw the
native upload and synthetic Drive excerpts in one request and that a
failed Drive recheck suppressed the combined answer.

```powershell
$env:RELAY_TEST_ENGINE = (Resolve-Path 'build/auth0-isolated-runtime/server/engine.exe').Path
$env:TIKTOKEN_CACHE_DIR = (Resolve-Path 'build/relay-tokenizer-cache').Path
$env:UV_CACHE_DIR = (Resolve-Path 'build/auth0-test-uv-cache').Path
$env:UV_OFFLINE = '1'
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$testRun = 'build/relay-combined-engine-' + [Guid]::NewGuid().ToString('N')
python -m pytest apps/relay/tests/test_upload_engine.py --basetemp $testRun --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=590 --tb=short
```

## Milestone 5 Notion retrieval

Run from the repository root with local socket access for asyncio and the
organization HTTPS fixture. The packaged MCP client uses an in-process
`httpx2.MockTransport`. The suite uses signed synthetic Relay tokens,
disposable storage and simulated provider and model responses.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_notion_knowledge.py apps/relay/tests/test_slack_knowledge.py apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_authorization.py apps/relay/tests/test_memberships.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_synthetic_knowledge.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=90 --tb=short
ruff check apps/relay/trusted/memberships.py apps/relay/trusted/drive_knowledge.py apps/relay/trusted/provider_mcp.py apps/relay/trusted/notion_knowledge.py apps/relay/tests/test_notion_knowledge.py
ruff format --check apps/relay/trusted/memberships.py apps/relay/trusted/drive_knowledge.py apps/relay/trusted/provider_mcp.py apps/relay/trusted/notion_knowledge.py apps/relay/tests/test_notion_knowledge.py
```

On 2026-11-25, all 78 tests passed in 54.41 seconds, including 17 Notion
cases, the Drive MCP regression, and the organization HTTPS fixture. Ruff
lint and format checks passed. The Notion cases exercised the MCP handshake,
JSON text identity and structured page responses, exact page scoping,
identity mismatch, rejected connector and truncated results, token
rotation, and answer withholding after revocation or edits. Live Notion
OAuth, credential storage, and the live page response remain unverified.

## Milestone 5 Slack retrieval

Run from the repository root with local socket access for asyncio and the
organization HTTPS fixture. Slack and Auth0 requests use in-process fake
responses. The tests use real signed test tokens, the existing Auth0
validation and Token Vault helpers, and a disposable membership database.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_slack_knowledge.py apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_authorization.py apps/relay/tests/test_memberships.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_synthetic_knowledge.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=90 --tb=short
ruff check apps/relay/trusted/memberships.py apps/relay/trusted/slack_knowledge.py apps/relay/tests/test_slack_knowledge.py
ruff format --check apps/relay/trusted/memberships.py apps/relay/trusted/slack_knowledge.py apps/relay/tests/test_slack_knowledge.py
```

On 2026-11-25, all 61 tests passed in 47.45 seconds, including 18 Slack tests
and the organization HTTPS test. Ruff lint and format checks passed. The
Slack cases covered account and workspace mismatch, public-only grants,
private-channel request scope, channel and workspace response filtering,
malformed messages, unauthorized selections, and post-generation
revocation and edits. The tests did not contact Slack, Auth0, FGA, or a
live model service.

## Milestone 4 Drive retrieval

Run from the repository root. The packaged `mcp` client runs over an
`httpx2.MockTransport` with no external network traffic. On Windows, the
two `win32` paths make the packaged PyWin32 modules visible to standalone
Python. The runner needs local socket access to start its asyncio loop.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;dist/server/Lib/site-packages/win32;dist/server/Lib/site-packages/win32/lib;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_drive_knowledge.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_authorization.py apps/relay/tests/test_memberships.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_synthetic_knowledge.py --deselect=apps/relay/tests/test_memberships.py::test_organization_preview_over_https --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=35 --tb=short
ruff check apps/relay/trusted/drive_knowledge.py apps/relay/trusted/memberships.py apps/relay/tests/test_drive_knowledge.py
ruff format --check apps/relay/trusted/drive_knowledge.py apps/relay/trusted/memberships.py apps/relay/tests/test_drive_knowledge.py
```

On 2026-11-25, 13 Drive tests passed and the focused regression suite passed
42 tests. The initial sandboxed attempt timed out on the Windows asyncio
socket pair. With local
socket access, the tests exercised the MCP handshake, search, checked reads,
citations, same-subject linking, folder moves, content changes, revoked
provider and Relay grants, and a switch of the linked account. Live Google,
Auth0, FGA, or model services were not called.

The separate organization HTTPS test also passed in 37.63 seconds after
the folder table change. It used synthetic signed tokens, a local test
certificate, and a disposable database. Pytest warned about `asyncio_mode`
because this synchronous test command loads only the timeout plugin.

```powershell
$env:PYTHONPATH = 'dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_memberships.py::test_organization_preview_over_https --noconftest -q -p pytest_timeout --timeout=90 --tb=short
```

## Milestone 3 packaged engine fixture

The opt-in Windows test uses a disposable runtime under `build`. It runs
RocketRide's packaged parser, chunker, embedding and model nodes through the
SDK. During the test, the embedding and model requests go to a localhost
HTTP simulator. Auth0 and FGA are fixtures and the documents are fictional.

On 2026-11-25, the runtime dependency resolver initially failed offline on
an uncached `filelock` wheel. Running the same constrained resolver online
installed `filelock==4.3.1` and `langchain-text-splitters==1.2.0` in the
disposable copy. The other two nodes' dependencies were already satisfied.
Use the root workspace and keep the selected runtime free of an `.env` file.

```powershell
$env:RELAY_TEST_ENGINE = (Resolve-Path 'build/auth0-isolated-runtime/server/engine.exe').Path
$env:UV_CACHE_DIR = (Resolve-Path 'build/auth0-test-uv-cache').Path
$env:UV_OFFLINE = '0'
$requirements = @('preprocessor_langchain', 'embedding_openai', 'llm_ollama') | ForEach-Object { (Resolve-Path ('nodes/src/nodes/' + $_ + '/requirements.txt')).Path }
Push-Location (Split-Path $env:RELAY_TEST_ENGINE -Parent)
try { & $env:RELAY_TEST_ENGINE -c 'import depends,sys; [depends.depends(p) for p in sys.argv[1:]]' @requirements } finally { Pop-Location }
New-Item -ItemType Directory -Path 'build/relay-tokenizer-cache' -Force | Out-Null
$env:TIKTOKEN_CACHE_DIR = (Resolve-Path 'build/relay-tokenizer-cache').Path
$env:PYTHONPATH = 'build/auth0-isolated-runtime/server/Lib/site-packages'
python -c "import tiktoken; print([tiktoken.get_encoding(name).name for name in ('cl100k_base', 'o200k_base')])"
```

The tokenizer preparation fetches only the installed tokenizer's public
encoding tables and verifies their checksums. The test uses the warmed local
cache, keeps dependency resolution offline, and locates its engine log in
the pytest output directory.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$testRun = 'build/relay-upload-engine-' + [Guid]::NewGuid().ToString('N')
python -m pytest apps/relay/tests/test_upload_engine.py apps/relay/tests/test_upload_rag.py apps/relay/tests/test_authorization.py apps/relay/tests/test_memberships.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_synthetic_knowledge.py --basetemp $testRun --deselect=apps/relay/tests/test_memberships.py::test_organization_preview_over_https --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=590 --tb=short
```

The first engine attempt returned `Connection error` at task creation. The
fixture now opts its loopback `OPENAI_API_BASE` into `RR_SUBPROCESS_ENV`.
With local socket access, the corrected standalone engine test passed in
23.14 seconds. It exercised pipeline validation, native upload and question
embedding, generation, citations, and denial after project revocation.
The final combined run added explicit FGA denial to the engine scenario and
passed 30 tests in 24.50 seconds, with the separate organization HTTPS test
deselected. Ruff lint and formatting passed.

## Milestone 3 upload and RAG core

Run from the repository root. On Windows, Python asyncio requires local
socket access for its event loop. This suite uses synthetic model, embedding,
Auth0 and FGA responses and contacts no service.

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_upload_rag.py apps/relay/tests/test_authorization.py apps/relay/tests/test_memberships.py apps/relay/tests/test_live_chat.py apps/relay/tests/test_synthetic_knowledge.py --deselect=apps/relay/tests/test_memberships.py::test_organization_preview_over_https --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout --timeout=30
ruff check apps/relay/trusted/upload_rag.py apps/relay/trusted/rocketride_uploads.py apps/relay/tests/test_upload_rag.py
ruff format --check apps/relay/trusted/upload_rag.py apps/relay/trusted/rocketride_uploads.py apps/relay/tests/test_upload_rag.py
```

On 2026-11-25, 29 tests passed and the existing membership HTTPS test was
deselected. Both Ruff checks passed. Tests exercised the SDK `Question` format,
the bounded upload and query lane responses, same-organization retrieval,
project revocation before generation, FGA denial during generation, failed
ingestion, concurrent replacement, and stale direct citations. The earlier
[native fixture](synthetic-knowledge.md) used local model weights. The
packaged test above adds current SDK and engine coverage with a model
simulator. Live FGA remains pending.

## Milestone 2 organization preview

In addition to the membership core checks below, run the loopback HTTPS
suite from the root with local socket access. The endpoint tests supply
synthetic signed tokens and fake Auth0 responses.

```powershell
$env:PYTHONPATH = 'dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_memberships.py::test_organization_preview_over_https apps/relay/tests/test_slack_operator_callback.py --noconftest -q -p pytest_timeout --timeout=90
```

On 2026-11-25, all three HTTPS tests passed in 67.58 seconds with one pytest
configuration warning. The new test verified opt-in, rejection of invalid
tokens and extra identity fields, creation, copied-invite acceptance and
single use, roster restrictions, and immediate permission changes. The 41
offline checks passed with two pytest configuration warnings. Ruff lint
and format checks passed on the five changed Python files. From
`apps/relay-ui`, `./node_modules/.bin/tsc.cmd --noEmit` and
`./node_modules/.bin/rsbuild.cmd build` passed. The local App Builder source
verification passed with 26 files, and the two existing UI unit tests passed
with Node's module-type warning. The production bundle omitted the
organization preview selector. Live Auth0 browser testing and deployment
isolation remain open.

## Milestone 2 membership core

```powershell
$env:PYTHONPATH = 'dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_memberships.py apps/relay/tests/test_authorization.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_live_chat.py nodes/test/tool_auth0/test_trusted_primitives.py --deselect=apps/relay/tests/test_memberships.py::test_organization_preview_over_https --noconftest -q
ruff check apps/relay/trusted/memberships.py apps/relay/tests/test_memberships.py
ruff format --check apps/relay/trusted/memberships.py apps/relay/tests/test_memberships.py
```

On 2026-11-25 the focused run passed 41 tests with two existing pytest
configuration warnings. Both Ruff checks passed. The membership tests use a
real disposable SQLite file and RS256-signed synthetic tokens, with Auth0
JWKS and UserInfo responses simulated. They cover verified email matching,
token audience checks, atomic single use under concurrency, expiry,
revocation, and organization and project scope. Production storage and
invitation delivery still need validation in the approved host.

## Milestone 1 preview authentication

From the repository root, use the installed runtime libraries:

```powershell
$env:PYTHONPATH = 'dist/server/Lib/site-packages;apps/relay/trusted;apps/relay/tests'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest apps/relay/tests/test_authorization.py apps/relay/tests/test_relay_connections.py apps/relay/tests/test_live_chat.py nodes/test/tool_auth0/test_trusted_primitives.py --noconftest -q
python -m pytest apps/relay/tests/test_slack_operator_callback.py --noconftest -q -p pytest_timeout --timeout=20
```

On 2026-11-25 the first command passed 38 tests with two pytest configuration
warnings. The second initially failed because Windows sandbox policy rejected
outbound loopback connections (`WinError 10013`). With local socket access it
passed two tests with one pytest configuration warning. Ruff lint and format
checks passed on the four changed Python files. These tests exercise signed
synthetic tokens, mocked provider responses, and the local HTTPS listener.
Deployment isolation and live provider access remain separate release checks.

The existing staged experimental runtime also passed two tests in 47.66
seconds with one pytest configuration warning. The tests ran outside the
Windows socket sandbox after the initial sandbox attempt was interrupted.
Use only a disposable runtime without a `.env` file and run this command
sequentially. The fixtures bind to loopback and use synthetic credentials.

```powershell
Get-ChildItem Env: | Where-Object { $_.Name -match '^(ROCKETRIDE_|AUTH0_|RELAY_|GOOGLE_|SLACK_|NOTION_|OPENAI_|ANTHROPIC_|GEMINI_|FGA_|HTTPS?_PROXY$|ALL_PROXY$)' } | ForEach-Object { Remove-Item -LiteralPath ('Env:' + $_.Name) }
$env:NO_PROXY = '127.0.0.1,localhost'
$env:PYTHONPATH = 'dist/server/Lib/site-packages'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PROTECTED_AUTH_TEST_ENGINE = (Resolve-Path 'build/auth0-isolated-runtime/server/engine.exe').Path
$env:UV_CACHE_DIR = (Join-Path (Get-Location) 'build/relay-uv-cache')
python -m pytest build/native-stage/test_runtime.py build/native-stage/test_packaged_startup.py --noconftest -q -p pytest_timeout --timeout=210
```

The listening engine exercised the experimental route with injected synthetic
JWKS and FGA responses, then exercised disabled mode twice. App Builder has no
supported registration path for this route. Private credential delivery,
storage isolation, and direct privileged-route denial in the deployment role
model remain unverified.

Synthetic RAG runtime evidence and exact limitations are recorded in [synthetic knowledge](synthetic-knowledge.md) and [progress](PROGRESS.md). Native engine and isolated store checks have run with fictional data; FGA and identity decisions are mocked, and the UI replays recorded fictional results. These checks do not establish employee authorization. Never use a synthetic identity as an employee identity.

The repository-supported node workflow is documented in `docs/development/nodes/testing.md`. `./builder nodes:test` builds the engine and dependencies, installs `nodes/test/requirements.txt` via the engine's constrained `depends()`, starts a test server and runs pytest. On Windows the built interpreter is `dist/server/engine.exe` (`engine.exe -m pytest ...`), not necessarily the system `python`. Never install globally or replace engine constraints with unconstrained installs.

Offline tests use mocked providers and synthetic identities. Relevant suites are in `nodes/test/tool_auth0/` and `nodes/test/tool_google_workspace/`. Test authorization at the model-input boundary; cover wrong issuer/audience/signature/expiry, revocation, outages, cross-user credentials, approval denial/expiration/replay, concurrency and unknown external outcomes. `test_integrated_workflows.py` and `test_approval_workflow.py` are synthetic backend workflows, not full engine pipelines.

## Recorded results

- Built engine: the original Auth0 client/tool subset passed 174 tests; later engine runs sometimes reported passing assertions but terminated with Windows exception `0xc0000008`. Such runs are **incomplete**, not passes. The root cause has not been established.
- Focused alternative: direct Python 3.12 with `dist/server/Lib/site-packages` on `PYTHONPATH`, `--noconftest`, and explicitly loaded `pytest_asyncio` and `pytest_timeout` passed 227 Auth0 tests and 23 synthetic protocol/workflow tests. It excludes the engine conftest and is not equivalent to a successful builder/engine run.
- The same direct approach recorded 195 Google Workspace tests passed, 6 skipped because `googleapiclient` was unavailable. Live pgvector suites previously skipped because `psycopg2` and a disposable DSN were unavailable.
- `ruff check`, `ruff format --check`, the Auth0 node README validator and credential catalog check passed for the relevant work. `docs:check` and node sync were interrupted after stalling; `docs:build` was not run.

Example focused Windows command, from the repository root; it uses existing engine packages and does not install anything:

```powershell
$env:PYTHONPATH = (Resolve-Path 'dist/server/Lib/site-packages').Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest nodes/test/tool_auth0/test_integrated_workflows.py nodes/test/tool_auth0/test_approval_workflow.py --noconftest -q -p pytest_asyncio.plugin -p pytest_timeout
```

Use the builder/engine workflow for authoritative integration checks once stable. Tests requiring node-specific dependencies may skip until the constrained install succeeds; prior attempts could not reach the configured package index.

## Opt-in live tests

Use only explicitly designated nonproduction resources and sanitized output. `nodes/test/tool_auth0/LIVE_TESTING.md` records partial Management API live checks. `nodes/test/tool_auth0/live_test.py` and `live-test.pipe` define read-only synthetic FGA checks against a configured local engine; a script's existence is not evidence that it passed. Do not run them against an unknown target or forward credentials into logs. Database live tests create/drop tables and require a disposable `RR_TEST_PG_DSN`; see `docs/development/nodes/testing.md` before using them. Live action sends require separately authorized disposable infrastructure and a confirmed test recipient.


## Foundation session (2026-11-24)

Seven offline tests in `apps/relay/tests/test_authorization.py` passed with fake identity verification and FGA decisions; they do not execute the engine, verify a JWT or establish a deployment boundary. A 227-test existing Auth0 batch passed again under the direct Python alternative; see PROGRESS.md for the scope. App Builder source packaging verification passed. The app typecheck/build could not complete because dependencies could not be installed from the offline pnpm cache. No live provider call was made in this session. User-reported earlier live read-only engine/FGA execution has not been independently reproduced or accompanied by sanitized results here.


Native-first investigation: the filtered pnpm install failed because registry DNS was unavailable; direct TypeScript resolution through another app's dependencies failed and does not count as a typecheck. No App Builder preview, engine or live Auth0 test ran in that session. The pending platform regression and bypass tests are listed in [the proposal](native-trusted-execution-proposal.md).


## Session hardening browser checks — 2026-11-24

Embedded local preview: manager profile verified, refresh failed with sanitized `consent_required`; user confirmed Allow Skipping User Consent is enabled for the API. Manager in one tab and intern in a second: intern profile appeared in the second and the manager tab switched to a session-changed screen. Intern logout returned to sign-in. The signed-out attempt yielded `login_required`. This does not simulate actual token expiry or verify completed restoration, server authorization, request cancellation or persisted cross-user data isolation. Test non-verifiable localhost consent separately from cookie blocking and first-party app policy, and retest on a properly configured HTTPS deployment before making persistence claims.
