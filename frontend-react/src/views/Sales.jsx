import React from 'react';
import { api, money, number } from '../api';
import { DataTable, FooterNote, Loading, ErrorState } from '../components/Primitives.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  EmptyPanel,
  InsightCard,
} from '../components/UI.jsx';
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

  const bestDay = daily.reduce((best, d) => (!best || d.revenue > best.revenue ? d : best), null);
  const avgDailyRevenue = daily.length
    ? daily.reduce((sum, d) => sum + (d.revenue || 0), 0) / daily.length
    : 0;
  const revenuePerUnit = summary?.total_units ? summary.total_revenue / summary.total_units : 0;

  return (
    <div className="view premium sales-view">
      <PageHeader
        eyebrow="Analytics"
        title="Sales performance"
        subtitle="Revenue, order volume, and category mix computed from recorded transactions."
        meta={summary ? `${number(summary.total_orders)} transactions in the selected window` : 'Loading the selected window…'}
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
          <MetricGrid>
            <MetricCard label="Units sold" value={number(summary.total_units)} hint={`Last ${days} days`} icon="sales" />
            <MetricCard label="Revenue" value={money(summary.total_revenue)} hint="At recorded prices" icon="sales" tone="ok" />
            <MetricCard label="Transactions" value={number(summary.total_orders)} hint="Sales records" icon="products" tone="info" />
            <MetricCard label="Avg. order qty" value={summary.avg_order_qty ?? '—'} hint="Units per transaction" icon="benchmark" tone="warn" />
            <MetricCard label="Products sold" value={number(summary.unique_products_sold)} hint="Distinct SKUs" icon="database" />
          </MetricGrid>

          <Section title="Daily sales" note={`Units and revenue · last ${days} days`} icon="sales">
            {daily.length === 0 ? (
              <EmptyPanel icon="sales" title="No sales recorded in this window">
                Try a wider date range or confirm the database has seeded sales.
              </EmptyPanel>
            ) : (
              <>
                <LineChart
                  labels={daily.map((d) => String(d.date).slice(5))}
                  datasets={[
                    lineDataset('Units', daily.map((d) => d.units), PALETTE.info),
                    {
                      ...lineDataset('Revenue', daily.map((d) => d.revenue), PALETTE.accent, false),
                      yAxisID: 'y1',
                      borderWidth: 1.8,
                    },
                  ]}
                  options={{
                    scales: {
                      y: { beginAtZero: true, ticks: { color: PALETTE.ink, font: { size: 10 } }, grid: { color: PALETTE.grid } },
                      y1: {
                        position: 'right',
                        beginAtZero: true,
                        grid: { drawOnChartArea: false },
                        ticks: { color: PALETTE.ink, font: { size: 10 }, callback: (v) => `$${v}` },
                      },
                    },
                  }}
                />
                <div className="chart-legend-note">
                  <span className="legend-swatch"><i style={{ '--swatch': PALETTE.info }} />Units</span>
                  <span className="legend-swatch"><i style={{ '--swatch': PALETTE.accent }} />Revenue (right axis)</span>
                  <span style={{ marginLeft: 'auto' }}>Average {money(avgDailyRevenue)} per day</span>
                </div>
              </>
            )}
          </Section>

          <div className="split-2">
            <Section title="Revenue by category" note="Share of total in this window" icon="dashboard">
              {categories.length === 0 ? (
                <EmptyPanel icon="file" title="No category revenue yet" />
              ) : (
                <DoughnutChart
                  labels={categories.map((c) => c.category)}
                  values={categories.map((c) => c.revenue)}
                />
              )}
            </Section>

            <Section title="Category detail" note="Units and revenue per category" icon="products" flush>
              <DataTable
                columns={[
                  { key: 'category', label: 'Category' },
                  { key: 'units', label: 'Units', num: true, render: (r) => number(r.units) },
                  { key: 'revenue', label: 'Revenue', num: true, render: (r) => money(r.revenue) },
                  {
                    key: 'share',
                    label: 'Share',
                    num: true,
                    value: (r) => r.revenue,
                    render: (r) => {
                      const total = categories.reduce((sum, c) => sum + (c.revenue || 0), 0);
                      return total ? `${((r.revenue / total) * 100).toFixed(1)}%` : '—';
                    },
                  },
                ]}
                rows={categories}
                rowKey={(r) => r.category}
                emptyText="No sales in this window."
              />
            </Section>
          </div>

          <Section title="Window insights" note="Derived from the loaded sales payload" icon="info">
            <div className="insight-grid">
              <InsightCard
                icon="arrowUp"
                tone="ok"
                label="Best revenue day"
                value={bestDay ? money(bestDay.revenue) : 'No sales'}
                detail={bestDay ? `${bestDay.date} · ${number(bestDay.units)} units` : 'No daily series'}
              />
              <InsightCard
                icon="sales"
                tone="info"
                label="Revenue per unit"
                value={money(revenuePerUnit)}
                detail="Blended across the window"
              />
              <InsightCard
                icon="benchmark"
                tone="warn"
                label="Average daily revenue"
                value={money(avgDailyRevenue)}
                detail={`Across ${daily.length} recorded day${daily.length === 1 ? '' : 's'}`}
              />
            </div>
          </Section>

          <FooterNote>All figures come from the validated sales service. The language model only narrates these numbers — it never generates them.</FooterNote>
        </>
      )}
    </div>
  );
}
