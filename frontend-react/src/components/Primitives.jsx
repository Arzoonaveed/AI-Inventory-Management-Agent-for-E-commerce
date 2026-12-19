import React from 'react';
import Icon from './Icon.jsx';

export function StatCard({ label, value, hint, tone }) {
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className="stat-value" style={tone ? { color: tone } : undefined}>
        {value}
      </div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  );
}

export function ViewHead({ title, subtitle, actions, meta }) {
  return (
    <div className="view-head">
      <div>
        <h2 className="view-title">{title}</h2>
        {subtitle && <p className="view-sub">{subtitle}</p>}
        {meta && <div className="subtle" style={{ marginTop: 6 }}>{meta}</div>}
      </div>
      {actions && <div className="view-actions">{actions}</div>}
    </div>
  );
}

export function Panel({ title, note, children, flush = false, className = '' }) {
  return (
    <section className={`panel ${className}`}>
      {(title || note) && (
        <header className="panel-head">
          <h3 className="panel-title">{title}</h3>
          {note && <span className="panel-note">{note}</span>}
        </header>
      )}
      <div className={`panel-body ${flush ? 'flush' : ''}`}>{children}</div>
    </section>
  );
}

const STATUS_TONE = {
  ok: 'ok',
  low: 'low',
  out: 'out',
  critical: 'critical',
  high: 'high',
  medium: 'medium',
};

const STATUS_LABEL = {
  ok: 'OK',
  low: 'Low',
  out: 'Out',
  critical: 'Critical',
  high: 'High',
  medium: 'Medium',
};

/** Colour is always paired with the status word, never used alone. */
export function StatusBadge({ status, label }) {
  const key = String(status || '').toLowerCase();
  return (
    <span className={`badge ${STATUS_TONE[key] || 'info'}`}>
      {label ?? STATUS_LABEL[key] ?? key}
    </span>
  );
}

const PAGE_SIZE = 50;

/**
 * Sortable, paginated, scrollable table.
 * columns: { key, label, num, render, value, sortable }
 * Large datasets are paged (50 rows) instead of rendering thousands of rows.
 */
export function DataTable({ columns, rows, rowKey = (r) => r.sku ?? r.id, emptyText = 'No records to display.', onRowClick, compact = false }) {
  const [sort, setSort] = React.useState({ key: null, dir: 'asc' });
  const [page, setPage] = React.useState(0);

  const sorted = React.useMemo(() => {
    if (!sort.key) return rows;
    const column = columns.find((c) => c.key === sort.key);
    const get = column?.value ?? ((r) => r[sort.key]);
    return [...rows].sort((a, b) => {
      const av = get(a);
      const bv = get(b);
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      const result = typeof av === 'number' && typeof bv === 'number'
        ? av - bv
        : String(av).localeCompare(String(bv), undefined, { numeric: true });
      return sort.dir === 'asc' ? result : -result;
    });
  }, [rows, sort, columns]);

  const toggle = (key) => {
    setPage(0);
    setSort((s) => ({ key, dir: s.key === key && s.dir === 'asc' ? 'desc' : 'asc' }));
  };

  const pageCount = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount - 1);
  const pageRows = sorted.slice(currentPage * PAGE_SIZE, currentPage * PAGE_SIZE + PAGE_SIZE);

  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            {columns.map((col) => {
              const sortable = col.sortable !== false;
              return (
                <th
                  key={col.key}
                  className={`${col.num ? 'num' : ''} ${sortable ? 'sortable' : ''}`}
                  onClick={sortable ? () => toggle(col.key) : undefined}
                  onKeyDown={sortable ? (e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      toggle(col.key);
                    }
                  } : undefined}
                  tabIndex={sortable ? 0 : undefined}
                  aria-sort={sort.key === col.key ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}
                >
                  {col.label}
                  {sort.key === col.key && (
                    <span className="sort-indicator" aria-hidden="true">{sort.dir === 'asc' ? '↑' : '↓'}</span>
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.length === 0 ? (
            <tr className="empty-row">
              <td colSpan={columns.length}>{emptyText}</td>
            </tr>
          ) : (
            pageRows.map((row, index) => (
              <tr
                key={rowKey(row, currentPage * PAGE_SIZE + index)}
                className={onRowClick ? 'clickable' : ''}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
              >
                {columns.map((col) => (
                  <td key={col.key} className={col.num ? 'num' : ''}>
                    {col.render ? col.render(row, currentPage * PAGE_SIZE + index) : row[col.key]}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
      {!compact && sorted.length > 0 && (
        <div className="table-foot">
          <span>
            {sorted.length} row{sorted.length === 1 ? '' : 's'}
            {pageCount > 1 && ` · page ${currentPage + 1} of ${pageCount}`}
          </span>
          {pageCount > 1 && (
            <span className="table-pager">
              <button type="button" className="btn sm ghost" onClick={() => setPage(Math.max(0, currentPage - 1))} disabled={currentPage === 0}>
                Previous
              </button>
              <button type="button" className="btn sm ghost" onClick={() => setPage(Math.min(pageCount - 1, currentPage + 1))} disabled={currentPage >= pageCount - 1}>
                Next
              </button>
            </span>
          )}
        </div>
      )}
    </div>
  );
}

export function Loading({ label = 'Loading data…' }) {
  return (
    <div className="loading" role="status">
      <span className="spinner" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="error-state" role="alert">
      <Icon name="alert" size={24} />
      <strong>Could not load this view</strong>
      <span>{message}</span>
      {onRetry && (
        <button className="btn sm" onClick={onRetry}>
          <Icon name="refresh" /> Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children }) {
  return (
    <div className="empty-state">
      <Icon name="file" size={24} />
      <strong>{title}</strong>
      {children && <span>{children}</span>}
    </div>
  );
}

const FOCUSABLE = 'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])';

export function Modal({ title, onClose, children, footer, narrow = false }) {
  const dialogRef = React.useRef(null);
  const closeRef = React.useRef(null);
  const lastFocused = React.useRef(null);

  React.useEffect(() => {
    lastFocused.current = document.activeElement;
    closeRef.current?.focus();
    return () => lastFocused.current?.focus?.();
  }, []);

  React.useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') {
        onClose();
        return;
      }
      if (e.key !== 'Tab' || !dialogRef.current) return;
      // Keep focus inside the dialog while it is open.
      const nodes = [...dialogRef.current.querySelectorAll(FOCUSABLE)].filter((n) => n.offsetParent !== null);
      if (!nodes.length) return;
      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div
      className="modal-overlay"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div ref={dialogRef} className={`modal ${narrow ? 'narrow' : ''}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="modal-head">
          <h3 className="modal-title">{title}</h3>
          <button ref={closeRef} className="icon-button" onClick={onClose} aria-label="Close dialog">
            <Icon name="close" />
          </button>
        </header>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function FooterNote({ children }) {
  return <p className="footer-note">{children}</p>;
}
