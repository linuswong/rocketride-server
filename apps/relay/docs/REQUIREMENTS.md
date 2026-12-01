# Product requirements

## MVP

- One fictional company with synthetic administrator, manager and intern identities; approximately 20–30 synthetic Engineering, HR and general documents.
- Authenticate each employee with Auth0. Administrators configure approved organizational integrations without automatically granting every employee the administrator's source access.
- Ingest selected Google Drive shared drives and folders; preserve source-level access, support updates and revocation, and synchronize authoritative relationships to FGA.
- Answer employee questions using permission-aware naive vector retrieval and citations. Unauthorized text, titles, snippets, citations and scores must not reach the user or model.
- Support individual Gmail connections through Token Vault. Keep mailbox data private and retrieve on demand; do not index private messages into shared knowledge.
- Propose a precise email action and require asynchronous approval, source and distribution-policy revalidation, and duplicate-attempt protection before sending. Audit security-relevant actions without recording secrets.
- Demonstrate manager/intern access differences, permission revocation including conversation context, two-user mailbox isolation, approved/denied/expired/modified actions, and fail-closed behavior on authorization outages.

## Later capabilities

- Notion workspace pages and approved Slack channels with provider-specific access and membership synchronization; restrict or omit resources whose access cannot be established.
- Knowledge and team administration, integration and synchronization visibility, audit views, an agent avatar and understandable activity/status UI.
- Broader Gmail search, additional personal integrations, hybrid search, reranking, query rewriting and context expansion, only after the core permission model is validated.

Team and knowledge-management UI details, avatar design and distribution-policy rules remain to be specified. See [SECURITY.md](SECURITY.md) for non-negotiable behavior and [ROADMAP.md](ROADMAP.md) for sequencing.
