import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

/** Render model output without executing HTML or loading remote images. */
export function RelayMarkdown({ text, live }: { text: string; live?: boolean }) {
	return <div className="relay-answer-text" aria-live={live ? 'polite' : undefined}>
		<ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml components={{
			a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
			img: ({ alt }) => <>{alt}</>,
		}}>{text}</ReactMarkdown>
	</div>;
}
