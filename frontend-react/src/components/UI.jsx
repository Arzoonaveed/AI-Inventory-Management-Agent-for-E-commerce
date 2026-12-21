import React from 'react';
import Icon from './Icon.jsx';

export function PageHeader({ eyebrow, title, subtitle, meta, actions }) {
  return (
    <header className="page-header">
      <div className="page-header-main">
        {eyebrow && <div className="page-eyebrow">{eyebrow}</div>}
        <h2 className="page-title">{title}</h2>
        {subtitle && <p className="page-sub">{subtitle}</p>}
        {meta && <div className="page-meta">{meta}</div>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function MetricGrid({ children, className = '' }) {
  return <div className={`metric-grid ${className}`}>{children}</div>;
}

export function MetricCard({ label, value, hint, icon, tone = 'teal', foot }) {
  return (
    <article className={`metric-card tone-${tone}`}>
      <div className="metric-top">
        <span className="metric-label">{label}</span>
        {icon && (
          <span className="metric-icon">
            <Icon name={icon} size={17} />
          </span>
        )}
      </div>
      <div className="metric-value">{value}</div>
      {hint && <div className="metric-hint">{hint}</div>}
      {foot && <div className="metric-foot">{foot}</div>}
    </article>
  );
}

export function Section({
  title,
  note,
  icon,
  actions,
  children,
  flush = false,
  className = '',
  bodyClassName = '',
}) {
  return (
    <section className={`section ${className}`}>
      {(title || note || actions) && (
        <header className="section-head">
          <div className="section-title-wrap">
            {icon && <span className="section-icon"><Icon name={icon} size={16} /></span>}
            <div>
              {title && <h3 className="section-title">{title}</h3>}
              {note && <div className="section-note">{note}</div>}
            </div>
          </div>
          {actions && <div className="section-actions">{actions}</div>}
        </header>
      )}
      <div className={`section-body ${flush ? 'flush' : ''} ${bodyClassName}`}>{children}</div>
    </section>
  );
}

export function FilterBar({ children, end }) {
  return (
    <div className="filter-bar">
      <div className="filter-bar-fields">{children}</div>
      {end && <div className="filter-bar-end">{end}</div>}
    </div>
  );
}

export function SearchInput({ value, onChange, placeholder, label }) {
  return (
    <div className="search-field">
      <Icon name="search" size={15} />
      <input
        className="input"
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={label || placeholder}
      />
    </div>
  );
}

export function Segmented({ options, value, onChange, label }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((option) => (
        <button
          type="button"
          key={option.value}
          className={option.value === value ? 'active' : ''}
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.icon && <Icon name={option.icon} size={13} />}
          {option.label}
        </button>
      ))}
    </div>
  );
}

const TONES = {
  ok: 'ok',
  healthy: 'ok',
  success: 'ok',
  low: 'warn',
  warn: 'warn',
  warning: 'warn',
  medium: 'warn',
  high: 'warn',
  out: 'danger',
  critical: 'danger',
  danger: 'danger',
  error: 'danger',
  failed: 'danger',
  info: 'info',
  running: 'info',
  neutral: 'neutral',
};

export function StatusPill({ tone = 'neutral', children, dot = true }) {
  const key = TONES[String(tone).toLowerCase()] || 'neutral';
  return (
    <span className={`status-pill ${key}`}>
      {dot && <span className="status-dot" />}
      {children}
    </span>
  );
}

export function Tag({ children, tone = 'neutral' }) {
  return <span className={`tag ${tone}`}>{children}</span>;
}

const ALERT_ICONS = {
  critical: 'alert',
  warning: 'alert',
  success: 'check',
  info: 'info',
  processing: 'refresh',
};

export function Alert({
  variant = 'info',
  title,
  description,
  children,
  icon,
  action,
  dismissible = false,
  onDismiss,
  compact = false,
  className = '',
  meta,
}) {
  const role = variant === 'critical' ? 'alert' : 'status';
  return (
    <div className={`alert alert-${variant} ${compact ? 'compact' : ''} ${className}`} role={role}>
      <span className="alert-icon">
        <Icon name={icon || ALERT_ICONS[variant] || 'info'} size={compact ? 14 : 16} />
      </span>
      <div className="alert-copy">
        {title && <div className="alert-title">{title}</div>}
        {description && <div className="alert-description">{description}</div>}
        {children}
        {meta && <div className="alert-meta">{meta}</div>}
      </div>
      {action && <div className="alert-actions">{action}</div>}
      {dismissible && (
        <button type="button" className="alert-dismiss" onClick={onDismiss} aria-label="Dismiss notification">
          <Icon name="close" size={13} />
        </button>
      )}
    </div>
  );
}

export function AlertAction({ children, onClick }) {
  return (
    <button type="button" className="alert-action" onClick={onClick}>
      {children}
      <Icon name="chevronRight" size={12} />
    </button>
  );
}

export function MiniBar({ value, max = 100, tone = 'teal' }) {
  const safeMax = Number(max) > 0 ? Number(max) : 1;
  const pct = Math.max(0, Math.min(100, (Number(value) || 0) / safeMax * 100));
  return (
    <div className={`mini-bar tone-${tone}`} aria-hidden="true">
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

export function ProgressBar({ value, tone = 'teal', label }) {
  const pct = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div
      className={`progress-bar tone-${tone}`}
      role="progressbar"
      aria-valuenow={Math.round(pct)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label || 'Progress'}
    >
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

export function InsightCard({ icon, tone = 'teal', label, value, detail, onClick }) {
  const Tag = onClick ? 'button' : 'div';
  return (
    <Tag type={onClick ? 'button' : undefined} className={`insight-card tone-${tone}`} onClick={onClick}>
      <span className="insight-icon"><Icon name={icon} size={17} /></span>
      <span className="insight-copy">
        <span className="insight-label">{label}</span>
        <span className="insight-value">{value}</span>
        {detail && <span className="insight-detail">{detail}</span>}
      </span>
      {onClick && <Icon name="chevronRight" size={15} className="insight-arrow" />}
    </Tag>
  );
}

export function EmptyPanel({ icon = 'file', title, children, action }) {
  return (
    <div className="empty-panel">
      <span className="empty-icon"><Icon name={icon} size={21} /></span>
      <strong>{title}</strong>
      {children && <span>{children}</span>}
      {action}
    </div>
  );
}

export function KeyValue({ items, columns }) {
  return (
    <div className="key-values" style={columns ? { '--kv-cols': columns } : undefined}>
      {items.map(([key, value]) => (
        <div className="key-value" key={key}>
          <div className="key-value-key">{key}</div>
          <div className="key-value-val">{value ?? '—'}</div>
        </div>
      ))}
    </div>
  );
}
