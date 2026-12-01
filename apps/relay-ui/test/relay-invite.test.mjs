import assert from 'node:assert/strict';
import test from 'node:test';
import { runInNewContext } from 'node:vm';
import {
	clearPreviewInvitation,
	previewInvitationUrl,
	previewInvitePath,
	previewInviteScript,
	previewShellPath,
	readPreviewInvitation,
} from '../src/relayInvite.ts';

const time = 1_800_000_000_000;
const expiry = time / 1000 + 7200;
const code = 'z'.repeat(43);
const origin = 'http://localhost:3701';

function openInvite(url, saved = new Map()) {
	const notice = { textContent: '' };
	const visits = [];
	const storage = {
		getItem: (key) => saved.get(key) ?? null,
		setItem: (key, value) => saved.set(key, value),
		removeItem: (key) => saved.delete(key),
	};
	runInNewContext(previewInviteScript, {
		Date: { now: () => time }, URLSearchParams,
		location: { hash: new URL(url).hash, replace: (path) => visits.push(path) },
		document: { getElementById: () => notice }, sessionStorage: storage,
	});
	return { notice: notice.textContent, visits, storage };
}

test('a copied invite keeps the code in the fragment and hands it off before shell startup', () => {
	const url = new URL(previewInvitationUrl(origin, code, expiry));
	assert.equal(url.pathname, previewInvitePath);
	assert.equal(url.search, '');
	assert.equal(new URLSearchParams(url.hash.slice(1)).get('relay-invite'), code);
	const { visits, storage } = openInvite(url);
	assert.deepEqual(visits, [previewShellPath]);
	assert.equal(readPreviewInvitation(storage, time), code);
	assert.equal(readPreviewInvitation(storage, time + 1000), code);
	clearPreviewInvitation(storage);
	assert.equal(readPreviewInvitation(storage, time), '');
});

test('expired and malformed links cannot overwrite a pending invite', () => {
	const pending = new Map();
	openInvite(previewInvitationUrl(origin, code, expiry), pending);
	const secondCode = 'a'.repeat(43);
	const expired = previewInvitationUrl(origin, secondCode, time / 1000);
	const duplicate = `${previewInvitationUrl(origin, secondCode, expiry)}&relay-invite=${code}`;
	for (const invalid of [expired, duplicate, `${origin}${previewInvitePath}`]) {
		const { notice, visits, storage } = openInvite(invalid, pending);
		assert.match(notice, /invalid or expired/);
		assert.deepEqual(visits, []);
		assert.equal(readPreviewInvitation(storage, time), code);
	}
});

test('reload drops an invitation after its expiration', () => {
	const saved = new Map();
	const { storage } = openInvite(previewInvitationUrl(origin, code, expiry), saved);
	assert.equal(readPreviewInvitation(storage, expiry * 1000), '');
	assert.equal(saved.size, 0);
});
