import React from 'react';
import { loadDashboard } from './api.js';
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
  { key: 'overview', label: 'Dashboard', icon: 'dashboard', title: 'Inventory overview' },
  { key: 'products', label: 'Products', icon: 'products', title: 'Products' },
  { key: 'import', label: 'Import CSV', icon: 'upload', title: 'Import products & sales' },
  { key: 'lowstock', label: 'Low Stock', icon: 'lowstock', title: 'Low stock' },
  { key: 'outofstock', label: 'Out of Stock', icon: 'outofstock', title: 'Out of stock' },
  { key: 'topsellers', label: 'Top Sellers', icon: 'topsellers', title: 'Top sellers' },
  { key: 'sales', label: 'Sales Summary', icon: 'sales', title: 'Sales analysis' },
  { key: 'reorder', label: 'Reorder Advice', icon: 'reorder', title: 'Reorder advice' },
  { key: 'chat', label: 'Chat', icon: 'chat', title: 'Arzo · Inventory assistant' },
  { key: 'benchmark', label: 'Benchmarking', icon: 'benchmark', title: 'Benchmarking' },
  { key: 'settings', label: 'Settings', icon: 'settings', title: 'Settings' },
];

export default function App() {
  const [view, setView] = React.useState('overview');
  const [data, setData] = React.useState(null);
  const [mode, setMode] = React.useState('loading');
  const [error, setError] = React.useState(null);
  const [collapsed, setCollapsed] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [selectedProduct, setSelectedProduct] = React.useState(null);
  const [reloadKey, setReloadKey] = React.useState(0);

  const load = React.useCallback(() => {
    let cancelled = false;
    setError(null);
    loadDashboard().then((result) => {
      if (cancelled) return;
      setData(result.payload);
      setMode(result.mode);
      setError(result.error);
    });
    return () => { cancelled = true; };
  }, []);

  React.useEffect(load, [load, reloadKey]);

  const current = NAV.find((n) => n.key === view) || NAV[0];
  const isChat = view === 'chat';
  const model = data?.config?.LLM_MODEL || '';

  const select = (key) => {
    setView(key);
    setMobileOpen(false);
  };

  const renderView = () => {
    if (view === 'chat') return <Chat mode={mode} />;
    if (view === 'benchmark') return <Benchmark />;

    if (!data) return error ? <ErrorState message={error} onRetry={() => setReloadKey((k) => k + 1)} /> : <Loading />;

    switch (view) {
      case 'overview': return <Overview data={data} mode={mode} onSelectProduct={setSelectedProduct} />;
      case 'products': return <Products data={data} onSelectProduct={setSelectedProduct} />;
      case 'import':
        return <ImportView mode={mode} onImported={() => setReloadKey((k) => k + 1)} />;
      case 'lowstock': return <LowStock data={data} onSelectProduct={setSelectedProduct} />;
      case 'outofstock': return <OutOfStock data={data} onSelectProduct={setSelectedProduct} />;
      case 'topsellers': return <TopSellers data={data} />;
      case 'sales': return <Sales mode={mode} />;
      case 'reorder': return <Reorder mode={mode} onSelectProduct={setSelectedProduct} />;
      case 'settings':
        return <Settings data={data} mode={mode} onReload={() => setReloadKey((k) => k + 1)} />;
      default: return <Overview data={data} mode={mode} onSelectProduct={setSelectedProduct} />;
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
          <Icon name="products" className="brand-icon" size={26} />
          <div className="brand-text">
            <div className="brand-name">InventraAI</div>
            <div className="brand-sub">Inventory agent</div>
          </div>
        </div>

        <div className="nav-section-title">Workspace</div>
        <nav className="nav" aria-label="Main navigation">
          {NAV.map((item) => (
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

        <div className="sidebar-footer">
          <div>Local SQLite data</div>
          <div>{data?.generated_at ? `Generated ${data.generated_at}` : 'Loading…'}</div>
        </div>
      </aside>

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
            <h1 className="topbar-title">{current.title}</h1>
            <span className="topbar-sub">{current.label}</span>
          </div>
          <div className="topbar-right">
            {model && <span className="badge" title="Configured model">{model}</span>}
            <span className={`badge ${mode}`}>
              <span className="dot" /> {mode === 'live' ? 'Live' : mode === 'snapshot' ? 'Snapshot' : mode === 'loading' ? 'Connecting' : 'Offline'}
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
