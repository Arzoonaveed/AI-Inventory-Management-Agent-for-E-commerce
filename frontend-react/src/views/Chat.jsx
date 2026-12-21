import React from 'react';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import { api, exportUrl } from '../api';
import Icon from '../components/Icon.jsx';
import { Modal } from '../components/Primitives.jsx';
import { Alert, AlertAction, Segmented } from '../components/UI.jsx';
import { BarChart, LineChart, DoughnutChart, barDataset, lineDataset } from '../components/Charts.jsx';

const STORAGE_KEY = 'inventraai.chat.conversations.v1';
const HINTS = [
  { text: 'Which products are low on stock?', icon: 'lowstock' },
  { text: 'Forecast demand for SKU-0001', icon: 'sales' },
  { text: 'Chart daily sales for the last 30 days', icon: 'benchmark' },
  { text: 'What should I reorder first?', icon: 'reorder' },
];

const uid = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
const newRequestId = () => (globalThis.crypto?.randomUUID ? globalThis.crypto.randomUUID() : uid());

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

function timeOf(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function Message({ message, onRetry }) {
  const isUser = message.role === 'user';
  const [copied, setCopied] = React.useState(false);
  const isError = Boolean(message.error) || ['error', 'stopped', 'timeout'].includes(message.status);
  const errorTitle = message.status === 'stopped'
    ? 'Response interrupted'
    : message.status === 'timeout'
      ? 'Request timed out'
      : 'Request could not be completed';

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message.text || '');
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    } catch {
      setCopied(false);
    }
  };

  const tokens = message.usage?.total_tokens ?? message.tokens_total;
  const tokenSource = message.token_source || (tokens != null ? 'actual' : '');

  return (
    <div className={`chat-row ${isUser ? 'user' : 'agent'}`}>
      <div className="chat-avatar">{isUser ? 'A' : <Icon name="products" size={15} />}</div>
      <div className={`chat-bubble ${isError ? 'has-alert' : ''}`}>
        <div className="chat-bubble-head">
          <span className="chat-author">{isUser ? 'Arzoo' : 'Arzo · Inventory assistant'}</span>
          {!isUser && message.model && <span className="chat-model-pill">{message.model}</span>}
          <span className="chat-time">{timeOf(message.at)}</span>
          {!isUser && message.text && !isError && (
            <button type="button" className="chat-copy" onClick={copy} title="Copy answer" aria-label="Copy answer">
              <Icon name={copied ? 'check' : 'copy'} size={12} />
              {copied ? 'Copied' : 'Copy'}
            </button>
          )}
        </div>

        {isError ? (
          <Alert
            variant={message.status === 'stopped' ? 'warning' : 'critical'}
            compact
            title={errorTitle}
            description={message.error || message.text}
            action={onRetry ? <AlertAction onClick={onRetry}>Retry</AlertAction> : null}
          />
        ) : isUser ? (
          <div className="chat-user-text">{message.text}</div>
        ) : (
          <Markdown text={message.text} />
        )}

        {!isUser && !isError && message.tools?.length > 0 && (
          <div className="chat-tools">
            <span className="chat-tools-label">Tools used</span>
            {message.tools.map((tool, i) => <span className="chat-tool" key={`${tool}-${i}`}>{tool}</span>)}
          </div>
        )}
        {!isUser && !isError && message.charts?.map((spec, i) => <AgentChart key={i} spec={spec} />)}
        {!isUser && !isError && (
          <div className="chat-meta-line">
            {message.provider && <span>{message.provider}</span>}
            {message.steps != null && <span>{message.steps} step{message.steps === 1 ? '' : 's'}</span>}
            {message.latency_ms != null && <span>{Math.round(message.latency_ms)} ms</span>}
            {tokens != null && <span>{tokens} tokens{tokenSource === 'missing' ? ' (n/a)' : ''}</span>}
          </div>
        )}
      </div>
    </div>
  );
}

const COMPARE_STATUS_LABEL = {
  queued: 'Queued',
  running: 'Running',
  done: 'Completed',
  failed: 'Failed',
  timeout: 'Timed out',
  stopped: 'Stopped',
};

function Pending({ pending }) {
  const startedAt = pending?.startedAt;
  const [elapsed, setElapsed] = React.useState(0);

  React.useEffect(() => {
    if (!startedAt) {
      setElapsed(0);
      return undefined;
    }
    const tick = () => setElapsed(Math.max(0, Math.round((Date.now() - startedAt) / 1000)));
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [startedAt]);

  if (!pending) return null;
  const last = pending.progress?.[pending.progress.length - 1] || '';
  const stage = pending.compare
    ? 'Comparing selected models'
    : last.startsWith('Calling')
      ? 'Running inventory tools'
      : last.startsWith('Completed')
        ? 'Preparing response'
        : 'Processing request';
  const detail = last || (pending.compare
    ? `Running ${pending.models.length} model${pending.models.length === 1 ? '' : 's'} ${pending.execution}…`
    : 'Waiting for the model to respond…');

  return (
    <div className="chat-row agent">
      <div className="chat-avatar"><Icon name="products" size={15} /></div>
      <div className="chat-bubble working-bubble">
        <div className="chat-bubble-head">
          <span className="chat-author">Arzo · Inventory assistant</span>
          {pending.model && <span className="chat-model-pill">{pending.model}</span>}
        </div>
        <Alert
          variant="processing"
          compact
          title={(
            <span className="working-title">
              {stage}
              <span className="working-dots" aria-hidden="true"><i /><i /><i /></span>
            </span>
          )}
          description={`${elapsed}s elapsed · ${detail}`}
        >
          {!pending.compare && pending.progress?.length > 1 && (
            <div className="chat-progress">
              {pending.progress.slice(0, -1).map((line, i) => (
                <div className="chat-progress-line" key={i}>
                  <span className="chat-progress-dot" />
                  {line}
                </div>
              ))}
            </div>
          )}
          {pending.compare && (
            <div className="compare-progress-list">
              {pending.models.map((raw) => {
                const item = typeof raw === 'string' ? { model: raw, status: 'queued' } : raw;
                return (
                  <div className={`compare-progress-item ${item.status}`} key={item.model}>
                    <span className={`compare-progress-icon ${item.status}`}>
                      {item.status === 'done'
                        ? <Icon name="check" size={11} />
                        : item.status === 'failed'
                          ? <Icon name="alert" size={11} />
                          : item.status === 'stopped'
                            ? <Icon name="close" size={11} />
                            : <span className="compare-progress-dot" />}
                    </span>
                    <span className="mono">{item.model}</span>
                    <span className="compare-progress-state">{COMPARE_STATUS_LABEL[item.status] || item.status}</span>
                  </div>
                );
              })}
            </div>
          )}
        </Alert>
      </div>
    </div>
  );
}

function CompareSummary({ group }) {
  const fastest = group.latencies.length
    ? group.latencies.reduce((best, item) => (item.latency < best.latency ? item : best))
    : null;
  return (
    <div className="compare-summary">
      <span className="compare-summary-title">Comparison summary</span>
      <span>{group.models.length} models</span>
      <span className="ok">{group.ok} succeeded</span>
      {group.failed > 0 && <span className="danger">{group.failed} failed</span>}
      {fastest && <span>Fastest: <strong>{fastest.model}</strong> · {Math.round(fastest.latency)} ms</span>}
    </div>
  );
}

function serverConversationToLocal(conversation) {
  return {
    id: conversation.conversation_id,
    title: conversation.title,
    createdAt: conversation.created_at,
    updatedAt: conversation.updated_at,
    messages: (conversation.messages || []).map((m) => ({
      id: `server-${m.message_id}`,
      requestId: m.request_id,
      role: m.role === 'assistant' ? 'agent' : 'user',
      text: m.content,
      model: m.model || '',
      provider: m.provider || '',
      tools: m.tools || [],
      charts: m.charts || [],
      steps: m.steps,
      latency_ms: m.latency_ms,
      usage: {
        total_tokens: m.tokens_total,
        input_tokens: m.tokens_in,
        output_tokens: m.tokens_out,
      },
      tokens_total: m.tokens_total,
      token_source: m.token_source,
      status: m.status,
      error: m.error || '',
      at: m.created_at,
    })),
  };
}

export default function Chat({ mode }) {
  const [conversations, setConversations] = React.useState(readStored);
  const [activeId, setActiveId] = React.useState(() => readStored()[0]?.id || null);
  const [draft, setDraft] = React.useState('');
  const [sending, setSending] = React.useState(false);
  const [pending, setPending] = React.useState(null);
  const [pendingDelete, setPendingDelete] = React.useState(null);
  const [historySearch, setHistorySearch] = React.useState('');
  const [historyOpen, setHistoryOpen] = React.useState(false);
  const [historyCollapsed, setHistoryCollapsed] = React.useState(false);
  const [historySource, setHistorySource] = React.useState('local');
  const [historyError, setHistoryError] = React.useState('');
  const [modelsState, setModelsState] = React.useState({ loading: true, error: '', models: [] });
  const [selectedModel, setSelectedModel] = React.useState('');
  const [compareMode, setCompareMode] = React.useState(false);
  const [compareModels, setCompareModels] = React.useState([]);
  const [execution, setExecution] = React.useState('sequential');
  const [modelCheck, setModelCheck] = React.useState({ state: 'idle', label: '', detail: '', eligibility: '' });
  const [compareChecks, setCompareChecks] = React.useState({});
  const [exportState, setExportState] = React.useState({ busy: '', error: '', ok: '' });
  const scrollRef = React.useRef(null);
  const abortRef = React.useRef(null);
  const inputRef = React.useRef(null);

  React.useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
  }, [conversations]);

  React.useEffect(() => () => abortRef.current?.abort(), []);

  React.useEffect(() => {
    let cancelled = false;
    api.modelRegistry()
      .then((registry) => {
        if (cancelled) return;
        setModelsState({ loading: false, error: '', models: registry.models || [] });
        setSelectedModel((prev) => prev || registry.default?.model_name || registry.models?.[0]?.model_name || '');
        setCompareModels((prev) => (prev.length ? prev : (registry.models || []).slice(0, 2).map((m) => m.model_name)));
      })
      .catch((err) => {
        if (!cancelled) setModelsState({ loading: false, error: err.message, models: [] });
      });
    return () => { cancelled = true; };
  }, []);

  React.useEffect(() => {
    let cancelled = false;
    api.chatHistory(true, 50)
      .then((result) => {
        if (cancelled) return;
        const mapped = (result.conversations || []).map(serverConversationToLocal);
        if (mapped.length) {
          setConversations(mapped);
          setHistorySource('server');
          setActiveId((prev) => (prev && mapped.some((c) => c.id === prev) ? prev : mapped[0].id));
        }
      })
      .catch((err) => {
        if (!cancelled) setHistoryError(`Server history unavailable: ${err.message}`);
      });
    return () => { cancelled = true; };
  }, []);

  React.useEffect(() => {
    if (!selectedModel) return undefined;
    let cancelled = false;
    setModelCheck({ state: 'checking', label: 'Checking availability…', detail: '', eligibility: '' });
    api.verifyModel(selectedModel)
      .then((result) => {
        if (cancelled) return;
        setModelCheck({
          state: result.available ? 'ok' : result.reachable ? 'warn' : 'danger',
          label: result.available ? 'Available' : result.reachable ? 'Not installed' : 'Unreachable',
          detail: result.error || result.provider,
          eligibility: result.academic_eligibility,
        });
      })
      .catch((err) => {
        if (!cancelled) setModelCheck({ state: 'danger', label: 'Check failed', detail: err.message, eligibility: '' });
      });
    return () => { cancelled = true; };
  }, [selectedModel]);

  const compareKey = compareModels.join('|');

  React.useEffect(() => {
    if (!compareMode || !compareModels.length) return undefined;
    let cancelled = false;
    compareModels.forEach((model) => {
      setCompareChecks((prev) => ({ ...prev, [model]: { state: 'checking', label: 'Checking availability…' } }));
      api.verifyModel(model)
        .then((result) => {
          if (cancelled) return;
          setCompareChecks((prev) => ({
            ...prev,
            [model]: {
              state: result.available ? 'ok' : result.reachable ? 'warn' : 'danger',
              label: result.available ? 'Available' : result.reachable ? 'Not installed' : 'Unreachable',
            },
          }));
        })
        .catch((err) => {
          if (!cancelled) setCompareChecks((prev) => ({ ...prev, [model]: { state: 'danger', label: err.message } }));
        });
    });
    return () => { cancelled = true; };
  }, [compareMode, compareKey]);

  const active = conversations.find((c) => c.id === activeId) || null;
  const lastUserText = [...(active?.messages || [])].reverse().find((m) => m.role === 'user')?.text || '';
  const compareSummaries = React.useMemo(() => {
    const groups = new Map();
    (active?.messages || []).forEach((message, index) => {
      if (message.role !== 'agent' || !message.requestId) return;
      const group = groups.get(message.requestId) || {
        requestId: message.requestId,
        models: [],
        lastIndex: index,
        ok: 0,
        failed: 0,
        latencies: [],
      };
      group.models.push(message.model || 'model');
      group.lastIndex = index;
      if (message.error || ['error', 'stopped', 'timeout'].includes(message.status)) group.failed += 1;
      else group.ok += 1;
      if (message.latency_ms != null) group.latencies.push({ model: message.model, latency: message.latency_ms });
      groups.set(message.requestId, group);
    });
    return new Map([...groups.values()].filter((g) => g.models.length > 1).map((g) => [g.lastIndex, g]));
  }, [active]);
  const selectedMeta = modelsState.models.find((m) => m.model_name === selectedModel) || null;
  const selectedCompareMeta = compareModels
    .map((name) => modelsState.models.find((m) => m.model_name === name))
    .filter(Boolean);
  const anyLocalCompare = selectedCompareMeta.some((m) => m.is_local);

  React.useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [active?.messages?.length, sending, activeId]);

  const filteredConversations = React.useMemo(() => {
    const q = historySearch.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((c) => String(c.title || '').toLowerCase().includes(q));
  }, [conversations, historySearch]);

  const newChat = () => {
    const conv = { id: uid(), title: 'New conversation', createdAt: new Date().toISOString(), messages: [] };
    setConversations((prev) => [conv, ...prev]);
    setActiveId(conv.id);
    setDraft('');
    setHistoryOpen(false);
    setTimeout(() => inputRef.current?.focus(), 0);
  };

  const selectChat = (id) => {
    setActiveId(id);
    setDraft('');
    setHistoryOpen(false);
  };

  const removeChat = async (id) => {
    setPendingDelete(null);
    try {
      await api.deleteChatConversation(id);
    } catch {
      // Local removal still works when the backend is offline.
    }
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) setActiveId(null);
  };

  const appendMessage = (conversationId, message) => {
    setConversations((prev) => prev.map((c) => (c.id === conversationId
      ? { ...c, messages: [...c.messages, message] }
      : c)));
  };

  const startConversation = (text, userMessage) => {
    if (activeId) {
      setConversations((prev) => prev.map((c) => (c.id === activeId
        ? {
            ...c,
            title: c.messages.length === 0 ? text.slice(0, 48) : c.title,
            messages: [...c.messages, userMessage],
          }
        : c)));
      return activeId;
    }
    const id = uid();
    setConversations((prev) => [
      { id, title: text.slice(0, 48), createdAt: new Date().toISOString(), messages: [userMessage] },
      ...prev,
    ]);
    setActiveId(id);
    return id;
  };

  const historyForRequest = () => (active?.messages || [])
    .filter((m) => m.text && !m.error && m.role !== 'pending')
    .map((m) => ({ role: m.role === 'user' ? 'user' : 'agent', text: m.text }))
    .slice(-40);

  const sendSingle = async (text) => {
    const id = startConversation(text, {
      id: `u-${newRequestId()}`, role: 'user', text, at: new Date().toISOString(),
    });
    const requestId = newRequestId();
    const history = historyForRequest();
    const model = selectedModel || undefined;
    setDraft('');
    setSending(true);
    setPending({ requestId, model, progress: [], startedAt: Date.now() });

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      let result = null;
      let streamError = null;
      const onEvent = (ev) => {
        if (ev.event === 'tool_call' && ev.tools?.length) {
          setPending((prev) => prev && ({ ...prev, progress: [...(prev.progress || []), `Calling ${ev.tools.join(', ')}…`] }));
        } else if (ev.event === 'tool_result') {
          setPending((prev) => prev && ({ ...prev, progress: [...(prev.progress || []), `Completed ${ev.tool || 'tool'}`] }));
        } else if (ev.event === 'result') {
          result = ev;
        } else if (ev.event === 'error') {
          streamError = new Error(ev.detail || 'Agent error');
        }
      };
      try {
        await api.chatStream({
          message: text, history, model, conversation_id: id, request_id: requestId,
          signal: controller.signal, onEvent,
        });
      } catch (err) {
        if (err.name === 'AbortError') throw err;
        // Never double the wait by retrying a timed-out stream as a one-shot call.
        if (/timed out/i.test(err.message || '')) throw err;
        // Older backend or a proxy that buffers SSE: fall back to one-shot chat.
        result = await api.chat({ message: text, history, model, conversation_id: id, request_id: requestId }, controller.signal);
      }
      if (streamError) throw streamError;
      if (!result) throw new Error('The agent returned no answer.');
      appendMessage(id, {
        id: `a-${requestId}`,
        requestId,
        role: 'agent',
        text: result.answer || '(no answer)',
        tools: result.tools || [],
        charts: result.charts || [],
        steps: result.steps,
        latency_ms: result.latency_ms,
        model: result.model || model || selectedMeta?.model_name || 'active model',
        provider: result.provider || selectedMeta?.provider || '',
        usage: result.usage || {},
        at: new Date().toISOString(),
      });
    } catch (err) {
      if (err.name === 'AbortError') {
        appendMessage(id, {
          id: `a-${requestId}`, requestId, role: 'agent', text: 'Generation stopped.',
          status: 'stopped', error: 'Generation stopped.', at: new Date().toISOString(),
        });
      } else {
        const detail = mode === 'snapshot'
          ? 'The chat requires the FastAPI backend. Start uvicorn (see RUN.md) and reload to use Arzo.'
          : err.message;
        appendMessage(id, {
          id: `a-${requestId}`, requestId, role: 'agent', text: detail,
          status: /timed out/i.test(detail) ? 'timeout' : 'error',
          error: detail, at: new Date().toISOString(),
        });
      }
    } finally {
      setSending(false);
      setPending(null);
      abortRef.current = null;
    }
  };

  const sendCompare = async (text) => {
    if (!compareModels.length) return;
    const id = startConversation(text, {
      id: `u-${newRequestId()}`, role: 'user', text, at: new Date().toISOString(),
    });
    const requestId = newRequestId();
    const history = historyForRequest();
    const selected = [...compareModels];
    const controller = new AbortController();
    abortRef.current = controller;
    setDraft('');
    setSending(true);
    setPending({
      requestId,
      compare: true,
      models: selected.map((model) => ({ model, status: 'queued' })),
      execution,
      progress: [],
      startedAt: Date.now(),
    });

    const setModelStatus = (model, status) => {
      setPending((prev) => prev && ({
        ...prev,
        models: prev.models.map((item) => (item.model === model ? { ...item, status } : item)),
      }));
    };

    const runOne = async (model) => {
      if (controller.signal.aborted) return;
      setModelStatus(model, 'running');
      try {
        const result = await api.chat({
          message: text,
          history,
          model,
          conversation_id: id,
          request_id: requestId,
        }, controller.signal);
        appendMessage(id, {
          id: `a-${requestId}-${model}`,
          requestId,
          role: 'agent',
          text: result.answer || '(no answer)',
          tools: result.tools || [],
          charts: result.charts || [],
          steps: result.steps,
          latency_ms: result.latency_ms,
          model: result.model || model,
          provider: result.provider || '',
          usage: result.usage || {},
          at: new Date().toISOString(),
        });
        setModelStatus(model, 'done');
      } catch (err) {
        if (err.name === 'AbortError') {
          setModelStatus(model, 'stopped');
          appendMessage(id, {
            id: `a-${requestId}-${model}`,
            requestId,
            role: 'agent',
            text: 'Generation stopped.',
            status: 'stopped',
            error: 'Generation stopped.',
            model,
            at: new Date().toISOString(),
          });
          return;
        }
        const timedOut = /timed out/i.test(err.message || '');
        appendMessage(id, {
          id: `a-${requestId}-${model}`,
          requestId,
          role: 'agent',
          text: err.message,
          status: timedOut ? 'timeout' : 'error',
          error: err.message,
          model,
          at: new Date().toISOString(),
        });
        setModelStatus(model, timedOut ? 'timeout' : 'failed');
      }
    };

    try {
      if (execution === 'parallel') {
        await Promise.all(selected.map(runOne));
      } else {
        for (const model of selected) {
          if (controller.signal.aborted) break;
          await runOne(model);
        }
      }
    } finally {
      setSending(false);
      setPending(null);
      abortRef.current = null;
    }
  };

  const send = (override) => {
    const text = (override ?? draft).trim();
    if (!text || sending) return;
    if (compareMode && !compareModels.length) return;
    if (compareMode) sendCompare(text);
    else sendSingle(text);
  };

  const stop = () => abortRef.current?.abort();

  const toggleCompareModel = (model) => {
    setCompareModels((prev) => (prev.includes(model) ? prev.filter((m) => m !== model) : [...prev, model]));
  };

  const downloadExcel = async (conversationId) => {
    const key = conversationId || 'all';
    setExportState({ busy: key, error: '', ok: '' });
    try {
      const path = conversationId ? `/api/chat/export/${encodeURIComponent(conversationId)}` : '/api/chat/export';
      const response = await fetch(exportUrl(path));
      if (!response.ok) {
        let detail = `HTTP ${response.status}`;
        try {
          const payload = await response.json();
          if (payload?.detail) detail = payload.detail;
        } catch {
          // keep the status text
        }
        throw new Error(detail);
      }
      const blob = await response.blob();
      const filename = `InventraAI_chat_${conversationId || 'all'}.xlsx`;
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setExportState({ busy: '', error: '', ok: `Downloaded ${filename}` });
    } catch (err) {
      setExportState({ busy: '', error: err.message, ok: '' });
    }
  };

  const hasMessages = Boolean(active && active.messages.length);
  const canSend = Boolean(draft.trim()) && !sending && (!compareMode || compareModels.length > 0);
  const toggleHistory = () => {
    if (window.matchMedia('(max-width: 820px)').matches) setHistoryOpen((v) => !v);
    else setHistoryCollapsed((v) => !v);
  };

  return (
    <div className="view chat-view premium chat-workspace">
      <div className="chat-shell">
        <aside className={`chat-history ${historyOpen ? 'mobile-open' : ''} ${historyCollapsed ? 'collapsed' : ''}`}>
          <div className="chat-history-head">
            <div className="chat-history-brand">
              <span className="chat-history-mark"><Icon name="products" size={16} /></span>
              <div>
                <div className="chat-history-name">Arzo</div>
                <div className="chat-history-role">Inventory assistant</div>
              </div>
              <span className={`chat-history-source ${historySource}`}>{historySource === 'server' ? 'Saved' : 'Local'}</span>
            </div>
            <button className="btn primary chat-new" onClick={newChat}>
              <Icon name="plus" /> New conversation
            </button>
            {conversations.length > 0 && (
              <div className="chat-history-search">
                <Icon name="search" size={14} />
                <input
                  value={historySearch}
                  onChange={(e) => setHistorySearch(e.target.value)}
                  placeholder="Search conversations…"
                  aria-label="Search conversations"
                />
              </div>
            )}
          </div>
          <div className="chat-history-list">
            {conversations.length === 0 && (
              <div className="chat-history-empty">No conversations yet. Start one above.</div>
            )}
            {conversations.length > 0 && filteredConversations.length === 0 && (
              <div className="chat-history-empty">No conversation matches “{historySearch}”.</div>
            )}
            {filteredConversations.map((c) => (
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
          <div className="chat-history-foot">
            <span className="chat-history-avatar">A</span>
            <span>
              <strong>Arzoo</strong>
              <small>Owner · history saved in SQLite</small>
            </span>
          </div>
        </aside>

        <div className="chat-main">
          <header className="chat-topbar">
            <button
              type="button"
              className="icon-button chat-history-toggle"
              onClick={toggleHistory}
              aria-label="Toggle conversations"
              title="Toggle conversations"
            >
              <Icon name="menu" />
            </button>
            <div className="chat-topbar-copy">
              <strong>{active?.title || 'New conversation'}</strong>
              <span>
                {compareMode
                  ? `${compareModels.length} model${compareModels.length === 1 ? '' : 's'} selected · ${execution}`
                  : selectedModel
                    ? `${selectedModel} · ${selectedMeta?.provider || 'provider'}`
                    : 'No model selected'}
              </span>
            </div>
            <div className="chat-topbar-actions">
              <button
                className="btn sm"
                onClick={() => downloadExcel(activeId)}
                disabled={!activeId || Boolean(exportState.busy)}
              >
                <Icon name="download" /> {exportState.busy === activeId ? 'Exporting…' : 'Download Excel'}
              </button>
              <button
                className="btn sm ghost"
                onClick={() => downloadExcel(null)}
                disabled={Boolean(exportState.busy)}
                title="Export every saved conversation"
              >
                All history
              </button>
            </div>
          </header>

          {(exportState.error || exportState.ok) && (
            <div className="chat-export-notice">
              <Alert
                variant={exportState.error ? 'critical' : 'success'}
                compact
                title={exportState.error ? 'Excel export failed' : 'Excel export ready'}
                description={exportState.error || exportState.ok}
                dismissible
                onDismiss={() => setExportState({ busy: '', error: '', ok: '' })}
              />
            </div>
          )}
          {historyError && (
            <div className="chat-export-notice">
              <Alert variant="warning" compact title="History notice" description={historyError} />
            </div>
          )}

          <div className="chat-scroll" ref={scrollRef}>
            {!hasMessages ? (
              <div className="chat-empty">
                <span className="chat-empty-mark"><Icon name="products" size={26} /></span>
                <h2>Ask Arzo about your inventory</h2>
                <p>Questions are answered with real SQLite data through validated tools — stock, sales, forecasts, and reorder logic.</p>
                <div className="chat-suggestion-grid">
                  {HINTS.map((h) => (
                    <button key={h.text} className="chat-suggestion" onClick={() => send(h.text)} disabled={sending}>
                      <span className="chat-suggestion-icon"><Icon name={h.icon} size={15} /></span>
                      <span>{h.text}</span>
                      <Icon name="chevronRight" size={14} className="chat-suggestion-arrow" />
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="chat-thread">
                {active.messages.map((m, index) => (
                  <React.Fragment key={m.id}>
                    <Message
                      message={m}
                      onRetry={!sending && lastUserText ? () => send(lastUserText) : undefined}
                    />
                    {compareSummaries.get(index) && <CompareSummary group={compareSummaries.get(index)} />}
                  </React.Fragment>
                ))}
                <Pending pending={pending} />
              </div>
            )}
          </div>

          <div className="chat-composer">
            <div className="chat-composer-inner">
              {compareMode && (
                <div className="compare-panel">
                  <div className="compare-panel-head">
                    <div>
                      <strong>Compare models</strong>
                      <span>Same question, same tools, independent responses.</span>
                    </div>
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => setCompareMode(false)}
                      aria-label="Close compare mode"
                    >
                      <Icon name="close" />
                    </button>
                  </div>
                  <div className="compare-models">
                    {modelsState.models.map((m) => {
                      const check = compareChecks[m.model_name];
                      return (
                        <label className={`model-chip ${compareModels.includes(m.model_name) ? 'selected' : ''}`} key={m.model_name}>
                          <input
                            type="checkbox"
                            checked={compareModels.includes(m.model_name)}
                            onChange={() => toggleCompareModel(m.model_name)}
                          />
                          <span>{m.model_name}</span>
                          <small>{m.provider}</small>
                          {check && <span className={`model-chip-status ${check.state}`} title={check.label} />}
                        </label>
                      );
                    })}
                  </div>
                  <div className="compare-panel-foot">
                    <Segmented
                      label="Comparison execution"
                      value={execution}
                      onChange={setExecution}
                      options={[
                        { value: 'sequential', label: 'Sequential' },
                        { value: 'parallel', label: 'Parallel' },
                      ]}
                    />
                    <span className="muted">{compareModels.length} model{compareModels.length === 1 ? '' : 's'} selected</span>
                  </div>
                  {execution === 'parallel' && anyLocalCompare && (
                    <Alert
                      className="chat-compare-warning"
                      variant="warning"
                      compact
                      title="Parallel is not ideal for local models"
                      description="Local models share GPU and RAM. Use Sequential unless this machine has enough capacity."
                      action={<AlertAction onClick={() => setExecution('sequential')}>Use sequential</AlertAction>}
                    />
                  )}
                  {compareModels.some((m) => compareChecks[m]?.state === 'danger') && (
                    <Alert
                      className="chat-compare-warning"
                      variant="critical"
                      compact
                      title="Some selected models are unreachable"
                      description="Those responses will fail, but the remaining models still run. Start Ollama or check the provider URL/key."
                    />
                  )}
                </div>
              )}

              {modelsState.error && (
                <div className="chat-model-error">Model registry unavailable: {modelsState.error}</div>
              )}

              <div className="composer-row">
                <textarea
                  ref={inputRef}
                  className="composer-input"
                  rows={1}
                  placeholder={compareMode ? 'Ask the same question to every selected model…' : 'Ask about stock, sales, forecasts, or reorders…'}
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
                {sending ? (
                  <button className="chat-send stop" onClick={stop} aria-label="Stop generating">
                    <Icon name="stop" />
                  </button>
                ) : (
                  <button
                    className="chat-send"
                    onClick={() => send()}
                    disabled={!canSend}
                    aria-label="Send message"
                  >
                    <Icon name="send" />
                  </button>
                )}
              </div>

              <div className="composer-tools">
                {!compareMode && (
                  <>
                    <label className="model-select-field">
                      <Icon name="benchmark" size={14} />
                      <select
                        value={selectedModel}
                        onChange={(e) => setSelectedModel(e.target.value)}
                        disabled={modelsState.loading || !modelsState.models.length}
                        aria-label="Chat model"
                      >
                        {modelsState.loading && <option value="">Loading models…</option>}
                        {!modelsState.loading && !modelsState.models.length && <option value="">No models configured</option>}
                        {modelsState.models.map((m) => (
                          <option key={m.model_name} value={m.model_name}>
                            {m.model_name} · {m.provider}
                          </option>
                        ))}
                      </select>
                    </label>
                    {selectedMeta && (
                      <span className={`model-status ${modelCheck.state}`} title={modelCheck.detail}>
                        <span className="status-dot" />
                        {modelCheck.label || 'Configured'}
                      </span>
                    )}
                    <button
                      type="button"
                      className="btn sm ghost compare-toggle"
                      onClick={() => setCompareMode(true)}
                    >
                      <Icon name="benchmark" /> Compare models
                    </button>
                  </>
                )}
              </div>

              <div className="composer-foot">
                Enter to send · Shift + Enter for a new line · each response is saved to SQLite with its exact model identity
              </div>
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
            “{pendingDelete.title}” and all of its messages will be removed from this browser and the saved SQLite history.
          </p>
        </Modal>
      )}
    </div>
  );
}
