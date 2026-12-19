import React from 'react';
import { api, money, number, statusOf } from '../api.js';
import { Modal, StatusBadge, Loading, ErrorState, FooterNote } from './Primitives.jsx';
import { LineChart, lineDataset, PALETTE } from './Charts.jsx';

/** Product detail + demand forecast, opened from any product row. */
export default function ProductModal({ product, onClose, mode }) {
  const [state, setState] = React.useState({ loading: true, data: null, error: null });

  React.useEffect(() => {
    let cancelled = false;
    setState({ loading: true, data: null, error: null });
    api.forecast(product.sku)
      .then((data) => !cancelled && setState({ loading: false, data, error: null }))
      .catch((err) => !cancelled && setState({ loading: false, data: null, error: err.message }));
    return () => {
      cancelled = true;
    };
  }, [product.sku]);

  const status = statusOf(product);
  const data = state.data;

  const historyLabels = (data?.history || []).map((h) => h.date.slice(5));
  const historyValues = (data?.history || []).map((h) => h.units);
  const forecastLabels = (data?.forecast || []).map((f) => (f.date || f.day || '').slice?.(5) ?? '');
  const forecastValues = (data?.forecast || []).map((f) => f.predicted_qty ?? f.predicted_units ?? f.units ?? f.value ?? 0);
  const allLabels = [...historyLabels, ...forecastLabels];
  const padding = new Array(historyValues.length).fill(null);

  return (
    <Modal title={`${product.sku} — ${product.name}`} onClose={onClose}>
      <div className="kv-grid" style={{ marginBottom: 20 }}>
        <div className="kv-item">
          <div className="kv-key">Status</div>
          <div className="kv-val"><StatusBadge status={status} /></div>
        </div>
        <div className="kv-item">
          <div className="kv-key">Category</div>
          <div className="kv-val">{product.category}</div>
        </div>
        <div className="kv-item">
          <div className="kv-key">Current stock</div>
          <div className="kv-val">{number(product.current_stock)} units</div>
        </div>
        <div className="kv-item">
          <div className="kv-key">Min threshold</div>
          <div className="kv-val">{number(product.min_stock_threshold)} units</div>
        </div>
        <div className="kv-item">
          <div className="kv-key">Unit price</div>
          <div className="kv-val">{money(product.price)}</div>
        </div>
        <div className="kv-item">
          <div className="kv-key">Lifetime units sold</div>
          <div className="kv-val">{number(product.total_units_sold)}</div>
        </div>
      </div>

      {state.loading && <Loading label="Computing demand forecast…" />}
      {state.error && (
        <ErrorState
          message={mode === 'snapshot' ? 'Forecasts require the FastAPI backend. Start uvicorn to enable this view.' : state.error}
        />
      )}
      {data && (
        <>
          <div className="grid stats" style={{ marginBottom: 16 }}>
            <div className="stat-card">
              <div className="stat-label">Forecast total</div>
              <div className="stat-value">{number(data.forecast_total)}</div>
              <div className="stat-hint">next {data.forecast?.length ?? 0} days</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Method</div>
              <div className="stat-value" style={{ fontSize: 'var(--fs-md)', textTransform: 'capitalize' }}>
                {String(data.method || '-').replaceAll('_', ' ')}
              </div>
              <div className="stat-hint">validated forecast</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">MAE</div>
              <div className="stat-value">{data.metrics?.mae != null ? Number(data.metrics.mae).toFixed(2) : '—'}</div>
              <div className="stat-hint">mean absolute error</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">MAPE</div>
              <div className="stat-value">{data.metrics?.mape != null ? `${Number(data.metrics.mape).toFixed(1)}%` : '—'}</div>
              <div className="stat-hint">mean abs. % error</div>
            </div>
          </div>

          <LineChart
            height="chart-sm"
            labels={allLabels}
            datasets={[
              lineDataset('Actual units (90d)', historyValues, PALETTE.info, false),
              {
                ...lineDataset('Forecast units', [...padding, ...forecastValues], PALETTE.accent, false),
                borderDash: [5, 4],
                pointRadius: 2,
              },
            ]}
          />
          <FooterNote>
            History comes from SQLite sales. Forecast and MAE/MAPE are produced by the validated Python
            forecasting service — the LLM never invents these numbers.
          </FooterNote>
        </>
      )}
    </Modal>
  );
}
