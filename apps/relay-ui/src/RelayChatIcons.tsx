import React from 'react';
import type { Provider } from './organizationChatResponse';
import drive from './providers/google-drive.svg?url';
import notion from './providers/notion.svg?url';
import slack from './providers/slack.svg?url';

const logos = { drive, notion, slack };

export function ProviderMark({ provider }: { provider: Provider }) {
	return <span className="relay-provider-mark" data-provider={provider} aria-hidden="true">
		{provider === 'uploads' ? <ChatIcon name="sources" /> : <img src={logos[provider]} alt="" />}
	</span>;
}

const icons = {
	chat: <path d="M5 5h14a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H10l-5 3v-3a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z" />,
	search: <><circle cx="10.5" cy="10.5" r="5.5" /><path d="m15 15 5 5" /></>,
	organizations: <><rect x="7" y="3" width="10" height="18" rx="1.5" /><path d="M4 21v-9m16 9v-9M10 7h4m-4 4h4m-4 4h4" /></>,
	account: <><circle cx="12" cy="8" r="3" /><path d="M5 20v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2" /></>,
	sidebar: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M9 5v14" /></>,
	close: <path d="m6 6 12 12M18 6 6 18" />,
	plus: <path d="M12 5v14M5 12h14" />,
	more: <><circle cx="5" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="19" cy="12" r="1" /></>,

	copy: <><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" /></>,
	check: <path d="m5 12 4 4L19 6" />,
	send: <path d="M12 19V5m-6 6 6-6 6 6" />,
	sources: <><rect x="5" y="4" width="14" height="16" rx="2" /><path d="M9 8h6m-6 4h6m-6 4h3" /></>,
	external: <path d="M7 17 17 7M8 7h9v9" />,
};

export function ChatIcon({ name }: { name: keyof typeof icons }) {
	return <svg className="relay-chat-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
		strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{icons[name]}</svg>;
}

export function CopyAnswerButton({ message, onCopy }: { message: string; onCopy: () => void }) {
	const copied = message === 'Copied.';
	return <div className="relay-answer-footer">
		<button className="relay-copy-icon" type="button" aria-label="Copy answer" title={copied ? 'Copied' : 'Copy answer'}
			data-copied={copied || undefined} onClick={onCopy}>
			<ChatIcon name={copied ? 'check' : 'copy'} />
		</button>
		<span className="relay-copy-feedback" role="status">{message}</span>
	</div>;
}
