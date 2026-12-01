import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth0 } from '@auth0/auth0-react';
import { ConnectionRequestError, requestRelay } from './relayApi';
import { ProviderMark } from './RelayChatIcons';

const labels = {
	checking: 'Checking connection…',
	connected: 'Connected',
	not_connected: 'Not connected',
	reconnect: 'Reconnect required',
	unavailable: 'Temporarily unavailable',
	preview_disabled: 'Notion linking needs a designated local test workspace',
} as const;
type Status = keyof typeof labels;

function statusOf(value: unknown): Status {
	return typeof value === 'string' && value !== 'checking' && Object.hasOwn(labels, value) ? value as Status : 'unavailable';
}

export function RelayNotionConnection({ audience, subject }: { audience: string; subject: string }) {
	const { getAccessTokenSilently, getIdTokenClaims } = useAuth0();
	const [status, setStatus] = useState<Status>('checking');
	const [linked, setLinked] = useState(false);
	const [message, setMessage] = useState('');
	const [error, setError] = useState('');
	const flight = useRef<{ controller: AbortController; popup: Window | null } | null>(null);

	const run = useCallback(async (connect = false) => {
		if (flight.current) return;
		const popup = connect ? window.open('about:blank', '_blank', 'popup,width=530,height=690') : null;
		if (connect && !popup) { setError('Allow pop-ups for Relay to connect Notion.'); return; }
		const controller = new AbortController();
		const { signal } = controller;
		flight.current = { controller, popup };
		setError('');
		setMessage(connect ? 'Starting Notion authorization…' : '');
		const update = (reply: Record<string, unknown>) => {
			const next = statusOf(reply.status);
			setStatus(next);
			if (next === 'connected' || reply.linked === true) setLinked(true);
			else if (next === 'not_connected' || next === 'reconnect') setLinked(false);
		};
		try {
			const api = await getAccessTokenSilently({ authorizationParams: { audience }, timeoutInSeconds: 8 });
			const sameSubject = Boolean(api) && (await getIdTokenClaims())?.sub === subject;
			if (signal.aborted) return;
			if (!api || !sameSubject) throw new ConnectionRequestError(401);
			const tokens = { api };
			if (!popup) {
				const reply = await requestRelay(tokens, { action: 'notion_status' }, signal);
				if (!signal.aborted) update(reply);
				return;
			}
			const reply = await requestRelay(tokens, { action: 'notion_start' }, signal);
			if (signal.aborted) return;
			if (typeof reply.url !== 'string' || typeof reply.state !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(reply.state)) {
				throw new Error('Unexpected Notion authorization response.');
			}
			const url = new URL(reply.url);
			if (url.origin !== 'https://mcp.notion.com' || url.pathname !== '/authorize' || url.username || url.password
				|| url.searchParams.get('state') !== reply.state) throw new Error('Invalid Notion authorization location.');
			popup.location.replace(url.href);
			setMessage('Choose the designated Notion test workspace in the pop-up.');
			const deadline = Date.now() + 300_000;
			while (!signal.aborted && !popup.closed && Date.now() < deadline) {
				const progress = await requestRelay(tokens, { action: 'notion_finish', state: reply.state }, signal);
				if (signal.aborted) return;
				if (progress.status !== 'authorizing') { update(progress); return; }
				await new Promise((resolve) => window.setTimeout(resolve, 1500));
			}
			if (!signal.aborted) setError('Notion authorization was closed or expired. Try again.');
		} catch (reason) {
			if (signal.aborted) return;
			const code = reason instanceof ConnectionRequestError ? reason.status : 0;
			setStatus(code === 400 && !connect ? 'preview_disabled' : 'unavailable');
			if (connect) setError(code === 403 ? 'Choose the designated Notion test workspace.'
				: code === 401 ? 'Verify your Relay sign-in and try again.' : 'Relay could not verify the Notion link. Try again.');
		} finally {
			popup?.close();
			if (flight.current?.controller === controller) {
				flight.current = null;
				setMessage('');
			}
		}
	}, [audience, subject, getAccessTokenSilently, getIdTokenClaims]);

	useEffect(() => {
		void run();
		return () => {
			flight.current?.controller.abort();
			flight.current?.popup?.close();
			flight.current = null;
		};
	}, [run]);

	return <article className="relay-empty-card">
		<h2><ProviderMark provider="notion" />Notion</h2>
		<p className="relay-provider-state" data-status={status}>{linked && status === 'unavailable' && 'Linked · '}{labels[status]}</p>
		{(status === 'not_connected' || status === 'reconnect') && <button type="button" disabled={Boolean(message)} onClick={() => void run(true)}>{status === 'reconnect' ? 'Reconnect Notion' : 'Connect Notion'}</button>}
		{(status === 'connected' || status === 'unavailable') && <button type="button" disabled={Boolean(message)} onClick={() => void run()}>Check Notion connection</button>}
		{message && <p role="status">{message}</p>}
		{error && <p className="relay-notice" role="alert">{error}</p>}
	</article>;
}
