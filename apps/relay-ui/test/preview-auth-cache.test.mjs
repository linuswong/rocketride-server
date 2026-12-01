import assert from 'node:assert/strict';
import test from 'node:test';
import { PreviewAuthCache } from '../src/previewAuthCache.ts';

function storage() {
	const values = new Map();
	return {
		get length() { return values.size; },
		key: (index) => [...values.keys()][index] ?? null,
		getItem: (key) => values.get(key) ?? null,
		setItem: (key, value) => { values.set(key, value); },
		removeItem: (key) => { values.delete(key); },
	};
}

test('reopen restores SDK state and an old tab cannot repopulate it after an account switch', () => {
	const shared = storage();
	const first = new PreviewAuthCache(shared, 'tenant-a');
	const sdkKey = '@@auth0spajs@@::app::api::openid';
	first.set(sdkKey, { subject: 'first' });
	const reopened = new PreviewAuthCache(shared, 'tenant-a');
	const otherTenant = new PreviewAuthCache(shared, 'tenant-b');
	assert.deepEqual(reopened.get(sdkKey), { subject: 'first' });
	assert.equal(otherTenant.get(sdkKey), undefined);
	reopened.startNewSession();
	assert.equal(reopened.get(sdkKey), undefined);
	first.set(sdkKey, { subject: 'first' });
	reopened.set(sdkKey, { subject: 'second' });
	first.remove(sdkKey);
	assert.deepEqual(first.allKeys(), []);
	assert.equal(first.get(sdkKey), undefined);
	assert.deepEqual(new PreviewAuthCache(shared, 'tenant-a').get(sdkKey), { subject: 'second' });
	reopened.startNewSession();
	assert.equal(new PreviewAuthCache(shared, 'tenant-a').get(sdkKey), undefined);
});

test('interactive create and disconnect permissions stay in the current tab', () => {
	const shared = storage();
	const scopes = ['create', 'delete'].map((action) =>
		`@@auth0spajs@@::app::account::openid read:me:connected_accounts ${action}:me:connected_accounts`);
	const active = new PreviewAuthCache(shared, 'tenant-a');
	for (const scope of scopes) active.set(scope, { token: 'synthetic' });
	assert.deepEqual(active.allKeys(), scopes);
	assert.equal(shared.length, 0);
	for (const scope of scopes) assert.equal(new PreviewAuthCache(shared, 'tenant-a').get(scope), undefined);
});

test('disabling persistence clears old credentials and prevents another tab from reviving them', () => {
	const shared = storage();
	const active = new PreviewAuthCache(shared, 'tenant-a');
	const otherTenant = new PreviewAuthCache(shared, 'tenant-b');
	const key = '@@auth0spajs@@::app::api::openid';
	active.set(key, { token: 'old-session' });
	otherTenant.set(key, { token: 'other-tenant' });
	const memoryMode = new PreviewAuthCache(shared, 'tenant-a');
	memoryMode.clearSavedSession();
	active.set(key, { token: 'late-renewal' });
	assert.equal(new PreviewAuthCache(shared, 'tenant-a').get(key), undefined);
	assert.deepEqual(otherTenant.get(key), { token: 'other-tenant' });
});
