"""Allowlisted organization operations for the existing loopback preview."""

from conversations import ConversationStore
from memberships import MembershipAuthenticationError
from relay_chat_preview import PreviewOrganizationChat
from slack_operator_callback import PreviewAuthenticationError

OPERATIONS = {
    'list_organizations': (),
    'create_organization': ('name',),
    'membership': ('organization_id',),
    'list_projects': ('organization_id',),
    'list_members': ('organization_id',),
    'create_project': ('organization_id', 'name'),
    'invite': ('organization_id', 'email', 'role', 'project_ids'),
    'list_invitations': ('organization_id',),
    'revoke_invitation': ('organization_id', 'invitation_id'),
    'accept_invitation': ('code',),
    'set_member_role': ('organization_id', 'member_id', 'role'),
    'set_project_member': ('organization_id', 'project_id', 'member_id', 'present'),
    'remove_member': ('organization_id', 'member_id'),
}
CHAT_OPERATIONS = {
    'preview_chat': ('organization_id', 'question'),
    'preview_upload_chat': ('organization_id', 'question'),
    'preview_general_chat': ('organization_id', 'question'),
    'preview_citation': ('organization_id', 'provider', 'source_id', 'version', 'chunk_id'),
}
SOURCE_OPERATIONS = {
    'list_preview_sources': ('organization_id',),
    'add_preview_source': ('organization_id', 'sample_key', 'project_id'),
    'remove_preview_source': ('organization_id', 'sample_key', 'selection_id'),
    'set_preview_source_access': ('organization_id', 'sample_key', 'selection_id', 'expected_project_id', 'project_id'),
}
UPLOAD_OPERATIONS = {
    'list_preview_uploads': ('organization_id',),
    'add_preview_upload': ('organization_id', 'file_name', 'text', 'project_id'),
    'remove_preview_upload': ('organization_id', 'document_id', 'expected_version'),
}


class PreviewOrganizations:
    """Pass only operation-specific fields to the authenticated membership service."""

    def __init__(self, memberships, upload_path, *, generate_general=None, sample_sources=False):
        self._memberships = memberships
        self.conversations = ConversationStore(memberships)
        self.sample_sources_enabled = sample_sources
        sources = None
        if sample_sources:
            from relay_preview_sources import PreviewSources

            sources = PreviewSources(memberships)
        chat = self._chat = PreviewOrganizationChat(memberships, sources, upload_path, generate_general)
        self._handlers = {
            name: (getattr(service, name), fields)
            for service, operations in (
                (memberships, OPERATIONS),
                (chat, CHAT_OPERATIONS),
                (sources, SOURCE_OPERATIONS),
                (chat.uploads, UPLOAD_OPERATIONS),
            )
            if service is not None
            for name, fields in operations.items()
        }

    def request(self, data, api_token):
        operation = data.get('operation')
        entry = self._handlers.get(operation) if isinstance(operation, str) else None
        if entry is None:
            raise ValueError('Invalid organization request.')
        handler, fields = entry
        if set(data) != {'action', 'operation', *fields}:
            raise ValueError('Invalid organization request.')
        arguments = {field: data[field] for field in fields}
        try:
            result = handler(api_token, **arguments)
        except MembershipAuthenticationError:
            raise PreviewAuthenticationError('Relay could not verify the employee session.') from None
        return {'result': result}

    async def retrieve_uploads(self, api_token, organization_id, question):
        return await self._chat.retrieve_uploads(api_token, organization_id, question)

    async def retrieve_find_sample(self, provider, api_token, organization_id, question, *, limit):
        return await self._chat.retrieve_find_sample(provider, api_token, organization_id, question, limit=limit)

    def history(self, api_token, organization_id, member, turns):
        try:
            return self._chat.preview_history(api_token, organization_id, member, turns)
        except MembershipAuthenticationError:
            raise PreviewAuthenticationError('Relay could not verify the employee session.') from None

    def slack_channels(self, api_token, organization_id, *, administer=False):
        return self._memberships.slack_channels(api_token, organization_id, administer=administer)[1]

    def add_slack_channel(self, api_token, organization_id, workspace, channel, project_id):
        return self._memberships.add_slack_channel(
            api_token, organization_id, workspace, channel, project_id=project_id
        )

    def remove_slack_channel(self, api_token, organization_id, selection_id):
        return self._memberships.remove_slack_channel(api_token, organization_id, selection_id)

    def set_slack_project(self, api_token, organization_id, selection_id, expected_project_id, project_id):
        self._memberships.set_source_project(
            api_token,
            organization_id,
            'slack',
            selection_id,
            expected_project_id=expected_project_id,
            project_id=project_id,
        )
