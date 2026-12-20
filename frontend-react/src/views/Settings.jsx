import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api';
import { ViewHead, Panel, FooterNote, Loading, ErrorState } from '../components/Primitives.jsx';
import Icon from '../components/Icon.jsx';

const EMPTY_PROVIDER = { name: '', base_url: 'https://ollama.com/v1', api_key: '' };
const EMPTY_MODEL = { provider_id: '', model_name: '', label: '', is_default: false };

export default function Settings({ data, mode, onReload }) {
  const queryClient = useQueryClient();
  const [health, setHealth] = React.useState(null);
  const [providerForm, setProviderForm] = React.useState(EMPTY_PROVIDER);
  const [modelForm, setModelForm] = React.useState(EMPTY_MODEL);
  const [formError, setFormError] = React.useState(null);

  React.useEffect(() => {
    if (mode !== 'live') return undefined;
    let cancelled = false;
    api.health().then((h) => !cancelled && setHealth(h)).catch(() => {});
    return () => { cancelled = true; };
  }, [mode]);

  const settingsQuery = useQuery({
    queryKey: ['settings', 'llm'],
    queryFn: api.llmSettings,
    enabled: mode === 'live',
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['settings', 'llm'] });
    queryClient.invalidateQueries({ queryKey: ['benchmark', 'config'] });
  };

  const providerMutation = useMutation({
    mutationFn: (payload) => api.saveProvider(payload),
    onSuccess: () => {
      setProviderForm(EMPTY_PROVIDER);
      setFormError(null);
      invalidate();
    },
    onError: (err) => setFormError(err.message),
  });
  const deleteProviderMutation = useMutation({
    mutationFn: (id) => api.deleteProvider(id),
    onSuccess: invalidate,
    onError: (err) => setFormError(err.message),
  });
  const modelMutation = useMutation({
    mutationFn: (payload) => api.addModel(payload),
    onSuccess: () => {
      setModelForm((f) => ({ ...EMPTY_MODEL, provider_id: f.provider_id }));
      setFormError(null);
      invalidate();
    },
    onError: (err) => setFormError(err.message),
  });
  const deleteModelMutation = useMutation({
    mutationFn: (id) => api.deleteModel(id),
    onSuccess: invalidate,
    onError: (err) => setFormError(err.message),
  });
  const defaultMutation = useMutation({
    mutationFn: (id) => api.setDefaultModel(id),
    onSuccess: invalidate,
    onError: (err) => setFormError(err.message),
  });

  const config = data.config || {};
  const llm = settingsQuery.data;

  const submitProvider = (e) => {
    e.preventDefault();
    if (!providerForm.name.trim() || !providerForm.base_url.trim()) return;
    providerMutation.mutate({
      name: providerForm.name.trim(),
      base_url: providerForm.base_url.trim(),
      api_key: providerForm.api_key || undefined,
    });
  };

  const submitModel = (e) => {
    e.preventDefault();
    const providerId = Number(modelForm.provider_id);
    if (!providerId || !modelForm.model_name.trim()) return;
    modelMutation.mutate({
      provider_id: providerId,
      model_name: modelForm.model_name.trim(),
      label: modelForm.label.trim(),
      is_default: modelForm.is_default,
    });
  };

  return (
    <div className="view">
      <ViewHead
        title="Settings"
        subtitle="Manage LLM providers and models here (stored in SQLite). .env remains the fallback when nothing is configured."
        actions={
          <>
            <span className={`badge ${mode}`}><span className="dot" /> {mode === 'live' ? 'Backend connected' : 'Offline snapshot'}</span>
            <button className="btn sm" onClick={onReload}><Icon name="refresh" /> Reload data</button>
          </>
        }
      />

      <Panel title="LLM models & providers" note="Database-backed · .env is the fallback">
        {mode !== 'live' && (
          <p className="subtle">
            Start the backend with <span className="code">uvicorn src.api.main:app --host 127.0.0.1 --port 8000</span> to manage models.
          </p>
        )}
        {mode === 'live' && settingsQuery.isLoading && <Loading label="Loading LLM settings…" />}
        {mode === 'live' && settingsQuery.error && (
          <ErrorState message={settingsQuery.error.message} onRetry={() => settingsQuery.refetch()} />
        )}

        {llm && (
          <>
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-key">Active model</div>
                <div className="kv-val"><span className="code">{llm.active.model}</span></div>
              </div>
              <div className="kv-item">
                <div className="kv-key">Provider</div>
                <div className="kv-val">{llm.active.provider}</div>
              </div>
              <div className="kv-item">
                <div className="kv-key">Base URL</div>
                <div className="kv-val">{llm.active.base_url}</div>
              </div>
              <div className="kv-item">
                <div className="kv-key">Source</div>
                <div className="kv-val">
                  <span className={`badge ${llm.active.source === 'database' ? 'ok' : 'info'}`}>{llm.active.source}</span>
                  {' '}{llm.active.has_api_key ? 'key configured' : 'no key'}
                </div>
              </div>
            </div>

            <div className="divider" />

            {llm.providers.length === 0 && (
              <p className="subtle">No providers in the database yet. Add one below; until then the values from .env are used.</p>
            )}
            {llm.providers.map((p) => (
              <div className="settings-provider" key={p.provider_id}>
                <div className="settings-provider-head">
                  <strong>{p.name}</strong>
                  <span className="code">{p.base_url}</span>
                  <span className={`badge ${p.is_local ? 'info' : 'ok'}`}>{p.is_local ? 'local' : 'cloud'}</span>
                  <span className={`badge ${p.has_api_key ? 'ok' : 'low'}`}>
                    {p.has_api_key ? `key ${p.api_key_masked}` : 'no key'}
                  </span>
                  <span style={{ flex: 1 }} />
                  <button
                    className="btn sm danger"
                    onClick={() => deleteProviderMutation.mutate(p.provider_id)}
                    aria-label={`Delete provider ${p.name}`}
                  >
                    <Icon name="trash" />
                  </button>
                </div>
                <div className="settings-models">
                  {p.models.length === 0 && <span className="subtle">No models for this provider yet.</span>}
                  {p.models.map((m) => (
                    <span className={`settings-model ${m.is_default ? 'default' : ''}`} key={m.model_id}>
                      <code>{m.model_name}</code>
                      {m.is_default ? (
                        <span className="badge ok">default</span>
                      ) : (
                        <button className="btn sm ghost" onClick={() => defaultMutation.mutate(m.model_id)}>Make default</button>
                      )}
                      <button
                        className="btn sm ghost"
                        onClick={() => deleteModelMutation.mutate(m.model_id)}
                        aria-label={`Delete model ${m.model_name}`}
                      >
                        <Icon name="trash" size={13} />
                      </button>
                    </span>
                  ))}
                </div>
              </div>
            ))}

            {formError && <div className="banner"><Icon name="alert" /><div>{formError}</div></div>}

            <form className="settings-form" onSubmit={submitProvider}>
              <div className="field-label">Add provider</div>
              <div className="settings-form-row">
                <input
                  className="input" placeholder="Name (e.g. Ollama Cloud)"
                  value={providerForm.name} aria-label="Provider name"
                  onChange={(e) => setProviderForm((f) => ({ ...f, name: e.target.value }))}
                />
                <input
                  className="input" placeholder="Base URL (https://ollama.com/v1)"
                  value={providerForm.base_url} aria-label="Provider base URL"
                  onChange={(e) => setProviderForm((f) => ({ ...f, base_url: e.target.value }))}
                />
                <input
                  className="input" type="password" placeholder="API key" autoComplete="off"
                  value={providerForm.api_key} aria-label="Provider API key"
                  onChange={(e) => setProviderForm((f) => ({ ...f, api_key: e.target.value }))}
                />
                <button className="btn primary" type="submit" disabled={providerMutation.isPending}>
                  <Icon name="plus" /> Add provider
                </button>
              </div>
              <p className="subtle" style={{ marginTop: 6 }}>
                Use <span className="code">http://localhost:11434/v1</span> for local Ollama: the API key is optional
                and each model is released with <span className="code">ollama stop</span> after benchmarking.
              </p>
            </form>

            <form className="settings-form" onSubmit={submitModel}>
              <div className="field-label">Add model</div>
              <div className="settings-form-row">
                <select
                  className="select" value={modelForm.provider_id} aria-label="Model provider"
                  onChange={(e) => setModelForm((f) => ({ ...f, provider_id: e.target.value }))}
                >
                  <option value="">Select provider…</option>
                  {llm.providers.map((p) => <option key={p.provider_id} value={p.provider_id}>{p.name}</option>)}
                </select>
                <input
                  className="input" placeholder="Model name (e.g. gemma4:31b)"
                  value={modelForm.model_name} aria-label="Model name"
                  onChange={(e) => setModelForm((f) => ({ ...f, model_name: e.target.value }))}
                />
                <input
                  className="input" placeholder="Label (optional)"
                  value={modelForm.label} aria-label="Model label"
                  onChange={(e) => setModelForm((f) => ({ ...f, label: e.target.value }))}
                />
                <label className="checkbox">
                  <input
                    type="checkbox" checked={modelForm.is_default}
                    onChange={(e) => setModelForm((f) => ({ ...f, is_default: e.target.checked }))}
                  />
                  Default
                </label>
                <button className="btn primary" type="submit" disabled={!llm.providers.length || modelMutation.isPending}>
                  <Icon name="plus" /> Add model
                </button>
              </div>
            </form>

            <FooterNote>
              API keys are stored in the local SQLite database and only ever shown masked.
              The benchmark page and chat pick up these models automatically.
            </FooterNote>
          </>
        )}
      </Panel>

      <Panel title="Runtime configuration" note=".env fallback (no secrets)">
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
