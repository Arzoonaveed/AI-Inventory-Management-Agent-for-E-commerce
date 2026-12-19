import React from 'react';
import { money, number } from '../api.js';
import { StatCard, ViewHead, Panel, DataTable, StatusBadge, FooterNote } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';
import { LineChart, BarChart, lineDataset, barDataset, PALETTE } from '../components/Charts.jsx';

export default function Overview({ data, mode, onSelectProduct }) {
  const [search, setSearch] = React.useState('');
  const [filter, setFilter] = React.useState('');

  const summary = data.summary;
  const out = data.out_of_stock || [];
  const low = (data.low_stock || []).filter((p) => p.current_stock > 0);
  const attention = React.useMemo(() => {
    const rows = [...out.map((p) => ({ ...p, status: 'out' })), ...low.map((p) => ({ ...p, status: 'low' }))];
    const q = search.trim().toLowerCase();
    return rows.filter((p) => {
      const matchesFilter = !filter || p.status === filter;
      const matchesSearch = !q || [p.sku, p.name, p.category].some((v) => String(v || '').toLowerCase().includes(q));
      return matchesFilter && matchesSearch;
    });
  }, [out, low, search, filter]);

  const daily = data.sales_daily_30d || [];
  const top = data.top_sellers || [];

  const attentionColumns = [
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
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    { key: 'current_stock', label: 'On hand', num: true, render: (r) => number(r.current_stock) },
    { key: 'min_stock_threshold', label: 'Minimum', num: true, render: (r) => number(r.min_stock_threshold) },
    { key: 'price', label: 'Price', num: true, render: (r) => money(r.price) },
  ];

  return (
    <div className="view">
      <ViewHead
        title="Inventory overview"
        subtitle="Live stock position, demand signal, and the items that need a decision today."
        meta={`Snapshot generated ${data.generated_at || '—'}`}
        actions={
          <>
            <span className={`badge ${mode}`}>
              <span className="dot" /> {mode === 'live' ? 'Live data' : 'Offline snapshot'}
            </span>
          </>
        }
      />

      {summary.out_of_stock_count > 0 ? (
        <div className="banner" role="status">
          <Icon name="alert" />
          <div>
            <strong>Action required. </strong>
            {summary.out_of_stock_count} product{summary.out_of_stock_count === 1 ? '' : 's'} are out of stock and{' '}
            {summary.low_stock_count} are running low. Review the flagged items below.
          </div>
        </div>
      ) : summary.low_stock_count > 0 ? (
        <div className="banner warn" role="status">
          <Icon name="alert" />
          <div>
            <strong>Attention. </strong>
            {summary.low_stock_count} product{summary.low_stock_count === 1 ? '' : 's'} are below their minimum stock level.
          </div>
        </div>
      ) : (
        <div className="banner info" role="status">
          <Icon name="check" />
          <div><strong>All clear. </strong>Every product is at or above its minimum stock level.</div>
        </div>
      )}

      <div className="grid stats">
        <StatCard label="Total products" value={number(summary.total_products)} hint="In catalogue" />
        <StatCard label="Stock units" value={number(summary.total_stock_units)} hint="Across all products" />
        <StatCard label="Low stock" value={number(summary.low_stock_count)} hint="Below minimum" tone="var(--warn)" />
        <StatCard label="Out of stock" value={number(summary.out_of_stock_count)} hint="Zero units available" tone="var(--danger)" />
        <StatCard label="Inventory value" value={money(summary.inventory_value_at_price)} hint="At selling price" />
      </div>

      <Panel
        title="Needs attention"
        note={`${out.length + low.length} flagged item${out.length + low.length === 1 ? '' : 's'}`}
        flush
      >
        <div style={{ padding: '12px 16px 0' }}>
          <div className="toolbar">
            <div className="search">
              <input
                className="input"
                type="search"
                placeholder="Search by name, SKU, or category…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search attention items"
              />
            </div>
            <select className="select" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter by status">
              <option value="">All flagged items</option>
              <option value="out">Out of stock</option>
              <option value="low">Low stock</option>
            </select>
          </div>
        </div>
        <DataTable
          columns={attentionColumns}
          rows={attention}
          rowKey={(r) => r.sku}
          onRowClick={onSelectProduct}
          emptyText="No items match the current filters."
        />
      </Panel>

      <div className="grid charts">
        <Panel title="Sales activity" note="Last 30 days" className="">
          <LineChart
            labels={daily.map((d) => String(d.date).slice(5))}
            datasets={[
              lineDataset('Units sold', daily.map((d) => d.units), PALETTE.info),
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
                  position: 'right',
                  beginAtZero: true,
                  grid: { drawOnChartArea: false },
                  ticks: { color: PALETTE.ink, font: { size: 10 }, callback: (v) => `$${v}` },
                },
              },
            }}
          />
          <FooterNote>Units and revenue are aggregated from recorded sales. Missing days are shown as zero.</FooterNote>
        </Panel>

        <Panel title="Top sellers" note="By lifetime units">
          <BarChart
            horizontal
            labels={top.map((p) => p.name)}
            datasets={[barDataset('Units sold', top.map((p) => p.total_units), PALETTE.accent)]}
          />
          <FooterNote>Click any flagged product above to inspect its demand forecast.</FooterNote>
        </Panel>
      </div>
    </div>
  );
}
