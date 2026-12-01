export const previewShellPath = '/?appid=local.relay&rrdev=1&relay-org-preview=1';
export const previewInvitePath = '/relay/invite';
const pendingInviteKey = 'relay-preview:pending-invitation';
const inviteCode = /^[A-Za-z0-9_-]{43}$/;

export function previewInvitationUrl(origin: string, code: unknown, expiresAt: unknown): string {
	if (typeof code !== 'string' || !inviteCode.test(code) || typeof expiresAt !== 'number' || !Number.isSafeInteger(expiresAt)) {
		throw new Error('Unexpected invite response.');
	}
	const link = new URL(previewInvitePath, origin);
	link.hash = new URLSearchParams({ 'relay-invite': code, expires: String(expiresAt) }).toString();
	return link.toString();
}

export function readPreviewInvitation(storage: Storage, now = Date.now()): string {
	try {
		const value = JSON.parse(storage.getItem(pendingInviteKey) ?? 'null');
		if (typeof value?.code === 'string' && inviteCode.test(value.code)
			&& Number.isSafeInteger(value.expiresAt) && value.expiresAt > now / 1000) return value.code;
	} catch { /* The invitation entry explains when tab storage is unavailable. */ }
	clearPreviewInvitation(storage);
	return '';
}

export function clearPreviewInvitation(storage: Storage) {
	try { storage.removeItem(pendingInviteKey); }
	catch { /* The server still enforces expiry and single use. */ }
}

// This script runs on the Relay-owned entry before RocketRide starts and cleans up the URL.
export const previewInviteScript = `
const params = new URLSearchParams(location.hash.slice(1));
const [code, ...otherCodes] = params.getAll('relay-invite');
const [expiry, ...otherExpiries] = params.getAll('expires');
const expiresAt = Number(expiry);
const storageKey = ${JSON.stringify(pendingInviteKey)};
const notice = document.getElementById('notice');
if (otherCodes.length || otherExpiries.length || !${inviteCode}.test(code ?? '') ||
	!Number.isSafeInteger(expiresAt) || expiresAt <= Date.now() / 1000) {
	notice.textContent = 'This invitation is invalid or expired. Ask your teammate for a new link.';
} else {
	try {
		sessionStorage.setItem(storageKey, JSON.stringify({ code, expiresAt }));
		location.replace(${JSON.stringify(previewShellPath)});
	} catch {
		notice.textContent = 'Relay could not save this invitation in your tab. Allow site storage and reopen the original link.';
	}
}`;
