import React from 'react';
import { api, money, number } from '../api';
import { DataTable, FooterNote, Loading, ErrorState } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  FilterBar,
  SearchInput,
  StatusPill,
  Tag,
  MiniBar,
  KeyValue,
  Alert,
} from '../components/UI.jsx';

const URGENCY_TONE = { CRITICAL: 'danger', HIGH: 'warn', MEDIUM: 'info', LOW: 'ok' };

export default function Reorder({ mode, onSelectProduct }) {
  const [onlyNeeded, setOnlyNeeded] = React.useState(true);
  const [search, setSearch] = React.useState('');
  const [urgency, setUrgency] = React.useState('');
  const [state, setState] = React.useState({ loading: true, error: null, items: [] });
  const [whatIfForm, setWhatIfForm] = React.useState({ sku: '', daily_sales: 10, planning_days: 30 });
  const [whatIfState, setWhatIfState] = React.useState({ busy: false, error: null, result: null });

  const load = React.useCallback(() => {
    let cancelled = false;
    setState((s) => ({ ...s, loading: true, error: null }));
    api.reorder(100, onlyNeeded)
      .then((data) => !cancelled && setState({ loading: false, error: null, items: data.items || [] }))
      .catch((err) => !cancelled && setState((s) => ({ ...s, loading: false, error: err.message })));
    return () => { cancelled = true; };
  }, [onlyNeeded]);

  React.useEffect(load, [load]);

  const { items, loading, error } = state;
  const counts = React.useMemo(() => items.reduce((acc, r) => {
    acc[r.urgency] = (acc[r.urgency] || 0) + 1;
    return acc;
  }, {}), [items]);
  const orderUnits = items.reduce((sum, r) => sum + (r.recommended_reorder_qty || 0), 0);
  const orderValue = items.reduce((sum, r) => sum + (r.recommended_reorder_qty || 0) * (r.price || 0), 0);

  const rows = React.useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((r) => (!urgency || r.urgency === urgency)
      && (!q || [r.sku, r.name, r.category].some((v) => String(v || '').toLowerCase().includes(q))));
  }, [items, search, urgency]);

  const runWhatIf = async (e) => {
    e.preventDefault();
    const sku = whatIfForm.sku.trim();
    if (!sku) return;
    setWhatIfState((s) => ({ ...s, busy: true, error: null }));
    try {
      const result = await api.whatIf({
        sku,
        daily_sales: Number(whatIfForm.daily_sales) || 0,
        planning_days: Number(whatIfForm.planning_days) || 30,
      });
      setWhatIfState({ busy: false, error: null, result });
    } catch (err) {
      setWhatIfState({ busy: false, error: err.message, result: null });
    }
  };

  const columns = [
    {
      key: 'name',
      label: 'Product',
      render: (r) => (
        <>
          <div className="cell-name">{r.name}</div>
          <div className="cell-sub">{r.sku} · {r.category}</div>
        </>
      ),
    },
    {
      key: 'urgency',
      label: 'Urgency',
      render: (r) => (
        <StatusPill tone={URGENCY_TONE[r.urgency] || 'neutral'}>{r.urgency}</StatusPill>
      ),
    },
    {
      key: 'current_stock',
      label: 'On hand',
      num: true,
      render: (r) => (
        <div className="stock-inline">
          <span className="mono">{number(r.current_stock)}</span>
          <MiniBar
            value={r.current_stock}
            max={Math.max(1, r.reorder_point, r.current_stock)}
            tone={r.current_stock === 0 ? 'danger' : 'warn'}
          />
        </div>
      ),
    },
    { key: 'reorder_point', label: 'Reorder point', num: true, render: (r) => number(r.reorder_point) },
    { key: 'safety_stock', label: 'Safety stock', num: true, render: (r) => number(r.safety_stock) },
    {
      key: 'forecasted_demand',
      label: `Forecast ${items[0]?.forecast_horizon_days ?? 7}d`,
      num: true,
      render: (r) => number(r.forecasted_demand),
    },
    {
      key: 'recommended_reorder_qty',
      label: 'Order qty',
      num: true,
      render: (r) => <strong className="order-qty">{number(r.recommended_reorder_qty)}</strong>,
    },
    {
      key: 'reason',
      label: 'Calculation',
      render: (r) => <span className="cell-clip cell-sub" title={r.reason}>{r.reason}</span>,
      sortable: false,
    },
  ];

  const result = whatIfState.result;

  return (
    <div className="view premium reorder-view">
      <PageHeader
        eyebrow="Analytics · Replenishment"
        title="Reorder intelligence"
        subtitle="Reorder point, safety stock, and recommended quantities from the validated replenishment engine."
        meta={`${items.length} recommendation${items.length === 1 ? '' : 's'} in the current queue`}
        actions={
          <label className="checkbox">
            <input type="checkbox" checked={onlyNeeded} onChange={(e) => setOnlyNeeded(e.target.checked)} />
            Only products needing a reorder
          </label>
        }
      />

      {loading && <Loading label="Computing reorder recommendations…" />}
      {error && (
        <ErrorState
          message={mode === 'snapshot' ? 'Reorder advice requires the FastAPI backend. Start uvicorn to enable this view.' : error}
          onRetry={load}
        />
      )}

      {!loading && !error && (
        <>
          <MetricGrid>
            <MetricCard label="Critical" value={number(counts.CRITICAL || 0)} hint="Zero units available" icon="alert" tone="danger" />
            <MetricCard label="High" value={number(counts.HIGH || 0)} hint="Below minimum threshold" icon="lowstock" tone="warn" />
            <MetricCard label="Medium" value={number(counts.MEDIUM || 0)} hint="At or under reorder point" icon="info" tone="info" />
            <MetricCard label="Units to order" value={number(orderUnits)} hint="Recommended total" icon="reorder" />
            <MetricCard label="Order value" value={money(orderValue)} hint="At selling price" icon="sales" tone="ok" />
          </MetricGrid>

          <Section
            title="What-if analysis"
            note="Hypothetical demand vs current stock · read-only, nothing is changed"
            icon="benchmark"
          >
            <form className="whatif-form" onSubmit={runWhatIf}>
              <label className="field">
                <span className="field-label">Product</span>
                <input
                  className="input"
                  placeholder="SKU or name (e.g. SKU-0001)"
                  value={whatIfForm.sku}
                  aria-label="Product SKU or name"
                  onChange={(e) => setWhatIfForm((f) => ({ ...f, sku: e.target.value }))}
                />
              </label>
              <label className="field">
                <span className="field-label">Daily sales (units)</span>
                <input
                  className="input"
                  type="number"
                  min="0"
                  step="0.5"
                  value={whatIfForm.daily_sales}
                  aria-label="Hypothetical daily sales"
                  onChange={(e) => setWhatIfForm((f) => ({ ...f, daily_sales: e.target.value }))}
                />
              </label>
              <label className="field">
                <span className="field-label">Planning period (days)</span>
                <input
                  className="input"
                  type="number"
                  min="1"
                  max="3650"
                  value={whatIfForm.planning_days}
                  aria-label="Planning period in days"
                  onChange={(e) => setWhatIfForm((f) => ({ ...f, planning_days: e.target.value }))}
                />
              </label>
              <button className="btn primary" type="submit" disabled={whatIfState.busy || !whatIfForm.sku.trim()}>
                {whatIfState.busy ? 'Calculating…' : 'Simulate'}
              </button>
            </form>

            {whatIfState.error && (
              <Alert
                className="whatif-error"
                variant="critical"
                compact
                title="Simulation could not be completed"
                description={whatIfState.error}
              />
            )}

            {result && (
              <div className="whatif-result">
                <div className="whatif-result-head">
                  <div>
                    <div className="whatif-title">{result.name}</div>
                    <div className="cell-sub">{result.sku} · {result.category}</div>
                  </div>
                  <StatusPill tone={URGENCY_TONE[result.urgency] || 'neutral'}>{result.urgency}</StatusPill>
                </div>
                <KeyValue
                  columns={4}
                  items={[
                    ['On hand', number(result.current_stock)],
                    ['Expected demand', number(result.expected_demand)],
                    ['Safety stock', number(result.safety_stock)],
                    ['Coverage', result.coverage_days == null ? '—' : `${result.coverage_days} days`],
                    ['Projected stock', number(result.projected_stock_after)],
                    ['Target stock', number(result.target_stock)],
                    ['Stockout risk', result.stockout_risk ? 'Yes' : 'No'],
                    ['Recommended order', number(result.recommended_reorder_qty)],
                  ]}
                />
                <p className="whatif-explanation">{result.explanation}</p>
              </div>
            )}
          </Section>

          <Section
            title="Recommendations"
            note="Most urgent first · click a row for product details"
            icon="reorder"
            flush
          >
            <FilterBar>
              <SearchInput
                value={search}
                onChange={setSearch}
                placeholder="Search recommendations…"
                label="Search recommendations"
              />
              <select className="select" value={urgency} onChange={(e) => setUrgency(e.target.value)} aria-label="Filter by urgency">
                <option value="">All urgency levels</option>
                <option value="CRITICAL">Critical</option>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
              </select>
              {urgency && <Tag tone="teal">{rows.length} shown</Tag>}
            </FilterBar>
            <DataTable
              columns={columns}
              rows={rows}
              rowKey={(r) => r.sku}
              onRowClick={(r) => onSelectProduct?.({
                ...r,
                price: r.price,
                min_stock_threshold: r.min_stock_threshold,
              })}
              emptyText={onlyNeeded ? 'No products currently need a reorder.' : 'No recommendations available.'}
            />
          </Section>

          <FooterNote>
            Safety stock = multiplier × daily demand std-dev × √lead time. Recommended quantity covers the forecast horizon
            plus safety stock minus current inventory, bounded by configured min/max order sizes.
          </FooterNote>
        </>
      )}
    </div>
  );
}
