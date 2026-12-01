import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth0 } from '@auth0/auth0-react';
import { authDiagnostic, getAccountAccessToken, requiresInteractiveVerification } from './authDiagnostics';
import { ConnectionRequestError, previewOrigin, requestRelay } from './relayApi';
import { RelayNotionConnection } from './RelayNotionConnection';
import { ProviderMark } from './RelayChatIcons';
import { readLastKnownLinks, rememberLink, type LinkedProvider } from './sourceLinkStatus';
import './relay-connections.css';

const providers = { slack: 'Slack', drive: 'Google Drive' } as const;
type Provider = LinkedProvider;
const providerKeys = Object.keys(providers) as Provider[];
const statusLabels = {
	unknown: 'Checking connection…',
	connected: 'Connected',
	not_connected: 'Not connected',
	multiple_accounts: 'Multiple accounts linked',
	permission_required: 'Drive read permission needed',
	scope_required: 'Linked · Slack read access needed',
	verification_required: 'Access check paused',
	unavailable: 'Status temporarily unavailable',
	preview_disabled: 'Connection unavailable in this preview',
} as const;
type Status = keyof typeof statusLabels;
type ConnectionAction = { provider?: Provider; slackAction?: 'verify' | 'authorize_reads' | 'disconnect_test'; interactive?: boolean; driveRead?: boolean };

function statusOf(value: unknown): Status {
	return typeof value === 'string' && value !== 'unknown' && Object.hasOwn(statusLabels, value) ? value as Status : 'unavailable';
}

export function RelayConnections({ active, domain, audience, subject, organizationPreview }: {
	active: boolean; domain: string; audience: string; subject: string; organizationPreview: boolean;
}) {
	const { getAccessTokenSilently, getAccessTokenWithPopup, getIdTokenClaims } = useAuth0();
	const [statuses, setStatuses] = useState<Record<Provider, Status>>({ slack: 'unknown', drive: 'unknown' });
	const linkKey = organizationPreview && window.location.origin === previewOrigin
		? `relay-source-links:${JSON.stringify([domain, audience, subject])}` : '';
	const [linked, setLinked] = useState(() => readLastKnownLinks(linkKey));
	const [activity, setActivity] = useState('');
	const [error, setError] = useState('');
	const [slackTest, setSlackTest] = useState(false);
	const [slackDisconnect, setSlackDisconnect] = useState(false);
	const [testResult, setTestResult] = useState<{ answer: string; citation?: string }>();
	const flight = useRef<{ requests: AbortController; popup: Window | null } | null>(null);
	const retryStatusOnOpen = useRef(false);

	const run = useCallback(async ({ provider, slackAction, interactive = false, driveRead = false }: ConnectionAction = {}) => {
		if (flight.current || window.location.origin !== previewOrigin) return;
		const needsPopup = interactive || Boolean(provider);
		const popup = needsPopup ? window.open('about:blank', '_blank', 'popup,width=530,height=690') : null;
		if (needsPopup && !popup) {
			setError('Allow pop-ups for Relay and try again.');
			return;
		}
		const requests = new AbortController();
		const { signal } = requests;
		flight.current = { requests, popup };
		setError('');
		setTestResult(undefined);
		setActivity(needsPopup ? 'Checking employee access…' : 'Checking source connections…');
		const update = (provider: Provider, value: unknown) => {
			const status = statusOf(value);
			setStatuses((current) => ({ ...current, [provider]: status }));
			if (['connected', 'multiple_accounts', 'permission_required', 'scope_required', 'not_connected'].includes(status)) {
				const isLinked = status !== 'not_connected';
				rememberLink(linkKey, provider, isLinked);
				setLinked((current) => ({ ...current, [provider]: isLinked }));
			}
		};
		let stage = 'Relay access';
		const checked = new Set<Provider>();
		try {
			const api = await getAccessTokenSilently({ authorizationParams: { audience }, timeoutInSeconds: 8 });
			if (signal.aborted) return;
			if (!api) throw new Error('Relay access unavailable.');
			if (!provider && !slackAction && organizationPreview) {
				const result = await requestRelay({ api }, { action: 'background_status' }, signal).catch((reason: unknown) => {
					if (reason instanceof ConnectionRequestError && [401, 403, 428].includes(reason.status)) return undefined;
					throw reason;
				});
				if (signal.aborted) return;
				if (result && (await getIdTokenClaims())?.sub === subject) {
					if (signal.aborted) return;
					setSlackDisconnect(result.slack_disconnect_test === true);
					for (const item of providerKeys) {
						const status = statusOf(result[item]);
						if (status !== 'connected' && status !== 'preview_disabled') continue;
						update(item, status);
						checked.add(item);
					}
					if (checked.size === providerKeys.length) {
						retryStatusOnOpen.current = false;
						return;
					}
				}
			}
			stage = 'Auth0 My Account access';
			const account = await getAccountAccessToken({ getAccessTokenSilently, getAccessTokenWithPopup },
				domain, signal, { link: Boolean(provider), disconnect: slackAction === 'disconnect_test', popup });
			if (signal.aborted) return;
			if (!account) throw { error: 'login_required' };
			const sameSubject = (await getIdTokenClaims())?.sub === subject;
			if (signal.aborted) return;
			if (!sameSubject) {
				if (!provider && !slackAction) setStatuses({ slack: 'unavailable', drive: 'unavailable' });
				setError('Use the same Auth0 employee account for Relay and Connected Accounts.');
				return;
			}
			const tokens = { api, account };
			stage = 'Local connection';
			if (slackAction === 'disconnect_test') {
				setActivity('Disconnecting the Slack test link…');
				const result = await requestRelay(tokens, { action: 'disconnect_slack_test' }, signal);
				if (signal.aborted) return;
				setSlackDisconnect(false);
				update('slack', result.status);
				return;
			}
			if (slackAction === 'verify') {
				setActivity('Verifying the fictional Slack test message…');
				const result = await requestRelay(tokens, { action: 'verify_slack_test' }, signal);
				if (signal.aborted) return;
				if (typeof result.error === 'string') { setError(result.error); return; }
				if (typeof result.answer !== 'string') throw new Error('Unexpected Slack test response.');
				const link: unknown = Array.isArray(result.citations) ? result.citations[0]?.source_id : undefined;
				const citation = typeof link === 'string' && /^https:\/\/app\.slack\.com\/archives\/[CG][A-Z0-9]+\/p\d+$/.test(link)
					? link : undefined;
				setTestResult({ answer: result.answer, citation });
				return;
			}
			if (!provider) {
				const result = await requestRelay(tokens, { action: 'status' }, signal);
				if (signal.aborted) return;
				retryStatusOnOpen.current = false;
				for (const item of providerKeys) {
					if (statusOf(result[item]) === 'unavailable' && checked.has(item)) continue;
					update(item, result[item] ?? (item === 'drive' ? 'preview_disabled' : 'unavailable'));
				}
				if (result.drive_stage === 'account_lookup') setError('Auth0 couldn’t list Google Drive accounts. Retry the connection check.');
				if (result.drive_stage === 'rate_limited') setError('Auth0 is limiting connection checks. Wait briefly and check again. Your links are kept.');
				setSlackTest(result.slack_test === true);
				return;
			}
			if (!popup) return;
			const action = slackAction === 'authorize_reads' ? 'start_slack_read' : driveRead ? 'start_drive_read' : 'start';
			const started = await requestRelay(tokens, { action, provider }, signal);
			if (typeof started.url !== 'string' || typeof started.state !== 'string') {
				update(provider, started.status);
				return;
			}
			const consentUrl = new URL(started.url);
			if (consentUrl.origin !== `https://${domain}` || consentUrl.username || consentUrl.password) {
				throw new Error('Relay received an invalid authorization destination.');
			}
			popup.location.replace(consentUrl.href);
			setActivity(`Complete ${providers[provider]} authorization in the pop-up.`);
			const end = Date.now() + 300_000;
			while (!signal.aborted && Date.now() < end) {
				const result = await requestRelay(tokens, { action: 'finish', state: started.state }, signal);
				if (result.status !== 'authorizing') {
					update(provider, result.status);
					return;
				}
				await new Promise((resolve) => window.setTimeout(resolve, 1500));
			}
			if (!signal.aborted) throw new Error('Authorization expired. Start a new connection.');
		} catch (reason: unknown) {
			if (!signal.aborted) {
				const diagnostic = authDiagnostic(reason, audience);
				const needsVerification = stage === 'Auth0 My Account access' && requiresInteractiveVerification(diagnostic, needsPopup);
				if (!provider && !slackAction) {
					retryStatusOnOpen.current = needsVerification;
					const status = needsVerification ? 'verification_required' : 'unavailable';
					setStatuses((current) => ({
						slack: checked.has('slack') ? current.slack : status,
						drive: checked.has('drive') ? current.drive : status,
					}));
				}
				if (stage === 'Auth0 My Account access' && diagnostic.startsWith('missing_scopes')) {
					setError('The Auth0 renewal policy needs read access to linked accounts. Ask the Relay administrator to check this setting.');
				} else if (stage !== 'Local connection') {
					setError(!needsPopup
						? (needsVerification ? '' : `${stage} is temporarily unavailable. Retry in Sources.`)
						: diagnostic === 'authentication_assurance_required'
						? 'Auth0 did not grant the verification required for connected accounts. Sign in with the same test account and complete its MFA challenge. If no challenge appears, check that this Auth0 user has an enrolled factor.'
						: `${stage} failed (${diagnostic}). Retry with the same employee account.`);
				} else if (reason instanceof ConnectionRequestError) {
					setError(slackAction === 'verify' && reason.status === 403
						? 'This Auth0 account is not the designated Slack test user. Sign in with the test account to verify the message.'
						: provider === 'drive'
						? 'Google Drive could not connect. Check the Google connection and Drive consent in Auth0.'
						: `Relay could not complete the request (HTTP ${reason.status}).`);
				} else {
					setError('Relay could not reach the HTTPS connections listener. Check the localhost certificate and retry.');
				}
			}
		} finally {
			if (flight.current?.requests === requests) {
				popup?.close();
				flight.current = null;
				setActivity('');
			}
		}
	}, [audience, domain, getAccessTokenSilently, getAccessTokenWithPopup, getIdTokenClaims, linkKey, organizationPreview, subject]);

	useEffect(() => {
		void run();
		return () => {
			flight.current?.requests.abort();
			flight.current?.popup?.close();
			flight.current = null;
		};
	}, [run]);
	useEffect(() => {
		if (active && retryStatusOnOpen.current) void run();
	}, [active, run]);

	function cancel() {
		flight.current?.requests.abort();
		flight.current?.popup?.close();
		flight.current = null;
		setActivity('');
		setStatuses((current) => ({
			slack: current.slack === 'unknown' ? 'unavailable' : current.slack,
			drive: current.drive === 'unknown' ? 'unavailable' : current.drive,
		}));
	}

	if (window.location.origin !== previewOrigin) {
		return <p role="status">Account linking is available in the Relay localhost preview on port 3701.</p>;
	}
	const verificationNeeded = providerKeys.some((provider) => statuses[provider] === 'verification_required');
	return (
		<section className="relay-connections" aria-label="Source connections">
			<div className="relay-source-grid">
				{providerKeys.map((provider) => (
					<article className="relay-empty-card" key={provider}>
						<h2><ProviderMark provider={provider} />{providers[provider]}</h2>
						<p className="relay-provider-state" data-status={statuses[provider]}>{linked[provider] && (statuses[provider] === 'unavailable' || statuses[provider] === 'verification_required') && 'Previously linked · '}{statusLabels[statuses[provider]]}</p>
						{statuses[provider] === 'scope_required' ? (
							<button type="button" disabled={Boolean(activity)} onClick={() => void run({ provider: 'slack', slackAction: 'authorize_reads' })}>
								Authorize Slack reads
							</button>
						) : statuses[provider] === 'permission_required' && provider === 'drive' ? (
							<button type="button" disabled={Boolean(activity)} onClick={() => void run({ provider, driveRead: true })}>
								Authorize Drive reads
							</button>
						) : statuses[provider] === 'not_connected' && (
							<button type="button" disabled={Boolean(activity)} onClick={() => void run({ provider })}>
								Connect {providers[provider]}
							</button>
						)}
					</article>
				))}
				{organizationPreview && <RelayNotionConnection audience={audience} subject={subject} />}
			</div>
			{verificationNeeded && <p role="status">Auth0 needs to verify your source access. Existing links stay in place.</p>}
			<div className="relay-connection-actions">
				<button type="button" disabled={Boolean(activity)} onClick={() => void run()}>Check connections</button>
				{verificationNeeded && <button type="button" disabled={Boolean(activity)} onClick={() => void run({ interactive: true })}>Verify source access</button>}
				{slackDisconnect && <button type="button" disabled={Boolean(activity)}
					onClick={() => void run({ slackAction: 'disconnect_test', interactive: true })}>Disconnect Slack test link</button>}
				{slackTest && statuses.slack === 'connected' && <button type="button" disabled={Boolean(activity)}
					onClick={() => void run({ slackAction: 'verify', interactive: true })}>Verify Slack test message</button>}
				{activity && <button type="button" onClick={cancel}>Cancel</button>}
			</div>
			{activity && <p role="status">{activity}</p>}
			{testResult && <p role="status">{testResult.answer}{testResult.citation && <>
				{' '}<a href={testResult.citation} target="_blank" rel="noreferrer">Open Slack citation</a>
			</>}</p>}
			{error && <p className="relay-notice" role="alert">{error}</p>}
		</section>
	);
}
