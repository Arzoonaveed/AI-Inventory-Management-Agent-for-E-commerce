import React from 'react';
import { api, loadDashboard } from './api';
import Icon from './components/Icon.jsx';
import { Loading, ErrorState, Modal } from './components/Primitives.jsx';
import ProductModal from './components/ProductModal.jsx';

// Views are code-split so the initial bundle stays small and each screen
// loads on demand. Chart-heavy views (Chat, Benchmark) are the largest.
const Overview = React.lazy(() => import('./views/Overview.jsx'));
const Products = React.lazy(() => import('./views/Products.jsx'));
const ImportView = React.lazy(() => import('./views/Import.jsx'));
const LowStock = React.lazy(() => import('./views/StockAlerts.jsx').then((m) => ({ default: m.LowStock })));
const OutOfStock = React.lazy(() => import('./views/StockAlerts.jsx').then((m) => ({ default: m.OutOfStock })));
const TopSellers = React.lazy(() => import('./views/TopSellers.jsx'));
const Sales = React.lazy(() => import('./views/Sales.jsx'));
const Reorder = React.lazy(() => import('./views/Reorder.jsx'));
const Chat = React.lazy(() => import('./views/Chat.jsx'));
const Benchmark = React.lazy(() => import('./views/Benchmark.jsx'));
const Settings = React.lazy(() => import('./views/Settings.jsx'));

const NAV = [
  { key: 'overview', label: 'Dashboard', icon: 'dashboard', title: 'Inventory overview', group: 'Overview' },
  { key: 'products', label: 'Products', icon: 'products', title: 'Products', group: 'Operations' },
  { key: 'import', label: 'Import CSV', icon: 'upload', title: 'Import products & sales', group: 'Operations' },
  { key: 'lowstock', label: 'Low Stock', icon: 'lowstock', title: 'Low stock', group: 'Operations' },
  { key: 'outofstock', label: 'Out of Stock', icon: 'outofstock', title: 'Out of stock', group: 'Operations' },
  { key: 'topsellers', label: 'Top Sellers', icon: 'topsellers', title: 'Top sellers', group: 'Analytics' },
  { key: 'sales', label: 'Sales Summary', icon: 'sales', title: 'Sales analysis', group: 'Analytics' },
  { key: 'reorder', label: 'Reorder Advice', icon: 'reorder', title: 'Reorder advice', group: 'Analytics' },
  { key: 'chat', label: 'Chat', icon: 'chat', title: 'Arzo · Inventory assistant', group: 'Intelligence' },
  { key: 'benchmark', label: 'Benchmarking', icon: 'benchmark', title: 'Benchmarking', group: 'Intelligence' },
  { key: 'settings', label: 'Settings', icon: 'settings', title: 'Settings', group: 'System' },
];

const NAV_GROUPS = ['Overview', 'Operations', 'Analytics', 'Intelligence', 'System'];

const MODE_LABEL = { live: 'Live', snapshot: 'Snapshot', loading: 'Connecting', empty: 'Offline', offline: 'Offline' };

export default function App() {
  const [view, setView] = React.useState('overview');
  const [data, setData] = React.useState(null);
  const [mode, setMode] = React.useState('loading');
  const [error, setError] = React.useState(null);
  const [collapsed, setCollapsed] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [selectedProduct, setSelectedProduct] = React.useState(null);
  const [reloadKey, setReloadKey] = React.useState(0);
  const [refreshing, setRefreshing] = React.useState(false);
  const [lastLoadedAt, setLastLoadedAt] = React.useState(null);
  const [refreshError, setRefreshError] = React.useState(null);
  const lastLoadRef = React.useRef(0);
  const refreshingRef = React.useRef(false);

  const load = React.useCallback(() => {
    let cancelled = false;
    setError(null);
    loadDashboard().then((result) => {
      if (cancelled) return;
      setData(result.payload);
      setMode(result.mode);
      setError(result.error);
      setRefreshError(null);
      setLastLoadedAt(new Date());
      lastLoadRef.current = Date.now();
    });
    return () => { cancelled = true; };
  }, []);

  React.useEffect(load, [load, reloadKey]);

  const refresh = React.useCallback(async () => {
    if (refreshingRef.current) return;
    refreshingRef.current = true;
    setRefreshing(true);
    try {
      const payload = await api.dashboard();
      if (!payload?.products?.length) {
        throw new Error('The backend returned an empty dashboard payload.');
      }
      setData(payload);
      setMode('live');
      setError(null);
      setRefreshError(null);
      setLastLoadedAt(new Date());
      lastLoadRef.current = Date.now();
    } catch (err) {
      setRefreshError(err?.message || 'Could not refresh dashboard data.');
    } finally {
      refreshingRef.current = false;
      setRefreshing(false);
    }
  }, []);

  React.useEffect(() => {
    if (view !== 'overview' || mode !== 'live') return undefined;
    const tick = () => {
      if (document.visibilityState === 'visible') refresh();
    };
    if (Date.now() - lastLoadRef.current > 30000) refresh();
    const timer = window.setInterval(tick, 60000);
    const onVisible = () => {
      if (document.visibilityState === 'visible' && Date.now() - lastLoadRef.current > 30000) refresh();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [view, mode, refresh]);

  const current = NAV.find((n) => n.key === view) || NAV[0];
  const isChat = view === 'chat';

  const select = (key) => {
    setView(key);
    setMobileOpen(false);
  };

  const renderView = () => {
    if (view === 'chat') return <Chat mode={mode} />;
    if (view === 'benchmark') return <Benchmark />;

    if (!data) return error ? <ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /> : <Loading />;

    switch (view) {
      case 'overview':
        return (
          <Overview
            data={data}
            mode={mode}
            onSelectProduct={setSelectedProduct}
            onNavigate={select}
            refreshing={refreshing}
            onRefresh={refresh}
            lastLoadedAt={lastLoadedAt}
            refreshError={refreshError}
          />
        );
      case 'products':
        return (
          <Products
            data={data}
            onSelectProduct={setSelectedProduct}
            onNavigate={select}
            onChanged={() => setReloadKey((k) => k + 1)}
          />
        );
      case 'import':
        return <ImportView mode={mode} onImported={() => setReloadKey((k) => k + 1)} onNavigate={select} />;
      case 'lowstock': return <LowStock data={data} onSelectProduct={setSelectedProduct} onNavigate={select} />;
      case 'outofstock': return <OutOfStock data={data} onSelectProduct={setSelectedProduct} onNavigate={select} />;
      case 'topsellers': return <TopSellers data={data} onSelectProduct={setSelectedProduct} />;
      case 'sales': return <Sales mode={mode} />;
      case 'reorder': return <Reorder mode={mode} onSelectProduct={setSelectedProduct} />;
      case 'settings':
        return <Settings data={data} mode={mode} onReload={() => setReloadKey((k) => k + 1)} />;
      default:
        return (
          <Overview
            data={data}
            mode={mode}
            onSelectProduct={setSelectedProduct}
            onNavigate={select}
            refreshing={refreshing}
            onRefresh={refresh}
            lastLoadedAt={lastLoadedAt}
            refreshError={refreshError}
          />
        );
    }
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to main content</a>

      <aside className={`sidebar ${collapsed ? 'collapsed' : ''} ${mobileOpen ? 'open' : ''}`}>
        <button
          className="sidebar-toggle"
          onClick={() => setCollapsed((c) => !c)}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!collapsed}
        >
          <Icon name="chevronLeft" />
        </button>

        <div className="brand">
          <span className="brand-mark"><Icon name="products" size={20} /></span>
          <div className="brand-text">
            <div className="brand-name">InventraAI</div>
            <div className="brand-sub">Inventory intelligence</div>
          </div>
        </div>

        <div className="nav-groups">
          {NAV_GROUPS.map((group) => (
            <div className="nav-group" key={group}>
              <div className="nav-section-title">{group}</div>
              <nav className="nav" aria-label={`${group} navigation`}>
                {NAV.filter((item) => item.group === group).map((item) => (
                  <button
                    key={item.key}
                    className={`nav-item ${view === item.key ? 'active' : ''}`}
                    onClick={() => select(item.key)}
                    title={collapsed ? item.label : undefined}
                    aria-current={view === item.key ? 'page' : undefined}
                  >
                    <Icon name={item.icon} />
                    <span className="nav-label">{item.label}</span>
                  </button>
                ))}
              </nav>
            </div>
          ))}
        </div>

        <div className="sidebar-user" title="Signed in as Arzoo">
          <span className="sidebar-avatar">A</span>
          <span className="sidebar-user-copy">
            <span className="sidebar-user-name">Arzoo</span>
            <span className="sidebar-user-role">Owner</span>
          </span>
        </div>

        <div className="sidebar-footer">
          <div className="sidebar-project">AI Inventory Management Agent for E-commerce</div>
          <div>Local SQLite data</div>
          <div>{data?.generated_at ? `Snapshot ${data.generated_at}` : 'Connecting…'}</div>
        </div>
      </aside>

      {mobileOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <main className="main" id="main-content" tabIndex={-1}>
        <header className="topbar">
          <div className="topbar-heading">
            <button
              className="icon-button mobile-menu"
              onClick={() => setMobileOpen((o) => !o)}
              aria-label="Toggle navigation"
            >
              <Icon name="menu" />
            </button>
            <div style={{ minWidth: 0 }}>
              <div className="topbar-breadcrumb">
                <span>Workspace</span>
                <span className="sep">/</span>
                <span>{current.label}</span>
              </div>
              <h1 className="topbar-title">{current.title}</h1>
            </div>
          </div>
          <div className="topbar-right">
            {refreshError ? (
              <span className="badge snapshot mode-badge" title={refreshError}>
                <span className="dot" /> Data may be stale
              </span>
            ) : mode !== 'live' && mode !== 'loading' ? (
              <span className={`badge ${mode} mode-badge`}>
                <span className="dot" /> {MODE_LABEL[mode] || mode}
              </span>
            ) : null}
            <span className="user-chip" title="Signed in as Arzoo">
              <span className="user-chip-avatar">A</span>
              <span className="user-chip-copy">
                <span className="user-chip-name">Arzoo</span>
                <span className="user-chip-role">Owner</span>
              </span>
            </span>
          </div>
        </header>

        <div className={`content ${isChat ? 'chat-mode' : ''}`}>
          <React.Suspense fallback={<Loading label="Loading view…" />}>
            {renderView()}
          </React.Suspense>
        </div>
      </main>

      {selectedProduct && (
        <ProductModal
          product={selectedProduct}
          mode={mode}
          onClose={() => setSelectedProduct(null)}
        />
      )}

      {error && data && (
        <Modal title="Data source notice" narrow onClose={() => setError(null)}>
          <p className="confirm-text">{error}</p>
        </Modal>
      )}
    </div>
  );
}
