import type { Auth0ContextInterface } from '@auth0/auth0-react';

/** Return only known, non-sensitive Auth0 diagnostic categories. */
const knownCodes = new Set([
	'access_denied', 'cancelled', 'consent_required', 'invalid_audience', 'invalid_client',
	'interaction_required', 'invalid_configuration', 'invalid_grant', 'invalid_request', 'invalid_scope', 'login_required',
	'mfa_required', 'missing_refresh_token', 'missing_scopes', 'popup_open', 'server_error', 'timeout', 'unauthorized_client',
]);

export function requiresInteractiveVerification(diagnostic: string, afterPopup = false): boolean {
	return /^(authentication_assurance_required|consent_required|login_required|mfa_required|interaction_required|missing_refresh_token|invalid_grant)\b/.test(diagnostic)
		|| (afterPopup && /^timeout\b/.test(diagnostic));
}

export function authDiagnostic(value: unknown, audience = ''): string {
	if (!value || typeof value !== 'object') return 'unknown';
	const error = value as { error?: unknown; error_description?: unknown; message?: unknown; name?: unknown };
	const message = [error.message, error.error_description].filter((part): part is string => typeof part === 'string').join(' ').toLowerCase();
	if (message.includes('client') && message.includes('not authorized') && message.includes('access')) {
		return audience && message.includes(audience.toLowerCase()) ? 'client_not_authorized_for_configured_api' : 'client_not_authorized_for_resource';
	}
	if (message.includes('callback url mismatch') || message.includes('callback url is not in the list')) return 'callback_url_mismatch';
	if (message.includes('allowed web origins') || message.includes('origin is not allowed')) return 'web_origin_not_allowed';
	if (error.error === 'unmet_authentication_requirements' || message.includes('required authentication assurance level')) {
		return 'authentication_assurance_required';
	}
	if (typeof error.error === 'string' && knownCodes.has(error.error)) {
		const hints = ['callback', 'redirect_uri', 'origin', 'audience', 'client', 'scope', 'response_type', 'web_message', 'grant_type', 'connection', 'session', 'cookie', 'missing', 'required', 'application', 'client_id', 'not found', 'not allowed', 'does not exist', 'not enabled', 'not registered', 'not authorized', 'invalid', 'tenant', 'configuration', 'localhost', 'cross-origin', 'cross origin', 'https'].filter((hint) => message.includes(hint));
		return hints.length ? `${error.error} (${hints.join(', ')})` : error.error;
	}
	if (error.name === 'TypeError') return 'network_or_browser_error';
	return 'unknown';
}

export const accountReadScope = 'read:me:connected_accounts';

export function accountAuthorization(domain: string, { link = false, disconnect = false, reauthenticate = false } = {}) {
	return {
		audience: `https://${domain}/me/`,
		scope: disconnect ? `${accountReadScope} delete:me:connected_accounts`
			: link ? `${accountReadScope} create:me:connected_accounts` : accountReadScope,
		...(reauthenticate ? { prompt: 'login' as const } : {}),
	};
}

type Auth0TokenMethods = Pick<Auth0ContextInterface, 'getAccessTokenSilently' | 'getAccessTokenWithPopup'>;

export async function getAccountAccessToken(
	{ getAccessTokenSilently, getAccessTokenWithPopup }: Auth0TokenMethods,
	domain: string,
	signal: AbortSignal,
	{ link = false, disconnect = false, popup = null }: { link?: boolean; disconnect?: boolean; popup?: Window | null } = {},
): Promise<string | undefined> {
	if (signal.aborted || (disconnect && !popup)) return;
	const authorizationParams = accountAuthorization(domain, { link, disconnect });
	const needsFreshLogin = (reason: unknown) => /^(authentication_assurance_required|mfa_required)\b/.test(authDiagnostic(reason));
	let reauthenticate = false;
	try {
		// Request create or delete grants only after an explicit user action.
		const account = await getAccessTokenSilently({ authorizationParams,
			...(link || disconnect ? { cacheMode: 'cache-only' } : { timeoutInSeconds: 8 }) });
		if (signal.aborted) return;
		if (account || !popup) return account;
	} catch (reason) {
		if (signal.aborted) return;
		if (!popup || !requiresInteractiveVerification(authDiagnostic(reason))) throw reason;
		reauthenticate = needsFreshLogin(reason);
	}
	if (!popup || signal.aborted) return;
	const verify = (fresh: boolean) => getAccessTokenWithPopup({ authorizationParams: accountAuthorization(domain, { link, disconnect, reauthenticate: fresh }) },
		{ popup, closePopup: false, timeoutInSeconds: 180 });
	try {
		return await verify(reauthenticate);
	} catch (reason) {
		if (signal.aborted) return;
		if (reauthenticate || !needsFreshLogin(reason)) throw reason;
		return verify(true);
	}
}
