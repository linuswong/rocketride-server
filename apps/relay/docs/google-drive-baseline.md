# Google Drive baseline (development only)

This isolated smoke test directly calls the existing `tool_drive` node through a
`tools` source. No agent or model is involved. It lists `Bronco Racing`, fetches
metadata for `Relay Integration Test`, exports the Google Doc as `text/plain`,
decodes the node's `data_base64`, and asserts `RELAY-DRIVE-7824` is present.
It follows all list pages and fails on ambiguous folder or document names. It
terminates and starts a second task, rereads the saved editor pipeline and
repeats the same checks. The test only invokes read operations.

## Run

Use a designated demo account and the configured development engine. Sign in
through the editor's existing Google OAuth flow and save the authenticated
`apps/relay/pipelines/drive-baseline.pipe` with User authentication and
`access: readonly`. The runner requires exactly one Drive node in that file.
The file contains actual OAuth credentials: it is ignored by Relay's
`.gitignore`, but remains plaintext on disk. Restrict local file access; never
commit, copy into documentation, or share it. Git ignore does not protect an
already tracked file or erase previous copies. The separate
`google-drive-baseline.pipe` is a credential-free template. Keep traces and
protocol debugging disabled and use only a trusted development engine: the
credential is passed through RocketRide's per-run environment substitution and
the runtime must receive it. Do not print errors, task configuration, logs, or
environment values without checking for secrets.

From the repository root, with the Python SDK and its dependencies installed
and the development connection configured in the existing `.env`:

```powershell
$env:PYTHONPATH = 'packages/client-python/src;dist/server/Lib/site-packages'
python -u apps/relay/tests/drive_baseline.py
```

Alternatively use an environment with the current RocketRide Python SDK already
installed. The script exits nonzero on failure and suppresses exception details
because provider errors can contain sensitive information. It prints file names,
the selected document ID, MIME type, and modification time, but not document
contents or credentials. Those metadata are also potentially sensitive. A
startup timeout can leave a task running until its 120-second idle TTL expires;
check the engine before retrying. The script's two successful runs establish
that the saved file can be reread for a new task, not that the editor or browser
session survives a reload.

## Live evidence (2026-11-24)

The local development engine validated the corrected pipeline and both direct
tool runs passed. `Bronco Racing` contained one non-trashed entry, `Relay
Integration Test`. `file_get` returned ID
`1WUek-6A4l8gHnd3up7LdWgvXavousC8LertK6eAmgLw`, MIME type
`application/vnd.google-apps.document`, modified
`2026-11-24T19:37:30.113Z`. In each run, the decoded `file_export` tool response
contained the verification code. Exit code was 0. This is not an ingestion,
FGA, permission synchronization, or refresh test.

## OAuth and access boundary

The saved node now has `access: readonly`, but its recorded Google OAuth scope
includes the full `https://www.googleapis.com/auth/drive` grant. The current
Drive node's source maps readonly to `drive.readonly`, and its mutating tool
methods call `require_write`; the node rejects those operations when its resolved
tier is readonly. Its scope coverage check accepts the full Drive grant as a
superset. Therefore the node-level guard does not reduce the credential's Google
permissions: anyone with the token can potentially use its broader grant outside
this readonly node. The actual broad grant is verified; why the OAuth broker
requested or retained it, and whether a fresh authorization can obtain only
`drive.readonly`, are not established. Investigate the existing OAuth broker and
consent behavior with its owners; do not create a new OAuth client as a fix.
Revoke or reduce the demo account's grant through the supported flow when it is
no longer needed, accounting for other uses of that grant.

The editor-saved `userToken` is a JSON credential payload containing an access
token and refresh token. RocketRide's Google client implements refresh through a
validated OAuth broker URL for broker credentials, or Google credentials when
the required client credentials are present. It can fail when the refresh path
is missing, rejected, or unreachable. The saved payload has a refresh token, but
the test did not force expiry or observe a refresh request; live refresh,
refreshed-token persistence, rotation, and editor reload behavior remain
unverified. Do not infer encryption at rest from the password-style UI or Git
ignore.

## Handoff

Keep this as a development smoke test. Before shared ingestion, establish a
trusted identity and source-permission mapping, synchronize authoritative
permissions with freshness and revocation handling, and enforce FGA before any
retrieved content reaches a model. Verify credential ownership, isolation,
least-privilege OAuth consent and refresh in the target deployment. This test
does not establish those boundaries or authorize production ingestion.
