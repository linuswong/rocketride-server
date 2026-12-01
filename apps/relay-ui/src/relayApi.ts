export { accountAuthorization, accountReadScope } from './authDiagnostics';

export const previewOrigin = 'http://localhost:3701';

type RelayTokens = { api: string; account?: string };

export class ConnectionRequestError extends Error {
	readonly status: number;

	constructor(status: number) {
		super('Connection request failed.');
		this.status = status;
	}
}

export async function requestRelay(tokens: RelayTokens, data: object, signal: AbortSignal): Promise<Record<string, unknown>> {
	const headers = new Headers({
		'Content-Type': 'application/json',
		Authorization: `Bearer ${tokens.api}`,
	});
	if (tokens.account) headers.set('X-Relay-My-Account', tokens.account);
	const response = await fetch('/relay/connections', {
		method: 'POST',
		headers,
		body: JSON.stringify(data),
		signal,
		cache: 'no-store',
		credentials: 'omit',
		redirect: 'error',
		referrerPolicy: 'no-referrer',
	});
	if (!response.ok) throw new ConnectionRequestError(response.status);
	return response.json();
}
