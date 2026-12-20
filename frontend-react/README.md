# InventraAI — React frontend (Phase 6)

A professional React + Vite dashboard for InventraAI. It talks to the existing
FastAPI backend at `/api/...` and covers every view of the HTML dashboard plus a
CSV import page: Dashboard, Products, Import CSV, Low Stock, Out of Stock,
Top Sellers, Sales, Reorder Advice, Chat, Benchmarking, and Settings.

The original `frontend/` (HTML/JS/Chart.js) is left untouched — this app lives
alongside it.

---

## Why this design

- **Professional, not "AI-looking".** A cool "inventory ledger" identity:
  `#edf1f3` canvas, white ledgers, `#142630` navy sidebar, `#1b2a33` ink, and
  one deep-teal signal colour (`#12655f`). IBM Plex Sans for the interface,
  IBM Plex Mono for SKUs and figures (both self-hosted — no CDN).
- **No gradients, no glow, no neon.** Colour is information, not decoration:
  green = healthy, amber = low, red = out/critical, blue = informational.
- **Sharp corners (2–3 px)**, 4 px spacing grid, tabular numbers, clear
  typographic hierarchy, paginated tables (50 rows) for large catalogues.
- **Accessible & responsive.** Semantic controls, visible focus rings, Escape
  closes dialogs, `prefers-reduced-motion` honoured, collapsible sidebar,
  mobile navigation, scrollable tables, keyboard-friendly chat.
- **Fast.** Views are code-split with `React.lazy`; charts and markdown load
  only where needed. No CDN dependencies — icons are inline SVG.

---

## Quick start

```bash
cd frontend-react
npm install                 # one-time
npm run dev                 # http://localhost:5173
npm run typecheck           # tsc --noEmit (typed modules only)
```

In dev, Vite proxies `/api` → `http://127.0.0.1:8000`, so start the backend in
another terminal:

```bash
uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

If the backend is offline, the Dashboard view falls back to the bundled
**offline snapshot** (generated from `frontend/js/data.js`) and the top bar
shows `Snapshot`. Live-only views (Sales, Reorder, Chat, Benchmarking, forecast
details) show a clear notice instead of fabricating data.

### Production build

```bash
npm run build                       # → frontend-react/dist/
npm run preview                     # optional local preview
```

Serve the built SPA from FastAPI with an opt-in environment variable:

```bash
FRONTEND_DIR=frontend-react/dist uvicorn src.api.main:app --host 127.0.0.1 --port 8000
# → http://127.0.0.1:8000
```

Without that variable, FastAPI keeps serving the original `frontend/` folder.

To point at a remote backend, set `VITE_API_BASE_URL` before building:

```bash
VITE_API_BASE_URL=https://api.example.com npm run build
```

---

## Structure

```text
frontend-react/
├── index.html
├── package.json
├── vite.config.js          # /api proxy for dev
├── tsconfig.json           # incremental TS (allowJs: views stay JSX for now)
├── .gitignore              # node_modules, dist, env, logs
└── src/
    ├── main.jsx            # entry + TanStack QueryClientProvider
    ├── App.jsx             # shell, navigation, view routing
    ├── api.ts              # typed fetch client + SSE chat stream + formatters
    ├── data/snapshot.json  # offline fallback payload
    ├── styles/
    │   ├── tokens.css      # design tokens (palette, spacing, type)
    │   └── app.css         # components, views, responsive rules
    ├── components/
    │   ├── Icon.jsx        # inline SVG icon set
    │   ├── Primitives.jsx  # StatCard, Panel, DataTable, Modal, states
    │   ├── Charts.jsx      # Chart.js wrapper (solid fills, muted palette)
    │   └── ProductModal.jsx
    └── views/
        ├── Overview.jsx
        ├── Products.jsx
        ├── Import.jsx        # CSV import (products + sales)
        ├── StockAlerts.jsx    # LowStock + OutOfStock
        ├── TopSellers.jsx
        ├── Sales.jsx
        ├── Reorder.jsx
        ├── Chat.jsx
        ├── Benchmark.jsx
        └── Settings.jsx
```

---

## Notes on behaviour

- **Data integrity.** Every number comes from SQLite through validated FastAPI
  services. The language model only routes tools and narrates results; chat
  charts are rendered from the exact `labels`/`values` the agent returns.
- **Benchmarking.** Model/prompt selection, Baseline vs Optimized mode, live
  progress, agent trace, per-model summary with 95% CIs, failure taxonomy and
  Pareto charts, cancel, and `.xlsx` / `.md` export all use the same endpoints
  as the original page. Evidence is written by the backend to
  `benchmark_results/`. Server state (config, latest run, live job polling) is
  managed by **TanStack Query** instead of hand-rolled effects.
- **Streaming chat.** Arzo streams over SSE (`/api/chat/stream`): tool-call
  progress lines appear live, then the final answer/charts. If SSE is
  unavailable the client silently falls back to `POST /api/chat`.
- **Conversations.** Chat history is stored in `localStorage` in this browser
  only. Deleting a conversation asks for confirmation.
- **Offline snapshot.** Generated from `frontend/js/data.js`; regenerate with:

  ```bash
  python -c "import re,json,pathlib; s=pathlib.Path('frontend/js/data.js').read_text(encoding='utf-8'); m=re.search(r'window\.PRODUCTS_DATA\s*=\s*(\{.*\})\s*;?\s*$', s, re.S); pathlib.Path('frontend-react/src/data/snapshot.json').write_text(json.dumps(json.loads(m.group(1)), indent=2), encoding='utf-8')"
  ```
