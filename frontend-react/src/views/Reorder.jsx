import React from 'react';
import { api, money, number } from '../api';
import { ViewHead, Panel, DataTable, StatusBadge, Loading, ErrorState, FooterNote } from '../components/Primitives.jsx';

export default function Reorder({ mode, onSelectProduct }) {
  const [onlyNeeded, setOnlyNeeded] = React.useState(true);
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

  return (
    <div className="view">
      <ViewHead
        title="Reorder advice"
        subtitle="Reorder point, safety stock, and recommended quantities from the validated replenishment engine."
        meta={`${items.length} recommendation${items.length === 1 ? '' : 's'}`}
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
          <div className="grid stats">
            <div className="stat-card">
              <div className="stat-label">Critical</div>
              <div className="stat-value" style={{ color: 'var(--danger)' }}>{counts.CRITICAL || 0}</div>
              <div className="stat-hint">Zero units available</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">High</div>
              <div className="stat-value" style={{ color: 'var(--warn)' }}>{counts.HIGH || 0}</div>
              <div className="stat-hint">Below minimum threshold</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Medium</div>
              <div className="stat-value">{counts.MEDIUM || 0}</div>
              <div className="stat-hint">At or under reorder point</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Units to order</div>
              <div className="stat-value">{number(items.reduce((s, r) => s + (r.recommended_reorder_qty || 0), 0))}</div>
              <div className="stat-hint">Recommended total</div>
            </div>
          </div>

          <Panel title="What-if analysis" note="Hypothetical demand vs current stock · read-only, nothing is changed">
            <form className="settings-form-row" style={{ marginTop: 0 }} onSubmit={runWhatIf}>
              <label className="field">
                <span className="field-label">Product</span>
                <input
                  className="input" placeholder="SKU or name (e.g. SKU-0001)"
                  value={whatIfForm.sku} aria-label="Product SKU or name"
                  onChange={(e) => setWhatIfForm((f) => ({ ...f, sku: e.target.value }))}
                />
              </label>
              <label className="field">
                <span className="field-label">Daily sales (units)</span>
                <input
                  className="input" type="number" min="0" step="0.5"
                  value={whatIfForm.daily_sales} aria-label="Hypothetical daily sales"
                  onChange={(e) => setWhatIfForm((f) => ({ ...f, daily_sales: e.target.value }))}
                />
              </label>
              <label className="field">
                <span className="field-label">Planning period (days)</span>
                <input
                  className="input" type="number" min="1" max="3650"
                  value={whatIfForm.planning_days} aria-label="Planning period in days"
                  onChange={(e) => setWhatIfForm((f) => ({ ...f, planning_days: e.target.value }))}
                />
              </label>
              <button className="btn primary" type="submit" disabled={whatIfState.busy || !whatIfForm.sku.trim()}>
                {whatIfState.busy ? 'Calculating…' : 'Simulate'}
              </button>
            </form>

            {whatIfState.error && (
              <div className="banner" style={{ marginTop: 12 }}><div>{whatIfState.error}</div></div>
            )}

            {whatIfState.result && (
              <>
                <div className="kv-grid" style={{ marginTop: 14 }}>
                  {[
                    ['Product', `${whatIfState.result.name} (${whatIfState.result.sku})`],
                    ['On hand', number(whatIfState.result.current_stock)],
                    ['Expected demand', number(whatIfState.result.expected_demand)],
                    ['Safety stock', number(whatIfState.result.safety_stock)],
                    ['Coverage', whatIfState.result.coverage_days == null ? '—' : `${whatIfState.result.coverage_days} days`],
                    ['Projected stock', number(whatIfState.result.projected_stock_after)],
                    ['Urgency', (
                      <StatusBadge
                        status={whatIfState.result.urgency === 'LOW' ? 'ok' : whatIfState.result.urgency.toLowerCase()}
                        label={whatIfState.result.urgency}
                      />
                    )],
                    ['Recommended order', number(whatIfState.result.recommended_reorder_qty)],
                  ].map(([key, value]) => (
                    <div className="kv-item" key={key}>
                      <div className="kv-key">{key}</div>
                      <div className="kv-val">{value}</div>
                    </div>
                  ))}
                </div>
                <p className="subtle" style={{ marginTop: 10 }}>{whatIfState.result.explanation}</p>
              </>
            )}
          </Panel>

          <Panel title="Recommendations" note="Most urgent first" flush>
            <DataTable
              columns={[
                { key: 'sku', label: 'SKU', render: (r) => <span className="code">{r.sku}</span> },
                {
                  key: 'name',
                  label: 'Product',
                  render: (r) => (
                    <>
                      <div className="cell-name">{r.name}</div>
                      <div className="cell-sub">{r.category}</div>
                    </>
                  ),
                },
                {
                  key: 'urgency',
                  label: 'Urgency',
                  render: (r) => (
                    <StatusBadge
                      status={r.urgency === 'LOW' ? 'ok' : r.urgency.toLowerCase()}
                      label={r.urgency}
                    />
                  ),
                },
                { key: 'current_stock', label: 'On hand', num: true, render: (r) => number(r.current_stock) },
                { key: 'reorder_point', label: 'Reorder point', num: true, render: (r) => r.reorder_point },
                { key: 'safety_stock', label: 'Safety stock', num: true, render: (r) => r.safety_stock },
                { key: 'forecasted_demand', label: `Forecast ${items[0]?.forecast_horizon_days ?? 7}d`, num: true, render: (r) => number(r.forecasted_demand) },
                {
                  key: 'recommended_reorder_qty', label: 'Order qty', num: true,
                  render: (r) => <strong>{number(r.recommended_reorder_qty)}</strong>,
                },
                {
                  key: 'reason',
                  label: 'Calculation',
                  render: (r) => <span className="cell-clip cell-sub" title={r.reason}>{r.reason}</span>,
                  sortable: false,
                },
              ]}
              rows={items}
              rowKey={(r) => r.sku}
              onRowClick={(r) => onSelectProduct?.({
                ...r,
                price: r.price,
                min_stock_threshold: r.min_stock_threshold,
              })}
              emptyText={onlyNeeded ? 'No products currently need a reorder.' : 'No recommendations available.'}
            />
          </Panel>
          <FooterNote>
            Safety stock = multiplier × daily demand std-dev × √lead time. Recommended quantity covers the forecast horizon
            plus safety stock minus current inventory, bounded by configured min/max order sizes.
          </FooterNote>
        </>
      )}
    </div>
  );
}
