import React from 'react';
import { api } from '../api.js';
import { ViewHead, Panel, FooterNote, Loading } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';

export default function Settings({ data, mode, onReload }) {
  const [health, setHealth] = React.useState(null);

  React.useEffect(() => {
    if (mode !== 'live') return;
    let cancelled = false;
    api.health().then((h) => !cancelled && setHealth(h)).catch(() => {});
    return () => { cancelled = true; };
  }, [mode]);

  const config = data.config || {};

  return (
    <div className="view">
      <ViewHead
        title="Settings"
        subtitle="Read-only runtime configuration. Values are controlled by .env and the SQLite database — edit there, then reload."
        actions={
          <>
            <span className={`badge ${mode}`}><span className="dot" /> {mode === 'live' ? 'Backend connected' : 'Offline snapshot'}</span>
            <button className="btn sm" onClick={onReload}><Icon name="refresh" /> Reload data</button>
          </>
        }
      />

      <Panel title="Runtime configuration" note="Snapshot without secrets">
        <div className="kv-grid">
          {[
            ['LLM provider', config.LLM_PROVIDER],
            ['LLM model', config.LLM_MODEL],
            ['LLM base URL', config.LLM_BASE_URL],
            ['Database path', config.DATABASE_PATH],
            ['Default minimum stock', config.DEFAULT_MIN_STOCK],
            ['Forecast horizon (days)', config.FORECAST_HORIZON_DAYS],
          ].map(([key, value]) => (
            <div className="kv-item" key={key}>
              <div className="kv-key">{key}</div>
              <div className="kv-val">{value || '—'}</div>
            </div>
          ))}
        </div>
        <FooterNote>The API key is never included in this payload or in evidence files.</FooterNote>
      </Panel>

      <div className="grid two">
        <Panel title="Backend" note="Health endpoint">
          {mode === 'live' ? (
            health ? (
              <div className="kv-grid">
                <div className="kv-item">
                  <div className="kv-key">Status</div>
                  <div className="kv-val"><span className="badge ok"><span className="dot" /> {health.status}</span></div>
                </div>
                <div className="kv-item">
                  <div className="kv-key">Database ready</div>
                  <div className="kv-val">{health.database_ready ? 'Yes' : 'No'}</div>
                </div>
                <div className="kv-item">
                  <div className="kv-key">Model</div>
                  <div className="kv-val">{health.model}</div>
                </div>
              </div>
            ) : <Loading label="Checking backend…" />
          ) : (
            <p className="subtle">
              The backend is not reachable. Start it with <span className="code">uvicorn src.api.main:app --host 127.0.0.1 --port 8000</span>
              {' '}to enable live data, forecasts, chat, and benchmarking.
            </p>
          )}
        </Panel>

        <Panel title="Data source" note="Where numbers come from">
          <div className="kv-grid">
            <div className="kv-item">
              <div className="kv-key">Mode</div>
              <div className="kv-val" style={{ textTransform: 'capitalize' }}>{mode}</div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Generated</div>
              <div className="kv-val">{data.generated_at || '—'}</div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Products</div>
              <div className="kv-val">{data.summary?.total_products ?? '—'}</div>
            </div>
          </div>
          <FooterNote>All analytics are computed in validated Python services; the language model only routes tools and narrates results.</FooterNote>
        </Panel>
      </div>

      <Panel title="Appearance" note="Design system">
        <p className="subtle">
          Neutral surfaces, a single bronze accent, sharp corners, and no decorative gradients —
          colour is reserved for status: green (healthy), amber (low), red (out/critical), blue (informational).
          The layout is responsive and honours the <span className="code">prefers-reduced-motion</span> setting.
        </p>
      </Panel>
    </div>
  );
}
