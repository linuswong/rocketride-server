import React, { useEffect, useRef, useState } from 'react';
import { useAuth0 } from '@auth0/auth0-react';
import { getAccountAccessToken } from './authDiagnostics';
import { ConnectionRequestError, requestRelay } from './relayApi';

type Channel = { channel_id: string | null; title: string; selection_id: string | null; project_id: string | null };
type ChannelList = { channels: Channel[]; limited: boolean };
type Change = { operation: 'add'; channel_id: string; project_id: string | null }
	| { operation: 'remove'; selection_id: string }
	| { operation: 'update'; selection_id: string; expected_project_id: string | null; project_id: string | null };

function channelList(value: unknown): ChannelList {
	if (!value || typeof value !== 'object' || !('channels' in value) || !Array.isArray(value.channels)
		|| !('limited' in value) || typeof value.limited !== 'boolean' || !value.channels.every((channel) =>
			channel && typeof channel === 'object' && typeof channel.title === 'string'
			&& (channel.channel_id === null || /^[CG][A-Z0-9]{1,31}$/.test(channel.channel_id))
			&& (channel.selection_id === null || /^[a-f0-9]{32}$/.test(channel.selection_id))
			&& (channel.project_id === null || /^[a-f0-9]{32}$/.test(channel.project_id))
			&& (channel.channel_id !== null || channel.selection_id !== null))) {
		throw new Error('Unexpected Slack channel list.');
	}
	return { channels: value.channels, limited: value.limited };
}

export function RelaySlackSources({ audience, domain, subject, organization, projects, disabled, onSources }: {
	audience: string; domain: string; subject: string; organization: string;
	projects: { id: string; name: string }[]; disabled: boolean; onSources: () => void;
}) {
	const { getAccessTokenSilently, getAccessTokenWithPopup, getIdTokenClaims } = useAuth0();
	const [listing, setListing] = useState<ChannelList>();
	const [running, setRunning] = useState(false);
	const busy = disabled || running;
	const [verify, setVerify] = useState(false);
	const [message, setMessage] = useState('');
	const [error, setError] = useState('');
	const [filter, setFilter] = useState('');
	const active = useRef<AbortController | null>(null);
	const popup = useRef<Window | null>(null);
	useEffect(() => () => { active.current?.abort(); popup.current?.close(); }, []);

	async function run(change?: Change, interactive = false) {
		if (disabled || active.current) return;
		const windowForAuth = interactive ? window.open('about:blank', '_blank', 'popup,width=530,height=690') : null;
		if (interactive && !windowForAuth) { setError('Allow pop-ups for Relay and try again.'); return; }
		popup.current = windowForAuth;
		const controller = new AbortController();
		active.current = controller;
		const { signal } = controller;
		setRunning(true);
		setError('');
		setMessage('');
		setVerify(false);
		try {
			let api = await getAccessTokenSilently({ authorizationParams: { audience }, timeoutInSeconds: 8 }).catch(() => undefined);
			if (!api && windowForAuth && !signal.aborted) {
				api = await getAccessTokenWithPopup({ authorizationParams: { audience } }, { popup: windowForAuth, closePopup: false }).catch(() => undefined);
			}
			if (signal.aborted) return;
			if (!api) {
				setVerify(true);
				setListing(undefined);
				setError('Verify your Auth0 session to manage Slack channels.');
				return;
			}
			const account = await getAccountAccessToken({ getAccessTokenSilently, getAccessTokenWithPopup }, domain, signal,
				{ popup: windowForAuth }).catch(() => undefined);
			if (signal.aborted) return;
			const sameSubject = (await getIdTokenClaims())?.sub === subject;
			if (signal.aborted) return;
			if (!sameSubject) {
				setVerify(true);
				setListing(undefined);
				setError('Verify your Auth0 session with the account you used to sign in to Relay.');
				return;
			}
			const base = { action: 'slack_sources', organization_id: organization };
			if (change) {
				const updated = await requestRelay({ api, account }, { ...base, ...change }, signal);
				if (updated.result !== true) throw new Error('Unexpected Slack source response.');
				if (!signal.aborted) setMessage('Slack source settings saved.');
			}
			const response = await requestRelay({ api, account }, { ...base, operation: 'list' }, signal);
			if (!signal.aborted) setListing(channelList(response.result));
		} catch (reason) {
			if (signal.aborted) return;
			const status = reason instanceof ConnectionRequestError ? reason.status : 0;
			setListing(undefined);
			const needsVerification = status === 401 || status === 428;
			setVerify(needsVerification);
			setError(needsVerification ? 'Verify your Auth0 session with the account you used to sign in to Relay.'
				: status === 403 ? 'Slack source setup is unavailable for this organization or account.'
				: status === 503 ? 'Open Sources to connect Slack or authorize reads.'
					: 'Relay could not load Slack channels. Check your session and try again.');
		} finally {
			windowForAuth?.close();
			popup.current = null;
			active.current = null;
			if (!signal.aborted) setRunning(false);
		}
	}

	const unselected = listing?.channels.filter((channel) => !channel.selection_id &&
		channel.title.toLowerCase().includes(filter.trim().toLowerCase())) ?? [];
	const selected = listing?.channels.filter((channel) => channel.selection_id) ?? [];
	const audiences = <><option value="">Everyone</option>{projects.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}</>;
	return <section className="relay-empty-card relay-org-sources" aria-label="Live Slack channels">
		<h2>Live Slack channels</h2>
		<p>Choose which channels Relay can search and who can use them.</p>
		<div className="relay-org-tools">
			<button type="button" disabled={busy} onClick={() => void run(undefined, verify)}>
				{verify ? 'Verify Slack access' : listing ? 'Refresh Slack channels' : 'Load Slack channels'}
			</button>
			<button type="button" onClick={onSources}>Open Sources</button>
		</div>
		{running && <p role="status">Checking Slack channels…</p>}
		{message && <p role="status">{message}</p>}
		{error && <p className="relay-notice" role="alert">{error}</p>}
		{listing?.limited && <p>Slack returned a partial list of channels.</p>}
		{listing && <>
			<form className="relay-org-tools" onSubmit={(event) => {
				event.preventDefault();
				const data = new FormData(event.currentTarget), channel = String(data.get('channel') ?? '');
				if (channel) void run({ operation: 'add', channel_id: channel, project_id: String(data.get('project') ?? '') || null });
			}}>
				<label>Filter channels<input value={filter} onChange={(event) => setFilter(event.target.value)} /></label>
				<label>Channel<select name="channel" required disabled={busy || unselected.length === 0}>
					<option value="">Choose a channel</option>{unselected.map((channel) =>
						<option value={channel.channel_id ?? ''} key={channel.channel_id}>{channel.title}</option>)}
				</select></label>
				<label>Access<select name="project" disabled={busy}>{audiences}</select></label>
				<button type="submit" disabled={busy || unselected.length === 0}>Add channel</button>
			</form>
			{selected.length === 0 ? <p>No Slack channels selected.</p> : <ul>{selected.map((channel) => {
				const selectionId = channel.selection_id!;
				return <li key={selectionId}><strong>{channel.title}</strong><div className="relay-org-source-access">
					<form className="relay-org-source-access" key={channel.project_id ?? 'everyone'} onSubmit={(event) => {
						event.preventDefault();
						const project = String(new FormData(event.currentTarget).get('project') ?? '') || null;
						if (project !== channel.project_id) void run({ operation: 'update', selection_id: selectionId,
							expected_project_id: channel.project_id, project_id: project });
					}}>
						<select name="project" aria-label={`Access for ${channel.title}`} defaultValue={channel.project_id ?? ''} disabled={busy}>{audiences}</select>
						<button type="submit" disabled={busy}>Save</button>
					</form>
					<button type="button" disabled={busy} aria-label={`Remove ${channel.title}`} onClick={() =>
						void run({ operation: 'remove', selection_id: selectionId })}>Remove</button>
				</div></li>;
			})}</ul>}
		</>}
	</section>;
}
