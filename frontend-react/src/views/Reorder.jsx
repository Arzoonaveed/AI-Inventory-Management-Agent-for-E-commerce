import React from 'react';
import { api, money, number } from '../api.js';
import { ViewHead, Panel, DataTable, StatusBadge, Loading, ErrorState, FooterNote } from '../components/Primitives.jsx';

export default function Reorder({ mode, onSelectProduct }) {
  const [onlyNeeded, setOnlyNeeded] = React.useState(true);
  const [state, setState] = React.useState({ loading: true, error: null, items: [] });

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
