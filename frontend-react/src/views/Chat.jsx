import React from 'react';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import { api } from '../api';
import Icon from '../components/Icon.jsx';
import { Modal } from '../components/Primitives.jsx';
import { BarChart, LineChart, DoughnutChart, barDataset, lineDataset, PALETTE } from '../components/Charts.jsx';

const STORAGE_KEY = 'inventraai.chat.conversations.v1';
const HINTS = [
  'Which products are low on stock?',
  'Forecast demand for SKU-0001',
  'Chart daily sales for the last 30 days',
  'What should I reorder first?',
];

const uid = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

function readStored() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function Markdown({ text }) {
  const html = React.useMemo(() => {
    try {
      return DOMPurify.sanitize(marked.parse(text || '', { async: false, gfm: true, breaks: true }));
    } catch {
      return '';
    }
  }, [text]);
  return <div className="chat-markdown" dangerouslySetInnerHTML={{ __html: html }} />;
}

function AgentChart({ spec }) {
  const type = spec.chart_type;
  const labels = spec.labels || [];
  const values = spec.values || [];
  if (!labels.length) return null;

  if (type === 'pie') {
    return (
      <div className="chat-chart">
        <div className="chat-chart-title">{spec.title || 'Chart'}</div>
        <DoughnutChart height="chart-sm" labels={labels} values={values} />
      </div>
    );
  }
  if (type === 'line') {
    return (
      <div className="chat-chart">
        <div className="chat-chart-title">{spec.title || 'Chart'}</div>
        <LineChart height="chart-sm" labels={labels} datasets={[lineDataset(spec.value_label || 'Value', values)]} />
      </div>
    );
  }
  return (
    <div className="chat-chart">
      <div className="chat-chart-title">{spec.title || 'Chart'}</div>
      <BarChart height="chart-sm" labels={labels} datasets={[barDataset(spec.value_label || 'Value', values)]} />
    </div>
  );
}

function Message({ message }) {
  const isUser = message.role === 'user';
  return (
    <div className={`chat-row ${isUser ? 'user' : ''}`}>
      <div className="chat-avatar">{isUser ? 'You' : 'AI'}</div>
      <div className={`chat-bubble ${message.error ? 'error' : ''}`}>
        <span className="chat-author">{isUser ? 'You' : 'Arzo · Inventory agent'}</span>
        {isUser ? message.text : <Markdown text={message.text} />}

        {!isUser && message.tools?.length > 0 && (
          <div className="chat-tools">
            <span className="chat-tools-label">Tools</span>
            {message.tools.map((tool, i) => <span className="chat-tool" key={`${tool}-${i}`}>{tool}</span>)}
          </div>
        )}
        {!isUser && message.charts?.map((spec, i) => <AgentChart key={i} spec={spec} />)}
        {!isUser && (message.latency_ms != null || message.steps != null) && !message.error && (
          <div className="cell-sub" style={{ marginTop: 8 }}>
            {message.steps != null && `${message.steps} step${message.steps === 1 ? '' : 's'}`}
            {message.steps != null && message.latency_ms != null && ' · '}
            {message.latency_ms != null && `${Math.round(message.latency_ms)} ms`}
            {message.model && ` · ${message.model}`}
          </div>
        )}
      </div>
    </div>
  );
}

export default function Chat({ mode }) {
  const [conversations, setConversations] = React.useState(readStored);
  const [activeId, setActiveId] = React.useState(() => readStored()[0]?.id || null);
  const [draft, setDraft] = React.useState('');
  const [sending, setSending] = React.useState(false);
  const [progress, setProgress] = React.useState([]);
  const [pendingDelete, setPendingDelete] = React.useState(null);
  const scrollRef = React.useRef(null);
  const abortRef = React.useRef(null);

  React.useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
  }, [conversations]);

  React.useEffect(() => () => abortRef.current?.abort(), []);

  const active = conversations.find((c) => c.id === activeId) || null;

  React.useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [active?.messages?.length, sending, activeId]);

  const newChat = () => {
    const conv = { id: uid(), title: 'New conversation', createdAt: new Date().toISOString(), messages: [] };
    setConversations((prev) => [conv, ...prev]);
    setActiveId(conv.id);
    setDraft('');
  };

  const selectChat = (id) => {
    setActiveId(id);
    setDraft('');
  };

  const removeChat = (id) => {
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) setActiveId(null);
    setPendingDelete(null);
  };

  const updateActive = (updater) =>
    setConversations((prev) => prev.map((c) => (c.id === activeId ? updater(c) : c)));

  const send = async (override) => {
    const text = (override ?? draft).trim();
    if (!text || sending) return;

    let convId = activeId;
    let history = [];
    if (!convId) {
      const conv = { id: uid(), title: text.slice(0, 48), createdAt: new Date().toISOString(), messages: [] };
      convId = conv.id;
      setConversations((prev) => [conv, ...prev]);
      setActiveId(convId);
    } else {
      const conv = conversations.find((c) => c.id === convId);
      history = (conv?.messages || [])
        .filter((m) => m.text && !m.error)
        .map((m) => ({ role: m.role === 'user' ? 'user' : 'agent', text: m.text }));
    }

    const userMessage = { id: uid(), role: 'user', text, at: new Date().toISOString() };
    setConversations((prev) => prev.map((c) => (c.id === convId
      ? {
          ...c,
          title: c.messages.length === 0 ? text.slice(0, 48) : c.title,
          messages: [...c.messages, userMessage],
        }
      : c)));
    setDraft('');
    setSending(true);

    const controller = new AbortController();
    abortRef.current = controller;
    setProgress([]);
    try {
      let result = null;
      let streamError = null;
      const onEvent = (ev) => {
        if (ev.event === 'tool_call' && ev.tools?.length) {
          setProgress((prev) => [...prev, `Calling ${ev.tools.join(', ')}…`]);
        } else if (ev.event === 'tool_result') {
          setProgress((prev) => [...prev, `✓ ${ev.tool || 'tool'}`]);
        } else if (ev.event === 'result') {
          result = ev;
        } else if (ev.event === 'error') {
          streamError = new Error(ev.detail || 'Agent error');
        }
      };
      try {
        await api.chatStream({ message: text, history: history.slice(-40), signal: controller.signal, onEvent });
      } catch (err) {
        if (err.name === 'AbortError') throw err;
        // Older backend or a proxy that buffers SSE: fall back to one-shot chat.
        result = await api.chat(text, history.slice(-40), controller.signal);
      }
      if (streamError) throw streamError;
      if (!result) throw new Error('The agent returned no answer.');
      setConversations((prev) => prev.map((c) => (c.id === convId
        ? {
            ...c,
            messages: [...c.messages, {
              id: uid(),
              role: 'agent',
              text: result.answer || '(no answer)',
              tools: result.tools || [],
              charts: result.charts || [],
              steps: result.steps,
              latency_ms: result.latency_ms,
              model: result.model,
              at: new Date().toISOString(),
            }],
          }
        : c)));
    } catch (err) {
      const detail = mode === 'snapshot'
        ? 'The chat requires the FastAPI backend. Start uvicorn (see RUN.md) and reload to use Arzo.'
        : err.message;
      setConversations((prev) => prev.map((c) => (c.id === convId
        ? {
            ...c,
            messages: [...c.messages, {
              id: uid(), role: 'agent', text: detail, error: true, at: new Date().toISOString(),
            }],
          }
        : c)));
    } finally {
      setSending(false);
      setProgress([]);
      abortRef.current = null;
    }
  };

  return (
    <div className="view chat-view">
      <div className="chat-shell">
        <aside className="chat-history">
          <div className="chat-history-head">
            <div className="chat-history-title">Conversations</div>
            <button className="btn primary chat-new" onClick={newChat}>
              <Icon name="plus" /> New conversation
            </button>
          </div>
          <div className="chat-history-list">
            {conversations.length === 0 && (
              <div className="chat-history-empty">No conversations yet. Start one above.</div>
            )}
            {conversations.map((c) => (
              <div key={c.id} className={`chat-conv ${c.id === activeId ? 'active' : ''}`}>
                <button
                  type="button"
                  className="chat-conv-select"
                  onClick={() => selectChat(c.id)}
                  aria-current={c.id === activeId ? 'true' : undefined}
                >
                  <span className="chat-conv-title">{c.title}</span>
                  <span className="chat-conv-meta">
                    {c.messages.length} message{c.messages.length === 1 ? '' : 's'}
                    {c.createdAt ? ` · ${new Date(c.createdAt).toLocaleDateString()}` : ''}
                  </span>
                </button>
                <button
                  type="button"
                  className="chat-conv-delete"
                  onClick={() => setPendingDelete(c)}
                  aria-label={`Delete ${c.title}`}
                >
                  <Icon name="trash" />
                </button>
              </div>
            ))}
          </div>
        </aside>

        <div className="chat-main">
          <div className="chat-scroll" ref={scrollRef}>
            {!active || active.messages.length === 0 ? (
              <div className="chat-empty">
                <h2>Ask Arzo about your inventory</h2>
                <p>Questions are answered with real SQLite data through validated tools — stock, sales, forecasts, and reorder logic.</p>
                <div className="chat-hints" style={{ justifyContent: 'center', marginTop: 20 }}>
                  {HINTS.map((h) => (
                    <button key={h} className="chat-hint" onClick={() => send(h)} disabled={sending}>{h}</button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="chat-thread">
                {active.messages.map((m) => <Message key={m.id} message={m} />)}
                {sending && (
                  <div className="chat-row">
                    <div className="chat-avatar">AI</div>
                    <div className="chat-bubble">
                      <span className="chat-author">Arzo · Inventory agent</span>
                      {progress.length > 0 ? (
                        <div style={{ marginTop: 6 }}>
                          {progress.map((line, i) => (
                            <div className="cell-sub" key={i}>{line}</div>
                          ))}
                        </div>
                      ) : (
                        <span className="chat-typing"><span /><span /><span /></span>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="chat-composer">
            <div className="chat-composer-inner">
              {active?.messages?.length > 0 && (
                <div className="chat-hints">
                  {HINTS.slice(0, 3).map((h) => (
                    <button key={h} className="chat-hint" onClick={() => send(h)} disabled={sending}>{h}</button>
                  ))}
                </div>
              )}
              <div className="composer-row">
                <textarea
                  className="composer-input"
                  rows={1}
                  placeholder="Ask about stock, sales, forecasts, or reorders…"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      send();
                    }
                  }}
                  aria-label="Message Arzo"
                />
                <button
                  className="chat-send"
                  onClick={() => send()}
                  disabled={!draft.trim() || sending}
                  aria-label="Send message"
                >
                  <Icon name="send" />
                </button>
              </div>
              <div className="composer-foot">Enter to send · Shift + Enter for a new line · conversations are saved in this browser</div>
            </div>
          </div>
        </div>
      </div>

      {pendingDelete && (
        <Modal
          title="Delete conversation?"
          narrow
          onClose={() => setPendingDelete(null)}
          footer={
            <>
              <button className="btn sm ghost" onClick={() => setPendingDelete(null)}>Cancel</button>
              <button className="btn sm danger" onClick={() => removeChat(pendingDelete.id)}>Delete</button>
            </>
          }
        >
          <p className="confirm-text">
            “{pendingDelete.title}” and all of its messages will be removed from this browser.
          </p>
        </Modal>
      )}
    </div>
  );
}
