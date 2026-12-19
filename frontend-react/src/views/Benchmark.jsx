import React from 'react';
import { api, exportUrl, number } from '../api.js';
import { ViewHead, Panel, DataTable, Loading, ErrorState, StatCard, FooterNote } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';
import { BarChart, barDataset, PALETTE } from '../components/Charts.jsx';

const STATUS_TONE = { passed: 'ok', success: 'ok', failed: 'low', error: 'danger' };

export default function Benchmark() {
  const [config, setConfig] = React.useState(null);
  const [configError, setConfigError] = React.useState(null);
  const [suite, setSuite] = React.useState('v2');
  const [models, setModels] = React.useState([]);
  const [prompts, setPrompts] = React.useState([]);
  const [mode, setMode] = React.useState('baseline');
  const [repeats, setRepeats] = React.useState(1);
  const [jobId, setJobId] = React.useState(null);
  const [job, setJob] = React.useState(null);
  const [jobError, setJobError] = React.useState(null);
  const [starting, setStarting] = React.useState(false);
  const [latest, setLatest] = React.useState(null);
  const [showRows, setShowRows] = React.useState(false);

  React.useEffect(() => {
    let cancelled = false;
    Promise.all([api.benchmarkConfig(), api.benchmarkLatest()])
      .then(([cfg, last]) => {
        if (cancelled) return;
        setConfig(cfg);
        const defaultSuite = cfg.default_suite || 'v2';
        setSuite(defaultSuite);
        setModels(cfg.models || []);
        setPrompts(((cfg.suites || {})[defaultSuite]?.prompts || cfg.prompts || []).map((p) => p.id));
        setRepeats(cfg.repeats_default || 1);
        setLatest(last?.status === 'ok' ? last : null);
      })
      .catch((err) => !cancelled && setConfigError(err.message));
    return () => { cancelled = true; };
  }, []);

  React.useEffect(() => {
    if (!config) return;
    const active = (config.suites || {})[suite];
    setPrompts(((active?.prompts || [])).map((p) => p.id));
  }, [suite, config]);

  React.useEffect(() => {
    if (!jobId) return undefined;
    let active = true;
    let timer;
    const poll = async () => {
      try {
        const data = await api.benchmarkJob(jobId);
        if (!active) return;
        setJob(data);
        setJobError(null);
        if (data.status === 'done' || data.status === 'failed') {
          setLatest(data);
          return;
        }
      } catch (err) {
        if (active) setJobError(err.message);
        return;
      }
      timer = setTimeout(poll, 700);
    };
    poll();
    return () => { active = false; clearTimeout(timer); };
  }, [jobId]);

  const activeSuite = config?.suites?.[suite];
  const suitePrompts = activeSuite?.prompts || config?.prompts || [];
  const running = job && job.status !== 'done' && job.status !== 'failed';

  const start = async () => {
    if (!models.length || !prompts.length) return;
    setStarting(true);
    setJobError(null);
    setJob(null);
    try {
      const result = await api.benchmarkRun({
        models,
        prompt_ids: prompts,
        suite,
        mode,
        repeats,
      });
      setJobId(result.job_id);
    } catch (err) {
      setJobError(err.message);
    } finally {
      setStarting(false);
    }
  };

  const toggle = (setter) => (value) => setter((prev) =>
    prev.includes(value) ? prev.filter((v) => v !== value) : [...prev, value]);

  const toggleModels = toggle(setModels);
  const togglePrompts = toggle(setPrompts);

  const summaryRows = Object.entries(job?.summary || {}).map(([model, s]) => ({ model, ...s }));
  const traceEvents = job?.trace || [];
  const results = job?.results || [];

  return (
    <div className="view">
      <ViewHead
        title="Benchmarking"
        subtitle="Cost-efficiency comparison of Ollama Cloud models across frozen inventory cases, in Baseline and Optimized prompt modes."
        meta={config?.base_url ? `${config.provider || 'ollama'} · ${config.base_url}` : 'Configure models in .env → LLM_BENCHMARK_MODELS'}
      />

      {!config && !configError && <Loading label="Loading benchmark configuration…" />}
      {configError && <ErrorState message={configError} onRetry={() => window.location.reload()} />}

      {config && (
        <>
          <div className="grid stats">
            <StatCard label="Candidate models" value={models.length} hint={config.provider || 'Ollama Cloud'} />
            <StatCard label="Frozen cases" value={suitePrompts.length} hint={activeSuite?.name || suite} />
            <StatCard label="Selected cases" value={prompts.length} hint="Uncheck to skip" />
            <StatCard label="Default model" value={config.default_model || '—'} hint={config.modes?.join(' vs ') || ''} />
          </div>

          <Panel title="Run configuration" note="Frozen cases — compare only within the same suite">
            <div className="bench-config-grid">
              <div>
                <div className="field-label" style={{ marginBottom: 8 }}>Suite</div>
                <select className="select" value={suite} onChange={(e) => setSuite(e.target.value)} aria-label="Benchmark suite">
                  {Object.entries(config.suites || {}).map(([key, s]) => (
                    <option key={key} value={key}>{s.name || key} — {s.description || ''}</option>
                  ))}
                </select>
                <div className="field-label" style={{ margin: '20px 0 8px' }}>
                  Models <span className="subtle">({models.length} / {config.models?.length || 0})</span>
                </div>
                <div className="bench-check-list">
                  {(config.models || []).map((m) => (
                    <label className="checkbox" key={m}>
                      <input type="checkbox" checked={models.includes(m)} onChange={() => toggleModels(m)} />
                      <code>{m}</code>
                    </label>
                  ))}
                </div>
              </div>
              <div>
                <div className="field-label" style={{ marginBottom: 8 }}>
                  Prompts <span className="subtle">({prompts.length} / {suitePrompts.length})</span>
                </div>
                <div className="bench-check-list">
                  {suitePrompts.map((p) => (
                    <label className="checkbox" key={p.id}>
                      <input type="checkbox" checked={prompts.includes(p.id)} onChange={() => togglePrompts(p.id)} />
                      <span>
                        <strong>{p.id}</strong> {p.question}{' '}
                        <span className="check-meta">[{p.category}{p.expected_tools?.length ? ` · ${p.expected_tools.join(', ')}` : ''}]</span>
                      </span>
                    </label>
                  ))}
                </div>
              </div>
            </div>

            <div className="divider" />

            <div className="bench-controls">
              <button className="btn primary" onClick={start} disabled={starting || running || !models.length || !prompts.length}>
                <Icon name={running ? 'refresh' : 'check'} />
                {running ? 'Running…' : 'Start benchmark'}
              </button>
              <label className="field">
                <span className="field-label">Mode</span>
                <select className="select" value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Prompt mode">
                  {(config.modes || ['baseline', 'optimized']).map((m) => (
                    <option key={m} value={m}>{m === 'baseline' ? 'Baseline (original prompt)' : 'Optimized (shorter context)'}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span className="field-label">Repeats</span>
                <input
                  className="input"
                  type="number"
                  min="1"
                  max="5"
                  value={repeats}
                  onChange={(e) => setRepeats(Math.min(5, Math.max(1, Number(e.target.value) || 1)))}
                  style={{ width: 70 }}
                  aria-label="Repeats per case"
                />
              </label>
              <button className="btn sm ghost" onClick={() => setPrompts(suitePrompts.map((p) => p.id))}>Select all</button>
              <button className="btn sm ghost" onClick={() => setPrompts(suitePrompts.slice(0, 5).map((p) => p.id))}>Smoke (first 5)</button>
              <a className="btn sm ghost" href={exportUrl('/api/benchmark/export/latest')} download>
                <Icon name="download" /> Export latest (.xlsx)
              </a>
            </div>
            <p className="subtle" style={{ marginTop: 12 }}>
              20 prompts × 5 cloud models takes time — each case is a real agent run including network latency.
              Run the same selection twice (baseline, then optimized) to produce the matched comparison evidence.
            </p>
          </Panel>

          {jobError && <div className="banner"><Icon name="alert" /><div><strong>Benchmark error. </strong>{jobError}</div></div>}

          {job && (
            <>
              <Panel title="Progress" note={`${job.done || 0} / ${job.total || 0} runs`}>
                <div className="bench-progress-head">
                  <strong style={{ textTransform: 'capitalize' }}>{job.status === 'done' ? 'Complete' : job.status}</strong>
                  <span className="subtle">{job.progress_pct || 0}%</span>
                </div>
                <div className="bench-progress">
                  <div className="bench-bar" style={{ width: `${job.progress_pct || 0}%` }} />
                </div>
                <div className="subtle" style={{ marginTop: 8 }}>
                  {job.current_prompt || (job.status === 'done' ? 'All runs finished.' : 'Preparing the first run…')}
                  {job.file && <> · Evidence: <span className="code">{job.file}</span></>}
                </div>
                {job.error && <div className="subtle" style={{ color: 'var(--danger)', marginTop: 6 }}>{job.error}</div>}
              </Panel>

              <Panel title="Live agent trace" note="Real LLM and tool events">
                <div className="bench-trace">
                  {traceEvents.length === 0 ? (
                    <div className="bench-trace-empty">No model or tool events yet.</div>
                  ) : (
                    [...traceEvents].reverse().slice(0, 40).map((event, i) => (
                      <div className="bench-trace-item" key={i}>
                        <div className="bench-trace-head">
                          <Icon name={event.kind === 'error' ? 'alert' : event.kind === 'tool' ? 'reorder' : 'chat'} size={13} />
                          <span className="code">{event.kind}</span>
                          <span>{event.message}</span>
                        </div>
                        {event.tool_input && <div className="bench-trace-data">input: {event.tool_input}</div>}
                        {event.tool_output && <div className="bench-trace-data">output: {event.tool_output}</div>}
                        {event.answer_preview && <div className="bench-trace-data">answer: {event.answer_preview}</div>}
                        {event.error && <div className="bench-trace-data" style={{ color: 'var(--danger)' }}>error: {event.error}</div>}
                      </div>
                    ))
                  )}
                </div>
              </Panel>

              {summaryRows.length > 0 && (
                <>
                  <Panel title="Model summary" note="Lower latency = faster · higher accuracy = better">
                    <DataTable
                      columns={[
                        { key: 'model', label: 'Model' },
                        { key: 'total', label: 'Runs', num: true },
                        { key: 'success_rate', label: 'Success %', num: true, render: (r) => `${r.success_rate}%` },
                        { key: 'tool_accuracy', label: 'Tool accuracy %', num: true, render: (r) => `${r.tool_accuracy}%` },
                        { key: 'median_latency_ms', label: 'Median ms', num: true, render: (r) => number(Math.round(r.median_latency_ms)) },
                        { key: 'p95_latency_ms', label: 'p95 ms', num: true, render: (r) => number(Math.round(r.p95_latency_ms)) },
                        { key: 'avg_steps', label: 'Avg steps', num: true },
                        { key: 'avg_tokens', label: 'Tokens*', num: true, render: (r) => number(Math.round(r.avg_tokens)) },
                        {
                          key: 'forecast_mae', label: 'Forecast MAE', num: true,
                          render: (r) => r.forecast_mae == null ? '—' : r.forecast_mae,
                        },
                      ]}
                      rows={summaryRows}
                      rowKey={(r) => r.model}
                    />
                  </Panel>

                  <div className="grid charts">
                    <Panel title="Success & tool accuracy" note="Per model (%)">
                      <BarChart
                        labels={summaryRows.map((r) => r.model)}
                        datasets={[
                          barDataset('Success %', summaryRows.map((r) => r.success_rate), PALETTE.ok),
                          barDataset('Tool accuracy %', summaryRows.map((r) => r.tool_accuracy), PALETTE.accent),
                        ]}
                      />
                    </Panel>
                    <Panel title="Median latency" note="Lower is better (ms)">
                      <BarChart
                        labels={summaryRows.map((r) => r.model)}
                        datasets={[barDataset('Median ms', summaryRows.map((r) => Math.round(r.median_latency_ms)), PALETTE.info)]}
                      />
                    </Panel>
                    <Panel title="Average steps" note="Fewer LLM calls = cheaper">
                      <BarChart
                        labels={summaryRows.map((r) => r.model)}
                        datasets={[barDataset('Steps', summaryRows.map((r) => r.avg_steps), PALETTE.warn)]}
                      />
                    </Panel>
                  </div>
                </>
              )}

              <Panel title="Live results" note={`${results.length} evidence rows`} flush>
                <div style={{ padding: '12px 16px 0' }}>
                  <button className="btn sm ghost" onClick={() => setShowRows((v) => !v)}>
                    {showRows ? 'Hide rows' : 'Show result rows'}
                  </button>
                </div>
                {showRows && (
                  <DataTable
                    columns={[
                      { key: 'id', label: 'Case' },
                      { key: 'model', label: 'Model' },
                      { key: 'status', label: 'Status', render: (r) => <span className={`badge ${STATUS_TONE[r.status] || 'info'}`}>{r.status}</span> },
                      { key: 'latency_ms', label: 'Latency', num: true, render: (r) => number(Math.round(r.latency_ms)) },
                      { key: 'steps', label: 'Steps', num: true },
                      { key: 'tokens_proxy', label: 'Tokens*', num: true },
                      {
                        key: 'tools_called', label: 'Tools', sortable: false,
                        render: (r) => (
                          <div className="bench-result-tools">
                            {(r.tools_called || []).map((t, i) => <span className="bench-tool" key={i}>{t}</span>)}
                          </div>
                        ),
                      },
                      { key: 'answer_preview', label: 'Answer', sortable: false, render: (r) => <span className="bench-answer" title={r.error || r.answer_preview}>{r.error || r.answer_preview || '—'}</span> },
                    ]}
                    rows={results}
                    rowKey={(r, i) => `${r.model}-${r.id}-${i}`}
                    emptyText="No result rows yet."
                  />
                )}
              </Panel>
              <FooterNote>
                * Token proxy = characters ÷ 4, used consistently because providers do not always return usage.
                Every row is an evidence record; failed cases remain recorded as <span className="code">error</span>.
              </FooterNote>
            </>
          )}

          {!job && latest && (
            <Panel title="Last saved run" note={latest.metadata?.platform || ''}>
              <div className="grid stats">
                <StatCard label="Mode" value={latest.mode || '—'} hint="Prompt mode" />
                <StatCard label="Suite" value={latest.suite || '—'} hint="Frozen case suite" />
                <StatCard label="Models" value={Object.keys(latest.summary || {}).length} hint="Compared" />
                <StatCard label="Runs recorded" value={(latest.results || []).length} hint="Evidence rows" />
              </div>
              <FooterNote>Evidence file: <span className="code">{latest.file || 'benchmark_results/'}</span></FooterNote>
            </Panel>
          )}
        </>
      )}
    </div>
  );
}
