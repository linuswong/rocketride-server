import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth0 } from '@auth0/auth0-react';
import { previewOrganizations, roleLabels } from './organizationChatResponse';
import type { PreviewOrganization, Role } from './organizationChatResponse';
import { ConnectionRequestError, previewOrigin, requestRelay } from './relayApi';
import { previewInvitationUrl } from './relayInvite';
import { RelaySlackSources } from './RelaySlackSources';
import { useOrganizationDirectory } from './RelayViews';
import './relay-organizations.css';

const memberRoles = ['member', 'manager', 'intern'] as const;
const ownerRoles = [...memberRoles, 'admin'] as const;
type Named = { id: string; name: string };
type Access = { id: string; role: Role; project_ids: string[] };
type Member = Access & { email: string | null };
type Invitation = Omit<Access, 'role'> & { email: string; role: Exclude<Role, 'owner'>; expires_at: number };
type Upload = { id: string; title: string; version: string; project_id: string | null };
type Details = {
	organization: PreviewOrganization; access: Access; projects: Named[]; members: Member[];
	invitations: Invitation[] | null; uploads: Upload[];
};
type Request = (operation: string, fields?: object) => Promise<unknown>;

function record(value: unknown): Record<string, unknown> | undefined {
	return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : undefined;
}

function roleOf(value: unknown): value is Role {
	return typeof value === 'string' && Object.prototype.hasOwnProperty.call(roleLabels, value);
}

function canAdminister(role: Role) { return role === 'owner' || role === 'admin'; }

function named(value: unknown): value is Named {
	const item = record(value);
	return typeof item?.id === 'string' && typeof item.name === 'string';
}

function accessOf(value: unknown): value is Access {
	const item = record(value);
	return typeof item?.id === 'string' && roleOf(item.role) && Array.isArray(item.project_ids)
		&& item.project_ids.every((id) => typeof id === 'string');
}

function invitationOf(value: unknown): value is Invitation {
	if (!accessOf(value) || value.role === 'owner') return false;
	const item = record(value);
	return typeof item?.email === 'string' && typeof item.expires_at === 'number' && Number.isSafeInteger(item.expires_at);
}

function uploadOf(value: unknown): value is Upload {
	const item = record(value);
	return typeof item?.id === 'string' && typeof item.title === 'string' && typeof item.version === 'string'
		&& (item.project_id === null || typeof item.project_id === 'string');
}

function listOf<T>(value: unknown, matches: (item: unknown) => item is T): T[] {
	if (!Array.isArray(value) || !value.every(matches)) throw new Error('Unexpected organization response.');
	return value;
}

export function RelayOrganizations({ active, audience, domain, subject, onboarding, invitation, onInvitationUsed,
	organizationId, onOrganizationChange, onEnterOrganization, onSources, onSwitchAccount }: {
	active: boolean;
	audience: string; domain: string; subject: string; onboarding?: 'create' | 'invite';
	invitation: string; onInvitationUsed: () => void; onSources: () => void; onSwitchAccount: () => void;
	organizationId: string; onOrganizationChange: (id: string) => void; onEnterOrganization: (id: string) => void;
}) {
	const { getAccessTokenSilently, getIdTokenClaims } = useAuth0();
	const [organizations, setOrganizations] = useOrganizationDirectory();
	const [snapshot, setDetails] = useState<Details | null>(null);
	const [selectedProject, setSelectedProject] = useState('');
	const [invitationLink, setInvitationLink] = useState('');
	const [error, setError] = useState('');
	const [notice, setNotice] = useState('');
	const [pending, setPending] = useState<'refreshing' | 'updating'>();
	const busy = pending !== undefined;
	const [available, setAvailable] = useState(false);
	const flight = useRef<AbortController | null>(null);
	const preferredOrganization = useRef(organizationId);

	const run = useCallback(async (work: (request: Request) => Promise<void>, automatic = false) => {
		if (flight.current) return;
		const controller = new AbortController();
		const { signal } = controller;
		flight.current = controller;
		setPending(automatic ? 'refreshing' : 'updating');
		setError('');
		setNotice('');
		try {
			const api = await getAccessTokenSilently({ authorizationParams: { audience, scope: 'openid profile email' } })
				.catch(() => undefined);
			if (signal.aborted) return;
			const sameSubject = api && (await getIdTokenClaims())?.sub === subject;
			if (signal.aborted) return;
			if (!sameSubject || !api) throw new ConnectionRequestError(401);
			await work(async (operation, fields = {}) => {
				const response = await requestRelay({ api }, { action: 'organizations', operation, ...fields }, signal);
				if (signal.aborted || !Object.prototype.hasOwnProperty.call(response, 'result')) {
					throw new Error('Unexpected organization response.');
				}
				setAvailable(true);
				return response.result;
			});
		} catch (reason) {
			if (signal.aborted) return;
			const status = reason instanceof ConnectionRequestError ? reason.status : 0;
			if (status === 401 || status === 403 || status === 503) {
				setOrganizations(undefined);
			}
			if (automatic || status === 401 || status === 403 || status === 503) {
				setDetails(null);
				setInvitationLink('');
			}
			if (status === 401 || status === 503) setAvailable(false);
			setError(status === 401 ? 'Sign in again to manage organizations.'
				: status === 403 ? 'Access denied. For an invitation, check the link and sign in with the invited email.'
					: status === 503 ? 'Start the local listener with --organization-preview, then refresh.'
						: 'Relay could not complete the organization request. Check the local preview and try again.');
		} finally {
			if (flight.current === controller) {
				flight.current = null;
				setPending(undefined);
			}
		}
	}, [audience, getAccessTokenSilently, getIdTokenClaims, setOrganizations, subject]);

	const open = useCallback(async (request: Request, organization: PreviewOrganization) => {
		onOrganizationChange(organization.id);
		setInvitationLink('');
		const fields = { organization_id: organization.id };
		const access = await request('membership', fields);
		if (!accessOf(access)) throw new Error('Unexpected membership response.');
		if (access.role !== organization.role) {
			setOrganizations((current) => current?.map((item) => item.id === organization.id ? { ...item, role: access.role } : item));
		}
		setDetails((current) => current?.organization.id === organization.id &&
			current.access.id === access.id && current.access.role === access.role &&
			current.access.project_ids.length === access.project_ids.length &&
			current.access.project_ids.every((id) => access.project_ids.includes(id)) ? current : null);
		const projects = listOf(await request('list_projects', fields), named);
		const admin = canAdminister(access.role);
		const members = admin ? listOf(await request('list_members', fields),
			(item): item is Member => accessOf(item) && (record(item)?.email === null || typeof record(item)?.email === 'string')) : [];
		let invitations: Invitation[] | null = null;
		if (admin) {
			try { invitations = listOf(await request('list_invitations', fields), invitationOf); }
			catch (reason) {
				// A running preview listener from before these operations can still serve the existing screens.
				if (!(reason instanceof ConnectionRequestError) || reason.status !== 400) throw reason;
			}
		}
		const uploads = admin ? listOf(await request('list_preview_uploads', fields), uploadOf) : [];
		setDetails({ organization, access, projects, members, invitations, uploads });
		setSelectedProject((current) => projects.some(({ id }) => id === current) ? current : projects[0]?.id ?? '');
	}, [onOrganizationChange, setOrganizations]);

	const refresh = useCallback(async (request: Request, preferredId?: string) => {
		const list = previewOrganizations(await request('list_organizations'));
		if (list.some(({ role }) => role === undefined)) throw new Error('Unexpected organization response.');
		setOrganizations(list);
		const selection = list.find(({ id }) => id === preferredId) ?? list[0];
		if (selection) await open(request, selection);
		else {
			onOrganizationChange('');
			setDetails(null);
		}
	}, [onOrganizationChange, open, setOrganizations]);

	useEffect(() => { preferredOrganization.current = organizationId; }, [organizationId]);
	useEffect(() => {
		if (!active || onboarding) {
			setPending(undefined);
			setInvitationLink('');
			setNotice('');
			return;
		}
		void run((request) => refresh(request, preferredOrganization.current), true);
		return () => {
			flight.current?.abort();
			flight.current = null;
		};
	}, [active, onboarding, refresh, run]);

	function submit(event: React.FormEvent<HTMLFormElement>, work: (request: Request, data: FormData) => Promise<void>) {
		event.preventDefault();
		const form = event.currentTarget;
		const data = new FormData(form);
		void run(async (request) => {
			await work(request, data);
			form.reset();
		});
	}

	function upload(event: React.FormEvent<HTMLFormElement>, organization: PreviewOrganization) {
		event.preventDefault();
		const data = new FormData(event.currentTarget);
		const file = data.get('file');
		if (!(file instanceof File) || file.size < 1 || file.size > 8192 || !/\.(?:txt|md|markdown)$/i.test(file.name)) {
			setError('Choose a fictional text or Markdown file up to 8 KiB.');
			return;
		}
		void run(async (request) => {
			let text: string;
			try { text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()); }
			catch { setError('Save the file as UTF-8 text and try again.'); return; }
			if (!text.trim() || /[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(text)) {
				setError('Choose a non-empty text or Markdown file.');
				return;
			}
			await request('add_preview_upload', { organization_id: organization.id, file_name: file.name, text,
				project_id: data.get('project_id') || null });
			await open(request, organization);
			setNotice('File indexed for Chat.');
		});
	}

	const selected = organizations?.find(({ id }) => id === organizationId);
	const details = selected && snapshot?.organization.id === selected.id && snapshot.access.role === selected.role ? snapshot : null;
	const administer = details && canAdminister(details.access.role);
	const showProgress = pending === 'updating' || (pending === 'refreshing' && !organizations);
	const inviteRoles = details?.invitations === null
		? details.access.role === 'owner' ? (['member', 'admin'] as const) : (['member'] as const)
		: details?.access.role === 'owner' ? ownerRoles : memberRoles;
	return <main className="relay-secondary relay-organizations" data-onboarding={onboarding}>
		<h1>{onboarding === 'invite' ? 'Join an organization' : onboarding === 'create' ? 'Create an organization' : 'Organizations'}<span>.</span></h1>
		<p>{onboarding === 'invite' ? 'Accept the invitation using the email address your teammate invited.'
			: onboarding === 'create' ? 'Give your team’s workspace a name to open Relay Chat.'
				: 'Use test organizations and fictional uploads in this local preview.'}</p>
		{error && <p className="relay-notice" role="alert">{error}</p>}
		{(showProgress || notice) && <p role="status">{showProgress ? 'Updating organizations…' : notice}</p>}
		{!onboarding && <div className="relay-org-tools">
			{!!organizations?.length && <label>Organization<select disabled={busy} value={selected?.id ?? ''} onChange={(event) => {
				const selection = organizations.find(({ id }) => id === event.target.value);
				if (selection) void run((request) => open(request, selection));
			}}><option value="" disabled>Choose an organization</option>{organizations.map((org) => <option key={org.id} value={org.id}>{org.name}</option>)}</select></label>}
			<button type="button" disabled={busy} onClick={() => void run((request) => refresh(request, selected?.id))}>Refresh</button>
		</div>}
		{!onboarding && organizations?.length === 0 && <p>You haven’t joined an organization yet.</p>}
		{(onboarding || available || organizations) && <div className="relay-org-grid">
			{invitation && <section className="relay-empty-card">
				{onboarding !== 'invite' && <h2>Invitation</h2>}
				<button type="button" disabled={busy} onClick={() => void run(async (request) => {
					const joined = record(await request('accept_invitation', { code: invitation }));
					if (typeof joined?.organization_id !== 'string') throw new Error('Unexpected invitation response.');
					onInvitationUsed();
					onEnterOrganization(joined.organization_id);
				})}>Accept invitation</button>
				<button type="button" disabled={busy} onClick={onSwitchAccount}>Use another account</button>
			</section>}
			{onboarding !== 'invite' && <form className="relay-empty-card" onSubmit={(event) => submit(event, async (request, data) => {
				const created = await request('create_organization', { name: data.get('name') });
				if (!named(created)) throw new Error('Unexpected organization response.');
				onEnterOrganization(created.id);
			})}>
				{onboarding !== 'create' && <h2>Create an organization</h2>}
				<label>Organization name<input name="name" required maxLength={120} disabled={busy} /></label>
				<button disabled={busy} type="submit">Create organization</button>
				{onboarding === 'create' && <p>Joining a teammate’s organization? Open the invitation link they shared.</p>}
			</form>}
		</div>}
		{!onboarding && details && <section className="relay-org-details">
			<header className="relay-org-summary"><h2>{details.organization.name}</h2><span>{roleLabels[details.access.role]}</span></header>
			{!administer && <div className="relay-empty-card"><h2>Your projects</h2>{details.projects.length
				? <ul>{details.projects.map((project) => <li key={project.id}>{project.name}</li>)}</ul>
				: <p>You have no assigned projects.</p>}</div>}
			{administer && <>
				{active && details.organization.live_slack_sources === true && <RelaySlackSources key={details.organization.id}
					audience={audience} domain={domain} subject={subject} organization={details.organization.id}
					projects={details.projects} disabled={busy} onSources={onSources} />}
				<section className="relay-empty-card relay-org-sources" aria-label="Uploads">
					<h2>Uploads</h2>
					<p>Use fictional UTF-8 text or Markdown files up to 8 KiB.</p>
					<form className="relay-org-tools" onSubmit={(event) => upload(event, details.organization)}>
						<label>File<input type="file" name="file" accept=".txt,.md,.markdown" disabled={busy} required /></label>
						<label>Access<select name="project_id" disabled={busy}><option value="">Everyone</option>
							{details.projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
						</select></label>
						<button type="submit" disabled={busy}>Upload and index</button>
					</form>
					{details.uploads.length > 0 && <ul>{details.uploads.map((file) => <li key={file.id}>
						<div><strong>{file.title}</strong><small>{file.project_id ? details.projects.find((project) => project.id === file.project_id)?.name ?? 'Project' : 'Everyone'}</small></div>
						<button type="button" disabled={busy} aria-label={`Remove ${file.title}`} onClick={() => void run(async (request) => {
							await request('remove_preview_upload', { organization_id: details.organization.id,
								document_id: file.id, expected_version: file.version });
							await open(request, details.organization);
							setNotice('Upload removed.');
						})}>Remove</button>
					</li>)}</ul>}
				</section>
				<div className="relay-org-grid">
					<form className="relay-empty-card" onSubmit={(event) => submit(event, async (request, data) => {
						await request('create_project', { organization_id: details.organization.id, name: data.get('name') });
						await open(request, details.organization);
					})}>
						<h2>Create a project</h2><label>Project name<input name="name" required maxLength={120} disabled={busy} /></label>
						<button disabled={busy} type="submit">Create project</button>
					</form>
					<form className="relay-empty-card" onSubmit={(event) => submit(event, async (request, data) => {
						setInvitationLink('');
						const created = record(await request('invite', {
							organization_id: details.organization.id,
							email: data.get('email'), role: data.get('role') ?? 'member', project_ids: data.getAll('project_id'),
						}));
						const link = previewInvitationUrl(previewOrigin, created?.code, created?.expires_at);
						await open(request, details.organization);
						setInvitationLink(link);
					})}>
						<h2>Invite a member</h2>
						<label>Email address<input name="email" type="email" required maxLength={254} disabled={busy} /></label>
						<label>Role<select name="role" disabled={busy}>{inviteRoles.map((role) =>
							<option key={role} value={role}>{roleLabels[role]}</option>)}</select></label>
						{details.projects.length > 0 && <fieldset disabled={busy}><legend>Starting projects</legend>{details.projects.map((project) => (
							<label key={project.id}><input type="checkbox" name="project_id" value={project.id} />{project.name}</label>
						))}</fieldset>}
						<button disabled={busy} type="submit">Create invite link</button>
					</form>
				</div>
				{invitationLink && <section className="relay-empty-card">
					<label>One-time invitation link<input readOnly value={invitationLink} onFocus={(event) => event.target.select()} /></label>
					<button type="button" onClick={() => {
						if (!navigator.clipboard) { setNotice('Select and copy the link manually.'); return; }
						void navigator.clipboard.writeText(invitationLink).then(() => setNotice('Invitation link copied.'))
							.catch(() => setNotice('Select and copy the link manually.'));
					}}>Copy link</button>
				</section>}
				{details.invitations !== null && <section className="relay-empty-card relay-org-roster">
					<h2>Pending invitations</h2>
					{details.invitations.length === 0 ? <p>There are no pending invitations.</p> :
						<ul>{details.invitations.map((invite) => <li key={invite.id}>
							<div><strong>{invite.email}</strong><small>{roleLabels[invite.role]} · Expires {new Date(invite.expires_at * 1000).toLocaleDateString()}</small></div>
							{(invite.role !== 'admin' || details.access.role === 'owner') && <button type="button" disabled={busy}
								aria-label={`Revoke invitation for ${invite.email}`} onClick={() => void run(async (request) => {
									await request('revoke_invitation', { organization_id: details.organization.id, invitation_id: invite.id });
									await open(request, details.organization);
									setNotice('Invitation revoked.');
								})}>Revoke</button>}
						</li>)}</ul>}
				</section>}
				<section className="relay-empty-card relay-org-roster">
					<h2>Members</h2>
					{details.projects.length > 0 && <label>Manage project access<select value={selectedProject} disabled={busy} onChange={(event) => setSelectedProject(event.target.value)}>{details.projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>}
					<ul>{details.members.map((member) => <li key={member.id}>
						<div><strong>{member.id === details.access.id ? 'You' : member.email ?? 'Organization owner'}</strong><small>{roleLabels[member.role]}</small></div>
						{selectedProject && <label><input type="checkbox" checked={member.project_ids.includes(selectedProject)} disabled={busy} onChange={(event) => {
							const present = event.target.checked;
							void run(async (request) => {
								await request('set_project_member', { organization_id: details.organization.id, project_id: selectedProject, member_id: member.id, present });
								await open(request, details.organization);
								setSelectedProject(selectedProject);
							});
						}} /> Project access</label>}
						{details.access.role === 'owner' && member.role !== 'owner' && (
							<label>Role<select disabled={busy} value={member.role} aria-label={`Role for ${member.email ?? 'member'}`} onChange={(event) => {
								const role = event.target.value;
								if (!roleOf(role) || role === 'owner') return;
								void run(async (request) => {
									await request('set_member_role', { organization_id: details.organization.id, member_id: member.id, role });
									await open(request, details.organization);
									setSelectedProject(selectedProject);
									setNotice(member.role === 'admin' ? 'Role updated and pending invitations revoked.' : 'Role updated.');
								});
							}}>{inviteRoles.map((role) => <option key={role} value={role}>{roleLabels[role]}</option>)}</select></label>
						)}
						{member.role !== 'owner' && (member.role !== 'admin' || details.access.role === 'owner') && (
							<button type="button" disabled={busy} onClick={() => void run(async (request) => {
								await request('remove_member', { organization_id: details.organization.id, member_id: member.id });
								await open(request, details.organization);
							})}>Remove member</button>
						)}
					</li>)}</ul>
				</section>
			</>}
		</section>}
	</main>;
}
