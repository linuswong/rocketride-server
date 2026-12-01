import React, { useEffect, useRef, useState } from 'react';
import { useAuth0 } from '@auth0/auth0-react';
import { getAccountAccessToken } from './authDiagnostics';
import { ConnectionRequestError, previewOrigin, requestRelay } from './relayApi';
import { ChatIcon, CopyAnswerButton } from './RelayChatIcons';
import { Mark } from './RelayViews';
import { RelayMarkdown } from './RelayMarkdown';
import './relay-chat.css';

type Citation = { title: string; source_id: string };
type DocumentCitation = { title: string; text: string };
type Verification = 'relay' | 'sources';
type Answer =
	| { kind: 'connected'; text: string; citations: Citation[]; unavailable: string[] }
	| { kind: 'document'; text: string; document: string; citations: DocumentCitation[] };

function validCitation(value: unknown): value is Citation {
	if (typeof value !== 'object' || value === null || !('title' in value) || !('source_id' in value)) return false;
	return typeof value.title === 'string' && typeof value.source_id === 'string' &&
		/^https:\/\/(?:app\.slack\.com\/archives\/[CG][A-Z0-9]+\/p\d+|drive\.google\.com\/open\?id=[A-Za-z0-9_-]+)$/.test(value.source_id);
}

function validDocumentCitation(value: unknown): value is DocumentCitation {
	return typeof value === 'object' && value !== null && 'title' in value && 'text' in value
		&& typeof value.title === 'string' && typeof value.text === 'string';
}

export function RelayChat({ domain, audience, subject }: { domain: string; audience: string; subject: string }) {
	const { getAccessTokenSilently, getAccessTokenWithPopup, getIdTokenClaims } = useAuth0();
	const [question, setQuestion] = useState('');
	const [submitted, setSubmitted] = useState('');
	const [output, setOutput] = useState<Answer>();
	const [copyMessage, setCopyMessage] = useState('');
	const [error, setError] = useState('');
	const [verificationRequired, setVerificationRequired] = useState<Verification>();
	const [waiting, setWaiting] = useState(false);
	const active = useRef<AbortController | null>(null);
	const popup = useRef<Window | null>(null);

	useEffect(() => () => {
		active.current?.abort();
		popup.current?.close();
	}, []);

	async function ask(value: string, verifySession?: Verification) {
		const text = value.trim();
		if (!text || active.current || window.location.origin !== previewOrigin) return;
		const documentQuestion = text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim() === 'what are the rule changes';
		const authWindow = verifySession ? window.open('about:blank', '_blank', 'popup,width=530,height=690') : null;
		if (verifySession && !authWindow) {
			setError('Allow pop-ups for Relay to verify your source access.');
			return;
		}
		const request = new AbortController();
		active.current = request;
		popup.current = authWindow;
		setSubmitted(text);
		setOutput(undefined);
		setCopyMessage('');
		setError('');
		setVerificationRequired(undefined);
		setWaiting(true);
		try {
			const api = await (authWindow && verifySession === 'relay'
				? getAccessTokenWithPopup({ authorizationParams: { audience } }, { popup: authWindow, closePopup: false })
				: getAccessTokenSilently({ authorizationParams: { audience }, timeoutInSeconds: 10 })).catch(() => undefined);
			if (request.signal.aborted) return;
			if (!api) throw new ConnectionRequestError(401);
			if (documentQuestion) {
				if ((await getIdTokenClaims())?.sub !== subject) throw new ConnectionRequestError(401);
				if (request.signal.aborted) return;
				authWindow?.close();
				const result = await requestRelay({ api }, { action: 'ask_document', question: text }, request.signal);
				if (typeof result.answer !== 'string' || result.document !== 'Rules Change.docx'
					|| !Array.isArray(result.citations) || !result.citations.length || !result.citations.every(validDocumentCitation)) {
					throw new Error('Invalid document answer.');
				}
				setOutput({ kind: 'document', text: result.answer, document: result.document, citations: result.citations });
				setQuestion('');
				return;
			}
			const account = await getAccountAccessToken({ getAccessTokenSilently, getAccessTokenWithPopup }, domain, request.signal,
				{ popup: authWindow }).catch(() => undefined);
			if (request.signal.aborted) return;
			const sameSubject = (await getIdTokenClaims())?.sub === subject;
			if (request.signal.aborted) return;
			if (!account || !sameSubject) {
				setVerificationRequired('sources');
				setError(account && !sameSubject ? 'Verify with the same Auth0 account you used to sign in to Relay.'
					: 'Verify your Auth0 session to search connected sources.');
				return;
			}
			authWindow?.close();
			const result = await requestRelay({ api, account }, { action: 'ask', question: text }, request.signal);
			if (typeof result.error === 'string') {
				setError(result.error);
				return;
			}
			if (typeof result.answer !== 'string') throw new Error('Invalid answer.');
			setOutput({
				kind: 'connected',
				text: result.answer,
				citations: Array.isArray(result.citations) ? result.citations.filter(validCitation) : [],
				unavailable: Array.isArray(result.unavailable)
					? result.unavailable.filter((item): item is string => item === 'slack' || item === 'drive')
					: [],
			});
			setQuestion((current) => current.trim() === text ? '' : current);
		} catch (reason) {
			if (!request.signal.aborted) {
				if (reason instanceof ConnectionRequestError && reason.status === 401) {
					setVerificationRequired('relay');
					setError('Verify your Auth0 session to continue in Relay.');
					return;
				}
				setError(documentQuestion ? 'This document answer is unavailable for your account.'
					: 'Relay could not complete the request. Check source access and try again.');
			}
		} finally {
			authWindow?.close();
			popup.current = null;
			active.current = null;
			if (!request.signal.aborted) setWaiting(false);
		}
	}

	async function copyAnswer(answer: string) {
		try { await navigator.clipboard.writeText(answer); setCopyMessage('Copied.'); }
		catch { setCopyMessage('Select the text to copy it.'); }
	}

	const local = window.location.origin === previewOrigin;
	return <main className="relay-chat">
		<div className="relay-chat-body relay-live-chat">
			{!submitted && <div className="relay-chat-welcome">
				<Mark />
				<h1>Ask Relay<span>.</span></h1>
				<p>Ask about your approved documents and Slack channels.</p>
			</div>}
			{submitted && <h1 className="relay-sr-only">Ask Relay</h1>}
			{submitted && <p className="relay-chat-question">{submitted}</p>}
			{waiting && <p role="status">Checking your sources…</p>}
			{output && <section className="relay-chat-answer" aria-label="Relay answer" aria-live="polite">
			<div className="relay-answer-byline"><Mark /> Relay</div>
				{output.kind === 'document' && <strong>{output.document}</strong>}
			<RelayMarkdown text={output.text} />
			<CopyAnswerButton message={copyMessage} onCopy={() => void copyAnswer(output.text)} />
				{output.kind === 'document' ? <section aria-label="Sources">
					{output.citations.map((source, index) => <details key={`${source.title}:${index}`}>
						<summary>{index + 1}. {source.title}</summary><p>{source.text}</p>
					</details>)}
				</section> : <>
					{output.citations.length > 0 && <ul aria-label="Sources">{output.citations.map((source, index) => (
						<li key={`${source.source_id}:${index}`}>
							<a href={source.source_id} target="_blank" rel="noreferrer">{source.title}</a>
						</li>
					))}</ul>}
					{output.unavailable.length > 0 && <p className="relay-notice">
						{output.unavailable.map((source) => source === 'slack' ? 'Slack' : 'Google Drive').join(' and ')} access unavailable for this answer.
					</p>}
				</>}
			</section>}
			{error && <p className="relay-notice" role="alert">{error}</p>}
			{verificationRequired && <div className="relay-preview-actions">
				<button type="button" onClick={() => void ask(submitted, verificationRequired)}>
					{verificationRequired === 'relay' ? 'Verify Relay session and retry' : 'Verify source access and retry'}
				</button>
			</div>}
			{!local && <p role="status">Open the Relay localhost preview to use chat.</p>}
		</div>
		<form className="relay-composer-area" onSubmit={(event) => { event.preventDefault(); void ask(question); }}>
			<div className="relay-composer">
				<label className="relay-sr-only" htmlFor="relay-question">Message Relay</label>
				<textarea id="relay-question" disabled={!local || waiting} rows={2} maxLength={1200}
					value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => {
						if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
						event.preventDefault();
						event.currentTarget.form?.requestSubmit();
					}} placeholder="Ask about your sources…" />
				<button className="relay-send-icon" type="submit" disabled={!local || waiting || !question.trim()} aria-label="Send message" title="Send message">
					<ChatIcon name="send" />
				</button>
			</div>
		</form>
	</main>;
}
