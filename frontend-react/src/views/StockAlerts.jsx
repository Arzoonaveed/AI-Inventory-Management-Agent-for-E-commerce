import React from 'react';
import { money, number, statusOf } from '../api.js';
import { ViewHead, Panel, DataTable, StatusBadge, FooterNote } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';

const COLUMNS = [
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
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={statusOf(r)} /> },
  { key: 'current_stock', label: 'On hand', num: true, render: (r) => number(r.current_stock) },
  { key: 'min_stock_threshold', label: 'Minimum', num: true, render: (r) => number(r.min_stock_threshold) },
  {
    key: 'gap',
    label: 'Gap to minimum',
    num: true,
    value: (r) => r.min_stock_threshold - r.current_stock,
    render: (r) => number(Math.max(0, r.min_stock_threshold - r.current_stock)),
  },
  { key: 'price', label: 'Price', num: true, render: (r) => money(r.price) },
];

function StockTable({ rows, search, onSelectProduct, kind }) {
  return (
    <DataTable
      columns={COLUMNS}
      rows={rows}
      rowKey={(r) => r.sku}
      onRowClick={onSelectProduct}
      emptyText={`No ${kind} products match this search.`}
    />
  );
}

export function LowStock({ data, onSelectProduct }) {
  const [search, setSearch] = React.useState('');
  const [includeOut, setIncludeOut] = React.useState(false);

  const all = data.low_stock || [];
  const rows = React.useMemo(() => {
    const q = search.trim().toLowerCase();
    return all.filter((p) => (includeOut || p.current_stock > 0)
      && (!q || [p.sku, p.name, p.category].some((v) => String(v || '').toLowerCase().includes(q))));
  }, [all, search, includeOut]);

  return (
    <div className="view">
      <ViewHead
        title="Low stock"
        subtitle="Products below their minimum stock threshold, ordered by units on hand."
        meta={`${rows.length} product${rows.length === 1 ? '' : 's'} below threshold`}
      />
      <div className="banner warn">
        <Icon name="lowstock" />
        <div><strong>Replenishment queue. </strong>These items still have stock, but will breach their threshold at the current sales rate.</div>
      </div>
      <Panel flush>
        <div style={{ padding: '12px 16px 0' }}>
          <div className="toolbar">
            <div className="search">
              <input
                className="input"
                type="search"
                placeholder="Search low-stock items…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search low-stock items"
              />
            </div>
            <label className="checkbox">
              <input type="checkbox" checked={includeOut} onChange={(e) => setIncludeOut(e.target.checked)} />
              Include out-of-stock items
            </label>
          </div>
        </div>
        <StockTable rows={rows} search={search} onSelectProduct={onSelectProduct} kind="low-stock" />
      </Panel>
      <FooterNote>Thresholds come from each product's configured minimum stock level. Click a row for its forecast.</FooterNote>
    </div>
  );
}

export function OutOfStock({ data, onSelectProduct }) {
  const [search, setSearch] = React.useState('');
  const rows = React.useMemo(() => {
    const q = search.trim().toLowerCase();
    return (data.out_of_stock || []).filter((p) =>
      !q || [p.sku, p.name, p.category].some((v) => String(v || '').toLowerCase().includes(q)));
  }, [data.out_of_stock, search]);

  return (
    <div className="view">
      <ViewHead
        title="Out of stock"
        subtitle="Products with zero units available — the highest-priority replenishment queue."
        meta={`${rows.length} product${rows.length === 1 ? '' : 's'} at zero units`}
      />
      <div className="banner">
        <Icon name="alert" />
        <div><strong>Zero availability. </strong>These SKUs cannot fulfil orders. Review reorder advice for recommended quantities.</div>
      </div>
      <Panel flush>
        <div style={{ padding: '12px 16px 0' }}>
          <div className="toolbar">
            <div className="search">
              <input
                className="input"
                type="search"
                placeholder="Search out-of-stock items…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search out-of-stock items"
              />
            </div>
          </div>
        </div>
        <StockTable rows={rows} search={search} onSelectProduct={onSelectProduct} kind="out-of-stock" />
      </Panel>
      <FooterNote>Availability is read directly from the inventory table — never inferred by the language model.</FooterNote>
    </div>
  );
}
