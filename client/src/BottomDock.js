import React, { useRef, useEffect, useCallback, useState } from 'react';
import Editor, { loader } from '@monaco-editor/react';
import ReactMarkdown from 'react-markdown';
import OllamaNotice from './OllamaNotice';
import { syntaxOf } from './nodeTypes';
import remarkGfm from 'remark-gfm';

// Use the copy that ships with Loom (scripts/copy-editor.js), not a CDN
loader.config({ paths: { vs: `${window.location.origin}/monaco/vs` } });

// Closing the source viewer cancels what it was still doing, and nothing in
// Monaco catches that. It is not an error, but would be reported as one.
window.addEventListener('unhandledrejection', (e) => {
  if (e.reason?.name === 'Canceled' && e.reason?.message === 'Canceled') {
    e.preventDefault();
    e.stopImmediatePropagation();
  }
}, true);

/**
 * True if pasted text looks like code: two or more lines, of which two are
 * indented or one looks like a statement. A single line never counts, so names
 * can be pasted into a sentence.
 */
function looksLikeCode(text) {
  if (!text || !text.includes('\n')) return false;
  const lines = text.split('\n').filter(l => l.trim());
  if (lines.length < 2) return false;

  const indented = lines.filter(l => /^[ \t]+\S/.test(l));
  if (indented.length >= 2) return true;

  const CODE_PATTERNS = [
    /^\s*(def |async def |class |import |from .+ import)/m,  // Python
    /^\s*(function |const |let |var |class |import |export |=>)/m, // JS/TS
    /^\s*(fn |pub fn |use |impl |struct |enum |mod )/m,       // Rust
    /^\s*(func |package |import \()/m,                        // Go
    /^\s*(public|private|protected|static)\s+\w/m,           // Java/C#
    /[{};]$/m,                                                 // C-family braces
    /#include|#define|#pragma/m,                               // C/C++
    /^\s*(sub |my \$|use )/m,                                 // Perl
    /^\s*(def |end$|require )/m,                              // Ruby
  ];
  return CODE_PATTERNS.some(p => p.test(text));
}

/**
 * The likely language of pasted code: that of the selected node's file, or else
 * a guess from the code itself. Empty if there is nothing to go by.
 */
function detectPastedLanguage(text, selected) {
  if (selected) {
    const idPart = selected.id?.split(':')[1] || selected.label || '';
    if (syntaxOf(idPart)) return syntaxOf(idPart);
  }

  if (/^\s*(def |async def |class .+:|from .+ import|import \w)/m.test(text)) return 'python';
  if (/^\s*(fn |pub fn |use |impl |struct |enum )/m.test(text))               return 'rust';
  if (/^\s*(func |package main|import \()/m.test(text))                       return 'go';
  if (/^\s*(function |const |let |var |=>|import .+ from|export )/m.test(text)) return 'javascript';
  if (/^\s*(public|private|void|class .+\{)/m.test(text))                    return 'java';
  if (/#include|#define/m.test(text))                                          return 'cpp';
  if (/^\s*(sub |my \$|use strict)/m.test(text))                              return 'perl';
  if (/^\s*(def .+|end$|require ['"]\w)/m.test(text))                            return 'ruby';

  return '';
}

/** Code in an answer: a block if it spans several lines, otherwise inline. */
function MarkdownCode({ node, children, className, ...props }) {
  const isBlock = node?.type === 'code' || String(children).includes('\n');
  if (isBlock) {
    return (
      <pre style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border-emphasis)',
        padding: '10px 12px',
        borderRadius: 4,
        overflowX: 'auto',
        margin: '8px 0',
        fontSize: '12px',
        lineHeight: 1.5
      }}>
        <code className={className} {...props}>{children}</code>
      </pre>
    );
  }
  return (
    <code style={{
      background: 'var(--bg-secondary)',
      padding: '2px 5px',
      borderRadius: 3,
      fontSize: '0.88em',
      fontFamily: 'var(--font-mono)'
    }} {...props}>
      {children}
    </code>
  );
}

/**
 * Turns LaTeX math into code. The model likes to write names as $name$, which
 * the chat would show with the dollar signs.
 */
function deLatex(text) {
  if (!text || !text.includes('$')) return text;
  text = text.replace(/\$\$([\s\S]+?)\$\$/g, (_, inner) => '```\n' + inner.trim() + '\n```');
  // Within one line only, which leaves most single dollar signs alone
  text = text.replace(/\$([^$\n]+?)\$/g, '`$1`');
  return text;
}

const MD_COMPONENTS = {
  p: ({ children }) => <p style={{ margin: '0 0 8px 0', lineHeight: 1.6 }}>{children}</p>,
  code: MarkdownCode,
  ul: ({ children }) => <ul style={{ margin: '4px 0 8px 16px', padding: 0 }}>{children}</ul>,
  ol: ({ children }) => <ol style={{ margin: '4px 0 8px 16px', padding: 0 }}>{children}</ol>,
  li: ({ children }) => <li style={{ marginBottom: 2 }}>{children}</li>,
  h2: ({ children }) => <h2 style={{ fontSize: '13px', fontWeight: 700, margin: '12px 0 4px 0', color: 'var(--accent-primary)' }}>{children}</h2>,
  h3: ({ children }) => <h3 style={{ fontSize: '12px', fontWeight: 600, margin: '8px 0 4px 0', color: 'var(--text-primary)' }}>{children}</h3>,
  strong: ({ children }) => <strong style={{ color: 'var(--text-primary)', fontWeight: 600 }}>{children}</strong>,
  table: ({ children }) => (
    <div style={{ overflowX: 'auto', margin: '8px 0' }}>
      <table style={{
        borderCollapse: 'collapse',
        fontSize: '12px',
        fontFamily: 'var(--font-mono)',
        width: '100%',
        minWidth: 'max-content',
      }}>{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead style={{ background: 'var(--bg-tertiary)' }}>{children}</thead>,
  tbody: ({ children }) => <tbody>{children}</tbody>,
  tr: ({ children }) => <tr style={{ borderBottom: '1px solid var(--border-default)' }}>{children}</tr>,
  th: ({ children }) => (
    <th style={{
      padding: '6px 12px',
      textAlign: 'left',
      color: 'var(--accent-primary)',
      fontWeight: 600,
      whiteSpace: 'nowrap',
      borderBottom: '1px solid var(--border-emphasis)',
    }}>{children}</th>
  ),
  td: ({ children }) => (
    <td style={{
      padding: '5px 12px',
      color: 'var(--text-secondary)',
      verticalAlign: 'top',
    }}>{children}</td>
  ),
};

/** Says that code did not fit into the model's context. */
export function leftOutNote(lines) {
  return `This is too long for the AI model. ${lines.toLocaleString('en')} lines were left out, so the answer may miss something.`;
}

/** The calls an answer is based on, from the entry point on. A click selects the function. */
function CallChain({ rows, onSelectNode }) {
  // The way to the selected function: the last row of every smaller depth
  const target = rows.findIndex(row => row.selected);
  const way = [];
  for (let i = target; i >= 0; i--) {
    if (way.length === 0 || rows[i].depth < way[0].depth) way.unshift(rows[i]);
  }
  return (
    <details className="chat-chain">
      <summary>{way.map(row => row.label).join(' → ')}</summary>
      {rows.map((row, i) => (
        <button
          key={i}
          className={`chat-chain-row${row.selected ? ' chat-chain-row--selected' : ''}`}
          style={{ paddingLeft: 8 + row.depth * 14 }}
          onClick={() => onSelectNode(row.id)}
          title={row.file}
        >
          {row.label}
          <span className="chat-chain-file">{row.file}</span>
        </button>
      ))}
    </details>
  );
}

function IconButton({ title, onClick, children }) {
  return (
    <button className="chat-action" title={title} aria-label={title} onClick={onClick}>
      <svg
        width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor"
        strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round"
      >
        {children}
      </svg>
    </button>
  );
}

/** Copies an answer as Markdown, and shows a check mark for a moment. */
function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return undefined;
    const timer = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(timer);
  }, [copied]);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch (e) {
      console.warn('Could not copy the answer:', e);
    }
  };
  return (
    <IconButton title={copied ? 'Copied' : 'Copy'} onClick={copy}>
      {copied
        ? <path d="M3 8.5l3.5 3.5L13 5" />
        : <path d="M6 6h7v7H6zM10 6V3H3v7h3" />}
    </IconButton>
  );
}

/** One message. Memoised, or every word of an answer would render all earlier ones. */
const ChatMessage = React.memo(function ChatMessage({
  message, onSelectNode, isLast, isWriting, onRegenerate, onToggleDetail,
}) {
  return (
    <div className={`chat-message ${message.role}`}>
      <div className="chat-bubble">
        {message.chain && <CallChain rows={message.chain} onSelectNode={onSelectNode} />}
        {message.leftOut > 0 && <div className="left-out-note">{leftOutNote(message.leftOut)}</div>}
        {/* Questions can contain Markdown too, such as pasted code */}
        {message.role === 'user' ? (
          <div style={{ whiteSpace: 'pre-wrap' }}>
            <ReactMarkdown components={MD_COMPONENTS} remarkPlugins={[remarkGfm]}>
              {message.content}
            </ReactMarkdown>
          </div>
        ) : (
          <ReactMarkdown components={MD_COMPONENTS} remarkPlugins={[remarkGfm]}>
            {deLatex(message.content)}
          </ReactMarkdown>
        )}
      </div>
      {message.role === 'assistant' && !isWriting && (
        <div className="chat-actions">
          <CopyButton text={message.content} />
          {isLast && (
            <>
              <IconButton title="Answer again" onClick={onRegenerate}>
                <path d="M13 8a5 5 0 1 1-1.6-3.7M13 2v3h-3" />
              </IconButton>
              <IconButton title={message.detailed ? 'Shorter answer' : 'More detail'} onClick={onToggleDetail}>
                {message.detailed ? <path d="M3 6h10M3 10h6" /> : <path d="M3 3h10M3 6.5h10M3 10h5M12 9v5M9.5 11.5h5" />}
              </IconButton>
            </>
          )}
        </div>
      )}
    </div>
  );
});

/** The panel below the graph, with the source viewer and the AI chat. */
export default function BottomDock({
  dockOpen, dockHeight, dockTab, setDockTab,
  setDockOpen,
  openDocument, setOpenDocument,
  chatMessages, setChatMessages,
  chatInput, setChatInput,
  chatLoading, sendChatMessage, onSelectNode, onRegenerate, onToggleDetail,
  ollamaNotice, onStartOllama, onDismissOllamaNotice,
  chatContextNode, setChatContextNode,
  selected,
  startDockResize,
}) {
  const chatEndRef = useRef(null);
  const textareaRef = useRef(null);

  // Fits the input to its text, up to 180px. It has to shrink first, or
  // scrollHeight never gets smaller.
  const autoResize = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, []);

  useEffect(() => { autoResize(); }, [chatInput, autoResize]);

  /** Puts pasted code into a Markdown code block. Other text is left alone. */
  const handlePaste = useCallback((e) => {
    const text = e.clipboardData.getData('text/plain');
    if (!text || !looksLikeCode(text)) return;

    e.preventDefault();
    const lang  = detectPastedLanguage(text, selected);
    const fence = `\`\`\`${lang}\n${text}\n\`\`\``;

    const el    = textareaRef.current;
    const start = el ? el.selectionStart : chatInput.length;
    const end   = el ? el.selectionEnd   : chatInput.length;

    const before = chatInput.slice(0, start);
    const after  = chatInput.slice(end);
    const sep    = before && !before.endsWith('\n') ? '\n\n' : '';
    const sep2   = after  && !after.startsWith('\n') ? '\n\n' : '';
    const next   = before + sep + fence + sep2 + after;

    setChatInput(next);

    requestAnimationFrame(() => {
      if (el) {
        const pos = (before + sep + fence + sep2).length;
        el.setSelectionRange(pos, pos);
        autoResize();
      }
    });
  }, [chatInput, selected, setChatInput, autoResize]);


  useEffect(() => {
    if (chatEndRef.current && dockTab === 'chat') {
      chatEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [chatMessages, dockTab, ollamaNotice]);

  // Another node was selected since the last question
  const didContextSwitch =
    chatMessages.length > 0 &&
    chatContextNode &&
    selected &&
    chatContextNode.id !== selected.id;

  /** Opens a tab, or closes the dock if that tab is open already. */
  const toggleTab = (tab) => {
    if (tab === dockTab) setDockOpen(false);
    else setDockTab(tab);
  };

  if (!dockOpen) return null;

  return (
    <div className="bottom-dock" style={{ height: dockHeight }}>
      <div
        className="dock-resize-handle"
        onMouseDown={startDockResize}
        title="Drag to resize"
      />

      <div className="dock-tab-bar">
        <button
          className={`dock-tab-btn ${dockTab === 'source' ? 'active' : ''}`}
          onClick={() => toggleTab('source')}
        >
          ◫ SOURCE
        </button>
        <button
          className={`dock-tab-btn ${dockTab === 'chat' ? 'active' : ''}`}
          onClick={() => toggleTab('chat')}
        >
          ✦ AI ASSISTANT
        </button>
        <button
          className="dock-tab-btn"
          style={{ marginLeft: 'auto' }}
          onClick={() => setDockOpen(false)}
          title="Close dock (Ctrl+J)"
        >
          ✕
        </button>
      </div>

      <div className="dock-content">
        {/* Source */}
        {dockTab === 'source' ? (
          openDocument ? (
            <Editor
              height="100%"
              language={openDocument.language}
              theme="vs-dark"
              value={openDocument.code}
              options={{
                readOnly: true,
                minimap: { enabled: false },
                fontSize: 13,
                wordWrap: 'on',
                scrollBeyondLastLine: false,
                fontFamily: 'var(--font-mono)',
                padding: { top: 16 },
                automaticLayout: true,
              }}
            />
          ) : (
            <div style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              height: '100%',
              gap: 8,
              color: 'var(--text-tertiary)',
              fontSize: 13
            }}>
              <span style={{ fontSize: 24 }}>◫</span>
              <span>No source open</span>
              <span style={{ fontSize: 11 }}>Select a node and press Ctrl+1</span>
            </div>
          )
        ) : (
          /* AI chat */
          <div className="chat-container">
            {didContextSwitch && (
              <div className="chat-banner">
                <span>
                  Context: <strong>{chatContextNode.label}</strong> → <strong>{selected.label}</strong>
                </span>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    onClick={() => setChatContextNode(selected)}
                    style={{
                      background: 'transparent',
                      border: '1px solid var(--warning)',
                      color: 'var(--warning)',
                      padding: '2px 10px',
                      borderRadius: 3,
                      fontSize: 11,
                      cursor: 'pointer',
                      fontFamily: 'var(--font-mono)'
                    }}
                  >
                    Continue
                  </button>
                  <button
                    onClick={() => {
                      setChatMessages([]);
                      setChatContextNode(selected);
                    }}
                    style={{
                      background: 'var(--warning)',
                      border: 'none',
                      color: 'var(--bg-primary)',
                      padding: '2px 10px',
                      borderRadius: 3,
                      fontSize: 11,
                      cursor: 'pointer',
                      fontFamily: 'var(--font-mono)',
                      fontWeight: 600
                    }}
                  >
                    Start Fresh
                  </button>
                </div>
              </div>
            )}

            <div className="chat-messages">
              {chatMessages.length === 0 ? (
                <div style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  height: '100%',
                  gap: 8,
                  color: 'var(--text-tertiary)',
                  fontSize: 13
                }}>
                  <span style={{ fontSize: 22 }}>✦</span>
                  <span>
                    {selected
                      ? `Ask about ${selected.type} '${selected.label}'`
                      : 'Ask about this repository'}
                  </span>
                  {selected && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, justifyContent: 'center', marginTop: 8 }}>
                      {['Explain this', 'What calls this?', 'Any bugs?', 'How does this fit in?'].map(q => (
                        <button
                          key={q}
                          className="chat-suggestion-btn"
                          onClick={() => sendChatMessage(q)}
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                chatMessages.map((msg, i) => (
                  <ChatMessage
                    key={i} message={msg} onSelectNode={onSelectNode}
                    isLast={i === chatMessages.length - 1}
                    isWriting={chatLoading && i === chatMessages.length - 1}
                    onRegenerate={onRegenerate} onToggleDetail={onToggleDetail}
                  />
                ))
              )}

              {chatLoading && (
                <div className="chat-message assistant">
                  <div className="chat-bubble" style={{ opacity: 0.6 }}>
                    <span style={{ animation: 'pulse 1.2s ease-in-out infinite' }}>
                      Thinking...
                    </span>
                  </div>
                </div>
              )}
              {ollamaNotice && (
                <OllamaNotice status={ollamaNotice.status} onStart={onStartOllama} onDismiss={onDismissOllamaNotice} />
              )}
              <div ref={chatEndRef} />
            </div>

            <div className="chat-input-row">
              <textarea
                ref={textareaRef}
                className="chat-textarea"
                rows={1}
                placeholder={
                  selected
                    ? `Ask about ${selected.label}...`
                    : 'Ask about the repository...'
                }
                value={chatInput}
                onChange={e => {
                  setChatInput(e.target.value);
                  autoResize();
                }}
                onPaste={handlePaste}
                onKeyDown={e => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    if (!chatLoading && chatInput.trim()) {
                      sendChatMessage(chatInput);
                    }
                  }
                }}
                disabled={chatLoading}
              />
              <button
                className="chat-send-btn"
                style={{
                  background: chatLoading || !chatInput.trim()
                    ? 'var(--bg-tertiary)'
                    : 'var(--accent-primary)',
                  color: chatLoading || !chatInput.trim()
                    ? 'var(--text-tertiary)'
                    : 'var(--bg-primary)',
                  cursor: chatLoading || !chatInput.trim() ? 'default' : 'pointer',
                }}
                onClick={() => sendChatMessage(chatInput)}
                disabled={chatLoading || !chatInput.trim()}
              >
                ↑
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
