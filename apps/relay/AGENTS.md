# Relay agent instructions

Relay is a separate RocketRide application for permission-aware enterprise knowledge and approved agent actions. It must not repurpose other applications. The App Builder scaffold is in `apps/relay-ui/`; these Relay instructions apply there too.

Current authorized development scope is the Auth0 integration and Relay application. Do not modify Google Workspace, Gmail, Google Drive, Notion, Slack or other unrelated nodes; reuse existing connector interfaces without changing implementations. Do not further modify shared engine, SDK, authentication or execution infrastructure without explicit RocketRide team approval. Preserve all existing work, and keep experimental shared-engine changes isolated in their existing worktree; do not merge them into the Auth0/Relay implementation. Identify shared packaging and dependency changes separately, document missing interfaces for future engineering review, and continue independent in-scope work.

## Start every implementation session

1. Read the root `AGENTS.md` and any applicable nested instructions; for node work also read `nodes/AGENTS.md` and `nodes/src/nodes/tool_auth0/AGENTS.md`.
2. Read [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md), [progress](docs/PROGRESS.md), and [handoff](docs/HANDOFF.md), in that order. Read [security](docs/SECURITY.md), [testing](docs/TESTING.md), and the task-specific RocketRide documentation before changing code.
3. Inspect `git status --short`, identify the active milestone and blockers, and continue from current evidence. Preserve unrelated and uncommitted changes; do not repeat a completed investigation without a reason.

## Engineering principles

- RocketRide-native implementation is a core requirement. Use App Builder, catalog nodes, existing infrastructure and narrowly scoped reusable platform extensions; do not duplicate Auth0 integrations. Follow the Google Workspace and Microsoft 365 multi-service patterns where applicable.
- Do not introduce a separate FastAPI backend, standalone authentication service or external application server without explicit developer approval. Any further shared-engine changes require explicit RocketRide team approval; document the precise gap, proposed files, compatibility, security implications and regression tests for review. Preserve the Auth0 Management API's read-only behavior.
- Start with permission-aware naive RAG. Use managed storage only after persistence and isolation are verified for the target deployment.
- Never trust browser or agent-supplied identities or roles. Verify Auth0 access tokens at a trusted boundary; enforce FGA before restricted content reaches the LLM, independent of the LLM, and fail closed.
- Isolate personal Gmail, protect all Vault credentials, use separate FGA reader and writer credentials, and require verified approval and current permissions before external actions. Use synthetic data; do not use production data in development.
- Follow the root conventions for Python, TypeScript, App Builder scaffolding, public contracts, tests and documentation. Mocked behavior is not live verification.

## End every implementation session

Run appropriate tests and record exact commands, outcomes, skips and abnormal exits. Update [progress](docs/PROGRESS.md), [handoff](docs/HANDOFF.md), relevant deliverables and, when a decision changes, [decision records](docs/decisions/). Record blockers and concrete next steps. Distinguish implemented, mock-tested, integration-tested, live-verified and blocked work; never silently mark unfinished work complete. Update app docs in `apps/relay/` and reusable node docs alongside the node, following repository rules.
