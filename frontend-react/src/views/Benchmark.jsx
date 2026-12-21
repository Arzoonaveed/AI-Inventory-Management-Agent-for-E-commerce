import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, exportUrl, number } from '../api';
import { DataTable, FooterNote, Loading, ErrorState } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  SearchInput,
  StatusPill,
  ProgressBar,
  EmptyPanel,
  Alert,
} from '../components/UI.jsx';
import { BarChart, barDataset, ScatterPlot, PALETTE } from '../components/Charts.jsx';

const STATUS_TONE = { passed: 'ok', success: 'ok', failed: 'low', error: 'danger', done: 'ok', running: 'info', queued: 'info', cancelled: 'neutral', interrupted: 'warn' };
const TERMINAL = new Set(['done', 'failed', 'cancelled', 'interrupted']);
const FAILURE_KINDS = ['ok', 'wrong_tools', 'empty_answer', 'timeout', 'http_error', 'exception'];
const FAILURE_COLORS = {
  ok: PALETTE.ok,
  wrong_tools: PALETTE.warn,
  empty_answer: PALETTE.info,
  timeout: PALETTE.danger,
  http_error: '#7d6b8a',
  exception: PALETTE.ink,
};

const MODE_LABEL = {
  baseline: 'Baseline (original prompt)',
  optimized: 'Optimized (shorter context)',
  routed: 'Routed (shorter prompt + relevant tools)',
};
const MODE_META = {
  baseline: { label: 'Baseline', detail: 'Original prompt with the full context.' },
  optimized: { label: 'Optimized', detail: 'Shorter context to test efficiency.' },
  routed: { label: 'Routed', detail: 'Shorter prompt plus relevant tools.' },
};

const pctCi = (w) => (w && w.n ? `${w.p}% (${w.low}–${w.high})` : '—');
const msCi = (ci) => (ci && ci.n
  ? `${number(Math.round(ci.estimate))} ms (${number(Math.round(ci.ci_low))}–${number(Math.round(ci.ci_high))})`
  : '—');

export default function Benchmark() {
  const queryClient = useQueryClient();
  const [suite, setSuite] = React.useState('v2');
  const [models, setModels] = React.useState([]);
  const [prompts, setPrompts] = React.useState([]);
  const [mode, setMode] = React.useState('baseline');
  const [repeats, setRepeats] = React.useState(1);
  const [jobId, setJobId] = React.useState(null);
  const [showRows, setShowRows] = React.useState(false);
  const [promptSearch, setPromptSearch] = React.useState('');
  const seeded = React.useRef(false);

  const configQuery = useQuery({ queryKey: ['benchmark', 'config'], queryFn: api.benchmarkConfig });
  const latestQuery = useQuery({ queryKey: ['benchmark', 'latest'], queryFn: api.benchmarkLatest });
  const jobQuery = useQuery({
    queryKey: ['benchmark', 'job', jobId],
    queryFn: () => api.benchmarkJob(jobId),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && TERMINAL.has(status) ? false : 700;
    },
  });

  const startMutation = useMutation({
    mutationFn: api.benchmarkRun,
    onSuccess: (result) => setJobId(result.job_id),
  });
  const cancelMutation = useMutation({
    mutationFn: () => api.benchmarkCancel(jobId),
    onSuccess: () => jobQuery.refetch(),
  });
  const resumeMutation = useMutation({
    mutationFn: () => api.benchmarkResume(jobId),
    onSuccess: () => jobQuery.refetch(),
  });

  const config = configQuery.data || null;
  const configError = configQuery.error?.message || null;
  const job = jobQuery.data || null;
  const latest = latestQuery.data?.status === 'ok' ? latestQuery.data : null;
  const jobError = jobQuery.error?.message || startMutation.error?.message || cancelMutation.error?.message || resumeMutation.error?.message || null;
  const modelMeta = React.useMemo(
    () => new Map((config?.model_metadata || []).map((m) => [m.model_name, m])),
    [config],
  );
  const eligibleCount = models.filter((m) => (modelMeta.get(m)?.academic_eligibility || 'unverified') === 'eligible').length;
  const unverifiedCount = models.filter((m) => (modelMeta.get(m)?.academic_eligibility || 'unverified') === 'unverified').length;
  const ineligibleSelected = models.some((m) => modelMeta.get(m)?.academic_eligibility === 'ineligible');

  // Seed the form once from the config (never clobber user selections).
  React.useEffect(() => {
    if (!config || seeded.current) return;
    seeded.current = true;
    const defaultSuite = config.default_suite || 'v2';
    const meta = new Map((config.model_metadata || []).map((m) => [m.model_name, m]));
    setSuite(defaultSuite);
    setModels((config.models || []).filter((m) => meta.get(m)?.academic_eligibility !== 'ineligible'));
    setPrompts((((config.suites || {})[defaultSuite]?.prompts) || config.prompts || []).map((p) => p.id));
    setRepeats(config.repeats_default || 1);
  }, [config]);

  React.useEffect(() => {
    if (!config) return;
    const active = (config.suites || {})[suite];
    setPrompts(((active?.prompts || [])).map((p) => p.id));
  }, [suite, config]);

  // Keep the "last saved run" panel fresh when a job reaches a terminal state.
  React.useEffect(() => {
    if (job && TERMINAL.has(job.status)) {
      queryClient.invalidateQueries({ queryKey: ['benchmark', 'latest'] });
    }
  }, [job, queryClient]);

  const activeSuite = config?.suites?.[suite];
  const suitePrompts = activeSuite?.prompts || config?.prompts || [];
  const filteredPrompts = React.useMemo(() => {
    const q = promptSearch.trim().toLowerCase();
    if (!q) return suitePrompts;
    return suitePrompts.filter((p) => [p.id, p.question, p.category, ...(p.expected_tools || [])]
      .some((v) => String(v || '').toLowerCase().includes(q)));
  }, [suitePrompts, promptSearch]);

  const running = Boolean(job) && !TERMINAL.has(job.status);
  const starting = startMutation.isPending;
  const selectedRuns = models.length * prompts.length * (Number(repeats) || 1);
  const strategyCount = (config?.modes || ['baseline']).length;
  const fullRuns = selectedRuns * strategyCount;

  const start = () => {
    if (!models.length || !prompts.length || ineligibleSelected) return;
    startMutation.mutate({ models, prompt_ids: prompts, suite, mode, repeats });
  };

  const startFull = () => {
    if (!models.length || !prompts.length || ineligibleSelected || running || starting) return;
    const proceed = window.confirm(
      `Run the full experiment?\n\n${models.length} models × ${prompts.length} cases × ${repeats} repeats × ${strategyCount} strategies = ${fullRuns} scored runs.\n\nThis can take a long time and may consume cloud credits.`,
    );
    if (!proceed) return;
    startMutation.mutate({
      models,
      prompt_ids: prompts,
      suite,
      mode: 'baseline',
      repeats,
      modes: config?.modes || ['baseline', 'optimized', 'routed'],
    });
  };

  const cancel = () => {
    if (jobId) cancelMutation.mutate();
  };

  const toggle = (setter) => (value) => setter((prev) =>
    prev.includes(value) ? prev.filter((v) => v !== value) : [...prev, value]);

  const toggleModels = toggle(setModels);
  const togglePrompts = toggle(setPrompts);

  const summaryRows = Object.entries(job?.summary || {}).map(([model, s]) => ({
    model,
    ...s,
    ...(job?.stats?.models?.[model] || {}),
  }));
  const stats = job?.stats || null;
  const statsRows = stats?.models ? Object.entries(stats.models).map(([model, s]) => ({ model, ...s })) : [];
  const paretoTokens = stats?.pareto?.accuracy_vs_tokens || [];
  const traceEvents = job?.trace || [];
  const results = job?.results || [];
  const failedRuns = results.filter((r) => !r.success).length;
  const latestRepeat = results.length ? results[results.length - 1].repeat : null;
  const elapsedSeconds = job?.started_at
    ? Math.max(0, Math.round((Date.now() - new Date(job.started_at).getTime()) / 1000))
    : 0;
  const elapsedLabel = `${Math.floor(elapsedSeconds / 3600) ? `${Math.floor(elapsedSeconds / 3600)}h ` : ''}${Math.floor((elapsedSeconds % 3600) / 60)}m ${elapsedSeconds % 60}s`;

  const summaryColumns = [
    { key: 'model', label: 'Model' },
    { key: 'total', label: 'Runs', num: true },
    {
      key: 'success_rate',
      label: 'Success %',
      num: true,
      render: (r) => (r.success_rate_pct ? pctCi(r.success_rate_pct) : r.success_rate == null ? 'n/a' : `${r.success_rate}%`),
    },
    {
      key: 'tool_accuracy',
      label: 'Tool accuracy %',
      num: true,
      render: (r) => (r.tool_accuracy_pct ? pctCi(r.tool_accuracy_pct) : r.tool_accuracy == null ? 'n/a' : `${r.tool_accuracy}%`),
    },
    {
      key: 'median_latency_ms',
      label: 'Median ms',
      num: true,
      render: (r) => (r.latency_median_ms ? msCi(r.latency_median_ms) : number(Math.round(r.median_latency_ms || 0))),
    },
    { key: 'p95_latency_ms', label: 'p95 ms', num: true, render: (r) => number(Math.round(r.p95_latency_ms || 0)) },
    { key: 'avg_steps', label: 'Avg steps', num: true },
                        {
                          key: 'avg_tokens', label: 'Tokens*', num: true,
                          render: (r) => (r.avg_tokens == null
                            ? 'n/a'
                            : `${number(Math.round(r.avg_tokens))}${r.token_source === 'proxy' ? ' (proxy)' : ''}`),
                        },
    { key: 'cost_usd', label: 'Cost USD', num: true, render: (r) => (r.cost_usd == null ? 'n/a' : `$${r.cost_usd.toFixed(4)}`) },
    { key: 'forecast_mae', label: 'Forecast MAE', num: true, render: (r) => (r.forecast_mae == null ? '—' : r.forecast_mae) },
  ];

  return (
    <div className="view premium benchmark-view">
      <PageHeader
        eyebrow="Intelligence · Evaluation"
        title="Benchmarking"
        subtitle="Cost-efficiency comparison of Ollama Cloud models across frozen inventory cases, in Baseline and Optimized prompt modes."
        meta={config?.base_url ? `${config.provider || 'ollama'} · ${config.base_url}` : 'Configure models in .env → LLM_BENCHMARK_MODELS'}
      />

      {!config && !configError && <Loading label="Loading benchmark configuration…" />}
      {configError && <ErrorState message={configError} onRetry={() => window.location.reload()} />}

      {config && (
        <>
          <MetricGrid>
            <MetricCard label="Candidate models" value={models.length} hint={`${eligibleCount} eligible · ${unverifiedCount} unverified`} icon="benchmark" />
            <MetricCard label="Frozen cases" value={suitePrompts.length} hint={activeSuite?.name || suite} icon="file" tone="info" />
            <MetricCard label="Selected cases" value={prompts.length} hint="Uncheck to skip" icon="check" tone="ok" />
            <MetricCard label="Default model" value={config.default_model || '—'} hint={config.modes?.join(' vs ') || ''} icon="products" />
          </MetricGrid>

          <Section
            title="Experiment setup"
            note="Frozen cases — compare only within the same suite"
            icon="settings"
            actions={<span className="tag teal">{selectedRuns} per strategy · {fullRuns} full</span>}
          >
            <div className="bench-setup-top">
              <label className="field bench-suite-field">
                <span className="field-label">Suite</span>
                <select className="select" value={suite} onChange={(e) => setSuite(e.target.value)} aria-label="Benchmark suite">
                  {Object.entries(config.suites || {}).map(([key, s]) => (
                    <option key={key} value={key}>{s.name || key} — {s.description || ''}</option>
                  ))}
                </select>
              </label>
              <div className="field bench-mode-field">
                <span className="field-label">Prompt mode</span>
                <div className="mode-grid">
                  {(config.modes || ['baseline', 'optimized']).map((m) => (
                    <button
                      type="button"
                      key={m}
                      className={`mode-card ${mode === m ? 'active' : ''}`}
                      aria-pressed={mode === m}
                      onClick={() => setMode(m)}
                    >
                      <span className="mode-card-title">{(MODE_META[m] || {}).label || MODE_LABEL[m] || m}</span>
                      <span className="mode-card-detail">{(MODE_META[m] || {}).detail || MODE_LABEL[m] || ''}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="divider" />

            <div className="bench-config-grid">
              <div>
                <div className="bench-list-head">
                  <div className="field-label">
                    Models <span className="muted">({models.length} / {config.models?.length || 0})</span>
                  </div>
                  <div className="cluster">
                    <button className="btn sm ghost" onClick={() => setModels(config.models || [])}>All</button>
                    <button className="btn sm ghost" onClick={() => setModels([])}>Clear</button>
                  </div>
                </div>
                <div className="bench-check-list">
                  {(config.models || []).map((m) => {
                    const meta = modelMeta.get(m);
                    const eligibility = meta?.academic_eligibility || 'unverified';
                    return (
                      <label className={`checkbox model-check ${eligibility}`} key={m}>
                        <input
                          type="checkbox"
                          checked={models.includes(m)}
                          onChange={() => toggleModels(m)}
                          disabled={eligibility === 'ineligible'}
                        />
                        <code>{m}</code>
                        <span className="model-check-meta">
                          {meta?.parameter_size_verified
                            ? `${meta.parameter_size_text || `${meta.parameter_count_billions}B`} verified`
                            : 'size unverified'}
                          {eligibility !== 'eligible' && (
                            <span className={`tag ${eligibility === 'ineligible' ? 'rust' : ''}`}>
                              {eligibility === 'ineligible' ? '≥ 120B' : 'unverified'}
                            </span>
                          )}
                        </span>
                      </label>
                    );
                  })}
                </div>
              </div>
              <div>
                <div className="bench-list-head">
                  <div className="field-label">
                    Prompts <span className="muted">({prompts.length} / {suitePrompts.length})</span>
                  </div>
                  <div className="cluster">
                    <button className="btn sm ghost" onClick={() => setPrompts(suitePrompts.map((p) => p.id))}>All</button>
                    <button className="btn sm ghost" onClick={() => setPrompts(suitePrompts.slice(0, 5).map((p) => p.id))}>Smoke 5</button>
                  </div>
                </div>
                <SearchInput
                  value={promptSearch}
                  onChange={setPromptSearch}
                  placeholder="Search prompts, categories, or tools…"
                  label="Search benchmark prompts"
                />
                <div className="bench-check-list bench-prompt-list">
                  {filteredPrompts.map((p) => (
                    <label className="checkbox" key={p.id}>
                      <input type="checkbox" checked={prompts.includes(p.id)} onChange={() => togglePrompts(p.id)} />
                      <span>
                        <strong>{p.id}</strong> {p.question}{' '}
                        <span className="check-meta">[{p.category}{p.expected_tools?.length ? ` · ${p.expected_tools.join(', ')}` : ''}]</span>
                      </span>
                    </label>
                  ))}
                  {filteredPrompts.length === 0 && <div className="muted">No prompts match this search.</div>}
                </div>
              </div>
            </div>

            <div className="divider" />

            {unverifiedCount > 0 && (
              <Alert
                className="bench-eligibility-alert"
                variant="warning"
                compact
                title="Parameter size unverified for some selected models"
                description={`${unverifiedCount} model${unverifiedCount === 1 ? '' : 's'} lack verified provider metadata. Confirm the size from reliable metadata before treating them as academically eligible (< 120B).`}
              />
            )}
            {ineligibleSelected && (
              <Alert
                className="bench-eligibility-alert"
                variant="critical"
                compact
                title="A selected model is not academically eligible"
                description="Models at or above 120B parameters are excluded from the formal comparison."
              />
            )}

            <div className="bench-controls">
              <button className="btn primary" onClick={start} disabled={starting || running || !models.length || !prompts.length || ineligibleSelected}>
                <Icon name={running ? 'refresh' : 'check'} />
                {running ? 'Running…' : 'Start benchmark'}
              </button>
              <button className="btn" onClick={startFull} disabled={starting || running || !models.length || !prompts.length || ineligibleSelected}>
                <Icon name="benchmark" /> Start full experiment
              </button>
              <label className="field">
                <span className="field-label">Repeats</span>
                <div className="stepper">
                  <button type="button" onClick={() => setRepeats((v) => Math.max(1, v - 1))} aria-label="Decrease repeats">−</button>
                  <input
                    className="input"
                    type="number"
                    min="1"
                    max="5"
                    value={repeats}
                    onChange={(e) => setRepeats(Math.min(5, Math.max(1, Number(e.target.value) || 1)))}
                    aria-label="Repeats per case"
                  />
                  <button type="button" onClick={() => setRepeats((v) => Math.min(5, v + 1))} aria-label="Increase repeats">+</button>
                </div>
              </label>
              <a className="btn sm ghost" href={exportUrl('/api/benchmark/export/latest')} download>
                <Icon name="download" /> Latest (.xlsx)
              </a>
              <a className="btn sm ghost" href={exportUrl('/api/benchmark/report/latest')} download>
                <Icon name="download" /> Latest (.md)
              </a>
            </div>
            <p className="muted bench-setup-note">
              20 prompts × 5 cloud models takes time — each case is a real agent run including network latency.
              Run the same selection twice (baseline, then optimized) to produce the matched comparison evidence.
            </p>
          </Section>

          {jobError && <Alert variant="critical" title="Benchmark error" description={jobError} />}

          {job && (
            <>
              <Section
                title="Progress"
                note={`${job.done || 0} / ${job.total || 0} runs`}
                icon="refresh"
                actions={<StatusPill tone={STATUS_TONE[job.status] || 'info'}>{job.status === 'done' ? 'Complete' : job.status}</StatusPill>}
              >
                {running && (
                  <Alert
                    variant="processing"
                    compact
                    title="Experiment running"
                    description={`Model evaluation is in progress · ${job.done || 0} of ${job.total || 0} runs completed${job.current_model ? ` · ${job.current_model}` : ''}.`}
                  />
                )}
                <div className="bench-meta-grid">
                  <div><span>Experiment ID</span><strong className="mono">{job.id}</strong></div>
                  <div><span>Strategy</span><strong>{job.modes?.length ? job.modes.join(' · ') : (job.mode || 'baseline')}</strong></div>
                  <div><span>Current model</span><strong>{job.current_model || '—'}</strong></div>
                  <div><span>Repetition</span><strong>{latestRepeat || 0} / {job.repeats || 1}</strong></div>
                  <div><span>Completed</span><strong>{job.done || 0} / {job.total || 0}</strong></div>
                  <div><span>Failed runs</span><strong>{failedRuns}</strong></div>
                  <div><span>Elapsed</span><strong>{elapsedLabel}</strong></div>
                </div>
                <div className="bench-progress-head">
                  <strong>{job.progress_pct || 0}% complete</strong>
                  <span className="muted">{job.current_model || ''}</span>
                </div>
                <ProgressBar value={job.progress_pct || 0} tone={job.status === 'failed' ? 'danger' : job.status === 'done' ? 'ok' : 'teal'} label="Benchmark progress" />
                <div className="muted" style={{ marginTop: 8, fontSize: 10.5 }}>
                  {job.current_prompt || (job.status === 'done' ? 'All runs finished.' : 'Preparing the first run…')}
                  {job.file && <> · Evidence: <span className="code">{job.file}</span></>}
                </div>
                <div className="cluster" style={{ marginTop: 10 }}>
                  {running && (
                    <button className="btn sm danger" onClick={cancel} disabled={Boolean(job.cancel_requested) || cancelMutation.isPending}>
                      <Icon name="close" /> {job.cancel_requested ? 'Cancelling…' : 'Cancel run'}
                    </button>
                  )}
                  {!running && jobId && ['interrupted', 'cancelled', 'failed'].includes(job.status) && (job.done || 0) < (job.total || 0) && (
                    <button className="btn sm" onClick={() => resumeMutation.mutate()} disabled={resumeMutation.isPending}>
                      <Icon name="refresh" /> {resumeMutation.isPending ? 'Resuming…' : 'Resume experiment'}
                    </button>
                  )}
                  {!running && jobId && (
                    <a className="btn sm ghost" href={exportUrl(`/api/benchmark/report/${jobId}`)} download>
                      <Icon name="download" /> Report (.md)
                    </a>
                  )}
                </div>
                {job.error && <div className="muted" style={{ color: 'var(--p-rust)', marginTop: 6, fontSize: 10.5 }}>{job.error}</div>}
              </Section>

              <Section title="Live agent trace" note="Real LLM and tool events" icon="chat">
                <div className="bench-trace">
                  {traceEvents.length === 0 ? (
                    <div className="bench-trace-empty">No model or tool events yet.</div>
                  ) : (
                    [...traceEvents].reverse().slice(0, 40).map((event, i) => (
                      <div className="bench-trace-item" key={i}>
                        <div className="bench-trace-head">
                          <span className={`trace-dot ${event.kind === 'error' ? 'danger' : event.kind === 'tool' ? 'warn' : 'info'}`} />
                          <Icon name={event.kind === 'error' ? 'alert' : event.kind === 'tool' ? 'reorder' : 'chat'} size={13} />
                          <span className="code">{event.kind}</span>
                          <span>{event.message}</span>
                        </div>
                        {event.tool_input && <div className="bench-trace-data">input: {event.tool_input}</div>}
                        {event.tool_output && <div className="bench-trace-data">output: {event.tool_output}</div>}
                        {event.answer_preview && <div className="bench-trace-data">answer: {event.answer_preview}</div>}
                        {event.error && <div className="bench-trace-data" style={{ color: 'var(--p-rust)' }}>error: {event.error}</div>}
                      </div>
                    ))
                  )}
                </div>
              </Section>

              {summaryRows.length > 0 && (
                <>
                  <Section title="Model summary" note="Mean with 95% CI · lower latency = faster · higher accuracy = better · n/a = not scored" icon="benchmark" flush>
                    <DataTable columns={summaryColumns} rows={summaryRows} rowKey={(r) => r.model} />
                  </Section>

                  <div className="split-2">
                    <Section title="Success & tool accuracy" note="Per model (%)" icon="check">
                      <BarChart
                        labels={summaryRows.map((r) => r.model)}
                        datasets={[
                          barDataset('Success %', summaryRows.map((r) => r.success_rate), PALETTE.ok),
                          barDataset('Tool accuracy %', summaryRows.map((r) => r.tool_accuracy), PALETTE.accent),
                        ]}
                      />
                    </Section>
                    <Section title="Median latency" note="Lower is better (ms)" icon="refresh">
                      <BarChart
                        labels={summaryRows.map((r) => r.model)}
                        datasets={[barDataset('Median ms', summaryRows.map((r) => Math.round(r.median_latency_ms)), PALETTE.info)]}
                      />
                    </Section>
                    <Section title="Average steps" note="Fewer LLM calls = cheaper" icon="reorder">
                      <BarChart
                        labels={summaryRows.map((r) => r.model)}
                        datasets={[barDataset('Steps', summaryRows.map((r) => r.avg_steps), PALETTE.warn)]}
                      />
                    </Section>
                    {statsRows.length > 0 && (
                      <Section title="Pareto frontier" note="Accuracy vs token cost · green = non-dominated" icon="benchmark">
                        <ScatterPlot
                          xLabel="Avg tokens"
                          yLabel="Tool accuracy %"
                          tooltipLabel={(ctx) => `${ctx.raw.model}: ${ctx.raw.y}% accuracy · ${number(ctx.raw.x)} tokens`}
                          datasets={[{
                            label: 'Model',
                            data: (stats?.points || []).map((p) => ({ x: p.avg_tokens, y: p.accuracy, model: p.model })),
                            backgroundColor: (stats?.points || []).map((p) => (paretoTokens.includes(p.model) ? PALETTE.ok : PALETTE.info)),
                            borderColor: (stats?.points || []).map((p) => (paretoTokens.includes(p.model) ? PALETTE.ok : PALETTE.info)),
                            pointRadius: (stats?.points || []).map((p) => (paretoTokens.includes(p.model) ? 7 : 4)),
                            pointHoverRadius: 8,
                          }]}
                        />
                      </Section>
                    )}
                  </div>

                  {statsRows.length > 0 && (
                    <Section title="Failure taxonomy" note="Why rows failed (stacked)" icon="alert">
                      <BarChart
                        stacked
                        labels={statsRows.map((r) => r.model)}
                        datasets={FAILURE_KINDS.map((kind) => barDataset(
                          kind,
                          statsRows.map((r) => (r.failures || {})[kind] || 0),
                          FAILURE_COLORS[kind],
                        ))}
                      />
                    </Section>
                  )}
                </>
              )}

              <Section
                title="Live results"
                note={`${results.length} evidence rows`}
                icon="file"
                flush
                actions={
                  <button className="btn sm ghost" onClick={() => setShowRows((v) => !v)}>
                    {showRows ? 'Hide rows' : 'Show result rows'}
                  </button>
                }
              >
                {showRows ? (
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
                ) : (
                  <EmptyPanel icon="file" title="Evidence rows are collapsed">
                    Show the rows to inspect every recorded model run.
                  </EmptyPanel>
                )}
              </Section>
              <FooterNote>
                * Token proxy = characters ÷ 4, used consistently because providers do not always return usage.
                Every row is an evidence record; failed cases remain recorded as <span className="code">error</span>.
                A failed row with 0 steps is an execution failure: its token figure is the question-length proxy,
                not model usage, and tool accuracy is <span className="code">n/a</span> when it could not be scored.
              </FooterNote>
            </>
          )}

          {!job && latest && (
            <Section title="Last saved run" note={latest.metadata?.platform || ''} icon="database">
              <MetricGrid>
                <MetricCard label="Mode" value={latest.mode || '—'} hint="Prompt mode" icon="chat" />
                <MetricCard label="Suite" value={latest.suite || '—'} hint="Frozen case suite" icon="file" tone="info" />
                <MetricCard label="Models" value={Object.keys(latest.summary || {}).length} hint="Compared" icon="benchmark" />
                <MetricCard label="Runs recorded" value={(latest.results || []).length} hint="Evidence rows" icon="database" tone="ok" />
              </MetricGrid>
              <FooterNote>Evidence file: <span className="code">{latest.file || 'benchmark_results/'}</span></FooterNote>
            </Section>
          )}

          {!job && !latest && latestQuery.isSuccess && (
            <Section title="No benchmark evidence yet" note="Results appear here after a run" icon="benchmark">
              <EmptyPanel icon="benchmark" title="Configure a run above">
                Select models and frozen cases, then start a benchmark. Live progress, traces, and model comparisons will appear here.
              </EmptyPanel>
            </Section>
          )}
        </>
      )}
    </div>
  );
}
