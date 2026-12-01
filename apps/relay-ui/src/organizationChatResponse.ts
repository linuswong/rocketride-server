export const providerLabels = {
	uploads: 'Admin upload',
	drive: 'Google Drive',
	slack: 'Slack',
	notion: 'Notion',
} as const;

export type Provider = keyof typeof providerLabels;
export type SourceChoice = 'auto' | 'general' | 'all' | Provider;
export type FindSource = Exclude<Provider, 'uploads'>;
export const findTypes = { slack: 'message', drive: 'document', notion: 'page' } as const;
export type FindType = typeof findTypes[FindSource];
export type FindMode = 'find' | 'ask_project';
export type FindResult = {
	source: FindSource; title: string; excerpt: string; url: string | null; type: FindType;
	updated_at?: string; sample?: true;
};
export type ProjectAnswer = { decision?: number; plan?: number; note?: string };
const driveSearchChoiceLabels = {
	ALLOW_ONCE: 'Allow once',
	ALLOW_RESOURCE_ALWAYS: 'Always allow this file',
	DENY_ONCE: 'Cancel Drive request',
} as const;
export type DriveSearchChoice = keyof typeof driveSearchChoiceLabels;
export type DriveSearchApproval = {
	id: string; title: string; message: string; options: { value: DriveSearchChoice; label: string }[];
};
export type FindResponse = {
	results: FindResult[]; unavailable: FindSource[]; limited?: FindSource[]; answer?: ProjectAnswer; approval?: DriveSearchApproval;
};
export const autoChatOperation = 'preview_auto_chat';
export const roleLabels = { owner: 'Owner', admin: 'Admin', manager: 'Manager', member: 'Employee', intern: 'Intern' } as const;
export type Role = keyof typeof roleLabels;
export type PreviewExcerptCitation = { provider: Provider; number: number; source_id: string; title: string; version: string; chunk_id: number };
type SlackTestCitation = { provider: 'slack'; number: number; title: string; url: string; version?: string };
type PreviewCitation = PreviewExcerptCitation | SlackTestCitation;
export type PreviewAnswer = {
	answer: string; citations: PreviewCitation[]; unavailable: Provider[]; limited?: boolean; proposedActions?: string[];
	verifySources?: boolean; searched?: Provider[];
};
export type PreviewOrganization = { id: string; name: string; role?: Role; live_slack_sources?: true };
type HistoryReference = [provider: Provider, source: string, version: string, chunk: number];

export function historyReferences(answer: PreviewAnswer): HistoryReference[] {
	return answer.citations.map((citation) => 'url' in citation
		? ['slack', citation.url, citation.version ?? 'live', 0]
		: [citation.provider, citation.source_id, citation.version, citation.chunk_id]);
}

export function driveCitation(source: string): boolean {
	return /^https:\/\/drive\.google\.com\/open\?id=[A-Za-z0-9_-]{1,150}$/.test(source);
}

export function notionCitation(source: string): boolean {
	return /^https:\/\/www\.notion\.so\/[a-f0-9]{32}$/.test(source);
}

export function originalDocumentLink({ provider, source_id }: Pick<PreviewExcerptCitation, 'provider' | 'source_id'>): string | undefined {
	if ((provider === 'drive' && driveCitation(source_id)) || (provider === 'notion' && notionCitation(source_id))) return source_id;
}

export function slackCitation(source: string): boolean {
	return /^https:\/\/app\.slack\.com\/archives\/[CG][A-Z0-9]{1,31}\/p[0-9]{14,21}$/.test(source);
}

const findLinks = { drive: driveCitation, notion: notionCitation, slack: slackCitation };

function findSource(value: unknown): value is FindSource {
	return typeof value === 'string' && Object.hasOwn(findTypes, value);
}

function findResult(value: unknown): FindResult {
	const row = record(value);
	if (!findSource(row?.source) || row.type !== findTypes[row.source] || typeof row.title !== 'string'
		|| !row.title.trim() || typeof row.excerpt !== 'string'
		|| (row.updated_at !== undefined && (typeof row.updated_at !== 'string'
			|| !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(row.updated_at)
			|| !Number.isFinite(Date.parse(row.updated_at))))) {
		throw new Error('Unexpected search result.');
	}
	const { source, title, excerpt, url, updated_at, sample } = row;
	const result = { source, type: findTypes[source], title, excerpt, ...(updated_at && { updated_at }) };
	if (sample === true && url === null) return { ...result, url, sample };
	if (sample !== undefined || typeof url !== 'string' || !findLinks[source](url)) throw new Error('Unexpected search result link.');
	return { ...result, url };
}

function projectAnswer(value: unknown, count: number): ProjectAnswer {
	const response = record(value);
	if (!response) throw new Error('Unexpected project answer.');
	const { decision, plan, note } = response;
	for (const reference of [decision, plan]) {
		if (reference !== undefined && (typeof reference !== 'number' || !Number.isInteger(reference) || reference < 0 || reference >= count)) {
			throw new Error('Unexpected project answer reference.');
		}
	}
	if (note !== undefined && typeof note !== 'string') throw new Error('Unexpected project answer note.');
	return { ...(typeof decision === 'number' && { decision }), ...(typeof plan === 'number' && { plan }), ...(note !== undefined && { note }) };
}

function driveSearchChoice(value: unknown): value is DriveSearchChoice {
	return typeof value === 'string' && Object.hasOwn(driveSearchChoiceLabels, value);
}

function driveSearchApproval(value: unknown): DriveSearchApproval {
	const approval = record(value);
	if (typeof approval?.id !== 'string' || !/^[a-f0-9]{32}$/.test(approval.id)
		|| typeof approval.title !== 'string' || !approval.title.trim() || [...approval.title].length > 240
		|| typeof approval.message !== 'string' || !approval.message.trim() || [...approval.message].length > 4800
		|| !Array.isArray(approval.options) || approval.options.length > 10) {
		throw new Error('Unexpected Google Drive permission request.');
	}
	const choices = new Set<DriveSearchChoice>();
	for (const value of approval.options) {
		const option = record(value);
		if (driveSearchChoice(option?.value)) choices.add(option.value);
	}
	const options = [...choices].map((choice) => ({ value: choice, label: driveSearchChoiceLabels[choice] }));
	return { id: approval.id, title: approval.title, message: approval.message, options };
}

export function findResponse(value: unknown, mode: FindMode): FindResponse {
	const reply = record(value);
	if (!Array.isArray(reply?.results) || reply.results.length > 20 || !Array.isArray(reply.unavailable) || !reply.unavailable.every(findSource)) {
		throw new Error('Unexpected search response.');
	}
	if (reply.limited !== undefined && (!Array.isArray(reply.limited) || !reply.limited.every(findSource))) {
		throw new Error('Unexpected search limits.');
	}
	const results = reply.results.map(findResult);
	const unavailable = [...new Set(reply.unavailable)];
	const limited = reply.limited && [...new Set(reply.limited)];
	const answer = mode === 'ask_project' && reply.answer !== undefined ? projectAnswer(reply.answer, results.length) : undefined;
	const approval = reply.approval === undefined ? undefined : driveSearchApproval(reply.approval);
	return { results, unavailable, ...(limited && { limited }), ...(answer && { answer }), ...(approval && { approval }) };
}

export function historyAccess(value: unknown, count: number): Array<boolean | null> {
	if (!Array.isArray(value) || value.length !== count || !value.every((item) => item === null || typeof item === 'boolean')) {
		throw new Error('Unexpected chat history response.');
	}
	return value;
}

function record(value: unknown): Record<string, unknown> | undefined {
	return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : undefined;
}

function provider(value: unknown): value is Provider {
	return typeof value === 'string' && Object.hasOwn(providerLabels, value);
}

const previewId = /^[a-f0-9]{32}$/;

export function previewOrganizations(value: unknown): PreviewOrganization[] {
	if (!Array.isArray(value) || !value.every((entry) => {
		const org = record(entry);
		return typeof org?.id === 'string' && previewId.test(org.id) && typeof org.name === 'string'
			&& (org.role === undefined || (typeof org.role === 'string' && Object.hasOwn(roleLabels, org.role)));
	})) throw new Error('Unexpected organization response.');
	return value;
}

export function previewAnswer(value: unknown, organization: string, { auto = false } = {}): PreviewAnswer {
	const reply = record(value);
	if (typeof reply?.answer !== 'string' || !Array.isArray(reply.citations) || !Array.isArray(reply.unavailable)
		|| !reply.unavailable.every(provider)) throw new Error('Unexpected chat response.');
	const seen = new Set<number>();
	const searched = auto ? reply.searched : undefined;
	if (searched !== undefined && (!Array.isArray(searched) || !searched.every(provider)
		|| new Set(searched).size !== searched.length || !reply.unavailable.every((source) => searched.includes(source)))) {
		throw new Error('Unexpected searched sources.');
	}
	const citations: PreviewCitation[] = reply.citations.map((value: unknown) => {
		const cite = record(value);
		if (!provider(cite?.provider) || typeof cite?.number !== 'number' || !Number.isInteger(cite.number)
			|| cite.number < 1 || cite.number > 12 || seen.has(cite.number)
			|| typeof cite.source_id !== 'string' || typeof cite.title !== 'string' || typeof cite.version !== 'string'
			|| typeof cite.chunk_id !== 'number' || !Number.isInteger(cite.chunk_id)) {
			throw new Error('Unexpected citation response.');
		}
		const sample = cite.source_id.startsWith(`synthetic:${organization}:${cite.provider}:`)
			&& cite.version === 'preview-v1' && cite.chunk_id === 0;
		const upload = cite.provider === 'uploads' && previewId.test(cite.source_id) && previewId.test(cite.version)
			&& cite.chunk_id >= 0 && cite.chunk_id < 256;
		const live = originalDocumentLink({ provider: cite.provider, source_id: cite.source_id }) && /^[a-f0-9]{64}$/.test(cite.version)
			&& cite.chunk_id >= 0 && cite.chunk_id < 7;
		if (auto && cite.provider === 'slack' && slackCitation(cite.source_id)
			&& /^[a-f0-9]{64}$/.test(cite.version) && cite.chunk_id >= 0) {
			seen.add(cite.number);
			return { provider: 'slack', number: cite.number, title: cite.title, url: cite.source_id, version: cite.version };
		}
		if (!sample && !upload && !live) {
			throw new Error('Unexpected citation response.');
		}
		seen.add(cite.number);
		return { provider: cite.provider, number: cite.number, source_id: cite.source_id,
			title: cite.title, version: cite.version, chunk_id: cite.chunk_id };
	});
	return { answer: reply.answer, citations, unavailable: reply.unavailable, ...(searched && { searched }) };
}

export function previewGreeting(question: string): string | undefined {
	return /^(?:hi|hello|hey)(?:\s+relay)?[!.?]*$/i.test(question.trim())
		? 'Hi. Ask me about your organization or choose a source to search.' : undefined;
}

export function combineSourceAnswers(answers: Array<[Provider | 'preview', PreviewAnswer]>, unavailable: Provider[]): PreviewAnswer {
	const answersWithEvidence = answers.filter(([, answer]) => answer.citations.length > 0);
	if (answersWithEvidence.length < 2) {
		const answer = answersWithEvidence[0]?.[1] ?? answers[0]?.[1];
		return answer ? { ...answer, unavailable } : { answer: 'I could not find an answer in the available sources.', citations: [], unavailable };
	}
	const combined: PreviewAnswer = { answer: '', citations: [], unavailable, proposedActions: [] };
	combined.answer = answersWithEvidence.map(([provider, answer]) => {
		const numbers = new Map<number, number>();
		for (const cite of answer.citations) {
			const number = combined.citations.length + 1;
			numbers.set(cite.number, number);
			combined.citations.push({ ...cite, number });
		}
		const renumber = (text: string) => text.replace(/\[(\d+)\]/g, (reference, number) => {
			const mapped = numbers.get(Number(number));
			return mapped === undefined ? reference : `[${mapped}]`;
		});
		combined.proposedActions?.push(...(answer.proposedActions ?? []).map(renumber));
		const label = provider === 'preview' ? 'Organization preview' : providerLabels[provider];
		return `${label}\n${renumber(answer.answer)}`;
	}).join('\n\n');
	combined.limited = answersWithEvidence.some(([, answer]) => answer.limited);
	return combined;
}

export function slackTestAnswer(value: unknown): PreviewAnswer {
	const reply = record(value);
	if (typeof reply?.answer !== 'string' || !Array.isArray(reply.citations) || reply.citations.length > 6) {
		throw new Error('Unexpected Slack test answer.');
	}
	const { answer, proposed_actions: actions = [] } = reply;
	if (!Array.isArray(actions) || actions.length > 2 || !actions.every((action): action is string =>
		typeof action === 'string' && action.length <= 260 && /\[(1[0-2]|[1-9])\]$/.test(action))) {
		throw new Error('Unexpected Slack action proposal.');
	}
	const references = [...new Set([...([answer, ...actions].join('\n')).matchAll(/\[(1[0-2]|[1-9])\]/g)].map((match) => Number(match[1])))];
	if (references.length !== reply.citations.length) throw new Error('Unexpected Slack test citation.');
	const citations: SlackTestCitation[] = reply.citations.map((value: unknown, index: number) => {
		const citation = record(value);
		const version = citation?.version;
		if (typeof citation?.title !== 'string' || typeof version !== 'string' || (version !== 'live' && !/^[0-9a-f]{64}$/.test(version))
			|| typeof citation.source_id !== 'string' || !/^https:\/\/app\.slack\.com\/archives\/[CG][A-Z0-9]+\/p\d+$/.test(citation.source_id)) {
			throw new Error('Unexpected Slack test citation.');
		}
		return { provider: 'slack', number: references[index], title: citation.title, url: citation.source_id,
			...(version === 'live' ? {} : { version }) };
	});
	return { answer, citations, proposedActions: actions,
		unavailable: Array.isArray(reply.unavailable) && reply.unavailable.includes('slack') ? ['slack'] : [], limited: reply.limited === true };
}
