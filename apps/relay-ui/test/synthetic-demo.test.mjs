import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

test('recorded synthetic scenarios preserve denied and unsupported results', async () => {
	const data = JSON.parse(await readFile(new URL('../src/synthetic-results.json', import.meta.url), 'utf8'));
	assert.equal(data.version, 1);
	assert.equal(data.scenarios.length, 6);
	const find = (identity, fragment) => data.scenarios.find((item) => item.identity === identity && item.question.includes(fragment));
	const manager = find('manager', 'compensation');
	const intern = find('intern', 'compensation');
	assert.match(manager.answer, /42 paper stars/i);
	assert.equal(manager.citations[0].source_id, 'synthetic:compensation');
	assert.equal(intern.citations.length, 0);
	assert.doesNotMatch(intern.answer, /42 paper stars/i);
	for (const identity of ['manager', 'intern']) {
		assert.equal(find(identity, 'unsupported').citations.length, 0);
		const engineering = find(identity, 'engineering');
		assert.equal(engineering.citations[0].source_id, 'synthetic:engineering-handbook');
		assert.ok(['verified_source_excerpt', 'validated_model_answer'].includes(engineering.method));
	}
});
