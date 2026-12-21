/**
 * Thin, typed API client for the FastAPI backend.
 *
 * - `npm run dev` proxies /api -> http://127.0.0.1:8000 (see vite.config.js).
 * - Production builds are served by FastAPI itself, so /api is same-origin.
 * - Set VITE_API_BASE_URL to override (e.g. a deployed backend).
 *
 * Incremental TypeScript: this module is typed; the views are still JSX
 * (allowJs in tsconfig.json) and can be migrated one by one.
 */
export type ChartSpec = {
  chart_type: string;
  title?: string;
  labels: Array<string | number>;
  values: number[];
  value_label?: string;
};

export type ChatTurn = { role: string; text: string };

export type ChatResult = {
  answer: string;
  tools: string[];
  charts: ChartSpec[];
  steps?: number;
  latency_ms?: number;
  model?: string;
  provider?: string;
  usage?: Record<string, number | null>;
  conversation_id?: string | null;
  request_id?: string | null;
  persisted?: boolean;
  persistence_error?: string;
};

export type ChatPayload = {
  message: string;
  history: ChatTurn[];
  model?: string;
  conversation_id?: string;
  request_id?: string;
};

export type RegistryModel = {
  model_name: string;
  provider: string;
  base_url: string;
  is_local: boolean;
  source: string;
  model_id: number | null;
  label: string;
  parameter_count_billions: number | null;
  parameter_size_text: string;
  parameter_size_source: string;
  parameter_size_verified: boolean;
  academic_eligibility: 'eligible' | 'ineligible' | 'unverified';
  academic_limit_b: number;
};

export type ModelRegistryResponse = {
  models: RegistryModel[];
  default: RegistryModel;
  env_fallback: {
    provider: string;
    model: string;
    base_url: string;
    has_api_key: boolean;
    benchmark_models: string[];
  };
  academic_limit_b: number;
};

export type ChatCompareResult = {
  model: string;
  provider: string;
  status: 'success' | 'error' | string;
  answer: string;
  tools: string[];
  charts: ChartSpec[];
  steps: number;
  latency_ms: number;
  usage: Record<string, number | null>;
  error: string;
  persisted: boolean;
};

export type ChatCompareResponse = {
  question: string;
  execution: 'sequential' | 'parallel';
  conversation_id?: string | null;
  request_id?: string | null;
  results: ChatCompareResult[];
};

export type ChatHistorySummary = {
  conversation_id: string;
  title: string;
  mode: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  models: string[];
};

export type ChatHistoryMessage = {
  message_id: number;
  conversation_id: string;
  request_id: string;
  role: 'user' | 'assistant' | string;
  content: string;
  model?: string | null;
  provider?: string | null;
  status: string;
  latency_ms?: number | null;
  steps?: number | null;
  tools: string[];
  charts: ChartSpec[];
  tokens_in?: number | null;
  tokens_out?: number | null;
  tokens_total?: number | null;
  token_source: string;
  cost_usd?: number | null;
  error?: string | null;
  created_at: string;
};

export type ChatHistoryConversation = {
  conversation_id: string;
  title: string;
  mode: string;
  created_at: string;
  updated_at: string;
  messages: ChatHistoryMessage[];
};

export type ProductPayload = {
  sku: string;
  name: string;
  category: string;
  price: number;
  cost: number;
  min_stock_threshold: number;
  supplier: string;
  current_stock: number;
};

export type BenchmarkPrompt = {
  id: string;
  question: string;
  category: string;
  expected_tools: string[];
  expected_any: string[][];
  notes: string;
};

export type BenchmarkSuite = {
  name?: string;
  description?: string;
  prompts: BenchmarkPrompt[];
};

export type BenchmarkConfig = {
  models: string[];
  model_metadata?: RegistryModel[];
  default_model: string;
  provider: string;
  base_url: string;
  prompts: BenchmarkPrompt[];
  repeats_default: number;
  modes: string[];
  metadata: Record<string, unknown>;
  default_suite: string;
  suites: Record<string, BenchmarkSuite>;
};

export type BenchmarkRunPayload = {
  models: string[];
  prompt_ids: string[];
  suite?: string;
  mode?: string;
  modes?: string[];
  repeats?: number;
  custom_questions?: string[];
};

export type BenchmarkRow = {
  id: string;
  model: string;
  repeat?: number;
  status?: string;
  success?: boolean;
  tool_accuracy?: boolean;
  latency_ms?: number;
  tokens_proxy?: number;
  steps?: number;
  tools_called?: string[];
  answer_preview?: string;
  error?: string;
  [key: string]: unknown;
};

export type BenchmarkStats = {
  models?: Record<string, Record<string, unknown>>;
  points?: Array<{
    model: string;
    accuracy: number;
    success: number;
    avg_tokens: number;
    p95_latency_ms: number;
    cost_usd: number | null;
  }>;
  pareto?: Record<string, string[]>;
};

export type BenchmarkJob = {
  id: string;
  status: string;
  mode?: string;
  suite?: string;
  models?: string[];
  prompt_ids?: string[];
  repeats?: number;
  total?: number;
  done?: number;
  progress_pct?: number;
  current_model?: string;
  current_prompt?: string;
  cancel_requested?: boolean;
  results?: BenchmarkRow[];
  summary?: Record<string, Record<string, unknown>>;
  stats?: BenchmarkStats;
  error?: string;
  file?: string;
  [key: string]: unknown;
};

export type StreamEvent = {
  event: 'tool_call' | 'tool_result' | 'result' | 'error';
  tools?: string[];
  tool?: string;
  preview?: string;
  detail?: string;
  answer?: string;
  charts?: ChartSpec[];
  steps?: number;
  latency_ms?: number;
  model?: string;
  provider?: string;
  usage?: Record<string, number | null>;
  conversation_id?: string | null;
  request_id?: string | null;
};

export type LlmModel = {
  model_id: number;
  provider_id: number;
  provider_name: string;
  model_name: string;
  label: string;
  is_default: boolean;
  enabled: boolean;
  created_at: string;
};

export type LlmProvider = {
  provider_id: number;
  name: string;
  base_url: string;
  api_key_masked: string;
  has_api_key: boolean;
  is_local: boolean;
  created_at: string;
  models: LlmModel[];
};

export type LlmSettings = {
  providers: LlmProvider[];
  models: LlmModel[];
  default_model: string;
  active: {
    model: string;
    provider: string;
    base_url: string;
    source: 'database' | 'env' | string;
    has_api_key: boolean;
  };
  env_fallback: {
    provider: string;
    model: string;
    base_url: string;
    has_api_key: boolean;
    benchmark_models: string[];
  };
};

export type WhatIfResult = {
  sku: string;
  name: string;
  category: string;
  current_stock: number;
  min_stock_threshold: number;
  hypothetical_daily_sales: number;
  planning_days: number;
  expected_demand: number;
  safety_stock: number;
  target_stock: number;
  projected_stock_after: number;
  coverage_days: number | null;
  stockout_risk: boolean;
  urgency: string;
  recommended_reorder_qty: number;
  explanation: string;
};

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE';
  body?: unknown;
  timeout?: number;
  signal?: AbortSignal;
};

const BASE: string = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function request<T = unknown>(
  path: string,
  { method = 'GET', body, timeout = 8000, signal }: RequestOptions = {},
): Promise<T> {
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
    return (await response.json()) as T;
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onOuterAbort);
  }
}

async function streamRequest(
  path: string,
  body: unknown,
  {
    signal,
    onEvent,
    timeoutMs = 900000,
    idleTimeoutMs = 90000,
  }: {
    signal?: AbortSignal;
    onEvent?: (event: StreamEvent) => void;
    timeoutMs?: number;
    idleTimeoutMs?: number;
  } = {},
): Promise<void> {
  const controller = new AbortController();
  let abortReason = '';
  let idleTimer: ReturnType<typeof setTimeout> | undefined;
  const armIdle = () => {
    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      abortReason = 'idle';
      controller.abort();
    }, idleTimeoutMs);
  };
  const maxTimer = setTimeout(() => {
    abortReason = 'max';
    controller.abort();
  }, timeoutMs);
  armIdle();
  const onOuterAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', onOuterAbort, { once: true });
  }
  try {
    const response = await fetch(`${BASE}${path}`, {
      method: 'POST',
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!response.ok || !response.body) {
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
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      armIdle();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx: number;
      while ((idx = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        const line = block.split('\n').find((l) => l.startsWith('data:'));
        if (!line) continue;
        try {
          onEvent?.(JSON.parse(line.slice(5).trim()) as StreamEvent);
        } catch {
          /* skip malformed frames */
        }
      }
    }
  } catch (err) {
    if (abortReason === 'idle') {
      throw new Error(`No response from the server for ${Math.ceil(idleTimeoutMs / 1000)} seconds. The request was stopped; retry or check the backend.`);
    }
    if (abortReason === 'max') {
      throw new Error(`Request exceeded the ${Math.ceil(timeoutMs / 1000)}-second limit. The model may still be loading; retry or choose a smaller model.`);
    }
    throw err;
  } finally {
    if (idleTimer) clearTimeout(idleTimer);
    clearTimeout(maxTimer);
    if (signal) signal.removeEventListener('abort', onOuterAbort);
  }
}

export const api = {
  get: <T = unknown>(path: string, options?: RequestOptions) => request<T>(path, options),
  post: <T = unknown>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: 'POST', body }),

  health: () => request<{ status: string }>('/api/health', { timeout: 3000 }),
  dashboard: () => request('/api/dashboard'),
  products: () => request('/api/products'),
  saveProduct: (payload: ProductPayload, productId?: number) =>
    productId
      ? request(`/api/products/${productId}`, { method: 'PUT', body: payload })
      : request('/api/products', { method: 'POST', body: payload }),
  lowStock: (threshold?: number) => request(`/api/low-stock${threshold != null ? `?threshold=${threshold}` : ''}`),
  outOfStock: () => request('/api/out-of-stock'),
  topSellers: (limit = 10, days?: number) => request(`/api/top-sellers?limit=${limit}${days ? `&days=${days}` : ''}`),
  salesSummary: (days?: number) => request(`/api/sales/summary${days ? `?days=${days}` : ''}`),
  salesDaily: (days = 30) => request(`/api/sales/daily?days=${days}`),
  salesCategories: () => request('/api/sales/categories'),
  forecast: (sku: string, horizon = 7) => request(`/api/forecast/${encodeURIComponent(sku)}?horizon=${horizon}`),
  reorder: (limit = 100, onlyNeeded = true) => request(`/api/reorder?limit=${limit}&only_needed=${onlyNeeded}`),
  whatIf: (payload: { sku?: string; product_id?: number; daily_sales: number; planning_days: number }) =>
    request<WhatIfResult>('/api/what-if', { method: 'POST', body: payload }),

  chat: (payload: ChatPayload, signal?: AbortSignal) =>
    request<ChatResult>('/api/chat', { method: 'POST', body: payload, timeout: 600000, signal }),

  chatStream: ({ signal, onEvent, timeoutMs, idleTimeoutMs, ...payload }: ChatPayload & {
    signal?: AbortSignal;
    onEvent?: (event: StreamEvent) => void;
    timeoutMs?: number;
    idleTimeoutMs?: number;
  }) => streamRequest('/api/chat/stream', payload, { signal, onEvent, timeoutMs, idleTimeoutMs }),

  chatCompare: (payload: ChatPayload & { models: string[]; execution: 'sequential' | 'parallel' }) =>
    request<ChatCompareResponse>('/api/chat/compare', { method: 'POST', body: payload, timeout: 900000 }),

  chatHistory: (full = false, limit = 50) =>
    request<{ conversations: Array<ChatHistorySummary | ChatHistoryConversation> }>(
      `/api/chat/history?limit=${limit}${full ? '&full=true' : ''}`,
    ),
  chatConversation: (id: string) =>
    request<ChatHistoryConversation>(`/api/chat/history/${encodeURIComponent(id)}`),
  deleteChatConversation: (id: string) =>
    request<{ deleted: boolean }>(`/api/chat/history/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  modelRegistry: () => request<ModelRegistryResponse>('/api/models'),
  verifyModel: (model: string) =>
    request<RegistryModel & { reachable: boolean; available: boolean; installed_models: string[]; error: string }>(
      '/api/models/verify', { method: 'POST', body: { model } },
    ),

  importTemplate: (kind: string) => request(`/api/import/template?kind=${kind}`),
  importPreview: (payload: unknown) => request('/api/import/preview', { method: 'POST', body: payload, timeout: 15000 }),
  importCommit: (payload: unknown) => request('/api/import/commit', { method: 'POST', body: payload, timeout: 20000 }),

  benchmarkConfig: () => request<BenchmarkConfig>('/api/benchmark/config'),
  benchmarkRun: (payload: BenchmarkRunPayload) =>
    request<{ job_id: string; status: string; models: string[]; mode: string; total: string }>(
      '/api/benchmark/run', { method: 'POST', body: payload, timeout: 15000 }),
  benchmarkJob: (id: string) => request<BenchmarkJob>(`/api/benchmark/jobs/${encodeURIComponent(id)}`),
  benchmarkJobs: () => request<{ jobs: BenchmarkJob[] }>('/api/benchmark/jobs'),
  benchmarkCancel: (id: string) =>
    request<{ job_id: string; status: string; cancel_requested: boolean }>(
      `/api/benchmark/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  benchmarkResume: (id: string) =>
    request<{ job_id: string; status: string; done: number; total: number }>(
      `/api/benchmark/jobs/${encodeURIComponent(id)}/resume`, { method: 'POST' }),
  benchmarkLatest: () => request<{ status: string } & Partial<BenchmarkJob>>('/api/benchmark/results/latest'),

  llmSettings: () => request<LlmSettings>('/api/settings/llm'),
  saveProvider: (payload: { name: string; base_url: string; api_key?: string }, providerId?: number) =>
    providerId
      ? request(`/api/settings/providers/${providerId}`, { method: 'PUT', body: payload })
      : request('/api/settings/providers', { method: 'POST', body: payload }),
  deleteProvider: (id: number) => request(`/api/settings/providers/${id}`, { method: 'DELETE' }),
  addModel: (payload: { provider_id: number; model_name: string; label?: string; is_default?: boolean }) =>
    request('/api/settings/models', { method: 'POST', body: payload }),
  deleteModel: (id: number) => request(`/api/settings/models/${id}`, { method: 'DELETE' }),
  setDefaultModel: (id: number) => request(`/api/settings/models/${id}/default`, { method: 'POST' }),
};

export const exportUrl = (path: string): string => `${BASE}${path}`;

/** Live payload when the backend is up; bundled snapshot when it is offline. */
export async function loadDashboardSnapshot() {
  const { default: snapshot } = await import('./data/snapshot.json');
  return snapshot;
}

export async function loadDashboard() {
  try {
    const payload = await api.dashboard();
    if ((payload as { products?: unknown[] })?.products?.length) {
      return { payload, mode: 'live', error: null };
    }
  } catch {
    /* fall through to offline snapshot */
  }
  try {
    return { payload: await loadDashboardSnapshot(), mode: 'snapshot', error: null };
  } catch {
    return { payload: null, mode: 'empty', error: 'No data available. Start the FastAPI backend or seed the database.' };
  }
}

export function statusOf(product: { current_stock: number; min_stock_threshold: number }): 'out' | 'low' | 'ok' {
  if (product.current_stock === 0) return 'out';
  if (product.current_stock < product.min_stock_threshold) return 'low';
  return 'ok';
}

export const money = (value?: number) =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }).format(value || 0);
export const number = (value?: number) => new Intl.NumberFormat('en-US').format(value || 0);
