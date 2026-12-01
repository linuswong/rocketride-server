export type LinkedProvider = 'slack' | 'drive';

/** A local display hint only. Provider access always requires a current check. */
export function readLastKnownLinks(key: string): Record<LinkedProvider, boolean> {
	try {
		if (key) {
			return {
				slack: window.localStorage.getItem(`${key}:slack`) === '1',
				drive: window.localStorage.getItem(`${key}:drive`) === '1',
			};
		}
	} catch {
		// Storage may be disabled. Continue with a live check.
	}
	return { slack: false, drive: false };
}

export function rememberLink(key: string, provider: LinkedProvider, linked: boolean): void {
	if (!key) return;
	try {
		if (linked) window.localStorage.setItem(`${key}:${provider}`, '1');
		else window.localStorage.removeItem(`${key}:${provider}`);
	} catch {
		// The current result still renders when storage is unavailable.
	}
}
