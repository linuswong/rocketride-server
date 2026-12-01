import React, { useEffect, useRef, useState } from 'react';
import { useAuth0 } from '@auth0/auth0-react';
import { getAccountAccessToken } from './authDiagnostics';
import { ChatIcon, ProviderMark } from './RelayChatIcons';
import { useOrganizationDirectory } from './RelayViews';
import { findResponse, findTypes, providerLabels } from './organizationChatResponse';
import type { DriveSearchApproval, DriveSearchChoice, FindMode, FindResponse, FindResult, FindSource, FindType } from './organizationChatResponse';
import { ConnectionRequestError, requestRelay } from './relayApi';
import './relay-find.css';

const sources: FindSource[] = ['slack', 'drive', 'notion'];
const typeLabels = { message: 'Message', document: 'Document', page: 'Page' };
const formatDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone: 'UTC' });

type Filters = { query: string; source: FindSource | ''; type: FindType | ''; from: string; to: string };
type SearchState = { status: 'idle' } | { status: 'loading'; mode: FindMode }
	| { status: 'error'; mode: FindMode; message: string; verify?: true }
	| { status: 'approval'; mode: FindMode; approval: DriveSearchApproval }
	| { status: 'complete'; mode: FindMode; response: FindResponse };
type DriveResolution = { id: string; choice: DriveSearchChoice };

function ResultTitle({ result }: { result: FindResult }) {
	return result.url ? <a className="relay-find-link" href={result.url} target="_blank" rel="noopener noreferrer">
		{result.title} <ChatIcon name="external" /><span className="relay-sr-only"> (opens in a new tab)</span>
	</a> : <span>{result.title}</span>;
}

function ResultDetails({ result }: { result: FindResult }) {
	return <p className="relay-find-details">
		<ProviderMark provider={result.source} />
		<span>{providerLabels[result.source]}</span>
		<span>{typeLabels[result.type]}</span>
		{result.updated_at && <time dateTime={result.updated_at}>{formatDate.format(new Date(result.updated_at))}</time>}
		{result.sample && <span>Sample content</span>}
	</p>;
}

function Answer({ response }: { response: FindResponse }) {
	const { answer, results } = response;
	const evidence = answer?.decision !== undefined && answer.decision === answer.plan
		? [{ label: 'Decision and plan', index: answer.decision }] : [
		{ label: 'Decision', index: answer?.decision },
		{ label: 'Plan', index: answer?.plan },
	];
	return <section className="relay-find-answer" aria-labelledby="relay-find-answer-heading">
		<h2 id="relay-find-answer-heading">Project answer</h2>
		{answer?.note && <p>{answer.note}</p>}
		{!answer?.note && evidence.every(({ index }) => index === undefined) && <p>No project answer could be verified from the available results.</p>}
		{evidence.map(({ label, index }) => {
			const result = index === undefined ? undefined : results[index];
			return result && <div className="relay-find-evidence" key={label}>
				<h3>{label}</h3>
				<ResultTitle result={result} />
				<ResultDetails result={result} />
				{result.excerpt && <p>{result.excerpt}</p>}
			</div>;
		})}
	</section>;
}

function DriveApprovalPrompt({ approval, onChoose }: {
	approval: DriveSearchApproval; onChoose: (choice: DriveSearchChoice) => void;
}) {
	const heading = useRef<HTMLHeadingElement>(null);
	useEffect(() => { heading.current?.focus(); }, [approval.id]);
	return <section className="relay-find-answer" aria-labelledby="relay-drive-approval-heading">
		<h2 id="relay-drive-approval-heading" ref={heading} tabIndex={-1}>{approval.title}</h2>
		<p className="relay-find-approval-message">{approval.message}</p>
		<div className="relay-find-approval-actions">
			{approval.options.filter(({ value }) => value !== 'DENY_ONCE').map(({ value, label }) => (
				<button className="relay-inline-button" type="button" key={value} onClick={() => onChoose(value)}>{label}</button>
			))}
			<button className="relay-inline-button" type="button" onClick={() => onChoose('DENY_ONCE')}>Cancel Drive request</button>
		</div>
	</section>;
}

function FindForm({ audience, domain, organization, subject, onSources }: {
	audience: string; domain: string; organization: string; subject: string; onSources: () => void;
}) {
	const { getAccessTokenSilently, getAccessTokenWithPopup, getIdTokenClaims } = useAuth0();
	const [filters, setFilters] = useState<Filters>({ query: '', source: '', type: '', from: '', to: '' });
	const [state, setState] = useState<SearchState>({ status: 'idle' });
	const flight = useRef<AbortController | null>(null);
	const authPopup = useRef<Window | null>(null);
	const dateInvalid = Boolean(filters.from && filters.to && filters.from > filters.to);
	const enabled = Boolean(filters.query.trim() && !dateInvalid);
	const queryTypes = filters.source ? [findTypes[filters.source]] : Object.values(findTypes);

	useEffect(() => () => {
		flight.current?.abort();
		authPopup.current?.close();
	}, []);

	function update(next: Partial<Filters>) {
		flight.current?.abort();
		flight.current = null;
		authPopup.current?.close();
		setFilters((previous) => ({ ...previous, ...next }));
		setState({ status: 'idle' });
	}

	async function run(mode: FindMode, verify = false, resolution?: DriveResolution) {
		if (!enabled || flight.current) return;
		if (state.status === 'approval' ? resolution?.id !== state.approval.id : resolution !== undefined) return;
		const popup = verify ? window.open('about:blank', '_blank', 'popup,width=530,height=690') : null;
		if (verify && !popup) {
			setState({ status: 'error', mode, message: 'Allow pop-ups for Relay and try session verification again.', verify: true });
			return;
		}
		const request = new AbortController();
		flight.current = request;
		authPopup.current = popup;
		setState({ status: 'loading', mode });
		try {
			const authorizationParams = { audience, scope: 'openid profile email' };
			const api = await (popup ? getAccessTokenWithPopup({ authorizationParams }, { popup, closePopup: false })
				: getAccessTokenSilently({ authorizationParams, timeoutInSeconds: 8 })).catch(() => undefined);
			if (request.signal.aborted) return;
			if (!api) {
				setState({ status: 'error', mode, message: 'Verify your Auth0 session to continue.', verify: true });
				return;
			}
			const { query, source, type, from, to } = filters;
			const account = !resolution && source !== 'notion' && type !== 'page'
				? await getAccountAccessToken({ getAccessTokenSilently, getAccessTokenWithPopup }, domain, request.signal).catch(() => undefined)
				: undefined;
			if (request.signal.aborted) return;
			const sameSubject = (await getIdTokenClaims())?.sub === subject;
			if (request.signal.aborted) return;
			if (!sameSubject) {
				setState({ status: 'error', mode, message: 'Verify with the same Auth0 account you used to sign in to Relay.', verify: true });
				return;
			}
			popup?.close();
			const data = resolution ? {
				action: 'resolve_drive_search', organization_id: organization, approval_id: resolution.id, choice: resolution.choice,
			} : {
				action: mode, organization_id: organization, query: query.trim(),
				...(source && { source }), ...(type && { type }), ...(from && { from }), ...(to && { to }),
			};
			const reply = await requestRelay({ api, account }, data, request.signal);
			if (request.signal.aborted) return;
			const response = findResponse(reply, mode);
			setState(response.approval ? { status: 'approval', mode, approval: response.approval } : { status: 'complete', mode, response });
		} catch (reason) {
			if (request.signal.aborted) return;
			const code = reason instanceof ConnectionRequestError ? reason.status : 0;
			if (code === 401) setState({ status: 'error', mode, message: 'Verify your Auth0 session to continue.', verify: true });
			else setState({ status: 'error', mode, message: code === 403 ? 'You no longer have access to search this organization.'
				: 'Relay could not complete the search. Try again.' });
		} finally {
			popup?.close();
			if (authPopup.current === popup) authPopup.current = null;
			if (flight.current === request) flight.current = null;
		}
	}

	return <>
		<form className="relay-find-form" role="search" onSubmit={(event) => {
			event.preventDefault();
			const submitter = (event.nativeEvent as SubmitEvent).submitter;
			void run(submitter?.getAttribute('value') === 'ask_project' ? 'ask_project' : 'find');
		}}>
			<div className="relay-find-entry">
				<label className="relay-find-query">
					<span className="relay-sr-only">Search or ask about a project</span>
					<ChatIcon name="search" />
					<input type="search" value={filters.query} maxLength={1200} placeholder="Search a project, decision, or plan"
						onChange={(event) => update({ query: event.target.value })} />
				</label>
				<div className="relay-find-actions">
					<button type="submit" value="find" disabled={!enabled || state.status === 'loading' || state.status === 'approval'}>Search</button>
					<button type="submit" value="ask_project" disabled={!enabled || state.status === 'loading' || state.status === 'approval'}><ChatIcon name="chat" /> Ask Relay</button>
				</div>
			</div>
			<div className="relay-find-filters">
				<label>Source<select value={filters.source} onChange={(event) => {
					const source = event.target.value as Filters['source'];
					update({ source, type: source && filters.type !== findTypes[source] ? '' : filters.type });
				}}><option value="">All sources</option>{sources.map((source) => <option key={source} value={source}>{providerLabels[source]}</option>)}</select></label>
				<label>Type<select value={filters.type} onChange={(event) => update({ type: event.target.value as Filters['type'] })}>
					<option value="">All types</option>{queryTypes.map((type) => <option key={type} value={type}>{typeLabels[type]}</option>)}
				</select></label>
				<label>From<input type="date" value={filters.from} max={filters.to || undefined} onChange={(event) => update({ from: event.target.value })} /></label>
				<label>To<input type="date" value={filters.to} min={filters.from || undefined} onChange={(event) => update({ to: event.target.value })} /></label>
			</div>
			{dateInvalid && <p className="relay-find-status" role="alert">Choose an end date on or after the start date.</p>}
		</form>
		{state.status === 'idle' && !filters.query.trim() && <div className="relay-find-empty">
			<ChatIcon name="search" />
			<p>Start with a project name or a phrase you remember.</p>
		</div>}
		{state.status === 'loading' && <p className="relay-find-status" role="status">{state.mode === 'ask_project' ? 'Checking project sources…' : 'Searching…'}</p>}
		{state.status === 'error' && <div className="relay-find-status">
			<p role="alert">{state.message}</p>
			<button className="relay-inline-button" type="button" onClick={() => void run(state.mode, state.verify)}>
				{state.verify ? 'Verify Relay session' : 'Retry search'}
			</button>
		</div>}
		{state.status === 'approval' && <DriveApprovalPrompt approval={state.approval}
			onChoose={(choice) => void run(state.mode, false, { id: state.approval.id, choice })} />}
		{state.status === 'complete' && <>
			{state.response.unavailable.length > 0 && <div className="relay-find-status">
				<p role="status">Could not search {state.response.unavailable.map((source) => providerLabels[source]).join(', ')}.</p>
				<button className="relay-inline-button" type="button" onClick={onSources}>Check source access</button>
			</div>}
			{state.response.limited?.includes('slack') && <p className="relay-find-status" role="status">Only recent Slack messages were checked.</p>}
			{state.mode === 'ask_project' && <Answer response={state.response} />}
			<section className="relay-find-results" aria-labelledby="relay-find-results-heading">
				<h2 id="relay-find-results-heading" aria-live="polite">{state.response.results.length} {state.response.results.length === 1 ? 'result' : 'results'}</h2>
				{state.response.results.length === 0 ? <p>No matches in the sources Relay could search.</p> : <ol>
					{state.response.results.map((result, index) => <li key={result.url ?? `${result.source}:${index}`}>
						<h3><ResultTitle result={result} /></h3>
						<ResultDetails result={result} />
						{result.excerpt && <p>{result.excerpt}</p>}
					</li>)}
				</ol>}
			</section>
		</>}
	</>;
}

export function RelayFind({ audience, domain, subject, organizationId, onOrganizationChange, onManage, onSources }: {
	audience: string; domain: string; subject: string; organizationId: string;
	onOrganizationChange: (id: string) => void; onManage: () => void; onSources: () => void;
}) {
	const [organizations] = useOrganizationDirectory();
	const organization = organizations?.find(({ id }) => id === organizationId);
	return <main className="relay-secondary relay-find">
		<div className="relay-find-header">
			<div><h1>Find<span>.</span></h1><p>Find project decisions and plans in Slack, Google Drive, and Notion.</p></div>
			{organizations && organizations.length > 0 && <label className="relay-find-organization">Organization
				<select value={organization?.id ?? ''} onChange={(event) => onOrganizationChange(event.target.value)}>
					{!organization && <option value="">Choose an organization</option>}
					{organizations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
				</select>
			</label>}
		</div>
		{!organizations && <p role="status">Waiting for your organizations…</p>}
		{organizations?.length === 0 && <div className="relay-find-status">
			<p>Create or join an organization to search its sources.</p>
			<button className="relay-inline-button" type="button" onClick={onManage}>Open Organizations</button>
		</div>}
		{organization && <FindForm key={`${subject}:${organization.id}`} audience={audience} domain={domain}
			organization={organization.id} subject={subject} onSources={onSources} />}
	</main>;
}
