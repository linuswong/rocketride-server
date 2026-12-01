import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useAuth0 } from '@auth0/auth0-react';
import { getAccountAccessToken } from './authDiagnostics';
import { ConnectionRequestError, requestRelay } from './relayApi';
import { combineSourceAnswers, originalDocumentLink, previewAnswer, previewOrganizations, providerLabels, slackTestAnswer } from './organizationChatResponse';
import type { PreviewAnswer, PreviewExcerptCitation, Provider, SourceChoice } from './organizationChatResponse';
import { ChatIcon, CopyAnswerButton } from './RelayChatIcons';
import { Mark, useChatSidebar, useOrganizationDirectory } from './RelayViews';
import { RelayMarkdown } from './RelayMarkdown';
import './relay-chat.css';

const loadingOrganizations = 'Loading organizations…';
const openingSavedChat = 'Opening saved chat…';
const providers = ['slack', 'drive', 'notion', 'uploads'] as const;
const sourceLabels = { ...providerLabels, uploads: 'Uploaded documents' };
const examplePrompts = [
	{ icon: 'search', question: 'What did we decide about the launch?' },
	{ icon: 'sources', question: 'Find the latest project plan.' },
	{ icon: 'chat', question: 'What are the next steps for the project?' },
] as const;
type ChatTurn = { id: string; question?: string; response?: PreviewAnswer; selection?: SourceChoice };
type Conversation = { draft: string; turns: ChatTurn[]; before?: number };
type SavedChat = { id: string; title: string; created_at: number };
const savedId = /^[a-f0-9]{32}$/;
const chatDate = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const chatLabel = (chat: SavedChat) => chat.title === 'New chat' ? 'Chat · ' + chatDate.format(chat.created_at) : chat.title;

function parseChat(value: unknown): SavedChat {
	const chat = value as Partial<SavedChat> | null;
	if (!chat || typeof chat.id !== 'string' || !savedId.test(chat.id) ||
		typeof chat.title !== 'string' || !Number.isSafeInteger(chat.created_at)) throw new Error('Unexpected chat.');
	return chat as SavedChat;
}

function parseTurn(value: unknown, organization: string): ChatTurn {
	const turn = value as { id?: string; unavailable?: boolean; payload?: Record<string, unknown> } | null;
	if (!turn || typeof turn.id !== 'string' || !savedId.test(turn.id)) throw new Error('Unexpected turn.');
	if (turn.unavailable === true) return { id: turn.id };
	const payload = turn.payload;
	if (typeof payload?.question !== 'string' || typeof payload.selection !== 'string' ||
		!['auto', 'general', 'all', ...providers].includes(payload.selection) ||
		!Array.isArray(payload.parts) || !payload.parts.length || !Array.isArray(payload.skipped) ||
		!payload.skipped.every((provider) => providers.includes(provider))) throw new Error('Unexpected saved answer.');
	const selection = payload.selection as SourceChoice;
	const parts = payload.parts.map((part: unknown): [Provider | 'preview', PreviewAnswer] => {
		if (!Array.isArray(part) || part.length !== 2 || !['auto', 'general', ...providers].includes(part[0])) {
			throw new Error('Unexpected saved answer.');
		}
		return [part[0] === 'auto' || part[0] === 'general' ? 'preview' : part[0],
			part[0] === 'slack' ? slackTestAnswer(part[1]) : previewAnswer(part[1], organization, { auto: part[0] === 'auto' })];
	});
	const response = selection === 'auto' || selection === 'general' ? parts[0][1] : combineSourceAnswers(parts, payload.skipped);
	response.verifySources = response.unavailable.some((provider) => provider === 'slack' || provider === 'drive');
	return { id: turn.id, question: payload.question, selection, response };
}
type Verification = 'relay' | 'provider';
const emptyConversation: Conversation = { draft: '', turns: [] };

export function RelayOrganizationChat({ active, audience, domain, subject, organizationId, onOrganizationChange, onNoOrganizations, onManage, onSources }: {
	active: boolean;
	audience: string; domain: string; subject: string; organizationId: string; onOrganizationChange: (id: string) => void;
	onNoOrganizations: (empty: boolean) => void; onManage: () => void; onSources: () => void;
}) {
	const { getAccessTokenSilently, getAccessTokenWithPopup, getIdTokenClaims } = useAuth0();
	const sidebar = useChatSidebar();
	const [organizations, setOrganizations] = useOrganizationDirectory();
	const [membershipCurrent, setMembershipCurrent] = useState(false);
	const [slackOrganization, setSlackOrganization] = useState('');
	const [driveOrganization, setDriveOrganization] = useState('');
	const [notionOrganization, setNotionOrganization] = useState('');
	const [uploadSearch, setUploadSearch] = useState(false);
	const backgroundReads = useRef<{ organization: string; slack: boolean; drive: boolean }>();
	const [conversations, setConversations] = useState<Record<string, Conversation>>({});
	const [selectedChats, setSelectedChats] = useState<Record<string, string>>({});
	const [loadedFor, setLoadedFor] = useState('');
	const requestedChatList = useRef('');
	const [chatLists, setChatLists] = useState<Record<string, SavedChat[]>>({});
	const [chatActionsOpen, setChatActionsOpen] = useState(false);
	const [chatEditor, setChatEditor] = useState<'rename' | 'delete'>();
	const [chatTitle, setChatTitle] = useState('');
	const pendingCreates = useRef(new Map<string, string>());
	const retryTurn = useRef<{ chat: string; question: string; choice: SourceChoice; id: string }>();
	const [checkedHistory, setCheckedHistory] = useState<{ key: string; allowed: Set<ChatTurn>; unverified?: boolean }>();
	const [submitted, setSubmitted] = useState('');
	const [choice, setChoice] = useState<SourceChoice>('auto');
	const [pendingChoice, setPendingChoice] = useState<SourceChoice>();
	const pendingOrganization = useRef('');
	const [running, setRunning] = useState(false);
	const [source, setSource] = useState<{ turn: ChatTurn; number: number; text: string }>();
	const [slackLink, setSlackLink] = useState<{ turn: ChatTurn; number: number }>();
	const [busy, setBusy] = useState('');
	const [error, setError] = useState('');
	const [verificationRequired, setVerificationRequired] = useState<Verification>();
	const [copyStatus, setCopyStatus] = useState<{ turn: ChatTurn; message: string }>();
	const flight = useRef<AbortController | null>(null);
	const dispatch = useRef<object | null>(null);
	const authPopup = useRef<Window | null>(null);
	const chatBody = useRef<HTMLDivElement>(null);
	const composer = useRef<HTMLTextAreaElement>(null);
	const focusNewChat = useRef(false);
	const scrollPositions = useRef(new Map<string, number>());
	const answerSection = useRef<HTMLElement>(null);
	const newAnswer = useRef<{ key: string; id: string }>();
	const submittedSection = useRef<HTMLParagraphElement>(null);
	const preferredOrganization = useRef(organizationId);
	const refreshWhenVisible = useRef(false);
	const openedHistory = useRef('');
	const sidebarOrganization = organizations?.some(({ id }) => id === organizationId) ? organizationId : '';
	const organization = sidebarOrganization;
	const slackWorkspace = organizations?.find(({ id }) => id === slackOrganization);
	const liveSlack = organization === slackWorkspace?.id;
	const liveDrive = !!organization && organization === driveOrganization;
	const liveNotion = !!organization && organization === notionOrganization;
	const eligible: Record<Provider, boolean> = { slack: liveSlack, drive: liveDrive, notion: liveNotion, uploads: Boolean(organization) && uploadSearch };
	const selectedChat = selectedChats[organization] ?? '';
	const chatKey = organization ? organization + ':' + selectedChat : '';
	const chatList = membershipCurrent && loadedFor === organization ? chatLists[organization] : undefined;
	const sidebarChats = sidebarOrganization ? chatLists[sidebarOrganization] : undefined;
	const sidebarSelection = selectedChats[sidebarOrganization];
	const { draft: question, turns, before } = conversations[chatKey] ?? emptyConversation;
	const latestTurn = turns.at(-1);
	const restored = membershipCurrent && checkedHistory?.key === chatKey;
	const checkingHistory = busy === openingSavedChat;

	useEffect(() => {
		if (focusNewChat.current && active && !selectedChat && membershipCurrent && loadedFor === organization && !busy) {
			focusNewChat.current = false;
			composer.current?.focus();
		}
	}, [active, busy, loadedFor, membershipCurrent, organization, selectedChat]);

	const run = useCallback(async (status: string, operation: string, fields: { organization_id?: string } & Record<string, unknown>,
		accept: (value: unknown, reply: Record<string, unknown>) => void, verifySession?: Verification, accountProviders: readonly ('slack' | 'drive')[] = []): Promise<Verification | undefined> => {
		if (flight.current) return;
		const popup = verifySession ? window.open('about:blank', '_blank', 'popup,width=530,height=690') : null;
		if (verifySession && !popup) {
			setVerificationRequired(verifySession);
			setError('Allow pop-ups for Relay and try verification again.');
			return;
		}
		authPopup.current = popup;
		const request = new AbortController();
		flight.current = request;
		setBusy(status);
		setError('');
		setVerificationRequired(undefined);
		try {
			const relayAuthorization = { audience, scope: 'openid profile email' };
			const api = await (popup && verifySession === 'relay'
				? getAccessTokenWithPopup({ authorizationParams: relayAuthorization }, { popup, closePopup: false })
				: getAccessTokenSilently({ authorizationParams: relayAuthorization, timeoutInSeconds: 8 })).catch(() => undefined);
			if (request.signal.aborted) return;
			if (!api) {
				setCheckedHistory(undefined);
				setVerificationRequired('relay');
				setError('Verify your Auth0 session to continue in Relay.');
				return 'relay';
			}
			let account: string | undefined;
			const binding = backgroundReads.current;
			const useBackground = binding && fields.organization_id === binding.organization
				&& verifySession !== 'provider' && accountProviders.every((provider) => binding[provider]);
			if ((accountProviders.length || verifySession === 'provider') && !useBackground) {
				account = await getAccountAccessToken({ getAccessTokenSilently, getAccessTokenWithPopup }, domain, request.signal,
					{ popup: verifySession === 'provider' ? popup : null }).catch(() => undefined);
			}
			if (request.signal.aborted) return;
			const sameSubject = (await getIdTokenClaims())?.sub === subject;
			if (request.signal.aborted) return;
			if (!sameSubject) {
				setOrganizations(undefined);
				setMembershipCurrent(false);
				setCheckedHistory(undefined);
				backgroundReads.current = undefined;
				scrollPositions.current.clear();
				setConversations({});
				setSelectedChats({});
				pendingCreates.current.clear();
				setChatLists({});
				setLoadedFor('');
				setSubmitted('');
				setSource(undefined);
				setVerificationRequired('relay');
				setError('Verify with the same Auth0 account you used to sign in to Relay.');
				return 'relay';
			}
			popup?.close();
			const data = { action: 'organizations', operation, ...fields };
			const reply = await requestRelay({ api, account }, data, request.signal);
			if (!request.signal.aborted) accept(reply.result, reply);
		} catch (reason) {
			if (request.signal.aborted) return;
			const code = reason instanceof ConnectionRequestError ? reason.status : 0;
			if (operation === 'saved_chats_list' && (code === 401 || code === 403)) {
				setChatLists((current) => Object.fromEntries(Object.entries(current).filter(([id]) => id !== fields.organization_id)));
			}
			if (code === 401 || code === 428) {
				const verification = code === 428 ? 'provider' : 'relay';
				if (code === 401) setCheckedHistory(undefined);
				setVerificationRequired(verification);
				setError(code === 428 ? 'Verify your linked account to continue.' : 'Verify your Auth0 session to continue in Relay.');
				return verification;
			}
			if (code === 403) {
				if (operation === 'list_organizations') {
					setOrganizations(undefined);
					setChatLists({});
				}
				setSource(undefined);
				setCheckedHistory(undefined);
				setError('You no longer have access to this organization, chat, or source.');
				return;
			}
			setError(code === 503 ? 'Relay or a selected source is unavailable. Try again.'
				: 'Relay could not complete the request. Try again.');
		} finally {
			popup?.close();
			if (authPopup.current === popup) authPopup.current = null;
			if (flight.current === request) { flight.current = null; setBusy(''); }
		}
	}, [audience, domain, subject, getAccessTokenSilently, getAccessTokenWithPopup, getIdTokenClaims, setOrganizations]);

	const load = useCallback((verifySession?: Verification) => {
		if (flight.current) return;
		setMembershipCurrent(false);
		requestedChatList.current = '';
		openedHistory.current = '';
		setLoadedFor('');
		setCheckedHistory(undefined);
		return run(loadingOrganizations, 'list_organizations', {}, (value, reply) => {
			const list = previewOrganizations(value);
			setOrganizations(list);
			const allowed = new Set(list.map(({ id }) => id));
			for (const id of scrollPositions.current.keys()) {
				if (!allowed.has(id.split(':')[0])) scrollPositions.current.delete(id);
			}
			setConversations((current) => Object.fromEntries(Object.entries(current).filter(([id]) => allowed.has(id.split(':')[0]))));
			setChatLists((current) => Object.fromEntries(Object.entries(current).filter(([id]) => allowed.has(id))));
			setSlackOrganization(list.find(({ id }) => id === reply.slack_test_organization)?.id ?? '');
			setDriveOrganization(list.find(({ id }) => id === reply.drive_test_organization)?.id ?? '');
			setNotionOrganization(list.find(({ id }) => id === reply.notion_test_organization)?.id ?? '');
			setUploadSearch(reply.preview_upload_search === true);
			const organization = list.find(({ id }) => id === reply.background_read_organization)?.id ?? '';
			const background = Array.isArray(reply.background_read_providers) ? reply.background_read_providers : [];
			backgroundReads.current = organization
				? { organization, slack: background.includes('slack'), drive: background.includes('drive') } : undefined;
			const preferred = list.find(({ id }) => id === preferredOrganization.current);
			onOrganizationChange(preferred?.id ?? list[0]?.id ?? '');
			setMembershipCurrent(true);
		}, verifySession);
	}, [onOrganizationChange, run, setOrganizations]);

	useEffect(() => { preferredOrganization.current = organizationId; }, [organizationId]);
	useEffect(() => {
		if (active && membershipCurrent && organizations) onNoOrganizations(organizations.length === 0);
	}, [active, membershipCurrent, onNoOrganizations, organizations]);
	useEffect(() => {
		void load();
		return () => {
			dispatch.current = null;
			flight.current?.abort();
			flight.current = null;
			authPopup.current?.close();
		};
	}, [load]);
	useEffect(() => {
		if (active) return;
		setCopyStatus(undefined);
		setChatActionsOpen(false);
		setChatEditor(undefined);
	}, [active]);

	const loadChats = useCallback((verifySession?: Verification) => {
		if (!sidebarOrganization || !membershipCurrent || flight.current) return;
		const organization = sidebarOrganization;
		requestedChatList.current = organization;
		void run('Loading saved chats…', 'saved_chats_list', { organization_id: organization }, (value) => {
			if (!Array.isArray(value)) throw new Error('Unexpected chat list.');
			const list = value.map(parseChat);
			setChatLists((current) => ({ ...current, [organization]: list }));
			setLoadedFor(organization);
			const startBlank = focusNewChat.current;
			setSelectedChats((current) => {
				const selection = current[organization];
				const selected = startBlank || selection === '' ? ''
					: list.some(({ id }) => id === selection) ? selection : list[0]?.id ?? '';
				return { ...current, [organization]: selected };
			});
		}, verifySession);
	}, [membershipCurrent, sidebarOrganization, run]);
	useEffect(() => {
		if (!sidebarOrganization) {
			requestedChatList.current = '';
		} else if (!busy && requestedChatList.current !== sidebarOrganization) {
			loadChats();
		}
	}, [busy, loadChats, sidebarOrganization]);

	const restore = useCallback((verifySession?: Verification, cursor?: number, keepFresh = false) => {
		if (!organization || !membershipCurrent || loadedFor !== organization || !selectedChat || flight.current) return;
		if (cursor === undefined && !keepFresh) setCheckedHistory(undefined);
		const accountProviders = (['slack', 'drive'] as const).filter((provider) => provider === 'slack' ? liveSlack : liveDrive);
		void run(openingSavedChat, 'saved_chats_open', {
			organization_id: organization, chat_id: selectedChat, before: cursor ?? null,
		}, (value) => {
			const page = value as { turns?: unknown[]; before?: number | null } | null;
			if (!Array.isArray(page?.turns) || (page.before !== null && !Number.isSafeInteger(page.before))) {
				throw new Error('Unexpected saved chat page.');
			}
			const loaded = page.turns.map((entry) => parseTurn(entry, organization));
			setConversations((current) => ({
				...current, [chatKey]: { ...(current[chatKey] ?? emptyConversation), before: page.before ?? undefined,
					turns: cursor === undefined ? loaded : [...loaded, ...(current[chatKey]?.turns ?? [])] },
			}));
			setCheckedHistory((current) => ({ key: chatKey,
				allowed: new Set([...(cursor !== undefined && current?.key === chatKey ? current.allowed : []),
					...loaded.filter((turn) => turn.response)]),
				unverified: loaded.some((turn) => !turn.response) || (cursor !== undefined && current?.unverified),
			}));
		}, verifySession, accountProviders);
	}, [chatKey, liveDrive, liveSlack, loadedFor, membershipCurrent, organization, run, selectedChat]);
	useEffect(() => {
		function refresh() {
			if (!active || document.hidden) {
				if (refreshWhenVisible.current) return;
				refreshWhenVisible.current = true;
				setCheckedHistory(undefined);
				setSource(undefined);
				setSlackLink(undefined);
				return;
			}
			if (!membershipCurrent || loadedFor !== organization || !selectedChat || busy || running || submitted || flight.current || dispatch.current) return;
			// Recheck older turns after returning. A reply released by the server
			// while away can stay visible while that history is being checked.
			const returning = refreshWhenVisible.current;
			const opening = openedHistory.current !== chatKey;
			refreshWhenVisible.current = false;
			openedHistory.current = chatKey;
			if (returning || (opening && checkedHistory?.key !== chatKey)) restore(undefined, undefined, returning);
		}
		refresh();
		document.addEventListener('visibilitychange', refresh);
		return () => document.removeEventListener('visibilitychange', refresh);
	}, [active, busy, chatKey, checkedHistory?.key, loadedFor, membershipCurrent, organization, restore, running, selectedChat, submitted]);

	useEffect(() => {
		if (!pendingOrganization.current || pendingOrganization.current === organizationId) return;
		pendingOrganization.current = '';
		setPendingChoice(undefined);
		setSubmitted('');
		setVerificationRequired(undefined);
	}, [organizationId]);
	useLayoutEffect(() => {
		if (restored && chatBody.current) chatBody.current.scrollTop = scrollPositions.current.get(chatKey) ?? 0;
	}, [chatKey, restored]);
	useLayoutEffect(() => {
		const body = chatBody.current;
		const answer = answerSection.current;
		if (!active || document.hidden || !restored || busy || refreshWhenVisible.current || !body || !answer ||
			newAnswer.current?.key !== chatKey || newAnswer.current.id !== latestTurn?.id) return;
		newAnswer.current = undefined;
		answer.scrollIntoView({ block: 'nearest' });
		scrollPositions.current.set(chatKey, body.scrollTop);
	}, [active, busy, chatKey, latestTurn, restored]);
	useEffect(() => {
		if (submitted) submittedSection.current?.scrollIntoView({ block: 'nearest' });
	}, [submitted]);

	function editDraft(id: string, draft: string) {
		const key = id + ':' + (selectedChats[id] ?? '');
		setConversations((current) => ({ ...current, [key]: { ...(current[key] ?? emptyConversation), draft } }));
	}

	function resetChatView() {
		dispatch.current = null;
		flight.current?.abort();
		flight.current = null;
		authPopup.current?.close();
		retryTurn.current = undefined;
		pendingOrganization.current = '';
		setCheckedHistory(undefined);
		openedHistory.current = '';
		newAnswer.current = undefined;
		setBusy('');
		setError('');
		setRunning(false);
		setPendingChoice(undefined);
		setVerificationRequired(undefined);
		setSubmitted('');
		setSource(undefined);
		setSlackLink(undefined);
		setCopyStatus(undefined);
		setChatEditor(undefined);
		setChatActionsOpen(false);
	}

	function choose(id: string) {
		if (id === organization) return;
		resetChatView();
		setLoadedFor('');
		preferredOrganization.current = id;
		setChoice('auto');
		onOrganizationChange(id);
	}

	function selectChat(id: string) {
		if (id) focusNewChat.current = false;
		if (id !== sidebarSelection) {
			resetChatView();
			setSelectedChats((current) => ({ ...current, [sidebarOrganization]: id }));
		}
		sidebar?.openChat();
	}

	function startNewChat() {
		focusNewChat.current = true;
		if (sidebarOrganization) selectChat('');
		else sidebar?.openChat();
		if (active && !selectedChat && composer.current) {
			focusNewChat.current = false;
			composer.current.focus();
		}
	}

	async function createChat(verifySession?: Verification): Promise<string | undefined> {
		let result: string | undefined;
		const id = pendingCreates.current.get(organization) ?? crypto.randomUUID().replaceAll('-', '');
		pendingCreates.current.set(organization, id);
		await run('Creating chat…', 'saved_chats_create', { organization_id: organization, chat_id: id }, (value) => {
			const chat = parseChat(value);
			if (chat.id !== id) throw new Error('Unexpected chat ID.');
			pendingCreates.current.delete(organization);
			result = chat.id;
			setChatLists((current) => ({
				...current, [organization]: [chat, ...(current[organization] ?? []).filter((item) => item.id !== id)],
			}));
		}, verifySession);
		return result;
	}

	function changeChat() {
		if (!selectedChat || !chatEditor) return;
		const deleting = chatEditor === 'delete';
		void run(deleting ? 'Deleting chat…' : 'Renaming chat…', 'saved_chats_' + chatEditor, {
			organization_id: organization, chat_id: selectedChat, ...(!deleting && { title: chatTitle.trim() }),
		}, () => {
			const updated = deleting ? (chatList ?? []).filter(({ id }) => id !== selectedChat)
				: (chatList ?? []).map((chat) => chat.id === selectedChat ? { ...chat, title: chatTitle.trim() } : chat);
			setChatLists((current) => ({ ...current, [organization]: updated }));
			if (deleting) {
				setConversations((current) => Object.fromEntries(Object.entries(current).filter(([key]) => key !== chatKey)));
				scrollPositions.current.delete(chatKey);
				selectChat(updated[0]?.id ?? '');
			}
			setChatEditor(undefined);
			setChatActionsOpen(false);
		});
	}

	async function ask(value: string, selected: SourceChoice = choice, verifySession?: Verification) {
		const text = value.trim();
		if (!organization || !membershipCurrent || loadedFor !== organization || !text || dispatch.current || (flight.current && !checkingHistory)) return;
		if (flight.current) {
			flight.current.abort();
			flight.current = null;
			authPopup.current?.close();
			refreshWhenVisible.current = true;
		}
		const request = {};
		dispatch.current = request;
		setRunning(true);
		pendingOrganization.current = organization;
		setSubmitted(text);
		setPendingChoice(selected);
		setSource(undefined);
		setSlackLink(undefined);
		setCopyStatus(undefined);
		try {
			const initialId = selectedChat || retryTurn.current?.chat;
			const id = initialId || await createChat(verifySession);
			if (!id || dispatch.current !== request) return;
			const retry = retryTurn.current;
			const turnId = retry?.chat === id && retry.question === text && retry.choice === selected
				? retry.id : crypto.randomUUID().replaceAll('-', '');
			retryTurn.current = { chat: id, question: text, choice: selected, id: turnId };
			const accountProviders = (['slack', 'drive'] as const).filter((provider) =>
				(selected === 'auto' || selected === 'all' || selected === provider) && eligible[provider]);
			await run('Thinking…', 'saved_chats_send', {
				organization_id: organization, chat_id: id, question: text, selection: selected, turn_id: turnId,
			}, (value) => {
				const turn = parseTurn(value, organization);
				const key = organization + ':' + id;
				if (turn.response) newAnswer.current = { key, id: turn.id };
				setConversations((current) => {
					const conversation = current[key] ?? emptyConversation;
					const draft = (current[chatKey]?.draft ?? '').trim() === text ? '' : current[chatKey]?.draft ?? '';
					return { ...current, [chatKey]: { ...(current[chatKey] ?? emptyConversation), draft },
						[key]: { ...conversation, draft, turns: [...conversation.turns.filter((item) => item.id !== turn.id), turn] } };
				});
				setCheckedHistory((current) => ({
					key, allowed: new Set([...(current?.key === key ? current.allowed : []), ...(turn.response ? [turn] : [])]),
					unverified: !turn.response || (current?.key === key && current.unverified),
				}));
				setChatLists((current) => {
					const list = current[organization] ?? [];
					const chat = list.find((item) => item.id === id);
					return chat ? { ...current, [organization]: [chat, ...list.filter((item) => item !== chat)] } : current;
				});
				if (!selectedChat) setSelectedChats((current) => ({ ...current, [organization]: id }));
				setSubmitted('');
				setPendingChoice(undefined);
				pendingOrganization.current = '';
				retryTurn.current = undefined;
			}, initialId ? verifySession : undefined, accountProviders);
		} finally {
			if (dispatch.current === request) { dispatch.current = null; setRunning(false); }
		}
	}

	async function openCitation(turn: ChatTurn, citation: PreviewExcerptCitation) {
		if (flight.current) return;
		if (source?.turn === turn && source.number === citation.number) { setSource(undefined); return; }
		setSource(undefined);
		const { provider, source_id, version, chunk_id, number } = citation;
		const accountProviders = (['slack', 'drive'] as const).filter((item) => item === 'slack' ? liveSlack : liveDrive);
		await run('Checking citation access…', 'saved_chats_citation', {
			organization_id: organization, chat_id: selectedChat, turn_id: turn.id,
			reference: [provider, source_id, version, chunk_id],
		}, (value) => {
			if (document.hidden || refreshWhenVisible.current) return;
			if (typeof value !== 'object' || value === null || !('text' in value) || typeof value.text !== 'string') {
				throw new Error('Unexpected citation response.');
			}
			setSource({ turn, number, text: value.text });
		}, undefined, accountProviders);
	}

	function checkSlackCitation(turn: ChatTurn, citation: { url: string; number: number; version?: string }) {
		setSlackLink(undefined);
		setSource(undefined);
		const accountProviders = (['slack', 'drive'] as const).filter((item) => item === 'slack' ? liveSlack : liveDrive);
		void run('Checking citation access…', 'saved_chats_citation', {
			organization_id: organization, chat_id: selectedChat, turn_id: turn.id,
			reference: ['slack', citation.url, citation.version ?? 'live', 0],
		}, (value) => {
			if (document.hidden || refreshWhenVisible.current) return;
			if (typeof value !== 'object' || !value || !('url' in value) || value.url !== citation.url) {
				throw new Error('Unexpected Slack citation.');
			}
			setSlackLink({ turn, number: citation.number });
		}, undefined, accountProviders);
	}

	async function copy(turn: ChatTurn, response: PreviewAnswer) {
		const { answer, proposedActions: actions } = response;
		const text = actions?.length
			? [answer, 'Suggested next steps', actions.map((action) => '• ' + action).join('\n')].join('\n\n')
			: answer;
		try { await navigator.clipboard.writeText(text); setCopyStatus({ turn, message: 'Copied.' }); }
		catch { setCopyStatus({ turn, message: 'Select the text to copy it.' }); }
	}

	const canEditChat = membershipCurrent && loadedFor === organization && !busy && !running;
	const canSend = membershipCurrent && loadedFor === organization && (!busy || checkingHistory) && !running;
	const chatNavigation = <section className="relay-chat-history" aria-labelledby="relay-chat-history-title">
		<button type="button" className="relay-new-chat" disabled={active && (!sidebarOrganization || !canSend)}
			onClick={startNewChat}>
			<ChatIcon name="plus" /> New chat
		</button>
		<h2 id="relay-chat-history-title">Saved chats</h2>
		<nav aria-label="Saved chats" className="relay-chat-history-list">
			{sidebarChats?.map((chat) => {
				const label = chatLabel(chat);
				const selected = active && chat.id === sidebarSelection;
				return <div className="relay-chat-history-item" key={chat.id}>
					<div className="relay-chat-history-row" data-selected={selected}>
						<button className="relay-chat-history-link" type="button" aria-current={selected ? 'page' : undefined}
							disabled={active && (!membershipCurrent || loadedFor !== organization)}
							onClick={() => selectChat(chat.id)} title={label}>
							<ChatIcon name="chat" /><span>{label}</span>
						</button>
						{selected && <button className="relay-chat-history-more" type="button" aria-label={'Actions for ' + label}
							aria-expanded={chatActionsOpen} disabled={!canEditChat}
							onClick={() => { setChatActionsOpen(!chatActionsOpen); setChatEditor(undefined); }}>
							<ChatIcon name="more" />
						</button>}
					</div>
					{selected && chatActionsOpen && <div className="relay-chat-history-actions">
						{chatEditor ? <form onSubmit={(event) => { event.preventDefault(); changeChat(); }}>
							{chatEditor === 'rename' ? <label>Chat name <input value={chatTitle} maxLength={120} required autoFocus
								onChange={(event) => setChatTitle(event.target.value)} /></label> : <p>Delete this chat from your account?</p>}
							<div>
								<button type="submit" disabled={!canEditChat || (chatEditor === 'rename' && !chatTitle.trim())}>
									{chatEditor === 'rename' ? 'Save name' : 'Delete'}
								</button>
								<button type="button" onClick={() => setChatEditor(undefined)}>Cancel</button>
							</div>
						</form> : <>
							<button type="button" onClick={() => { setChatTitle(chat.title); setChatEditor('rename'); }}>Rename chat</button>
							<button type="button" onClick={() => setChatEditor('delete')}>Delete chat</button>
						</>}
					</div>}
				</div>;
			})}
			{!sidebarChats && (busy === loadingOrganizations || busy === 'Loading saved chats…')
				&& <p role="status">Loading saved chats…</p>}
			{sidebarChats?.length === 0 && <p>No saved chats yet.</p>}
			{!active && error && <p role="alert">{error}</p>}
			{error && !sidebarChats && !busy && (sidebarOrganization || !active) && <button type="button"
				className="relay-chat-history-link" onClick={() => {
					if (!membershipCurrent) void load(verificationRequired === 'relay' ? verificationRequired : undefined);
					else loadChats(verificationRequired === 'relay' ? verificationRequired : undefined);
				}}>{verificationRequired === 'relay' ? 'Verify Relay session' : 'Retry loading chats'}</button>}
		</nav>
	</section>;

	return <>
		{sidebar?.target && createPortal(chatNavigation, sidebar.target)}
		<main className="relay-chat relay-chat-preview">
			{!!organizations?.length && <header className="relay-chat-header">
				<label className="relay-preview-org">
					<ChatIcon name="organizations" />
					<span className="relay-sr-only">Organization</span>
					<select value={organization} disabled={!membershipCurrent} onChange={(event) => choose(event.target.value)}>
						{organizations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
					</select>
				</label>
			</header>}
			<div ref={chatBody} className="relay-chat-body relay-live-chat" onScroll={(event) => {
				if (restored) scrollPositions.current.set(chatKey, event.currentTarget.scrollTop);
			}}>
				{!turns.length && !submitted && <div className="relay-chat-welcome">
					<Mark />
					<h1>Ask Relay<span>.</span></h1>
					<p>Ask a question about your work. Relay can search your available sources and link back to the evidence.</p>
					{organization && !selectedChat && <div className="relay-chat-prompts" role="group" aria-label="Example prompts">
						{examplePrompts.map(({ icon, question: prompt }) => <button className="relay-chat-prompt" type="button" key={prompt}
							disabled={!canEditChat || Boolean(question.trim())} onClick={() => {
								editDraft(organization, prompt);
								composer.current?.focus();
							}}>
						<ChatIcon name={icon} /><span>{prompt}</span><ChatIcon name="plus" />
						</button>)}
					</div>}
				</div>}
				{(turns.length > 0 || submitted) && <h1 className="relay-sr-only">Ask Relay</h1>}
				{organizations?.length === 0 && <div><p>Create or join an organization to try chat.</p>
					<button type="button" onClick={onManage}>Open Organizations</button></div>}
				{before !== undefined && restored && <button type="button" disabled={!!busy || running}
					onClick={() => restore(undefined, before)}>Load earlier messages</button>}
				{restored && turns.map((turn) => {
					const { response } = turn;
					if (!response || !checkedHistory.allowed.has(turn)) return <div className="relay-chat-turn" key={turn.id}>
						{turn.question && restored && <p className="relay-chat-question">{turn.question}</p>}
						{!busy && <p className="relay-notice">Previous answer unavailable. Ask again to refresh it.</p>}
					</div>;
					const actions = response.proposedActions ?? [];
					return <div className="relay-chat-turn" key={turn.id}>
						{turn.question && restored && <p className="relay-chat-question">{turn.question}</p>}
						<section ref={turn === latestTurn ? answerSection : undefined} className="relay-chat-answer" aria-label="Relay answer">
							<div className="relay-answer-byline"><Mark /> Relay</div>
							<RelayMarkdown text={response.answer} live={turn === latestTurn} />
							{actions.length > 0 && <section className="relay-chat-next-steps" aria-label="Suggested next steps">
								<h2>Suggested next steps</h2>
								<ol>{actions.map((action) => <li key={action}>{action}</li>)}</ol>
							</section>}
							<CopyAnswerButton message={copyStatus?.turn === turn ? copyStatus.message : ''} onCopy={() => void copy(turn, response)} />
							{response.citations.length > 0 && <div className="relay-answer-sources">
								<div className="relay-answer-source-label"><ChatIcon name="sources" /> Sources</div>
								<ul className="relay-preview-citations" aria-label="Sources">{response.citations.map((cite) => {
									const opened = source?.turn === turn && source.number === cite.number ? source : undefined;
									const original = opened && 'source_id' in cite ? originalDocumentLink(cite) : undefined;
									return <li key={cite.number} className={opened ? 'relay-citation-open' : undefined}>
										{'url' in cite ? <>
											<button type="button" disabled={!!busy || running} onClick={() => checkSlackCitation(turn, cite)}>[{cite.number}] Slack · {cite.title}</button>
											{slackLink?.turn === turn && slackLink.number === cite.number && <a href={cite.url} target="_blank" rel="noreferrer">Open in Slack <ChatIcon name="external" /></a>}
										</> : <>
											<button type="button" disabled={!!busy || running} aria-expanded={Boolean(opened)} onClick={() => void openCitation(turn, cite)}>
												[{cite.number}] {providerLabels[cite.provider]} · {cite.title}
											</button>
											{opened && <p className="relay-citation-excerpt">{opened.text}</p>}
											{original && <a href={original} target="_blank" rel="noopener noreferrer">
												Open in {cite.provider === 'drive' ? 'Drive' : 'Notion'} <ChatIcon name="external" />
											</a>}
										</>}
									</li>;
								})}</ul>
							</div>}
							{!response.citations.length && !!response.searched?.some((name) => !response.unavailable.includes(name)) && <p>
								Checked {response.searched.filter((name) => !response.unavailable.includes(name)).map((name) => sourceLabels[name]).join(', ')}.
							</p>}
							{response.unavailable.length > 0 && <div className="relay-answer-skipped">
								<p>Skipped {response.unavailable.map((name) => sourceLabels[name]).join(', ')}.</p>
							<div className="relay-preview-actions"><button type="button" disabled={!!busy || running}
								onClick={() => void ask(turn.question ?? '', turn.selection, response.verifySources ? 'provider' : undefined)}>
								{response.verifySources ? 'Verify source access and retry' : 'Retry search'}</button>
									<button type="button" onClick={onSources}>Check connections</button></div>
							</div>}
							{response.limited && <p>Name a channel to search it directly.</p>}
						</section>
					</div>;
				})}
				{submitted && <p ref={submittedSection} className="relay-chat-question">{submitted}</p>}
				{busy && (busy !== loadingOrganizations || !organizations) && <p role="status">{busy}</p>}
				{error && <p className="relay-notice" role="alert">{error}</p>}
				{verificationRequired && <div className="relay-preview-actions">
					<button type="button" onClick={() => {
						if (!membershipCurrent) void load('relay');
						else if (!submitted && organization && selectedChat && loadedFor === organization) restore(verificationRequired);
						else if (!submitted) loadChats(verificationRequired);
						else if (submitted && organization && pendingChoice) void ask(submitted, pendingChoice, verificationRequired);
						else void load('relay');
					}}>{verificationRequired === 'provider' ? 'Verify source access and retry' : 'Verify Relay session and retry'}</button>
				</div>}
				{membershipCurrent && organization && selectedChat && ((error && !restored) || checkedHistory?.unverified) && !verificationRequired && !busy && <div className="relay-preview-actions">
					<button type="button" onClick={() => restore()}>Check previous answers again</button>
					{checkedHistory?.unverified && (liveDrive || liveSlack) && <button type="button"
						onClick={() => restore('provider')}>Verify linked source access</button>}
				</div>}
				{membershipCurrent && submitted && pendingChoice && !verificationRequired && !running && !busy && <div className="relay-preview-actions">
					<button type="button" onClick={() => void ask(submitted, pendingChoice)}>Retry message</button>
					{pendingChoice === 'general' ? <button type="button" onClick={() => void ask(submitted, 'all')}>Search organization sources instead</button>
						: pendingChoice === 'auto' ? <button type="button" onClick={() => void ask(submitted, 'general')}>General answer</button>
						: <button type="button" onClick={onSources}>Check connections</button>}
				</div>}
				{error && !membershipCurrent && !verificationRequired && <div><button type="button" disabled={!!busy} onClick={() => void load()}>Retry</button></div>}
			</div>
			{organization && <form className="relay-composer-area" onSubmit={(event) => { event.preventDefault(); void ask(question); }}>
				<div className="relay-composer relay-composer-with-scope">
					<label className="relay-sr-only" htmlFor="relay-preview-question">Message Relay</label>
					<textarea ref={composer} id="relay-preview-question" rows={2} maxLength={1200} disabled={running || (!!busy && !checkingHistory && restored)} value={question}
						onChange={(event) => editDraft(organization, event.target.value)} onKeyDown={(event) => {
							if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
							event.preventDefault();
							event.currentTarget.form?.requestSubmit();
							}} placeholder="Message Relay…" />
					<div className="relay-composer-tools">
						<label className="relay-chat-picker">Search scope<select value={choice} disabled={!canSend} onChange={(event) => setChoice(event.target.value as SourceChoice)}>
							<option value="auto">Auto</option><option value="all">All sources</option>
							{providers.map((provider) => <option key={provider} value={provider} disabled={!eligible[provider]}>{sourceLabels[provider]}</option>)}
						</select></label>
						<button className="relay-send-icon" type="submit" disabled={!canSend || !question.trim()} aria-label="Send message" title="Send message">
							<ChatIcon name="send" />
						</button>
					</div>
				</div>
			</form>}
		</main>
	</>;
}
