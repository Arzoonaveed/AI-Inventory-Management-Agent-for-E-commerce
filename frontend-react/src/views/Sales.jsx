import React from 'react';
import { api, money, number } from '../api.js';
import { StatCard, ViewHead, Panel, DataTable, Loading, ErrorState, FooterNote } from '../components/Primitives.jsx';
import { LineChart, DoughnutChart, lineDataset, PALETTE } from '../components/Charts.jsx';

export default function Sales({ mode }) {
  const [days, setDays] = React.useState(30);
  const [state, setState] = React.useState({ loading: true, error: null, summary: null, daily: [], categories: [] });

  const load = React.useCallback(() => {
    let cancelled = false;
    setState((s) => ({ ...s, loading: true, error: null }));
    Promise.all([
      api.salesSummary(days),
      api.salesDaily(days),
      api.salesCategories(),
    ])
      .then(([summary, daily, categories]) => {
        if (!cancelled) setState({ loading: false, error: null, summary, daily: daily.series || [], categories: categories.items || [] });
      })
      .catch((err) => {
        if (!cancelled) setState((s) => ({ ...s, loading: false, error: err.message }));
      });
    return () => { cancelled = true; };
  }, [days]);

  React.useEffect(load, [load]);

  const { summary, daily, categories, loading, error } = state;

  return (
    <div className="view">
      <ViewHead
        title="Sales analysis"
        subtitle="Revenue, order volume, and category mix computed from recorded transactions."
        actions={
          <label className="field">
            <span className="field-label">Window</span>
            <select className="select" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Sales window in days">
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
          </label>
        }
      />

      {loading && <Loading label="Loading sales data…" />}
      {error && (
        <ErrorState
          message={mode === 'snapshot' ? 'Sales analytics require the FastAPI backend. Start uvicorn to enable this view.' : error}
          onRetry={load}
        />
      )}

      {!loading && !error && summary && (
        <>
          <div className="grid stats">
            <StatCard label="Units sold" value={number(summary.total_units)} hint={`Last ${days} days`} />
            <StatCard label="Revenue" value={money(summary.total_revenue)} hint="At recorded prices" />
            <StatCard label="Transactions" value={number(summary.total_orders)} hint="Sales records" />
            <StatCard label="Avg. order qty" value={summary.avg_order_qty ?? '—'} hint="Units per transaction" />
            <StatCard label="Products sold" value={number(summary.unique_products_sold)} hint="Distinct SKUs" />
          </div>

          <Panel title="Daily sales" note={`Last ${days} days`}>
            <LineChart
              labels={daily.map((d) => String(d.date).slice(5))}
              datasets={[
                lineDataset('Units', daily.map((d) => d.units), PALETTE.info),
                {
                  ...lineDataset('Revenue', daily.map((d) => d.revenue), PALETTE.accent, false),
                  yAxisID: 'y1',
                  borderWidth: 1.5,
                },
              ]}
              options={{
                scales: {
                  y: { beginAtZero: true, ticks: { color: PALETTE.ink, font: { size: 10 } }, grid: { color: PALETTE.grid } },
                  y1: {
                    position: 'right', beginAtZero: true,
                    grid: { drawOnChartArea: false },
                    ticks: { color: PALETTE.ink, font: { size: 10 }, callback: (v) => `$${v}` },
                  },
                },
              }}
            />
          </Panel>

          <div className="grid two">
            <Panel title="Revenue by category" note="Share of total">
              <DoughnutChart
                labels={categories.map((c) => c.category)}
                values={categories.map((c) => c.revenue)}
              />
            </Panel>
            <Panel title="Category detail" flush>
              <DataTable
                columns={[
                  { key: 'category', label: 'Category' },
                  { key: 'units', label: 'Units', num: true, render: (r) => number(r.units) },
                  { key: 'revenue', label: 'Revenue', num: true, render: (r) => money(r.revenue) },
                ]}
                rows={categories}
                rowKey={(r) => r.category}
                emptyText="No sales in this window."
              />
            </Panel>
          </div>
          <FooterNote>All figures come from the validated sales service. The language model only narrates these numbers — it never generates them.</FooterNote>
        </>
      )}
    </div>
  );
}
