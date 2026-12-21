import React from 'react';
import { money, number } from '../api';
import { DataTable, FooterNote } from '../components/Primitives.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  Segmented,
  StatusPill,
  MiniBar,
} from '../components/UI.jsx';
import { BarChart, barDataset, PALETTE } from '../components/Charts.jsx';

export default function TopSellers({ data, onSelectProduct }) {
  const [metric, setMetric] = React.useState('units');

  const products = data.products || [];
  const top = data.top_sellers || [];
  const byId = React.useMemo(() => new Map(products.map((p) => [p.product_id, p])), [products]);
  const rows = React.useMemo(
    () => top.map((p) => ({ ...(byId.get(p.product_id) || {}), ...p })),
    [top, byId],
  );

  const totalUnits = rows.reduce((sum, p) => sum + (p.total_units || 0), 0);
  const totalRevenue = rows.reduce((sum, p) => sum + (p.total_revenue || 0), 0);
  const leaderShare = totalRevenue && rows[0] ? (rows[0].total_revenue / totalRevenue) * 100 : 0;
  const avgPerUnit = totalUnits ? totalRevenue / totalUnits : 0;

  const podium = rows.slice(0, 3);
  const columns = [
    {
      key: 'rank',
      label: '#',
      sortable: false,
      render: (_row, index) => <span className={`rank-badge rank-${Math.min(index + 1, 4)}`}>{index + 1}</span>,
    },
    {
      key: 'name',
      label: 'Product',
      render: (r) => (
        <>
          <div className="cell-name">{r.name}</div>
          <div className="cell-sub">{r.category}{r.sku ? ` · ${r.sku}` : ''}</div>
        </>
      ),
    },
    { key: 'total_units', label: 'Units sold', num: true, render: (r) => number(r.total_units) },
    { key: 'total_revenue', label: 'Revenue', num: true, render: (r) => money(r.total_revenue) },
    {
      key: 'share',
      label: 'Share of revenue',
      num: true,
      value: (r) => r.total_revenue,
      render: (r) => (
        <div className="share-cell">
          <span className="mono">{totalRevenue ? `${((r.total_revenue / totalRevenue) * 100).toFixed(1)}%` : '—'}</span>
          <MiniBar value={r.total_revenue} max={totalRevenue || 1} />
        </div>
      ),
    },
    {
      key: 'stock',
      label: 'Availability',
      render: (r) => {
        if (r.current_stock == null) return <span className="cell-sub">—</span>;
        const tone = r.current_stock === 0 ? 'danger' : r.current_stock < r.min_stock_threshold ? 'warn' : 'ok';
        const label = r.current_stock === 0 ? 'Out' : r.current_stock < r.min_stock_threshold ? 'Low' : 'Healthy';
        return <StatusPill tone={tone}>{label} · {number(r.current_stock)}</StatusPill>;
      },
    },
  ];

  return (
    <div className="view premium top-sellers-view">
      <PageHeader
        eyebrow="Analytics"
        title="Top sellers"
        subtitle="The products carrying the most volume and revenue in the recorded sales window."
        meta={`Top ${rows.length} products by units sold`}
      />

      <MetricGrid>
        <MetricCard label="Units sold" value={number(totalUnits)} hint="Across ranked products" icon="topsellers" />
        <MetricCard label="Revenue" value={money(totalRevenue)} hint="At recorded sale prices" icon="sales" tone="info" />
        <MetricCard label="Revenue per unit" value={money(avgPerUnit)} hint="Blended average" icon="benchmark" tone="warn" />
        <MetricCard label="Leader share" value={`${leaderShare.toFixed(1)}%`} hint={rows[0]?.name || 'No sales'} icon="dashboard" tone="ok" />
      </MetricGrid>

      <Section
        title="Performance by product"
        note={metric === 'units' ? 'Units sold' : 'Revenue generated'}
        icon="benchmark"
        actions={
          <Segmented
            label="Chart metric"
            value={metric}
            onChange={setMetric}
            options={[
              { value: 'units', label: 'Units' },
              { value: 'revenue', label: 'Revenue' },
            ]}
          />
        }
      >
        <BarChart
          horizontal
          height="chart-lg"
          labels={rows.map((p) => p.name)}
          datasets={[
            barDataset(
              metric === 'units' ? 'Units' : 'Revenue',
              rows.map((p) => (metric === 'units' ? p.total_units : p.total_revenue)),
              metric === 'units' ? PALETTE.accent : PALETTE.info,
            ),
          ]}
        />
      </Section>

      {podium.length > 0 && (
        <div className="split-3 podium-grid">
          {podium.map((p, index) => (
            <article className={`podium-card rank-${index + 1}`} key={p.product_id ?? p.name}>
              <div className="podium-rank">{index + 1}</div>
              <div className="podium-copy">
                <div className="podium-name">{p.name}</div>
                <div className="podium-category">{p.category}</div>
              </div>
              <div className="podium-value">{number(p.total_units)}</div>
              <div className="podium-label">units · {money(p.total_revenue)}</div>
            </article>
          ))}
        </div>
      )}

      <Section title="Ranked products" note="Click a row for product details" icon="products" flush>
        <DataTable
          columns={columns}
          rows={rows}
          rowKey={(r) => r.product_id ?? r.name}
          onRowClick={onSelectProduct}
        />
      </Section>

      <FooterNote>Rankings are computed from SQLite sales records, zero-filled for days with no sales.</FooterNote>
    </div>
  );
}
