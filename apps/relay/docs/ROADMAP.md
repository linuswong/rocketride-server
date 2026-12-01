# Roadmap

## Free local version

1. Use the App Builder preview and HTTPS listener on one machine. Verify
   sign-in and invitations with two approved test accounts in separate browser
   sessions. Verify project separation and state across a listener restart.
2. Evaluate Find and Ask on older decisions and current plans in selected
   Slack, Drive, and Notion sources. Start with fixtures. Confirm Slack
   Real-time Search eligibility and old thread coverage in the approved test
   workspace before relying on it. Measure whether relevant sources surface
   and can be opened under current permissions.
3. Record task completion, time to a verifiable answer, and repeat use when
   the pilot team can use the local preview for approved work.

## First-release checklist

Use this checklist when Relay moves to a shared deployment.

1. **Choose the protected RocketRide deployment.** Verify that Relay can
   check the signed-in Auth0 subject, hold provider and FGA credentials on
   the server, and keep its model tasks, organization state and index private.
   Confirm storage survives restarts and prove access is isolated across
   organizations. The local preview uses disposable storage.
2. **Finish Sources and onboarding.** Ship admin folder, channel and page
   selection for Google Drive, Slack and Notion, with Everyone or project
   access. Members link Google once and link Slack or Notion when they first
   need it. Show linked, permission needed, unavailable and reconnect states.
   Verify Auth0 session restoration and the email-bound, single-use invite
   flow with a real owner and a second user. Confirm that only owners and
   admins can change project membership.
3. **Run Chat against approved sources.** Connect the protected organization
   chat route to the existing RocketRide model task and upload index. Confirm
   that ordinary questions and draft requests return citations and relevant
   next steps. Show which sources are unavailable and offer a clear way to
   retry. Verify ingestion status, removal, and access rechecks on a source
   citation. The current connector design retrieves live. Persisting provider
   embeddings as well would require a permissions-aware sync covering updates,
   deletions, and access revocation before any indexed excerpt is returned.
4. **Run a small pilot.** Walk through sign-in, invites, setup, search, mobile
   and keyboard navigation, source outages, and changes to permissions. Test
   with two members who have different access and across two organizations.
   Verify that removing a provider or project grant removes the content from
   new answers and existing citation lookups. Set up recoverable storage and
   operational monitoring before inviting employees.

After the live-retrieval first release, build a persistent connected-source
index through RocketRide ingestion. Persist organization, source, version,
and permission metadata with each chunk. Verify updates, deletes, disconnects,
and permission revocation before allowing any indexed provider excerpt into a
model input or citation response. The upload index and request-local provider
retrieval do not satisfy this follow-on milestone.

The local preview exercises the UI with fictional sources. The first live
acceptance case should connect one approved test Drive folder, answer a
question with a citation, then show the same question losing access after
the user's Drive permission is removed.
[Protected RocketRide host proposal](native-trusted-execution-proposal.md)

### Slack setup acceptance

The designated localhost pilot now has an opt-in administrator picker. It
limits live Slack Chat and history to the selected channels and project
grants. The protected host still needs member-owned bindings for both pilot
users and separate FGA writer credentials for production grant synchronization.
[Local pilot](HANDOFF.md#continue-the-local-pilot)

- An organization admin connects a Slack workspace, selects channels in
  Relay, and assigns access to Everyone or a project. The screen shows any
  Slack workspace approval required to complete setup.
- A member selects **Connect Slack** when they first need Slack, completes
  the consent prompt, and can use permitted Slack sources in Chat. Relay
  shows the linked account and prompts again when the connection needs
  attention.
- The protected service stores the verified Slack workspace and member
  binding, uses Token Vault for the member's current token, and synchronizes
  FGA grants from the administrator's source and project selections. A
  separate writer credential handles grant changes. A member's linked
  Slack access and the current Relay grant are both required for retrieval.
- Deploy-time configuration supplies credentials through the server's
  secret store. Test that the admin and member flows can be completed
  entirely in Relay and Slack without entering identifiers or secrets or
  opening an FGA dashboard.

The [accepted Relay build milestones](https://chatgpt.com/space/page_870315f30700819196324298f23684ce)
define the first release. Milestone 1 verifies the protected RocketRide path.
The first-release Milestone 4 Drive adapter has passed synthetic integration
tests. Live validation and deployment are tracked in
[the Drive progress entry](PROGRESS.md#milestone-4--member-scoped-drive-retrieval-2026-11-25).
Milestone 5 has synthetic-tested Slack and Notion retrieval adapters.
Live validation and deployment are tracked in the
[Slack handoff](HANDOFF.md#milestone-5--slack-retrieval) and
[Notion handoff](HANDOFF.md#milestone-5--notion-retrieval).
Milestone 6 combines the four sources for one cited answer. Employee hosting
and live acceptance are tracked in
[the organization chat handoff](HANDOFF.md#milestone-6--combined-organization-chat).
The table below records the earlier prototype phases.

Synthetic knowledge work: [fixture documents, native ingestion and retrieval, local model, mocked authorization and recorded UI evidence](synthetic-knowledge.md) are in progress. A fresh-collection single-command run passed with source-excerpt fallbacks where model output failed validation; live UI integration and deployment reliability remain open. Employee retrieval stays disabled pending the trusted boundary.

Status terms and current evidence are maintained in [PROGRESS.md](PROGRESS.md). Each milestone is complete only when its acceptance criteria pass; none is currently complete end to end.

| Milestone                       | Dependencies and deliverables                                                                                                            | Acceptance and current status                                                                                                                                                               |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0 — Infrastructure              | Target engine, isolated test storage, identity and Auth0 test configuration; verify broker, persistence, packaging and trust boundaries. | **In progress / blocked in part:** source and local mocks examined; storage isolation, deployment, authenticated task identity and live FGA results need evidence.                          |
| 1 — Foundation                  | Phase 0 trust decisions; App Builder scaffold, employee authentication and secure execution boundary.                                    | **In progress / blocked:** App Builder scaffold and offline authorization core exist; Auth0 login, protected hosting and engine bypass controls remain unverified.                                                                         |
| 2 — Synthetic knowledge and FGA | Phases 0–1; 20–30 synthetic documents, teams, permission mapping and FGA synchronization.                                                | **In progress:** reusable primitives and synthetic checks exist; approved data is published only after permission establishment and revocation is tested.                                   |
| 3 — Permission-aware RAG        | Phase 2; embeddings, cosine retrieval, authorized model context and citations.                                                           | **In progress:** trusted-backend mock workflow exists; manager/intern, revocation, stale conversation and model-input tests must pass on the actual deployed boundary.                      |
| 4 — Gmail and approvals         | Phases 1–3; user-owned Vault connections, approval state and action execution.                                                           | **In progress:** synthetic backend helpers and SQLite workflow exist; cross-user isolation and approval lifecycle must pass with verified connection ownership and safe provider execution. |
| 5 — Live Drive                  | Phases 2–3, nonproduction Drive and directory permissions; selected roots, ACL sync, cursors and deletions.                              | **Not started:** inherited access, stale synchronization, group changes and revocation must fail closed.                                                                                    |
| 6 — Notion and Slack            | Phase 5 and provider-specific permission evidence.                                                                                       | **Not started:** retrieve only resources with provable user access, preserve page/thread context and process changes.                                                                       |
| 7 — Polish and improvements     | Core acceptance scenarios; UI, avatar, audit views and optional retrieval improvements.                                                  | **Not started:** privacy, accessibility, citation and audit tests remain green.                                                                                                             |

The separate Auth0 integration is an enabling workstream, not a completed milestone. [Auth0 deliverables](auth0-integration-deliverables.md) record implementation details. The user reports successful read-only FGA checks through the local engine and development store. A sanitized run record is not present in this checkout, so exact cases and results are not independently verified here.

The [capability audit](auth0-capability-matrix.md) tracks remaining provider work independently of the engine boundary, including Connected Accounts discovery and consent, native batch compatibility, and packaging verification.


Native-first directive: implement the foundation through RocketRide capabilities or an approved reusable platform extension. The [native boundary proposal](native-trusted-execution-proposal.md) awaits developer review; no external backend is authorized.
