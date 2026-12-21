import React from 'react';
import { money, number, statusOf } from '../api';
import { DataTable, FooterNote } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  FilterBar,
  SearchInput,
  StatusPill,
  MiniBar,
  Alert,
  AlertAction,
} from '../components/UI.jsx';

const STATUS_LABEL = { ok: 'Healthy', low: 'Low stock', out: 'Out of stock' };
const STATUS_TONE = { ok: 'ok', low: 'warn', out: 'danger' };

function StockColumns() {
  return [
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
    {
      key: 'status',
      label: 'Status',
      render: (r) => {
        const s = statusOf(r);
        return <StatusPill tone={STATUS_TONE[s]}>{STATUS_LABEL[s]}</StatusPill>;
      },
    },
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
            tone={r.current_stock === 0 ? 'danger' : 'warn'}
          />
        </div>
      ),
    },
    { key: 'min_stock_threshold', label: 'Minimum', num: true, render: (r) => number(r.min_stock_threshold) },
    {
      key: 'gap',
      label: 'Gap to minimum',
      num: true,
      value: (r) => r.min_stock_threshold - r.current_stock,
      render: (r) => <strong className="mono">{number(Math.max(0, r.min_stock_threshold - r.current_stock))}</strong>,
    },
    { key: 'price', label: 'Price', num: true, render: (r) => money(r.price) },
  ];
}

export function LowStock({ data, onSelectProduct, onNavigate }) {
  const [search, setSearch] = React.useState('');
  const [category, setCategory] = React.useState('');
  const [includeOut, setIncludeOut] = React.useState(false);

  const all = data.low_stock || [];
  const categories = React.useMemo(
    () => [...new Set(all.map((p) => p.category).filter(Boolean))].sort(),
    [all],
  );
  const rows = React.useMemo(() => {
    const q = search.trim().toLowerCase();
    return all.filter((p) => (includeOut || p.current_stock > 0)
      && (!category || p.category === category)
      && (!q || [p.sku, p.name, p.category].some((v) => String(v || '').toLowerCase().includes(q))));
  }, [all, search, includeOut, category]);

  const inStock = all.filter((p) => p.current_stock > 0);
  const gap = rows.reduce((sum, p) => sum + Math.max(0, p.min_stock_threshold - p.current_stock), 0);
  const valueAtRisk = rows.reduce((sum, p) => sum + Math.max(0, p.min_stock_threshold - p.current_stock) * (p.price || 0), 0);

  return (
    <div className="view premium low-stock-view">
      <PageHeader
        eyebrow="Operations · Monitoring"
        title="Low stock watch"
        subtitle="Products that still have units but sit below their minimum threshold. This is the replenishment queue before availability turns critical."
        meta={`${rows.length} product${rows.length === 1 ? '' : 's'} matching the current filters`}
        actions={<button className="btn sm" onClick={() => onNavigate?.('reorder')}><Icon name="reorder" /> Reorder advice</button>}
      />

      <MetricGrid>
        <MetricCard label="Low stock" value={number(inStock.length)} hint="Below minimum, still available" icon="lowstock" tone="warn" />
        <MetricCard label="In this view" value={number(rows.length)} hint={includeOut ? 'Includes out-of-stock' : 'Excludes out-of-stock'} icon="filter" tone="info" />
        <MetricCard label="Units to minimum" value={number(gap)} hint="To reach configured thresholds" icon="arrowUp" tone="warn" />
        <MetricCard label="Value at risk" value={money(valueAtRisk)} hint="Gap × selling price" icon="sales" tone="danger" />
      </MetricGrid>

      {inStock.length > 0 ? (
        <Alert
          variant="warning"
          title="Stock attention needed"
          description={`${inStock.length} product${inStock.length === 1 ? ' is' : 's are'} below the minimum stock threshold but still have units available. Replenishment will keep availability ahead of demand.`}
          action={<AlertAction onClick={() => onNavigate?.('reorder')}>Review reorder advice</AlertAction>}
        />
      ) : (
        <Alert
          variant="success"
          title="No low-stock products"
          description="Every product with available stock is at or above its minimum threshold."
        />
      )}

      <Section title="Below-threshold products" note="Click a row for its demand forecast" icon="lowstock" flush>
        <FilterBar>
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search low-stock items…"
            label="Search low-stock items"
          />
          <select className="select" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Filter by category">
            <option value="">All categories</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <label className="checkbox">
            <input type="checkbox" checked={includeOut} onChange={(e) => setIncludeOut(e.target.checked)} />
            Include out-of-stock items
          </label>
        </FilterBar>
        <DataTable
          columns={StockColumns()}
          rows={rows}
          rowKey={(r) => r.sku}
          onRowClick={onSelectProduct}
          emptyText="No low-stock products match this search."
        />
      </Section>

      <FooterNote>Thresholds come from each product&apos;s configured minimum stock level. Click a row for its forecast.</FooterNote>
    </div>
  );
}

export function OutOfStock({ data, onSelectProduct, onNavigate }) {
  const [search, setSearch] = React.useState('');
  const [category, setCategory] = React.useState('');

  const productsBySku = React.useMemo(
    () => new Map((data.products || []).map((p) => [p.sku, p])),
    [data.products],
  );
  const all = React.useMemo(
    () => (data.out_of_stock || []).map((p) => ({ ...p, supplier: productsBySku.get(p.sku)?.supplier || '' })),
    [data.out_of_stock, productsBySku],
  );
  const categories = React.useMemo(
    () => [...new Set(all.map((p) => p.category).filter(Boolean))].sort(),
    [all],
  );
  const rows = React.useMemo(() => {
    const q = search.trim().toLowerCase();
    return all.filter((p) => (!category || p.category === category)
      && (!q || [p.sku, p.name, p.category, p.supplier].some((v) => String(v || '').toLowerCase().includes(q))));
  }, [all, search, category]);

  const suppliers = new Set(all.map((p) => p.supplier).filter(Boolean));
  const unitsToRestart = all.reduce((sum, p) => sum + (p.min_stock_threshold || 0), 0);
  const lostValue = all.reduce((sum, p) => sum + (p.min_stock_threshold || 0) * (p.price || 0), 0);

  const columns = [
    ...StockColumns().filter((c) => !['status', 'gap'].includes(c.key)),
    { key: 'supplier', label: 'Supplier', render: (r) => <span className="cell-sub">{r.supplier || '—'}</span> },
    {
      key: 'status',
      label: 'Availability',
      render: () => <StatusPill tone="danger">Unavailable</StatusPill>,
    },
  ];

  return (
    <div className="view premium out-of-stock-view">
      <PageHeader
        eyebrow="Operations · Critical availability"
        title="Out of stock"
        subtitle="SKUs at zero units. These cannot fulfil orders, so they sit at the top of the replenishment priority list."
        meta={`${rows.length} product${rows.length === 1 ? '' : 's'} at zero units`}
        actions={<button className="btn sm danger" onClick={() => onNavigate?.('reorder')}><Icon name="reorder" /> Review reorder advice</button>}
      />

      <MetricGrid>
        <MetricCard label="SKUs unavailable" value={number(all.length)} hint="Zero units on hand" icon="outofstock" tone="danger" />
        <MetricCard label="Suppliers affected" value={number(suppliers.size)} hint="Distinct suppliers" icon="database" tone="warn" />
        <MetricCard label="Units to restart" value={number(unitsToRestart)} hint="Sum of minimum thresholds" icon="arrowUp" tone="warn" />
        <MetricCard label="Value at minimum" value={money(lostValue)} hint="At selling price" icon="sales" tone="info" />
      </MetricGrid>

      {all.length > 0 ? (
        <Alert
          variant="critical"
          title="Zero availability"
          description={`${all.length} product${all.length === 1 ? '' : 's'} currently have no stock and cannot fulfil orders. Review reorder recommendations before the next order cycle.`}
          action={<AlertAction onClick={() => onNavigate?.('reorder')}>Review reorder advice</AlertAction>}
          meta={<><span className="tag">{suppliers.size} supplier{suppliers.size === 1 ? '' : 's'} affected</span></>}
        />
      ) : (
        <Alert
          variant="success"
          title="No out-of-stock products"
          description="Every product currently has at least one unit available."
        />
      )}

      <Section title="Unavailable products" note="Supplier shown where the catalogue provides it" icon="outofstock" flush>
        <FilterBar>
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search out-of-stock items…"
            label="Search out-of-stock items"
          />
          <select className="select" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Filter by category">
            <option value="">All categories</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </FilterBar>
        <DataTable
          columns={columns}
          rows={rows}
          rowKey={(r) => r.sku}
          onRowClick={onSelectProduct}
          emptyText="No out-of-stock products match this search."
        />
      </Section>

      <FooterNote>Availability is read directly from the inventory table — never inferred by the language model.</FooterNote>
    </div>
  );
}
