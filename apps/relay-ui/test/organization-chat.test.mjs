import assert from 'node:assert/strict';
import test from 'node:test';
import { combineSourceAnswers, historyAccess, historyReferences, originalDocumentLink, previewAnswer, previewGreeting, previewOrganizations, slackTestAnswer } from '../src/organizationChatResponse.ts';

const organization = 'a'.repeat(32);
const citation = {
	provider: 'drive', number: 3, source_id: `synthetic:${organization}:drive:schedule`,
	title: 'Sample schedule', version: 'preview-v1', chunk_id: 0,
};

test('a plain greeting gets a local reply without requiring a model', () => {
	assert.match(previewGreeting('hello'), /^Hi\./);
	assert.match(previewGreeting('Hey Relay!'), /^Hi\./);
	assert.equal(previewGreeting('Hi, what does our handbook say?'), undefined);
});

test('only canonical Drive and Notion sources can open as original document links', () => {
	const drive = 'https://drive.google.com/open?id=Relay_Plan-1';
	const notion = 'https://www.notion.so/1234567890abcdef1234567890abcdef';
	assert.equal(originalDocumentLink({ provider: 'drive', source_id: drive }), drive);
	assert.equal(originalDocumentLink({ provider: 'notion', source_id: notion }), notion);
	assert.equal(originalDocumentLink({ provider: 'drive', source_id: notion }), undefined);
	assert.equal(originalDocumentLink({ provider: 'uploads', source_id: drive }), undefined);
	assert.equal(originalDocumentLink(citation), undefined);
});

test('Auto preserves searched sources and accepts a versioned Slack citation', () => {
	const link = 'https://app.slack.com/archives/C123/p1234567890123456';
	const version = 'e'.repeat(64);
	const result = {
		answer: 'Update the synthetic release checklist [3].',
		citations: [{ provider: 'slack', number: 3, source_id: link, title: '#engineering', version, chunk_id: 3 }],
		searched: ['slack', 'drive'],
		unavailable: ['drive'],
	};
	const answer = previewAnswer(result, organization, { auto: true });
	assert.deepEqual(answer.searched, ['slack', 'drive']);
	assert.deepEqual(answer.unavailable, ['drive']);
	assert.deepEqual(historyReferences(answer), [['slack', link, version, 0]]);
	assert.throws(() => previewAnswer({ ...result, searched: ['slack'] }, organization, { auto: true }), /searched/);
	assert.throws(() => previewAnswer({ ...result, citations: [{ ...result.citations[0], version: 'live' }] }, organization, { auto: true }), /citation/);
});

test('partial search preserves versioned citations, skips and draft references', () => {
	const drive = { answer: 'Drive says Tuesday [3].', citations: [citation], unavailable: [] };
	const link = 'https://app.slack.com/archives/C123/p1234567890123456';
	const slack = slackTestAnswer({ answer: 'Slack says Wednesday [3]', citations: [{ title: '#test', source_id: link, version: 'live' }], proposed_actions: ['Draft an update. [3]'] });
	const partial = combineSourceAnswers([['drive', drive], ['slack', slack]], ['notion']);
	assert.deepEqual(partial.unavailable, ['notion']);
	assert.match(partial.answer, /Tuesday \[1\].+Wednesday \[2\]/s);
	assert.deepEqual(partial.proposedActions, ['Draft an update. [2]']);
	assert.deepEqual(historyReferences(partial), [...historyReferences(drive), ...historyReferences(slack)]);
	assert.deepEqual(combineSourceAnswers([['drive', drive]], ['notion']), { ...drive, unavailable: ['notion'] });
});

test('preview keeps the original citation number, provider and organization', () => {
	const organizations = [{ id: organization, name: 'Test organization', role: 'member' }];
	assert.deepEqual(previewOrganizations(organizations), organizations);
	const data = { answer: 'The rehearsal is Tuesday [3].', citations: [citation], unavailable: ['slack'] };
	assert.deepEqual(previewAnswer(data, organization), data);
});

test('preview rejects mismatched, ambiguous or external citations', () => {
	const data = { answer: 'Sample', citations: [citation], unavailable: [] };
	assert.throws(() => previewAnswer(data, 'b'.repeat(32)), /citation/);
	assert.throws(() => previewAnswer({ ...data, citations: [citation, citation] }, organization), /citation/);
	assert.throws(() => previewAnswer({ ...data, citations: [{ ...citation, source_id: 'https://example.test' }] }, organization), /citation/);
	assert.throws(() => previewAnswer({ ...data, unavailable: ['constructor'] }, organization), /chat/);
	assert.throws(() => previewOrganizations([{ id: 'unknown', name: 'Test' }]), /organization/);
});

test('preview accepts versioned upload chunks with a scoped citation request', () => {
	const upload = { ...citation, provider: 'uploads', source_id: 'b'.repeat(32), version: 'c'.repeat(32), chunk_id: 4 };
	const data = { answer: 'The fixture includes the answer [3].', citations: [upload], unavailable: [] };
	assert.deepEqual(previewAnswer(data, organization), data);
	assert.throws(() => previewAnswer({ ...data, citations: [{ ...upload, provider: 'notion' }] }, organization), /citation/);
	assert.throws(() => previewAnswer({ ...data, citations: [{ ...upload, chunk_id: -1 }] }, organization), /citation/);
});

test('the live Slack question preserves the citation number and accepts only a real Slack message URL', () => {

	const link = 'https://app.slack.com/archives/C123/p1234567890123456';
	const data = { answer: 'Found the test marker [2]', citations: [{ title: '#mechanical', source_id: link, version: 'live' }] };
	assert.deepEqual(slackTestAnswer(data).citations, [{ provider: 'slack', number: 2, title: '#mechanical', url: link }]);
	const actions = ['Offer to update the review checklist. [2]'];
	assert.deepEqual(slackTestAnswer({ ...data, proposed_actions: actions }).proposedActions, actions);
	assert.throws(() => slackTestAnswer({ ...data, proposed_actions: ['Update the checklist. [1]'] }), /citation/);
	assert.throws(() => slackTestAnswer({ ...data, citations: [{ ...data.citations[0], source_id: 'https://app.slack.com.example.test/' }] }), /citation/);
	assert.throws(() => previewAnswer({ ...data, unavailable: [] }, organization), /citation/);
});

test('preview accepts a versioned Drive source from the pinned Google host', () => {
	const live = { ...citation, source_id: 'https://drive.google.com/open?id=test-file', version: 'e'.repeat(64) };
	const data = { answer: 'The fixture includes the answer [3].', citations: [live], unavailable: [] };
	assert.deepEqual(previewAnswer(data, organization), data);
	assert.deepEqual(historyReferences(data), [['drive', live.source_id, live.version, 0]]);
	assert.throws(() => previewAnswer({ ...data, citations: [{ ...live, source_id: 'https://drive.google.com.example.test/open?id=test-file' }] }, organization), /citation/);
});

test('versioned native Notion citations stay scoped', () => {

	const live = { ...citation, provider: 'notion', source_id: `https://www.notion.so/${'b'.repeat(32)}`, version: 'e'.repeat(64) };
	const data = { answer: 'The fixture includes the answer [3].', citations: [live], unavailable: [] };
	assert.deepEqual(previewAnswer(data, organization), data);
	assert.deepEqual(historyReferences(data), [['notion', live.source_id, live.version, 0]]);
	assert.throws(() => previewAnswer({ ...data, citations: [{ ...live, source_id: live.source_id.replace('notion.so', 'notion.so.example.test') }] }, organization), /citation/);
});

test('history requests carry exact versioned source references and treat missing checks as unavailable', () => {
	const url = 'https://app.slack.com/archives/C123/p1234567890123456';
	const version = 'd'.repeat(64);
	const slack = slackTestAnswer({ answer: 'Update [1]', citations: [{ title: '#test', source_id: url, version }] });
	assert.deepEqual(historyReferences(slack), [['slack', url, version, 0]]);
	const local = previewAnswer({ answer: 'Update [3]', citations: [citation], unavailable: [] }, organization);
	assert.deepEqual(historyReferences(local), [['drive', citation.source_id, citation.version, 0]]);
	assert.deepEqual(historyAccess([true, null, false], 3), [true, null, false]);
	assert.throws(() => historyAccess([true, false], 3), /history/);
	assert.throws(() => historyAccess([true, 'yes'], 2), /history/);
});
