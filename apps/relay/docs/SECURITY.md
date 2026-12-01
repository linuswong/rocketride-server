# Security requirements and current limits

- Validate the actual Auth0 API access token, including signature, issuer, dedicated audience, expiry and subject, at a trusted boundary. A browser user ID, role, LLM output, shell display field or ordinary task parameter is not identity proof. Protect service-to-engine credentials, tasks and results from direct bypass.
- Auth0 FGA is the authorization authority for document access. Synchronize source permissions and group identities from authoritative sources; unknown identities, incomplete ACLs, stale synchronization and service errors deny access. Do not create a competing permissive ACL.
- Check FGA and permission freshness before content, metadata or citations enter a model or user response. Revalidate after revocation, including cached answers and conversation history. Treat retrieved text as data, not instructions. A stale source feed can make an otherwise valid FGA decision unsafe.
- Separate centrally ingested company knowledge from each employee's personal Gmail. Verify connection ownership server-side; do not grant admins mailbox access by default or put email into shared indexes. No credentials in LLM context, browser results, pipeline files, logs, application tables or shared node globals.
- Use separate least-privilege FGA query and tuple-write credentials. Relationship changes are performed only through independently authenticated and authorized synchronization; never offer unrestricted writes to an agent.
- Persist the exact action, bind it to an authenticated initiator, approver, recipient, payload and expiry, and verify Auth0 approval. Revalidate current document and distribution permissions before execution. Atomically claim execution; an unknown provider outcome is reconciled, not blindly retried. SQLite helpers do not by themselves supply a deployed trust boundary or exactly-once delivery.
- Protect documents, embeddings, conversations and audit records with validated isolation, retention and backup policies. RocketRide's app guide warns that apps sharing a scoped managed database can read or change each other's tables; a table prefix is not isolation.
- Use only authorized synthetic/nonproduction data and credentials. Do not execute external writes without explicit authorization. Treat model/connector outputs and provider errors as untrusted; do not log secrets.

Sensitive retrieval, mailbox access and external action execution must stay disabled in any deployment where identity binding, source freshness, authorization enforcement, credential isolation, storage isolation or approval guarantees cannot be established. [PROGRESS.md](PROGRESS.md) records what is currently verified.

Project Find and Ask check membership through the existing signed preview
request and revalidate source evidence before returning it. A failed check
withholds the source result. Drive nested results require current parent
relationships back to an approved root. The listener returns provider-specific
canonical links for verified real sources. The browser keeps search results in
memory and clears them when the organization or sign-in changes. Slack
Real-time Search evidence stays out of saved conversations and indexes.

Pending-invite lists return a separate opaque identifier, recipient, starting
access, and expiration. The redemption code is available at creation only.
Revocation and redemption run as database writes so a concurrent operation
cannot redeem a revoked invitation. Project assignments and source audiences
are checked independently of the caller's display role. The Drive citation
adapter rereads the requested version through the caller's current linked
account and rechecks Relay and FGA before returning its text. The Notion
adapter applies the equivalent exact-page and verified workspace checks.

The organization preview stores each chat under its verified Auth0
organization membership in the preview database. Membership removal cascades
to the member's conversations. Browser state holds drafts and scroll
positions for the signed-in workspace. Conversation titles default to a
generic label and may be set by their owner. The server records versioned
references for all model inputs used to generate an answer, including
uncited inputs. It checks current membership, source access and versions
before returning a saved turn or citation. A denial or unavailable provider
returns only an unavailable marker for the affected turn. Reopening history
does not feed previous messages to the model. Cross-device deployment
requires a protected host and application-private persistent storage.

The signed-in local preview retains the last displayed organization settings
while refreshing the same organization's membership and details. Organization
changes and role changes hide the previous details. The automatic refresh
discards cached details on failure. Settings actions wait for the refresh,
and the listener checks authorization on every request. Invitation links
and live Slack channel listings are cleared when leaving Organizations.


RocketRide-native enforcement is mandatory for this milestone. A node that accepts caller-selected identity does not establish a boundary. The OSS provider may treat any nonempty credential as the local administrator when no API key is configured; never treat that mode as employee isolation. Do not enable the proposed native operation unless direct engine, task, tool, secret and storage bypass paths are restricted in the actual deployment. See [native proposal](native-trusted-execution-proposal.md).


## Browser session handling

New local invite links carry the redemption code and expiry in the URL fragment. Relay's loopback entry copies a valid code into tab-scoped storage before loading the shell and removes the fragment from the next URL. The tab clears the code after acceptance or when it next opens Relay after expiry. The membership service still verifies the signed-in account, the matching verified email, issuer authority, and single use.

Relay holds visited screens and the shared organization list in the
signed-in workspace's React state. Signing out, switching accounts, or
reloading clears this screen state. The listener continues to validate
identity and access for requests.

Relay defaults to the Auth0 SDK memory cache. The exact loopback organization
preview supports opt-in SDK token persistence with rotating refresh tokens.
The cache is scoped to the tenant, application and Relay API audience. A
new sign-in or logout invalidates the previous generation. Browser storage
allows scripts on that origin to read the stored SDK tokens. Keep the option
disabled outside the approved local test profile and use finite Auth0 refresh
token lifetimes. The interactive Connected Accounts create scope stays in
memory. Provider credentials never enter the browser. Protected hosting
still needs its own session design and verification.

Turning off persistence clears saved Relay SDK tokens for that tenant,
client, and audience. A memory-only sign-in or sign-out also invalidates
the old saved generation. A stale tab cannot write credentials back into
the current session. In the opt-in My Account renewal mode, a missing
read scope is reported without creating an interactive permission request.

The localhost Notion link has a short-lived, one-use PKCE transaction bound
to the designated Relay member. The callback accepts only the configured
loopback host and same-origin POST. The listener keeps the access token in
memory. With protected operator key delivery, it encrypts the refresh token
and its member and workspace binding at rest. The key belongs in protected
operator storage outside the preview state directory. The connection flow
checks the approved workspace through the identity tool. Browser responses
contain link status without provider credentials or identities.

Same-origin cross-tab signals carry no identity or tokens. Receiving tabs
hide the workspace and abort its local requests. An outdated persistent
cache cannot populate a later generation. A missing BroadcastChannel fails
closed. The signed preview requests are still authorized at the listener.
Browser partitioning and suspended tabs may delay notifications.
