import React, { useState } from 'react';
import data from './synthetic-results.json';

type Citation = { title: string; source_id: string; version: string; chunk_id: number };
type Scenario = { identity: string; question: string; answer: string; citations: Citation[]; method?: string };

/** Playback of a locally generated test artifact. This does not authorize or query real data. */
export function SyntheticDemo() {
	const [identity, setIdentity] = useState('manager');
	const [question, setQuestion] = useState('What is the fictional compensation planning budget?');
	const [result, setResult] = useState<Scenario | null>(null);
	const scenarios = data.scenarios as Scenario[];
	const ask = () => setResult(scenarios.find((item) => item.identity === identity && item.question === question) || null);
	return <main className="relay-demo">
		<h2>Synthetic knowledge demonstration</h2>
		<p>Recorded local test results from fictional documents. Identities and FGA decisions are mocked; this is not employee access.</p>
		<section aria-label="Synthetic knowledge"><h3>Fictional sources</h3><p>Employee Handbook, Engineering Handbook, and Compensation Planning.</p></section>
		{scenarios.length === 0 ? <p role="status">No verified local demonstration has been recorded yet.</p> : <>
			<label htmlFor="demo-identity">Synthetic identity</label>{' '}
			<select id="demo-identity" value={identity} onChange={(event) => { setIdentity(event.target.value); setResult(null); }}>
				<option value="manager">Manager</option><option value="intern">Intern</option>
			</select>{' '}
			<label htmlFor="demo-question">Question</label>{' '}
			<select id="demo-question" value={question} onChange={(event) => { setQuestion(event.target.value); setResult(null); }}>
				<option>What is the fictional compensation planning budget?</option>
				<option>What does the engineering handbook say about peer review?</option>
				<option>An unsupported question</option>
			</select>{' '}
			<button type="button" onClick={ask}>Show recorded answer</button>
			{result && <section aria-label="Recorded answer"><h3>Answer</h3>
				{result.method === 'verified_source_excerpt' && <p>Exact source excerpt; the model response did not pass the source check.</p>}
				<p>{result.answer}</p>
				<h3>Sources</h3>{result.citations.length ? <ul>{result.citations.map((item) => <li key={`${item.source_id}:${item.chunk_id}`}>{item.title} — {item.source_id}, version {item.version}, chunk {item.chunk_id}</li>)}</ul> : <p>No sources were cited.</p>}
			</section>}
			{!result && <p>Choose an identity and question to display the recorded result.</p>}
		</>}
	</main>;
}
