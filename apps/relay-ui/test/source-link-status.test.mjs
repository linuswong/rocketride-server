import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readLastKnownLinks, rememberLink } from '../src/sourceLinkStatus.ts';

test('provider link hints survive remounts, stay scoped to the user, and clear on confirmed unlink', () => {
	const storage = new Map();
	globalThis.window = { localStorage: {
		getItem: (key) => storage.get(key) ?? null,
		setItem: (key, value) => storage.set(key, value),
		removeItem: (key) => storage.delete(key),
	} };
	try {
		const key = 'fixture-employee';
		rememberLink(key, 'slack', true);
		rememberLink(key, 'drive', true);
		assert.deepEqual(readLastKnownLinks(key), { slack: true, drive: true });
		assert.deepEqual(readLastKnownLinks('other-employee'), { slack: false, drive: false });
		rememberLink(key, 'drive', false);
		assert.deepEqual(readLastKnownLinks(key), { slack: true, drive: false });
		rememberLink('', 'drive', true);
		assert.deepEqual(readLastKnownLinks(''), { slack: false, drive: false });
		assert.equal(storage.size, 1);
		delete globalThis.window.localStorage;
		assert.doesNotThrow(() => rememberLink(key, 'slack', true));
		assert.deepEqual(readLastKnownLinks(key), { slack: false, drive: false });
	} finally {
		delete globalThis.window;
	}
});
