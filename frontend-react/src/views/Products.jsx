import React from 'react';
import { money, number, statusOf } from '../api';
import { DataTable, FooterNote } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';
import ProductFormModal from '../components/ProductFormModal.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  FilterBar,
  SearchInput,
  StatusPill,
  Tag,
  MiniBar,
  Alert,
} from '../components/UI.jsx';

const STATUS_LABEL = { ok: 'Healthy', low: 'Low stock', out: 'Out of stock' };
const STATUS_TONE = { ok: 'ok', low: 'warn', out: 'danger' };

export default function Products({ data, onSelectProduct, onNavigate, onChanged }) {
  const [search, setSearch] = React.useState('');
  const [category, setCategory] = React.useState('');
  const [status, setStatus] = React.useState('');
  const [formState, setFormState] = React.useState({ open: false, product: null });
  const [notice, setNotice] = React.useState('');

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

  const counts = React.useMemo(() => products.reduce((acc, p) => {
    acc[statusOf(p)] += 1;
    return acc;
  }, { ok: 0, low: 0, out: 0 }), [products]);

  const catalogueValue = products.reduce((sum, p) => sum + (p.price || 0) * (p.current_stock || 0), 0);
  const lifetimeRevenue = products.reduce((sum, p) => sum + (p.total_revenue || 0), 0);
  const hasFilters = Boolean(search || category || status);

  const columns = [
    {
      key: 'name',
      label: 'Product',
      render: (r) => (
        <>
          <div className="cell-name">{r.name}</div>
          <div className="cell-sub">{r.sku}</div>
        </>
      ),
    },
    { key: 'category', label: 'Category', render: (r) => <Tag>{r.category}</Tag> },
    {
      key: 'current_stock',
      label: 'On hand',
      num: true,
      render: (r) => (
        <div className="stock-inline">
          <span className="mono">{number(r.current_stock)}</span>
          <MiniBar
            value={r.current_stock}
            max={Math.max(1, r.min_stock_threshold, r.current_stock)}
            tone={statusOf(r) === 'ok' ? 'ok' : statusOf(r) === 'low' ? 'warn' : 'danger'}
          />
          <span className="cell-sub">min {number(r.min_stock_threshold)}</span>
        </div>
      ),
    },
    { key: 'price', label: 'Price', num: true, render: (r) => money(r.price) },
    {
      key: 'status',
      label: 'Status',
      render: (r) => {
        const s = statusOf(r);
        return <StatusPill tone={STATUS_TONE[s]}>{STATUS_LABEL[s]}</StatusPill>;
      },
    },
    { key: 'total_units_sold', label: 'Units sold', num: true, render: (r) => number(r.total_units_sold) },
    { key: 'total_revenue', label: 'Revenue', num: true, render: (r) => money(r.total_revenue) },
    { key: 'supplier', label: 'Supplier', render: (r) => <span className="cell-sub">{r.supplier || '—'}</span> },
    {
      key: 'actions',
      label: 'Actions',
      sortable: false,
      render: (r) => (
        <button
          type="button"
          className="btn sm ghost row-action"
          onClick={(event) => {
            event.stopPropagation();
            setFormState({ open: true, product: r });
          }}
          aria-label={`Edit ${r.name}`}
        >
          <Icon name="settings" size={13} /> Edit
        </button>
      ),
    },
  ];

  return (
    <div className="view premium products-view">
      <PageHeader
        eyebrow="Operations"
        title="Product catalogue"
        subtitle="Every SKU with live stock, thresholds, pricing, supplier, and sales performance. Open a row to inspect its demand forecast."
        meta={`${number(rows.length)} of ${number(products.length)} products shown`}
        actions={
          <>
            <button className="btn sm primary" onClick={() => setFormState({ open: true, product: null })}>
              <Icon name="plus" /> Add product
            </button>
            <button className="btn sm ghost" onClick={() => onNavigate?.('lowstock')}>Low stock</button>
            <button className="btn sm ghost" onClick={() => onNavigate?.('reorder')}>Reorder advice</button>
          </>
        }
      />

      {notice && (
        <Alert
          variant="success"
          title="Product saved"
          description={notice}
          dismissible
          onDismiss={() => setNotice('')}
        />
      )}

      <MetricGrid>
        <MetricCard label="Products" value={number(products.length)} hint={`${categories.length} categories`} icon="products" />
        <MetricCard label="Healthy" value={number(counts.ok)} hint="At or above minimum" icon="check" tone="ok" />
        <MetricCard label="Low stock" value={number(counts.low)} hint="Below minimum" icon="lowstock" tone="warn" />
        <MetricCard label="Out of stock" value={number(counts.out)} hint="Zero units" icon="outofstock" tone="danger" />
        <MetricCard label="Catalogue value" value={money(catalogueValue)} hint="On hand × selling price" icon="database" tone="info" />
        <MetricCard label="Lifetime revenue" value={money(lifetimeRevenue)} hint="Recorded sales" icon="sales" />
      </MetricGrid>

      <Section
        title="All products"
        note="Sortable and paginated · click any row for details"
        icon="products"
        flush
      >
        <FilterBar
          end={hasFilters ? (
            <button className="btn sm ghost" onClick={() => { setSearch(''); setCategory(''); setStatus(''); }}>
              Clear filters
            </button>
          ) : null}
        >
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search by name, SKU, category, or supplier…"
            label="Search products"
          />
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
        </FilterBar>

        <DataTable columns={columns} rows={rows} rowKey={(r) => r.sku} onRowClick={onSelectProduct} />
      </Section>

      <FooterNote>
        Stock status uses each product&apos;s configured minimum threshold. Supplier and sales fields come directly from SQLite.
      </FooterNote>

      {formState.open && (
        <ProductFormModal
          product={formState.product}
          onClose={() => setFormState({ open: false, product: null })}
          onSaved={(saved) => {
            setFormState({ open: false, product: null });
            setNotice(`${saved.name} (${saved.sku}) was saved with ${number(saved.current_stock)} units in stock.`);
            onChanged?.();
          }}
        />
      )}
    </div>
  );
}
