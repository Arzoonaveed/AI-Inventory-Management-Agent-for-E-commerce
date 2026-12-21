import React from 'react';
import { api, money, number, statusOf } from '../api';
import { Modal, Loading, ErrorState, FooterNote } from './Primitives.jsx';
import { StatusPill, Tag, MetricGrid, MetricCard, KeyValue } from './UI.jsx';
import { LineChart, lineDataset, PALETTE } from './Charts.jsx';

const STATUS_LABEL = { ok: 'Healthy', low: 'Low stock', out: 'Out of stock' };
const STATUS_TONE = { ok: 'ok', low: 'warn', out: 'danger' };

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
    <Modal title={`${product.sku || 'Product'} — ${product.name}`} onClose={onClose}>
      <div className="premium product-detail">
        <div className="product-detail-identity">
          <div>
            <div className="product-detail-name">{product.name}</div>
            <div className="cluster" style={{ marginTop: 5 }}>
              {product.sku && <span className="code">{product.sku}</span>}
              {product.category && <Tag tone="teal">{product.category}</Tag>}
              {product.supplier && <span className="muted" style={{ fontSize: 10.5 }}>{product.supplier}</span>}
            </div>
          </div>
          <StatusPill tone={STATUS_TONE[status]}>{STATUS_LABEL[status]}</StatusPill>
        </div>

        <KeyValue
          columns={3}
          items={[
            ['Current stock', `${number(product.current_stock)} units`],
            ['Min threshold', `${number(product.min_stock_threshold)} units`],
            ['Unit price', money(product.price)],
            ['Category', product.category || '—'],
            ['Supplier', product.supplier || '—'],
            ['Lifetime units sold', number(product.total_units_sold)],
          ]}
        />

        {state.loading && <Loading label="Computing demand forecast…" />}
        {state.error && (
          <ErrorState
            message={mode === 'snapshot' ? 'Forecasts require the FastAPI backend. Start uvicorn to enable this view.' : state.error}
          />
        )}
        {data && (
          <>
            <div className="product-detail-divider" />
            <MetricGrid>
              <MetricCard label="Forecast total" value={number(data.forecast_total)} hint={`Next ${data.forecast?.length ?? 0} days`} icon="sales" />
              <MetricCard
                label="Method"
                value={<span style={{ textTransform: 'capitalize' }}>{String(data.method || '-').replaceAll('_', ' ')}</span>}
                hint="Validated forecast"
                icon="benchmark"
                tone="info"
              />
              <MetricCard label="MAE" value={data.metrics?.mae != null ? Number(data.metrics.mae).toFixed(2) : '—'} hint="Mean absolute error" icon="alert" tone="warn" />
              <MetricCard label="MAPE" value={data.metrics?.mape != null ? `${Number(data.metrics.mape).toFixed(1)}%` : '—'} hint="Mean abs. % error" icon="dashboard" tone="ok" />
            </MetricGrid>

            <div className="product-forecast-chart">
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
            </div>
            <div className="chart-legend-note">
              <span className="legend-swatch"><i style={{ '--swatch': PALETTE.info }} />Actual units</span>
              <span className="legend-swatch"><i style={{ '--swatch': PALETTE.accent }} />Forecast units</span>
            </div>
            <FooterNote>
              History comes from SQLite sales. Forecast and MAE/MAPE are produced by the validated Python
              forecasting service — the LLM never invents these numbers.
            </FooterNote>
          </>
        )}
      </div>
    </Modal>
  );
}
