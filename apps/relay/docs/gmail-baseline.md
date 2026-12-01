# Gmail baseline (development only)

**Status: blocked before mailbox search.** The local engine validates the
credential-free pipeline and launches the read-only node, but its live
`check_connection` probe returns `connection_ok: false` and Google reason
`accessNotConfigured`. No search, metadata retrieval, message body verification,
or successful second task restart has been established. This reason commonly
indicates the Gmail API is unavailable for the Google project backing the OAuth
credential; the exact project configuration and cause have not been inspected.
Ask the owner of the existing RocketRide OAuth broker/client to check Gmail API
enablement and project restrictions for that credential. Do not create another
OAuth client or paste credentials into chat.

## Run after the blocker is resolved

The existing editor-saved pipeline was moved intact from `gmail-baseline.pipe`
to `pipelines/gmail-authenticated.local.pipe` so the requested name could hold a
credential-free pipeline. The local file was untracked when inspected and is now
ignored by `apps/relay/.gitignore`; the existing Drive credential file is also
ignored and untracked. The Gmail file contains a plaintext OAuth JSON payload,
including an access token and refresh token. Restrict access to the file and
never commit, copy, log, or share it. Git ignore does not encrypt a file, protect
already tracked files, or remove prior copies. The runner rereads it in memory and
passes the credential to the trusted development engine via RocketRide's per-run
environment substitution. The engine and direct client both receive it; avoid
traces, protocol debugging, and unreviewed logs.

Configure the existing development connection in the workspace `.env` and save
one `tool_gmail` node with User auth and `readonly` access in the ignored local
file. From the repository root, use the built engine interpreter, which provides
the runtime modules imported by the existing Gmail client:

```powershell
$env:PYTHONPATH = 'packages/client-python/src;nodes/src;packages/ai/src;dist/server/lib;dist/server/lib/site-packages'
dist/server/engine.exe -u apps/relay/tests/gmail_baseline.py
```

The runner validates the pipe, probes the connection, searches the inbox for a
narrow subject query, requires exactly one search result, and checks its exact
subject and ID with `message_get`. It then rereads the message through the
existing Gmail client service and decodes inline text MIME parts, asserting both
`RELAY-GMAIL-9362` and `$5,000`. It stops the first task, rereads the saved file,
and repeats. It prints only status and the message ID, which is still sensitive
metadata; it suppresses provider errors and message contents. No mutation, send,
archive, or mark-as-read operation is called. A startup timeout can leave a task
until its 120-second idle TTL expires.

The direct client read is necessary because the existing node's `message_get`
returns `clean_message`, which discards the MIME payload even for `format=full`.
Its snippet is not body evidence. The direct client uses the same saved
credential and the message ID returned by the pipeline, but its full-message
response is a Gmail API response through the existing client, not a node tool
response. The body path and both successful runs remain **unverified live**;
the decoder's offline tests do not establish a live result. Attachment-backed
text parts are not fetched and a missing inline body fails the assertion.

## Evidence and checks, 2026-11-24

- With the local development engine and system Python SDK, the pipeline
  validated; two attempts exited 1 at `check_connection`. The second exposed
  the sanitized `accessNotConfigured` reason. The built `dist/server/engine.exe`
  could import the Gmail client and a separate runner attempt again validated
  the pipe and exited 1 with the same diagnostic. No Gmail message was queried.
- `python -m pytest apps/relay/tests/test_gmail_baseline.py --noconftest -q`
  with `PYTHONPATH=packages/client-python/src;dist/server/lib/site-packages` and
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`: two offline decoding tests passed, with two
  pytest configuration warnings for disabled plugins. Ruff check and format
  check, Python compilation, JSON parsing, and the Git ignore checks passed.

## Scope, storage, and refresh

The saved credential's recorded scope field contains `gmail.readonly`,
`userinfo.email`, `userinfo.profile`, and `openid`; no Gmail modify, send,
settings, or full-mailbox scope appears in that field. This is a property of the
saved OAuth response, not an independent Google token-introspection result.
The node maps its readonly tier to `gmail.readonly` and guards its mutating
methods with write, send, settings, or delete checks. The recorded Gmail scope
therefore matches the node's read-only tier, unlike the previously recorded Drive
grant. Identity scopes are additional. No mutation was attempted to test gates.

The shared Google client accepts `userToken` as a JSON string containing
`access_token` (or `token`), optionally `scope`, `expiry_date` in milliseconds,
and refresh information. A refresh token is not required for an unexpired
access token; without a usable refresh path the call eventually fails at expiry.
With client ID and secret, Google credentials perform refresh; broker credentials
use a validated broker refresh URL and refresh token. The saved Gmail credential
includes a refresh token and broker URL, but refresh was not forced or observed,
and persistence or rotation of refreshed credentials is unverified.

## Token Vault preparation

The existing Auth0-local `DelegatedGmail` adapter already builds the existing
Gmail client from an externally obtained provider access token in an ephemeral
in-memory JSON configuration, and performs a bounded read. This supports the
compatibility assessment, not a live Token Vault result. Without a local refresh
token it must acquire a fresh provider access token through the trusted Vault
flow as needed; enforce expiry and scope from verified provider metadata rather
than assume them. The existing client permits absent scope metadata, so that is
not proof of a grant. The trusted host must authenticate and bind the employee,
verify account ownership and allowed scopes, handle consent and token exchange,
protect secrets and mailbox output, prevent direct bypass, and refresh or
reacquire tokens securely. The Connected Accounts callback and My Account token
acquisition host remain unavailable for live testing. See
[the host contract](auth0-connected-accounts-host-contract.md).
