import React from 'react';
import { money, number, statusOf } from '../api.js';
import { ViewHead, Panel, DataTable, StatusBadge } from '../components/Primitives.jsx';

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
  { key: 'category', label: 'Category' },
  { key: 'price', label: 'Price', num: true, render: (r) => money(r.price) },
  { key: 'current_stock', label: 'On hand', num: true, render: (r) => number(r.current_stock) },
  { key: 'min_stock_threshold', label: 'Minimum', num: true, render: (r) => number(r.min_stock_threshold) },
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={statusOf(r)} /> },
  { key: 'total_units_sold', label: 'Units sold', num: true, render: (r) => number(r.total_units_sold) },
  { key: 'total_revenue', label: 'Revenue', num: true, render: (r) => money(r.total_revenue) },
  { key: 'supplier', label: 'Supplier', render: (r) => <span className="cell-sub">{r.supplier || '—'}</span> },
];

export default function Products({ data, onSelectProduct }) {
  const [search, setSearch] = React.useState('');
  const [category, setCategory] = React.useState('');
  const [status, setStatus] = React.useState('');

  const products = data.products || [];
  const categories = React.useMemo(
    () => [...new Set(products.map((p) => p.category).filter(Boolean))].sort(),
    [products],
  );

  const rows = React.useMemo(() => {
    const q = search.trim().toLowerCase();
    return products.filter((p) => {
      const s = statusOf(p);
      return (!category || p.category === category)
        && (!status || s === status)
        && (!q || [p.sku, p.name, p.category, p.supplier].some((v) => String(v || '').toLowerCase().includes(q)));
    });
  }, [products, search, category, status]);

  return (
    <div className="view">
      <ViewHead
        title="Products"
        subtitle="The full catalogue with live stock, thresholds, and sales performance."
        meta={`${number(rows.length)} of ${number(products.length)} products shown`}
      />
      <Panel flush>
        <div style={{ padding: '12px 16px 0' }}>
          <div className="toolbar">
            <div className="search">
              <input
                className="input"
                type="search"
                placeholder="Search by name, SKU, category, or supplier…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search products"
              />
            </div>
            <select className="select" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Filter by category">
              <option value="">All categories</option>
              {categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select className="select" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by stock status">
              <option value="">All statuses</option>
              <option value="ok">Healthy</option>
              <option value="low">Low stock</option>
              <option value="out">Out of stock</option>
            </select>
            {(search || category || status) && (
              <button
                className="btn sm ghost"
                onClick={() => { setSearch(''); setCategory(''); setStatus(''); }}
              >
                Clear filters
              </button>
            )}
          </div>
        </div>
        <DataTable columns={COLUMNS} rows={rows} rowKey={(r) => r.sku} onRowClick={onSelectProduct} />
      </Panel>
    </div>
  );
}
