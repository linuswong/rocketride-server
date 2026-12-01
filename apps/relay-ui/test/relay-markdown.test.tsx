import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { RelayMarkdown } from '../src/RelayMarkdown';

function render(text: string) {
	return renderToStaticMarkup(<RelayMarkdown text={text} live />);
}

test('renders headings, emphasis, nested lists, citations and tables', () => {
	const html = render('### **Task**\n\nA **deadline** [1].\n\n* First\n  * Second\n\n| Item | Status |\n| --- | --- |\n| Review | Open |');
	assert.match(html, /<h3><strong>Task<\/strong><\/h3>/);
	assert.match(html, /<strong>deadline<\/strong> \[1\]/);
	assert.match(html, /<ul>[\s\S]*<li>First[\s\S]*<ul>[\s\S]*<li>Second/);
	assert.match(html, /<table>[\s\S]*Review/);
	assert.match(html, /aria-live="polite"/);
});

test('keeps plain text and prevents active HTML, unsafe links and remote images', () => {
	const html = render('Hello\nworld\n\n<script>alert(1)</script>\n\n[bad](javascript:alert%281%29) ![description](https://example.com/tracker.png)');
	assert.match(html, /Hello\nworld/);
	assert.doesNotMatch(html, /<script|javascript:|<img|tracker\.png/);
	assert.match(html, /description/);
	const link = render('[source](https://example.com)');
	assert.match(link, /rel="noopener noreferrer"/);
});
