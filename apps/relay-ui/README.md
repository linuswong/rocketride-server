# Relay

Relay is a RocketRide application for permission-aware enterprise knowledge. The signed-out landing explains what Relay can answer and offers **Create an organization** and **Log in**.

In the [local organization preview](../relay/docs/HANDOFF.md#landing-and-onboarding-preview), **Create an organization** opens Auth0 sign-up. Name the organization to enter Chat. Returning members use **Log in** to open Chat. To join a teammate, open their invitation and accept it with the verified email address they invited.

The [organization preview](../relay/docs/HANDOFF.md#juniper-quay-demo) supports test organizations, email-bound invite links, projects, and cited answers from approved uploads and the designated live Slack, Drive, and Notion sources. Chat can answer directly through a configured model task, search selected sources, or ask for clarification. The [legacy Chat preview](../relay/docs/HANDOFF.md#run-the-local-chat-preview) uses configured source mappings and delegated credentials.

Open **Find** to search selected Slack, Drive, and Notion sources for older
decisions and current plans. Filter by source, type, or date. **Ask Relay**
pairs evidence from the results and links to the originals when available.
Search and its answers stay in the current view. See [local project search](../relay/docs/SETUP.md#local-project-search).

The workspace sidebar switches between **Chat**, **Find**, **Sources**,
**Organizations**, and **Account**. In the organization preview, the sidebar
also lists the selected organization's saved conversations. **New chat** opens a blank
composer and saves the conversation when you send its first message. Select an
example prompt to put editable text in the composer, and use **Search scope**
to choose which sources Relay can search. Select a saved chat to reopen it,
and use its actions button to rename or delete it. The workspace follows the
RocketRide shell's light or dark mode with visible outlines around controls,
chat messages, and Find results. A sent Chat message keeps running when you
switch workspace sections or browser tabs. Relay rechecks saved source access
when you return and lets you send a message while history is loading.

On narrow screens, open the sidebar from the top bar. Press **Escape** to
close it and return focus to the sidebar button. A persistent preview
state directory keeps saved chats through listener restarts. See the
[saved chat handoff](../relay/docs/HANDOFF.md#saved-chats) for testing with a
fresh browser session and the shared hosting requirement.

Start the local listener with `--organization-preview` to use the organization flow. See the [protected deployment handoff](../relay/docs/HANDOFF.md#protected-deployment-decision) for Google linking and the release prerequisites.
