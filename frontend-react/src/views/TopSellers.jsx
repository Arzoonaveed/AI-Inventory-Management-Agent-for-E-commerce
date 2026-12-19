import React from 'react';
import { money, number } from '../api.js';
import { ViewHead, Panel, DataTable, FooterNote } from '../components/Primitives.jsx';
import { BarChart, barDataset, PALETTE } from '../components/Charts.jsx';

const COLUMNS = [
  { key: 'rank', label: '#', sortable: false, render: (_row, index) => index + 1 },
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
  { key: 'total_units', label: 'Units sold', num: true, render: (r) => number(r.total_units) },
  { key: 'total_revenue', label: 'Revenue', num: true, render: (r) => money(r.total_revenue) },
  {
    key: 'share',
    label: 'Share of revenue',
    num: true,
    value: (r) => r.total_revenue,
    render: (r) => {
      const total = (r.__total || 0);
      return total ? `${((r.total_revenue / total) * 100).toFixed(1)}%` : '—';
    },
  },
];

export default function TopSellers({ data }) {
  const top = data.top_sellers || [];
  const totalRevenue = top.reduce((sum, p) => sum + (p.total_revenue || 0), 0);
  const rows = top.map((p) => ({ ...p, __total: totalRevenue }));

  return (
    <div className="view">
      <ViewHead
        title="Top sellers"
        subtitle="Highest-volume products across the recorded sales window."
        meta={`Top ${top.length} products by units sold`}
      />
      <div className="grid stats">
        <div className="stat-card">
          <div className="stat-label">Units sold (top 10)</div>
          <div className="stat-value">{number(top.reduce((s, p) => s + (p.total_units || 0), 0))}</div>
          <div className="stat-hint">Across ranked products</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Revenue (top 10)</div>
          <div className="stat-value">{money(totalRevenue)}</div>
          <div className="stat-hint">At recorded sale prices</div>
        </div>
      </div>
      <Panel title="Units sold by product" note="All-time ranking">
        <BarChart
          horizontal
          height="chart-lg"
          labels={top.map((p) => p.name)}
          datasets={[barDataset('Units', top.map((p) => p.total_units), PALETTE.accent)]}
        />
      </Panel>
      <Panel title="Ranked products" flush>
        <DataTable columns={COLUMNS} rows={rows} rowKey={(r) => r.product_id ?? r.name} />
      </Panel>
      <FooterNote>Rankings are computed from SQLite sales records, zero-filled for days with no sales.</FooterNote>
    </div>
  );
}
