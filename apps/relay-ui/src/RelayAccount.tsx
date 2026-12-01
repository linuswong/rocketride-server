import React, { useEffect, useState } from 'react';
import { useAuth0 } from '@auth0/auth0-react';
import { ConnectionRequestError, requestRelay } from './relayApi';
import { previewOrganizations, roleLabels } from './organizationChatResponse';
import { useOrganizationDirectory } from './RelayViews';

export function RelayAccount({ active, audience, subject, selected, onOpen }: {
	active: boolean; audience: string; subject: string; selected: string; onOpen: (id: string) => void;
}) {
	const { getAccessTokenSilently, getIdTokenClaims } = useAuth0();
	const [directory, setDirectory] = useOrganizationDirectory();
	const organizations = directory?.every(({ role }) => role) ? directory : undefined;
	const [failed, setFailed] = useState(false);
	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		if (!active) {
			setFailed(false);
			return;
		}
		const controller = new AbortController();
		const { signal } = controller;
		setFailed(false);
		async function load() {
			const api = await getAccessTokenSilently({ authorizationParams: { audience }, timeoutInSeconds: 8 });
			if (!api || (await getIdTokenClaims())?.sub !== subject) throw new ConnectionRequestError(401);
			if (signal.aborted) return;
			const response = await requestRelay({ api }, { action: 'organizations', operation: 'list_organizations' }, signal);
			if (!signal.aborted) {
				const list = previewOrganizations(response.result);
				if (list.some(({ role }) => !role)) throw new Error('Organization role missing.');
				setDirectory(list);
			}
		}
		void load().catch((error: unknown) => {
			if (signal.aborted) return;
			if (error instanceof ConnectionRequestError && (error.status === 401 || error.status === 403)) setDirectory(undefined);
			setFailed(true);
		});
		return () => controller.abort();
	}, [active, attempt, audience, getAccessTokenSilently, getIdTokenClaims, setDirectory, subject]);
	return <section className="relay-empty-card relay-memberships" aria-labelledby="relay-memberships">
		<h2 id="relay-memberships">Organization memberships</h2>
		{failed ? <><p role="alert">Relay couldn’t load your memberships.</p><button type="button" onClick={() => setAttempt((value) => value + 1)}>Retry</button></>
			: organizations === undefined ? <p role="status">Loading memberships…</p>
				: organizations.length === 0 ? <p>You haven’t joined an organization yet.</p>
					: <ul>{organizations.map(({ id, name, role }) => <li key={id}>
						<div><strong>{name}</strong><span>{role && roleLabels[role]}{selected === id && ' · Current organization'}</span></div>
						<button type="button" aria-label={`Open ${name}`} onClick={() => onOpen(id)}>Open</button>
					</li>)}</ul>}
	</section>;
}
