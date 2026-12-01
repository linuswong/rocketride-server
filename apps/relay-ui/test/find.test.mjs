import assert from 'node:assert/strict';
import test from 'node:test';
import { findResponse } from '../src/organizationChatResponse.ts';

const decision = {
	source: 'slack', type: 'message', title: 'Launch decision', excerpt: 'Moved to Friday.',
	url: 'https://app.slack.com/archives/C123/p1234567890123456', updated_at: '2025-02-01T18:04:00.123456Z',
};
const plan = {
	source: 'drive', type: 'document', title: 'Current launch plan', excerpt: 'Schedule updated to Friday.',
	url: 'https://drive.google.com/open?id=Launch_Plan-1',
};
const notes = {
	source: 'notion', type: 'page', title: 'Project notes', excerpt: '',
	url: 'https://www.notion.so/1234567890abcdef1234567890abcdef',
};

test('Find preserves ranked results, partial-source status and the recent Slack limit', () => {
	const response = { results: [decision, plan], unavailable: ['notion'], limited: ['slack'] };
	assert.deepEqual(findResponse(response, 'find'), response);
	assert.deepEqual(findResponse({ results: [notes], unavailable: [] }, 'find').results, [notes]);
});

test('Find accepts a fictional fixture only without a URL and rejects untrusted links', () => {
	const sample = { ...notes, url: null, sample: true };
	assert.deepEqual(findResponse({ results: [sample], unavailable: [] }, 'find').results, [sample]);
	for (const bad of [
		{ ...decision, url: 'https://app.slack.com.evil.example/archives/C123/p1234567890123456' },
		{ ...plan, url: 'javascript:alert(1)' },
		{ ...plan, url: 'https://drive.google.com/open?id=123&redirect=https://evil.example' },
		{ ...notes, sample: true },
		{ ...notes, url: null },
	]) {
		assert.throws(() => findResponse({ results: [bad], unavailable: [] }, 'find'), /search result link/);
	}
});

test('Ask resolves only valid ranked result references and keeps unsupported results empty', () => {
	const response = { results: [decision, plan], unavailable: [], answer: { decision: 0, plan: 1, note: 'Dates agreed.' } };
	assert.deepEqual(findResponse(response, 'ask_project'), response);
	assert.equal(findResponse(response, 'find').answer, undefined);
	const empty = { results: [], unavailable: ['slack'], answer: { note: 'No references were verified.' } };
	assert.deepEqual(findResponse(empty, 'ask_project'), empty);
	for (const reference of [-1, 2, 0.5, '0', null]) {
		assert.throws(() => findResponse({ ...response, answer: { decision: reference } }, 'ask_project'), /answer reference/);
	}
});

test('Find rejects an unsupported source, type, or timestamp', () => {
	for (const bad of [
		{ ...decision, type: 'document' }, { ...decision, source: 'uploads' }, { ...decision, updated_at: 'unknown' },
	]) {
		assert.throws(() => findResponse({ results: [bad], unavailable: [] }, 'find'), /search result/);
	}
});

test('Find only presents the offered one-time and file-specific Drive choices', () => {
	const response = {
		results: [], unavailable: [], approval: {
			id: '1234567890abcdef1234567890abcdef', title: 'Drive access requested', message: 'Open the plan for this search?',
			options: [
				{ value: 'ALLOW_TOOL_ALWAYS', label: 'Allow once' },
				{ value: 'ALLOW_ONCE', label: 'Always allow' },
				{ value: 'ALLOW_RESOURCE_ALWAYS', label: 'Resource' },
				{ value: 'DENY_ONCE', label: 'Decline' },
				{ value: 'ALLOW_ONCE', label: 'Duplicate' },
			],
		},
	};
	assert.deepEqual(findResponse(response, 'find').approval, {
		...response.approval,
		options: [
			{ value: 'ALLOW_ONCE', label: 'Allow once' },
			{ value: 'ALLOW_RESOURCE_ALWAYS', label: 'Always allow this file' },
			{ value: 'DENY_ONCE', label: 'Cancel Drive request' },
		],
	});
	assert.deepEqual(findResponse({ ...response, approval: { ...response.approval, options: [] } }, 'ask_project').approval.options, []);
	assert.throws(() => findResponse({ ...response, approval: { ...response.approval, id: '<script>' } }, 'find'), /permission request/);
});
