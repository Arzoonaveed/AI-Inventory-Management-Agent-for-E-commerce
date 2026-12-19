/**
 * Thin API client for the FastAPI backend.
 *
 * - `npm run dev` proxies /api -> http://127.0.0.1:8000 (see vite.config.js).
 * - Production builds are served by FastAPI itself, so /api is same-origin.
 * - Set VITE_API_BASE_URL to override (e.g. a deployed backend).
 */
const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function request(path, { method = 'GET', body, timeout = 8000, signal } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  const onOuterAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', onOuterAbort, { once: true });
  }

  try {
    const response = await fetch(`${BASE}${path}`, {
      method,
      signal: controller.signal,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const payload = await response.json();
        if (payload?.detail) {
          detail = typeof payload.detail === 'string' ? payload.detail : JSON.stringify(payload.detail);
        }
      } catch {
        /* keep the status text */
      }
      throw new Error(detail);
    }
    return response.json();
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onOuterAbort);
  }
}

export const api = {
  get: (path, options) => request(path, options),
  post: (path, body, options) => request(path, { ...options, method: 'POST', body }),

  health: () => request('/api/health', { timeout: 3000 }),
  dashboard: () => request('/api/dashboard'),
  products: () => request('/api/products'),
  lowStock: (threshold) => request(`/api/low-stock${threshold != null ? `?threshold=${threshold}` : ''}`),
  outOfStock: () => request('/api/out-of-stock'),
  topSellers: (limit = 10, days) => request(`/api/top-sellers?limit=${limit}${days ? `&days=${days}` : ''}`),
  salesSummary: (days) => request(`/api/sales/summary${days ? `?days=${days}` : ''}`),
  salesDaily: (days = 30) => request(`/api/sales/daily?days=${days}`),
  salesCategories: () => request('/api/sales/categories'),
  forecast: (sku, horizon = 7) => request(`/api/forecast/${encodeURIComponent(sku)}?horizon=${horizon}`),
  reorder: (limit = 100, onlyNeeded = true) => request(`/api/reorder?limit=${limit}&only_needed=${onlyNeeded}`),

  chat: (message, history, signal) =>
    request('/api/chat', { method: 'POST', body: { message, history }, timeout: 180000, signal }),

  importTemplate: (kind) => request(`/api/import/template?kind=${kind}`),
  importPreview: (payload) => request('/api/import/preview', { method: 'POST', body: payload, timeout: 15000 }),
  importCommit: (payload) => request('/api/import/commit', { method: 'POST', body: payload, timeout: 20000 }),

  benchmarkConfig: () => request('/api/benchmark/config'),
  benchmarkRun: (payload) => request('/api/benchmark/run', { method: 'POST', body: payload, timeout: 15000 }),
  benchmarkJob: (id) => request(`/api/benchmark/jobs/${encodeURIComponent(id)}`),
  benchmarkLatest: () => request('/api/benchmark/results/latest'),
};

export const exportUrl = (path) => `${BASE}${path}`;

/** Live payload when the backend is up; bundled snapshot when it is offline. */
export async function loadDashboardSnapshot() {
  const { default: snapshot } = await import('./data/snapshot.json');
  return snapshot;
}

export async function loadDashboard() {
  try {
    const payload = await api.dashboard();
    if (payload?.products?.length) return { payload, mode: 'live', error: null };
  } catch {
    /* fall through to offline snapshot */
  }
  try {
    return { payload: await loadDashboardSnapshot(), mode: 'snapshot', error: null };
  } catch {
    return { payload: null, mode: 'empty', error: 'No data available. Start the FastAPI backend or seed the database.' };
  }
}

export function statusOf(product) {
  if (product.current_stock === 0) return 'out';
  if (product.current_stock < product.min_stock_threshold) return 'low';
  return 'ok';
}

export const money = (value) =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }).format(value || 0);
export const number = (value) => new Intl.NumberFormat('en-US').format(value || 0);
