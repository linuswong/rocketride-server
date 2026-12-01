import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import { ChatIcon, ProviderMark } from './RelayChatIcons';
import type { PreviewOrganization } from './organizationChatResponse';

export type WorkspacePage = 'chat' | 'find' | 'knowledge' | 'account' | 'organizations';

type OrganizationDirectory = ReturnType<typeof useState<PreviewOrganization[] | undefined>>;
const OrganizationDirectoryContext = createContext<OrganizationDirectory | undefined>(undefined);

const ChatSidebarContext = createContext<{ target: HTMLElement | null; openChat: () => void } | undefined>(undefined);

export function useChatSidebar() {
	return useContext(ChatSidebarContext);
}

export function useOrganizationDirectory() {
	const directory = useContext(OrganizationDirectoryContext);
	if (!directory) throw new Error('An organization directory requires a Relay workspace.');
	return directory;
}

export function Mark() {
	return <span className="relay-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M8 21.5 16 7l8 14.5M11 16h10" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"/><circle cx="16" cy="23" r="2" fill="currentColor"/></svg></span>;
}

export function Brand() {
	return <div className="relay-brand"><Mark /><span>relay<span className="relay-brand-dot">.</span></span></div>;
}

export function SignInLayout({ children, invited = false }: { children: React.ReactNode; invited?: boolean }) {
	return <main className="relay-login">
		<header className="relay-login-header"><Brand /></header>
		<div className="relay-login-content">
			<section className="relay-login-intro">
				<h1>Answers from <span>your work.</span></h1>
				<p>Search the Slack messages, Google Drive files, and Notion pages your team gives you access to. Follow citations back to the original sources.</p>
				<figure className="relay-login-example">
					<figcaption><ChatIcon name="chat" /> Example question</figcaption>
					<blockquote>What did we decide about the launch?</blockquote>
					<div className="relay-login-example-sources" aria-hidden="true">
						<ProviderMark provider="slack" /><ProviderMark provider="drive" /><ProviderMark provider="notion" />
					</div>
				</figure>
			</section>
			<section className="relay-login-card" aria-labelledby="relay-login-title">
				<h2 id="relay-login-title">{invited ? 'Join your organization' : 'Get started with Relay'}</h2>
				<p>{invited ? 'Use the email address your teammate invited.' : 'Create an organization for your team or log in to an existing workspace.'}</p>
				<div className="relay-login-actions">{children}</div>
			</section>
		</div>
	</main>;
}

const navItems: { id: WorkspacePage; label: string; icon: React.ComponentProps<typeof ChatIcon>['name'] }[] = [
	{ id: 'chat', label: 'Chat', icon: 'chat' },
	{ id: 'find', label: 'Find', icon: 'search' },
	{ id: 'knowledge', label: 'Sources', icon: 'sources' },
	{ id: 'organizations', label: 'Organizations', icon: 'organizations' },
	{ id: 'account', label: 'Account', icon: 'account' },
];

export function Workspace({ page, setPage, name, email, actionError, chat, find, connections, organizations, membership, onboarding, onOpenSettings, onSignOut, onSwitchAccount }: {
	page: WorkspacePage; setPage: (page: WorkspacePage) => void; name: string; email?: string; actionError: string;
	chat: React.ReactNode; find?: React.ReactNode; connections: React.ReactNode; organizations?: React.ReactNode; membership?: React.ReactNode;
	onboarding?: boolean; onOpenSettings?: () => void; onSignOut: () => void; onSwitchAccount: () => void;
}) {
	const navigation = navItems.filter(({ id }) => (id !== 'organizations' || organizations) && (id !== 'find' || find));
	const currentPage = navigation.find(({ id }) => id === page);
	const initial = Array.from(name.trim())[0]?.toUpperCase() || 'R';
	const directory = useState<PreviewOrganization[]>();
	const [chatSidebar, setChatSidebar] = useState<HTMLElement | null>(null);
	const [drawerOpen, setDrawerOpen] = useState(false);
	const sidebarFrame = useRef<HTMLElement>(null);
	const mainFrame = useRef<HTMLDivElement>(null);
	const menuButton = useRef<HTMLButtonElement>(null);
	const closeButton = useRef<HTMLButtonElement>(null);

	function openDrawer() {
		setDrawerOpen(true);
	}

	function closeDrawer() {
		setDrawerOpen(false);
		mainFrame.current?.removeAttribute('inert');
		menuButton.current?.focus();
	}

	function goTo(next: WorkspacePage) {
		setPage(next);
		if (drawerOpen) closeDrawer();
	}

	useEffect(() => {
		if (!drawerOpen || !closeButton.current?.getClientRects().length) return;
		const main = mainFrame.current;
		main?.setAttribute('inert', '');
		closeButton.current.focus();
		const compact = window.matchMedia?.('(max-width: 720px)');
		function resetDrawer() {
			if (compact && !compact.matches) setDrawerOpen(false);
		}
		compact?.addEventListener('change', resetDrawer);
		return () => {
			compact?.removeEventListener('change', resetDrawer);
			main?.removeAttribute('inert');
		};
	}, [drawerOpen]);
	const [openedPages, setOpenedPages] = useState(() => new Set([page]));
	useEffect(() => {
		setOpenedPages((current) => current.has(page) ? current : new Set(current).add(page));
	}, [page]);
	const screens: Record<WorkspacePage, React.ReactNode> = {
		chat,
		find,
		knowledge: <main className="relay-secondary">
			<h1>Sources</h1>
			<p>Check your linked accounts and grant read access when needed.</p>
			{connections}
			{organizations && <p className="relay-sources-manage"><button className="relay-inline-button" type="button" onClick={() => setPage('organizations')}>Manage organization sources and uploads</button></p>}
		</main>,
		organizations,
		account: <main className="relay-secondary">
			<h1>Account</h1>
			<section className="relay-empty-card relay-account-card"><span className="relay-avatar relay-avatar-large" aria-hidden="true">{initial}</span>
				<div className="relay-account-identity"><h2>{name}</h2>{email && <p>{email}</p>}</div>
				<div className="relay-account-actions">
					{onOpenSettings && <button type="button" onClick={onOpenSettings}>Open Relay settings</button>}
					<button type="button" onClick={onSwitchAccount}>Switch account</button><button type="button" onClick={onSignOut}>Sign out</button>
				</div>
				{actionError && <p className="relay-notice" role="alert">{actionError}</p>}
			</section>{membership}
		</main>,
	};
	return <OrganizationDirectoryContext.Provider value={directory}>
		<ChatSidebarContext.Provider value={{ target: chatSidebar, openChat: () => goTo('chat') }}>
			<div className="relay-workspace" onKeyDown={(event) => {
				if (!drawerOpen || !closeButton.current?.getClientRects().length) return;
				if (event.key === 'Escape') {
					event.preventDefault();
					closeDrawer();
				} else if (event.key === 'Tab') {
					const controls = sidebarFrame.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled)');
					const first = controls?.item(0);
					const last = controls?.item(controls.length - 1);
					if (event.shiftKey && document.activeElement === first) {
						event.preventDefault();
						last?.focus();
					} else if (!event.shiftKey && document.activeElement === last) {
						event.preventDefault();
						first?.focus();
					}
				}
			}}>
				<div className="relay-drawer-backdrop" data-open={drawerOpen} aria-hidden="true" onClick={closeDrawer} />
				<aside ref={sidebarFrame} id="relay-workspace-sidebar" className="relay-sidebar" aria-label="Relay workspace" data-open={drawerOpen}
					role={drawerOpen ? 'dialog' : undefined} aria-modal={drawerOpen || undefined}>
					<div className="relay-sidebar-header">
						<Brand />
						<button ref={closeButton} className="relay-drawer-toggle" type="button" aria-label="Close sidebar" onClick={closeDrawer}>
							<ChatIcon name="close" />
						</button>
					</div>
					<nav className="relay-nav" aria-label="Workspace sections">
						{navigation.filter(({ id }) => id !== 'account').map(({ id, label, icon }) =>
							<button key={id} type="button" aria-current={page === id ? 'page' : undefined} onClick={() => goTo(id)}>
								<ChatIcon name={icon} />{label}
							</button>)}
					</nav>
					{organizations && <div className="relay-sidebar-chats" ref={setChatSidebar} />}
					<div className="relay-sidebar-bottom">
						<nav aria-label="Account">
							<button className="relay-profile" type="button" aria-label="Account" aria-current={page === 'account' ? 'page' : undefined} onClick={() => goTo('account')}>
								<span className="relay-avatar" aria-hidden="true">{initial}</span>
								<span className="relay-profile-text"><strong title={name}>{name}</strong><small>Account</small></span>
								<ChatIcon name="account" />
							</button>
						</nav>
					</div>
				</aside>
				<div className="relay-main" ref={mainFrame}>
					<header className="relay-topbar">
						<button ref={menuButton} className="relay-drawer-toggle" type="button" aria-label="Open sidebar"
							aria-expanded={drawerOpen} aria-controls="relay-workspace-sidebar" onClick={openDrawer}>
							<ChatIcon name="sidebar" />
						</button>
						{currentPage && <><ChatIcon name={currentPage.icon} /><strong>{currentPage.label}</strong></>}
					</header>
					{navigation.map(({ id }) => (page === id || id !== 'find' && openedPages.has(id) || id === 'chat' && organizations && !onboarding) &&
						<div className="relay-content" key={id} hidden={page !== id}>{screens[id]}</div>)}
				</div>
			</div>
		</ChatSidebarContext.Provider>
	</OrganizationDirectoryContext.Provider>;
}
