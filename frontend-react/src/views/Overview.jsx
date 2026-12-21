import React from 'react';
import { api, money, number, statusOf } from '../api';
import { DataTable, StatusBadge, FooterNote } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  FilterBar,
  SearchInput,
  InsightCard,
  MiniBar,
  Alert,
  AlertAction,
  Segmented,
} from '../components/UI.jsx';
import { LineChart, BarChart, DoughnutChart, lineDataset, barDataset } from '../components/Charts.jsx';

// Dashboard-only palette: muted, coordinated hues that stay readable together.
const HEALTH_COLORS = { healthy: '#4f7c6b', low: '#b08a4f', out: '#9d6b62' };
const SALES_COLORS = { units: '#5d8197', revenue: '#2f7c73' };
const CHART_TEXT = { color: '#6b7d83', font: { family: "'IBM Plex Sans', 'Segoe UI', sans-serif", size: 10 } };
const CHART_GRID = 'rgba(223, 231, 229, 0.85)';

export default function Overview({
  data,
  mode,
  onSelectProduct,
  onNavigate,
  refreshing = false,
  onRefresh,
  lastLoadedAt,
  refreshError,
}) {
  const [search, setSearch] = React.useState('');
  const [filter, setFilter] = React.useState('');
  const [salesRange, setSalesRange] = React.useState(30);
  const [extendedSeries, setExtendedSeries] = React.useState(null);
  const [seriesState, setSeriesState] = React.useState({ loading: false, error: null });
  const [seriesRetry, setSeriesRetry] = React.useState(0);

  const summary = data.summary || {};
  const products = data.products || [];
  const out = data.out_of_stock || [];
  const low = (data.low_stock || []).filter((p) => p.current_stock > 0);

  const health = React.useMemo(() => {
    const counts = { ok: 0, low: 0, out: 0 };
    products.forEach((p) => {
      counts[statusOf({
        current_stock: Number(p.current_stock) || 0,
        min_stock_threshold: Number(p.min_stock_threshold) || 0,
      })] += 1;
    });
    return { healthy: counts.ok, low: counts.low, out: counts.out, total: products.length };
  }, [products]);

  const attention = React.useMemo(() => {
    const rows = [
      ...out.map((p) => ({ ...p, status: 'out' })),
      ...low.map((p) => ({ ...p, status: 'low' })),
    ];
    const q = search.trim().toLowerCase();
    return rows.filter((p) => {
      const matchesFilter = !filter || p.status === filter;
      const matchesSearch = !q || [p.sku, p.name, p.category].some((v) => String(v || '').toLowerCase().includes(q));
      return matchesFilter && matchesSearch;
    });
  }, [out, low, search, filter]);

  const daily30 = data.sales_daily_30d || [];
  const top = data.top_sellers || [];
  const units30 = daily30.reduce((sum, d) => sum + (d.units || 0), 0);
  const revenue30 = daily30.reduce((sum, d) => sum + (d.revenue || 0), 0);

  React.useEffect(() => {
    if (salesRange !== 90) return undefined;
    let cancelled = false;
    setExtendedSeries(null);
    setSeriesState({ loading: true, error: null });
    api.salesDaily(90)
      .then((result) => {
        if (cancelled) return;
        setExtendedSeries(result.series || []);
        setSeriesState({ loading: false, error: null });
      })
      .catch((err) => {
        if (!cancelled) setSeriesState({ loading: false, error: err.message });
      });
    return () => { cancelled = true; };
  }, [salesRange, data.generated_at, seriesRetry]);

  const salesSeries = React.useMemo(() => {
    if (salesRange === 90) return extendedSeries || [];
    return daily30.slice(-salesRange);
  }, [salesRange, extendedSeries, daily30]);
  const salesUnits = salesSeries.reduce((sum, d) => sum + (d.units || 0), 0);
  const salesRevenue = salesSeries.reduce((sum, d) => sum + (d.revenue || 0), 0);
  const seriesLoading = salesRange === 90 && seriesState.loading;
  const seriesError = salesRange === 90 ? seriesState.error : null;

  const categories = React.useMemo(() => {
    const map = new Map();
    products.forEach((p) => {
      const entry = map.get(p.category) || { category: p.category, revenue: 0, units: 0, products: 0 };
      entry.revenue += p.total_revenue || 0;
      entry.units += p.total_units_sold || 0;
      entry.products += 1;
      map.set(p.category, entry);
    });
    return [...map.values()].sort((a, b) => b.revenue - a.revenue);
  }, [products]);

  const restockGap = products.reduce((sum, p) => {
    if (statusOf(p) === 'ok') return sum;
    return sum + Math.max(0, (p.min_stock_threshold || 0) - (p.current_stock || 0));
  }, 0);
  const topCategory = categories[0] || null;
  const topSeller = top[0] || null;
  const healthPct = health.total ? Math.round((health.healthy / health.total) * 100) : 0;

  const attentionColumns = [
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
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'current_stock',
      label: 'On hand',
      num: true,
      render: (r) => (
        <div className="stock-inline">
          <span className="mono">{number(r.current_stock)}</span>
          <MiniBar
            value={r.current_stock}
            max={Math.max(1, r.min_stock_threshold)}
            tone={r.status === 'out' ? 'danger' : 'warn'}
          />
        </div>
      ),
    },
    { key: 'min_stock_threshold', label: 'Minimum', num: true, render: (r) => number(r.min_stock_threshold) },
    { key: 'price', label: 'Price', num: true, render: (r) => money(r.price) },
  ];

  const healthRows = [
    { label: 'Healthy', value: health.healthy, color: HEALTH_COLORS.healthy },
    { label: 'Low stock', value: health.low, color: HEALTH_COLORS.low },
    { label: 'Out of stock', value: health.out, color: HEALTH_COLORS.out },
  ];

  const todayLabel = new Date().toLocaleDateString(undefined, {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
  const hasOutOfStock = health.out > 0;
  const hasLowStock = health.low > 0;
  const lastRefreshLabel = lastLoadedAt
    ? lastLoadedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : null;

  return (
    <div className="view premium overview-view">
      <PageHeader
        eyebrow="AI Inventory Management Agent for E-commerce"
        title="Your inventory at a glance"
        subtitle="Monitor stock levels, sales performance and inventory decisions from one place."
        meta={`${todayLabel} · Data as of ${data.generated_at || '—'}`}
        actions={
          <>
            {refreshing ? (
              <span className="refresh-state"><span className="spinner mini" /> Refreshing…</span>
            ) : lastRefreshLabel ? (
              <span className="refresh-state">Updated {lastRefreshLabel}</span>
            ) : null}
            <button type="button" className="btn sm ghost" onClick={onRefresh} disabled={refreshing || !onRefresh}>
              <Icon name="refresh" /> Refresh
            </button>
            {!refreshError && mode !== 'live' && mode !== 'loading' && (
              <span className={`badge ${mode}`}>
                <span className="dot" /> {mode === 'snapshot' ? 'Offline snapshot' : 'Offline'}
              </span>
            )}
          </>
        }
      />

      {refreshError && (
        <Alert
          className="dashboard-refresh-error"
          variant="warning"
          compact
          title="Dashboard could not refresh"
          description={`${refreshError} Showing the last successful data${lastRefreshLabel ? ` from ${lastRefreshLabel}` : ''}.`}
          action={onRefresh ? <AlertAction onClick={onRefresh}>Try again</AlertAction> : null}
        />
      )}

      <Alert
        variant={hasOutOfStock ? 'critical' : hasLowStock ? 'warning' : 'success'}
        title={hasOutOfStock ? 'Stock needs attention' : hasLowStock ? 'Stock attention needed' : 'Inventory looks healthy'}
        description={
          hasOutOfStock
            ? `${health.out} product${health.out === 1 ? '' : 's'} currently have no stock and ${health.low} are below their minimum threshold. Review the attention queue or reorder recommendations.`
            : hasLowStock
              ? `${health.low} product${health.low === 1 ? '' : 's'} are below their minimum stock thresholds and may need replenishment.`
              : 'Every product is at or above its minimum stock level.'
        }
        action={
          hasOutOfStock || hasLowStock ? (
            <AlertAction onClick={() => onNavigate?.(hasOutOfStock ? 'reorder' : 'lowstock')}>
              {hasOutOfStock ? 'Review reorder advice' : 'View low stock'}
            </AlertAction>
          ) : null
        }
      />

      <MetricGrid>
        <MetricCard label="Total products" value={number(summary.total_products)} hint={`${categories.length} categories in catalogue`} icon="products" />
        <MetricCard label="Stock units" value={number(summary.total_stock_units)} hint="Across all products" icon="database" tone="info" />
        <MetricCard label="Low stock" value={number(health.low)} hint="Below minimum, still in stock" icon="lowstock" tone="warn" />
        <MetricCard label="Out of stock" value={number(health.out)} hint="Zero units available" icon="outofstock" tone="danger" />
        <MetricCard label="Inventory value" value={money(summary.inventory_value_at_price)} hint="At selling price" icon="sales" />
      </MetricGrid>

      <div className="split-main">
        <Section
          title="Sales activity"
          note={`Units and revenue · last ${salesRange} days`}
          icon="sales"
          actions={
            <>
              <Segmented
                label="Sales date range"
                value={salesRange}
                onChange={setSalesRange}
                options={[
                  { value: 7, label: '7D' },
                  { value: 30, label: '30D' },
                  { value: 90, label: '90D' },
                ]}
              />
              <span className="tag teal">{number(salesUnits)} units</span>
            </>
          }
        >
          {seriesLoading ? (
            <Alert
              variant="processing"
              compact
              title="Loading 90-day sales"
              description="Fetching the extended series from the sales API…"
            />
          ) : seriesError ? (
            <Alert
              variant="critical"
              compact
              title="Could not load the 90-day sales series"
              description={seriesError}
              action={<AlertAction onClick={() => setSeriesRetry((v) => v + 1)}>Try again</AlertAction>}
            />
          ) : salesSeries.length === 0 ? (
            <Alert
              variant="info"
              compact
              title="No sales data in this range"
              description="Try another date range or confirm the database contains sales records."
            />
          ) : (
            <>
              <LineChart
                labels={salesSeries.map((d) => String(d.date).slice(5))}
                datasets={[
                  lineDataset('Units sold', salesSeries.map((d) => d.units), SALES_COLORS.units),
                  {
                    ...lineDataset('Revenue', salesSeries.map((d) => d.revenue), SALES_COLORS.revenue, false),
                    yAxisID: 'y1',
                    borderWidth: 1.8,
                  },
                ]}
                options={{
                  plugins: {
                    legend: { labels: { ...CHART_TEXT, boxWidth: 8, boxHeight: 8, usePointStyle: true, pointStyle: 'rectRounded', padding: 16 } },
                  },
                  scales: {
                    x: { ticks: CHART_TEXT, grid: { color: CHART_GRID, drawTicks: false }, border: { display: false } },
                    y: { beginAtZero: true, ticks: CHART_TEXT, grid: { color: CHART_GRID, drawTicks: false }, border: { display: false } },
                    y1: {
                      position: 'right',
                      beginAtZero: true,
                      grid: { drawOnChartArea: false },
                      ticks: { ...CHART_TEXT, callback: (v) => `$${v}` },
                      border: { display: false },
                    },
                  },
                }}
              />
              <div className="chart-legend-note">
                <span className="legend-swatch"><i style={{ '--swatch': SALES_COLORS.units }} />Units sold</span>
                <span className="legend-swatch"><i style={{ '--swatch': SALES_COLORS.revenue }} />Revenue (right axis)</span>
                <span style={{ marginLeft: 'auto' }}>{money(salesRevenue)} in the window</span>
              </div>
            </>
          )}
        </Section>

        <Section
          title="Inventory health"
          note={`${healthPct}% healthy · ${health.total} products reconciled`}
          icon="dashboard"
        >
          <DoughnutChart
            height="chart-sm"
            labels={healthRows.map((r) => r.label)}
            values={healthRows.map((r) => r.value)}
            colors={healthRows.map((r) => r.color)}
          />
          <div className="health-list">
            {healthRows.map((row) => (
              <div className="health-row" key={row.label}>
                <span className="health-dot" style={{ background: row.color }} />
                <span className="health-label">{row.label}</span>
                <span className="health-count mono">{number(row.value)}</span>
                <span className="health-share">{health.total ? Math.round((row.value / health.total) * 100) : 0}%</span>
              </div>
            ))}
            <div className="health-row health-total">
              <span />
              <span className="health-label">Total products</span>
              <span className="health-count mono">{number(health.total)}</span>
              <span className="health-share">{health.total ? '100%' : '0%'}</span>
            </div>
          </div>
        </Section>
      </div>

      <Section
        title="Needs attention"
        note={`${out.length + low.length} flagged item${out.length + low.length === 1 ? '' : 's'} · click a row for its forecast`}
        icon="alert"
        flush
        actions={
          <>
            <button className="btn sm ghost" onClick={() => onNavigate?.('lowstock')}>Low stock</button>
            <button className="btn sm ghost" onClick={() => onNavigate?.('outofstock')}>Out of stock</button>
          </>
        }
      >
        <FilterBar>
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search by name, SKU, or category…"
            label="Search attention items"
          />
          <select className="select" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter by status">
            <option value="">All flagged items</option>
            <option value="out">Out of stock</option>
            <option value="low">Low stock</option>
          </select>
        </FilterBar>
        <DataTable
          columns={attentionColumns}
          rows={attention}
          rowKey={(r) => r.sku}
          onRowClick={onSelectProduct}
          emptyText="No items match the current filters."
        />
      </Section>

      <div className="split-2">
        <Section title="Top sellers" note="Lifetime units across ranked products" icon="topsellers">
          <BarChart
            horizontal
            labels={top.map((p) => p.name)}
            datasets={[barDataset('Units sold', top.map((p) => p.total_units), SALES_COLORS.revenue)]}
          />
        </Section>

        <Section title="Inventory insights" note="Signals derived from the current payload" icon="info">
          <div className="insight-grid">
            <InsightCard
              icon="topsellers"
              tone="teal"
              label="Top seller"
              value={topSeller ? topSeller.name : 'No sales yet'}
              detail={topSeller ? `${number(topSeller.total_units)} units · ${money(topSeller.total_revenue)}` : 'Ranking unavailable'}
              onClick={topSeller ? () => onNavigate?.('topsellers') : undefined}
            />
            <InsightCard
              icon="sales"
              tone="info"
              label="Revenue leader category"
              value={topCategory ? topCategory.category : 'No category data'}
              detail={topCategory ? `${money(topCategory.revenue)} lifetime revenue` : 'Category mix unavailable'}
              onClick={topCategory ? () => onNavigate?.('sales') : undefined}
            />
            <InsightCard
              icon="reorder"
              tone="warn"
              label="Restock gap"
              value={`${number(restockGap)} units`}
              detail="Needed to reach minimum levels"
              onClick={() => onNavigate?.('lowstock')}
            />
            <InsightCard
              icon="benchmark"
              tone="neutral"
              label="30-day revenue"
              value={money(revenue30)}
              detail={`${number(units30)} units sold`}
              onClick={() => onNavigate?.('sales')}
            />
          </div>
        </Section>
      </div>

      <FooterNote>
        Every figure is computed from SQLite through the validated service layer. The language model routes tools and narrates results; it never generates these numbers.
      </FooterNote>
    </div>
  );
}
