# 10. Scope Auth0 and Relay development

**Status:** Current direction, 2026-11-24. This supersedes earlier statements authorizing implementation of shared-engine extensions; it does not discard that work.

**Decision:** Continue implementation in the Auth0 node family and Relay application. Reuse existing connector interfaces without modifying Google Workspace, Gmail, Google Drive, Notion, Slack or other unrelated nodes. Further changes to shared engine, SDK, authentication or execution infrastructure require explicit approval from the RocketRide team. Identify shared packaging and dependency changes separately. Existing experimental engine changes remain in their separate worktree and must not be merged into the main implementation under this authorization.

**Consequences:** A trusted verified-user invocation boundary, task/credential isolation, protected server configuration and safe per-user connector credential handoff must be supplied by existing supported interfaces or proposed to RocketRide engineers. Do not claim a configuration flag, ordinary tool input or same-OS-user file permissions provide isolation. Keep employee-facing privileged execution disabled until the relevant boundary is established. Provider clients and deterministic tests that stay within Auth0/Relay can continue independently.

See [scope audit](../scope-audit-2026-11-24.md) for the existing changes and [security requirements](../SECURITY.md) for the deployment gate.
