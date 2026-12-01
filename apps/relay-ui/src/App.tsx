import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Auth0Provider, useAuth0 } from '@auth0/auth0-react';
import { AppLayout, ConnectionManager, useWorkspace } from 'shell';
import type { ShellAppProps } from 'shell';
import { authDiagnostic } from './authDiagnostics';
import { PreviewAuthCache } from './previewAuthCache';
import { RelayAccount } from './RelayAccount';
import { RelayChat } from './RelayChat';
import { RelayConnections } from './RelayConnections';
import { RelayFind } from './RelayFind';
import { RelayOrganizationChat } from './RelayOrganizationChat';
import { RelayOrganizations } from './RelayOrganizations';
import { previewOrigin } from './relayApi';
import { clearPreviewInvitation, readPreviewInvitation } from './relayInvite';
import { SyntheticDemo } from './SyntheticDemo';
import { SignInLayout, Workspace } from './RelayViews';
import type { WorkspacePage } from './RelayViews';
import './relay.css';

declare const __RELAY_PREVIEW_AUTH0__: { domain: string; clientId: string; audience: string } | null;

const previewLogoutKey = 'relay-preview:return-from-logout';

/** Return to the shell with only the parameters required to reopen Relay. */
function shellReturnUrl(): string {
	const current = new URL(window.location.href);
	const target = new URL(current.pathname, current.origin);
	target.searchParams.set('appid', 'local.relay');
	if (current.searchParams.get('rrdev') === '1') target.searchParams.set('rrdev', '1');
	return target.toString();
}

function openRelaySettings() {
	ConnectionManager.getInstance().emit('shell:openOverlay', { id: 'settings', section: 'local.relay' });
}

function returningFromPreviewLogout(): boolean {
	try { return Number(window.sessionStorage.getItem(previewLogoutKey)) > Date.now(); }
	catch { return false; }
}

function clearPreviewLogout() {
	try { window.sessionStorage.removeItem(previewLogoutKey); }
	catch { /* The registered logout return URL still works. */ }
}

type SignInAction = 'create' | 'login' | 'signup' | 'switch';

function SignInActions({ invited, canCreate, onSignIn }: {
	invited: boolean; canCreate: boolean; onSignIn?: (action: SignInAction) => void;
}) {
	if (invited) return <>
		<button className="relay-primary" type="button" disabled={!onSignIn} onClick={() => onSignIn?.('login')}>Log in to join <span aria-hidden="true">↗</span></button>
		<button type="button" disabled={!onSignIn} onClick={() => onSignIn?.('signup')}>Sign up to join</button>
	</>;
	return <>
		<button className="relay-primary" type="button" disabled={!canCreate || !onSignIn} onClick={() => onSignIn?.('create')}>Create an organization <span aria-hidden="true">↗</span></button>
		<button type="button" disabled={!onSignIn} onClick={() => onSignIn?.('login')}>Log in</button>
	</>;
}

function SignedInWorkspace({ audience, domain, user, organizationPreview, invitation, onInvitationUsed, createOrganization,
	actionError, onSwitchAccount, onSignOut }: {
	audience: string; domain: string; user: { sub: string; name?: string; email?: string }; organizationPreview: boolean;
	invitation: string; onInvitationUsed: () => void; createOrganization: boolean;
	actionError: string; onSwitchAccount: () => void; onSignOut: () => void;
}) {
	const [selectedPage, setPage] = useState<WorkspacePage>();
	const [organizationId, setOrganizationId] = useState('');
	const [hasNoOrganizations, setHasNoOrganizations] = useState(false);
	const onboarding = organizationPreview && selectedPage === undefined
		? invitation ? 'invite' : createOrganization || hasNoOrganizations ? 'create' : undefined
		: undefined;
	const page = selectedPage ?? (onboarding ? 'organizations' : 'chat');

	return <Workspace page={page} setPage={setPage} name={user.name || user.email || 'Employee'} email={user.email} actionError={actionError}
		onboarding={Boolean(onboarding)} onOpenSettings={organizationPreview ? openRelaySettings : undefined}
		membership={organizationPreview ? <RelayAccount active={page === 'account'} audience={audience} subject={user.sub} selected={organizationId} onOpen={(id) => {
			setOrganizationId(id);
			setPage('organizations');
		}} /> : undefined}
		chat={organizationPreview ? <RelayOrganizationChat audience={audience} domain={domain} subject={user.sub} organizationId={organizationId}
			active={page === 'chat'} onOrganizationChange={setOrganizationId} onNoOrganizations={setHasNoOrganizations}
			onManage={() => setPage('organizations')} onSources={() => setPage('knowledge')} />
			: <RelayChat subject={user.sub} domain={domain} audience={audience} />}
		find={organizationPreview ? <RelayFind audience={audience} domain={domain} subject={user.sub} organizationId={organizationId}
			onOrganizationChange={setOrganizationId} onManage={() => setPage('organizations')} onSources={() => setPage('knowledge')} /> : undefined}
		connections={<RelayConnections active={page === 'knowledge'} subject={user.sub} domain={domain} audience={audience} organizationPreview={organizationPreview} />}
		organizations={organizationPreview ? <RelayOrganizations audience={audience} domain={domain} subject={user.sub}
			active={page === 'organizations'} onboarding={onboarding} invitation={invitation} onInvitationUsed={onInvitationUsed}
			onSources={() => setPage('knowledge')} onSwitchAccount={onSwitchAccount}
			organizationId={organizationId} onOrganizationChange={setOrganizationId} onEnterOrganization={(id) => {
				setOrganizationId(id);
				setPage('chat');
			}} /> : undefined} onSwitchAccount={onSwitchAccount} onSignOut={onSignOut} />;
}

function Session({ audience, domain, clientId, sessionCache, persistent, organizationPreview, invitation, onInvitationUsed }: {
	audience: string; domain: string; clientId: string; organizationPreview: boolean;
	sessionCache?: PreviewAuthCache; persistent: boolean; invitation: string; onInvitationUsed: () => void;
}) {
	const { isLoading, isAuthenticated, user, error, loginWithPopup, logout, getAccessTokenSilently } = useAuth0();
	const [createOrganization, setCreateOrganization] = useState(false);
	const [actionError, setActionError] = useState('');
	const [restoring, setRestoring] = useState(false);
	const [restoreDiagnostic, setRestoreDiagnostic] = useState('');
	const [signingOut, setSigningOut] = useState(false);
	const restoreAttempted = useRef(false);
	const pendingLogin = useRef(false);
	const sessionChannel = useRef<BroadcastChannel | null>(null);
	const [remoteChanged, setRemoteChanged] = useState(false);
	const [switching, setSwitching] = useState(false);
	const [channelReady, setChannelReady] = useState(false);
	const [channelFailed, setChannelFailed] = useState(false);

	// Only a non-secret invalidation signal crosses tabs. A signal never grants
	// access. Leave the shared SDK cache alone when another tab signed in.
	useEffect(() => {
		if (typeof BroadcastChannel === 'undefined') { setChannelFailed(true); return; }
		let channel: BroadcastChannel;
		try { channel = new BroadcastChannel(`relay-session:${domain}:${clientId}`); }
		catch { setChannelFailed(true); return; }
		setChannelReady(true);
		sessionChannel.current = channel;
		const hideSession = () => {
			setRemoteChanged(true);
			setActionError('');
			setCreateOrganization(false);
			if (!persistent) void logout({ openUrl: false }).catch(() => setActionError('Reload this tab to sign in again.'));
		};
		channel.onmessage = (event: MessageEvent<unknown>) => { if (event.data === 'session-changed') hideSession(); };
		const checkGeneration = (event: StorageEvent) => { if (sessionCache && event.key === sessionCache.generationKey) hideSession(); };
		window.addEventListener('storage', checkGeneration);
		return () => { sessionChannel.current = null; channel.close(); window.removeEventListener('storage', checkGeneration); };
	}, [sessionCache, persistent, domain, clientId, logout]);

	const startLogin = async (action: SignInAction) => {
		if (pendingLogin.current) return;
		const popup = window.open('about:blank', '_blank', 'popup,width=530,height=690');
		if (!popup) { setActionError('Allow pop-ups for Relay and try again.'); return; }
		setActionError('');
		pendingLogin.current = true;
		setSwitching(true);
		if (action !== 'switch') setCreateOrganization(action === 'create');
		try {
			sessionCache?.startNewSession();
			if (action === 'switch') {
				sessionChannel.current?.postMessage('session-changed');
				await logout({ openUrl: false });
			}
			const authorizationParams = action === 'create' || action === 'signup'
				? { prompt: 'login' as const, screen_hint: 'signup' as const }
				: action === 'switch' || invitation ? { prompt: 'login' as const } : undefined;
			await loginWithPopup({ authorizationParams }, { popup });
			setRemoteChanged(false);
			sessionChannel.current?.postMessage('session-changed');
		} catch (reason: unknown) {
			setActionError(`Could not complete sign-in. Diagnostic: ${authDiagnostic(reason, audience)}.`);
		} finally {
			popup.close();
			pendingLogin.current = false;
			setSwitching(false);
		}
	};

	// checkSession can silently skip or swallow failure. Try the SDK's supported
	// silent flow once if the SDK has not recovered the existing session.
	useEffect(() => {
		if (!channelReady || remoteChanged || isLoading || error || restoreAttempted.current) return;
		restoreAttempted.current = true;
		if (isAuthenticated) return;
		setRestoring(true);
		void getAccessTokenSilently().then(() => setRestoreDiagnostic('')).catch((reason: unknown) => {
			setRestoreDiagnostic(authDiagnostic(reason, audience));
		}).finally(() => setRestoring(false));
	}, [channelReady, remoteChanged, isLoading, isAuthenticated, error, getAccessTokenSilently, audience]);

	useEffect(() => {
		if (!isAuthenticated || remoteChanged || signingOut || switching) return;
		let current = true;
		function check() {
			if (document.hidden) return;
			void getAccessTokenSilently({ timeoutInSeconds: 8 }).catch((reason: unknown) => {
				const diagnostic = authDiagnostic(reason, audience);
				if (!current || !/^(login_required|consent_required|interaction_required|invalid_grant|missing_refresh_token)\b/.test(diagnostic)) return;
				setRestoreDiagnostic(diagnostic);
				setRemoteChanged(true);
				sessionChannel.current?.postMessage('session-changed');
				try { sessionCache?.startNewSession(); }
				catch { setActionError('Relay could not clear its saved session.'); }
				void logout({ openUrl: false }).catch(() => setActionError('Reload Relay to sign in again.'));
			});
		}
		const timer = window.setInterval(check, 60_000);
		document.addEventListener('visibilitychange', check);
		return () => { current = false; window.clearInterval(timer); document.removeEventListener('visibilitychange', check); };
	}, [audience, sessionCache, getAccessTokenSilently, isAuthenticated, logout, remoteChanged, signingOut, switching]);

	if (channelFailed) return <main><p role="alert">Relay cannot synchronize sign-out across tabs in this browser. Sign-in is unavailable.</p></main>;
	if (!channelReady) return <p role="status">Preparing employee session…</p>;
	if (isLoading || restoring || switching) return <SignInLayout invited={Boolean(invitation)}><p role="status">Checking your session…</p></SignInLayout>;
	if (error) return <main><p role="alert">Employee sign-in failed. Diagnostic: {authDiagnostic(error, audience)}.</p><button type="button" onClick={() => window.location.reload()}>Retry</button></main>;
	if (signingOut) return <main><p role="status">Signing out…</p>{actionError && <><p role="alert">{actionError}</p><button type="button" onClick={() => window.location.reload()}>Reload</button></>}</main>;
	if (!isAuthenticated || remoteChanged) return (
		<SignInLayout invited={Boolean(invitation)}>
			{remoteChanged && <p className="relay-notice" role="status">Your Relay session changed. Sign in to continue in this tab.</p>}
			{restoreDiagnostic && !restoreDiagnostic.startsWith('login_required') && <p className="relay-notice" role="status">
				{restoreDiagnostic.startsWith('consent_required') ? 'Auth0 needs you to confirm this localhost session. Continue to use your existing sign-in.'
					: `Session could not be restored automatically (diagnostic: ${restoreDiagnostic}). Sign in to continue.`}
			</p>}
			<SignInActions invited={Boolean(invitation)} canCreate={organizationPreview} onSignIn={(action) => void startLogin(action)} />
			{actionError && <p className="relay-notice" role="alert">{actionError}</p>}
		</SignInLayout>
	);
	if (!user?.sub) return <main><p role="alert">Employee identity is unavailable. Sign in again.</p><button type="button" onClick={() => window.location.reload()}>Retry</button></main>;
	return <SignedInWorkspace key={user.sub} user={{ ...user, sub: user.sub }} audience={audience} domain={domain}
		organizationPreview={organizationPreview} invitation={invitation} onInvitationUsed={onInvitationUsed}
		createOrganization={createOrganization} actionError={actionError} onSwitchAccount={() => void startLogin('switch')} onSignOut={() => {
		setActionError(''); setSigningOut(true); sessionChannel.current?.postMessage('session-changed');
		try { sessionCache?.startNewSession(); }
		catch { setActionError('Relay could not clear its saved session.'); }
		if (organizationPreview) {
			// Keep the registered Auth0 URL and restore the preview flag in this tab after logout.
			try { window.sessionStorage.setItem(previewLogoutKey, String(Date.now() + 300_000)); }
			catch { /* The browser can still sign out without restoring the preview flag. */ }
		}
		void logout({ logoutParams: { returnTo: shellReturnUrl() } }).catch(() => {
			clearPreviewLogout();
			setActionError('Sign-out could not be completed. Reload and try again.');
		});
	}} />;
}

const App: React.FC<ShellAppProps> = () => {
	const { loaded, settings } = useWorkspace();
	const [darkPalette, setDarkPalette] = useState(() =>
		getComputedStyle(document.documentElement).getPropertyValue('--rr-palette-mode').trim() === 'dark');
	useEffect(() => {
		return ConnectionManager.getInstance().on('shell:themeChange', ({ tokens }) => {
			setDarkPalette(tokens['--rr-palette-mode'] === 'dark');
		});
	}, []);
	const query = new URLSearchParams(window.location.search);
	// Per-user workspace overrides are for loopback development only.
	// Production remains closed until an administrator-controlled source exists.
	const localPreview = process.env.NODE_ENV === 'development'
		&& ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)
		&& query.get('rrdev') === '1';
	const [resumeOrganizationPreview] = useState(() => localPreview && window.location.origin === previewOrigin
		&& !query.has('relay-org-preview') && returningFromPreviewLogout());
	const organizationPreview = localPreview && window.location.origin === previewOrigin
		&& (query.get('relay-org-preview') === '1' || resumeOrganizationPreview);
	useEffect(() => {
		if (!organizationPreview) return;
		clearPreviewLogout();
		if (!resumeOrganizationPreview) return;
		const current = new URL(window.location.href);
		if (current.searchParams.has('relay-org-preview')) return;
		current.searchParams.set('relay-org-preview', '1');
		window.history.replaceState(window.history.state, '', current);
	}, [organizationPreview, resumeOrganizationPreview]);
	const [invitation, setInvitation] = useState(() => {
		if (!organizationPreview) return '';
		try { return readPreviewInvitation(window.sessionStorage); }
		catch { return ''; }
	});
	// A complete operator configuration also works before the RocketRide workspace loads.
	const operatorAuth = typeof __RELAY_PREVIEW_AUTH0__ === 'undefined' ? null : __RELAY_PREVIEW_AUTH0__;
	const [domain, clientId, audience] = (operatorAuth ? [operatorAuth.domain, operatorAuth.clientId, operatorAuth.audience]
		: [settings['local.relay.auth0Domain'], settings['local.relay.auth0ClientId'], settings['local.relay.auth0Audience']])
		.map((value) => String(value || '').trim());
	const configured = localPreview && /^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.auth0\.com$/.test(domain)
		&& !domain.includes('..') && Boolean(clientId) && Boolean(audience) && audience !== clientId;
	const persistentSession = organizationPreview && settings['local.relay.auth0PersistentSession'] === true;
	const connectedAccountRenewal = organizationPreview && settings['local.relay.auth0ConnectedAccountRenewal'] === true;
	const sessionCache = useMemo(() => {
		if (!organizationPreview || !configured) return undefined;
		try { return new PreviewAuthCache(window.localStorage, `relay-auth0:${JSON.stringify([domain, clientId, audience])}`); }
		catch { return undefined; }
	}, [audience, clientId, configured, domain, organizationPreview]);
	const cache = persistentSession ? sessionCache : undefined;
	const [cacheProblem, setCacheProblem] = useState(false);
	useEffect(() => {
		if (!loaded) return;
		try {
			if (!persistentSession) sessionCache?.clearSavedSession();
			setCacheProblem(persistentSession && !sessionCache);
		} catch { setCacheProblem(true); }
	}, [loaded, persistentSession, sessionCache]);
	const returnUrl = shellReturnUrl();
	const syntheticDemo = localPreview && query.get('relay-demo') === '1';
	return (
		<AppLayout showStatus>
			<div className="relay-app" data-palette={darkPalette ? 'dark' : 'light'}>
				{syntheticDemo ? <SyntheticDemo /> : !localPreview ? (
					<SignInLayout><SignInActions invited={false} canCreate={false} />
						<p className="relay-notice" role="status">Relay sign-up and login aren’t available for this environment yet.</p>
					</SignInLayout>
				) : !configured ? (
					<SignInLayout invited={Boolean(invitation)}><SignInActions invited={Boolean(invitation)} canCreate={false} />
						<p className="relay-notice">The preview operator must configure Auth0 before you can continue.</p>
						{loaded && <button type="button" onClick={openRelaySettings}>Open Relay settings</button>}
					</SignInLayout>
				) : cacheProblem ? (
					<SignInLayout><p className="relay-notice" role="alert">Relay couldn’t update its saved session in this browser.</p><button type="button" onClick={openRelaySettings}>Open Relay settings</button></SignInLayout>
				) : (
					<Auth0Provider key={`${domain}|${clientId}|${audience}|${persistentSession}|${connectedAccountRenewal}`} domain={domain} clientId={clientId}
						cache={cache} useRefreshTokens={Boolean(cache) || connectedAccountRenewal}
						useMrrt={connectedAccountRenewal} useRefreshTokensFallback={Boolean(cache) && !connectedAccountRenewal} skipRedirectCallback
						authorizationParams={{ redirect_uri: returnUrl, audience }}>
						<Session audience={audience} domain={domain} clientId={clientId} sessionCache={sessionCache} persistent={Boolean(cache)} organizationPreview={organizationPreview}
							invitation={invitation} onInvitationUsed={() => {
								try { clearPreviewInvitation(window.sessionStorage); } catch { /* Storage is unavailable. */ }
								setInvitation('');
							}} />
					</Auth0Provider>
				)}
			</div>
		</AppLayout>
	);
};
export default App;
