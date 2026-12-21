# InventraAI — AI-Based Inventory Management Agent for E-commerce

> **Phase 6 — Benchmarking & Optimization (complete).** This tree contains the
> full build through Phase 6: foundation, inventory tools, sales/forecasting,
> the LangGraph agent (Baseline + Optimized prompts), the FastAPI backend,
> the live dashboard, and the Benchmarking page + CLI that runs
> **5 Ollama Cloud models × 20 frozen cases × Baseline/Optimized** with
> full evidence files in `benchmark_results/` (see `docs/PHASE6.md`).

Final Year Project (FYP 2, 5 Oct – 27 Nov 2026) module owned by **Arzo Naveed**.
Part of: *Cost-Efficient Optimization of Open-Source LLM Agents for System-Level Tasks*.
Supervisor: Dr Imran Ali Qureshi.

InventraAI is an intelligent inventory assistant for e-commerce: it monitors stock,
detects low/out-of-stock items, analyzes sales, forecasts demand, recommends reorders,
answers natural-language questions, and exposes everything through a web dashboard.
All heavy logic runs in validated Python functions; the LLM only orchestrates tool
calls and explains results using real data.

---

## Table of contents

- [Features (target)](#features-target)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Project structure](#project-structure)
- [Database schema](#database-schema)
- [Dummy data](#dummy-data)
- [Testing](#testing)
- [Git workflow / phases](#git-workflow--phases)
- [Troubleshooting](#troubleshooting)
- [License](#license)

---

## Features (target)

- **Inventory monitoring** — product records, stock quantities, prices, min-stock thresholds.
- **Low-stock detection** — automatic alerts when stock falls below threshold.
- **Inventory queries** — stock lookups, out-of-stock lists, low-stock lists.
- **Sales analysis** — fast/slow sellers, revenue by category, trends over time.
- **Demand forecasting** — moving average / exponential smoothing / linear trend with MAE/MAPE.
- **Smart reorder recommendations** — reorder point, safety stock, recommended quantities.
- **Natural-language interaction** — the **Arzo** assistant powered by Ollama Cloud (model configurable via `.env` or the Settings page), with streamed progress over SSE.
- **What-if analysis** — simulate a hypothetical daily sales rate over a planning period against real stock: expected demand, coverage days, stockout risk, and a reorder recommendation with an explanation. Available in the Reorder page, as `POST /api/what-if`, and as an agent tool (`what_if_simulate`). Read-only: it never changes inventory. — Arzo fetches data with a tool, builds bar/line/pie charts with a chart tool, rendered inline in the chat.
- **Conversation memory** — follow-ups like "chart that book" work because the last 12 turns are sent with each question.
- **Central model registry** — one provider/model catalogue for Chat and Benchmarking, with parameter-size verification and `< 120B` academic eligibility. Unknown sizes are reported as unverified, never guessed.
- **Multi-model Chat** — pick the exact chat model in the Chat UI, or run the same question through several models (sequential by default, parallel when appropriate) and compare their real answers, tools, latency, tokens, and status.
- **Persistent chat history + Excel** — conversations and every model response are stored in SQLite and can be downloaded as an 8-sheet `.xlsx` workbook with embedded charts.
- **Product management** — add and edit products with unique-SKU validation, stock thresholds, supplier, price, and inventory quantity.
- **Web dashboard** — FastAPI backend + HTML/JS (Chart.js) frontend, plus a professional React + Vite frontend in `frontend-react/` (all views, premium responsive design, accessible).
- **CSV import** — bulk-load products (with stock) and sales history from CSV with row-level validation, preview, duplicate handling, and an automatic database backup (`data/backups/`) before every import.
- **Model benchmarking** — compare the configured candidate models on **20 frozen prompts × Baseline/Optimized/Routed strategies × repeats**, reporting task success, tool accuracy, forecast MAE/MAPE, mean/median/p95 latency, steps, token source, and cost where configured — with 95% CIs, a failure taxonomy, a Pareto frontier, paired Wilcoxon/McNemar significance tests, durable job checkpoints, and live row-by-row progress. The academic Excel report contains 12 sheets with embedded charts. Full evidence JSON per run. See `docs/PHASE6.md`.

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.9+, FastAPI, Uvicorn |
| Database | SQLite (via `sqlite3`) |
| Data/ML | pandas, numpy, scikit-learn |
| LLM | Ollama Cloud (OpenAI-compatible), model name from `.env` |
| Agent | LangGraph (tool-calling) — Phase 4 |
| Frontend | HTML / CSS / JS (Chart.js) — Phase 5; React 19 + Vite 6 — Phase 6 (`frontend-react/`) |
| Testing | pytest |

---

## Quick start

> Full walkthrough (backend, both frontends, database, Settings page, tests,
> benchmarking): see **[SETUP.md](SETUP.md)**.

### 1. Clone and enter

```bash
git clone https://github.com/<your-username>/InventraAI.git
cd InventraAI
git checkout phase-1-foundation
```

### 2. Create virtual environment (recommended)

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment

```bash
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

Edit `.env` and set at least:

- `OLLAMA_API_KEY` — your Ollama Cloud key (required for cloud models)
- `OLLAMA_MODEL` — default model, e.g. `llama3.1:8b`
- `DATABASE_PATH` — defaults to `data/inventory.db`

Everything else has sensible defaults.

> **LLM provider flexibility:** Any OpenAI-compatible provider works out of the
> box (Ollama Cloud, Groq, OpenAI, local Ollama). Just set `LLM_BASE_URL`,
> `LLM_API_KEY`, and `LLM_MODEL` in `.env` — no code changes needed.

### 5. Initialize the database (seed dummy data)

```bash
python scripts/init_db.py
```

Expected output:

```text
{'status': 'seeded', 'products': 100, 'inventory': 100, 'sales': <n>}
DB path: ...\data\inventory.db
```

To wipe and re-seed:

```bash
python scripts/init_db.py --reset --products 100 --days 90
```

### 6. Start the whole application with one command

From the project root:

```powershell
.venv\Scripts\python.exe scripts\run_app.py
```

This starts FastAPI on `127.0.0.1:8000` and the React dev server on `127.0.0.1:5173`, then opens the browser. Press `Ctrl+C` to stop both safely.

For a single production server that serves the built React app from FastAPI:

```powershell
.venv\Scripts\python.exe scripts\run_app.py --prod
```

Then open `http://127.0.0.1:8000`.

### 7. Run tests

```bash
python -m pytest -q
```

---

## Configuration

All runtime behavior is controlled through `.env` (see `.env.example`).
The LLM model name is read from `LLM_MODEL` and can be swapped freely,
including in the benchmark runner (`LLM_BENCHMARK_MODELS`). The older
`OLLAMA_*` names remain supported as aliases. The Settings page can also store
providers/models in SQLite; the central registry merges those with the `.env`
fallback.

| Variable | Default | Description |
|---|---|---|
| `LLM_MODE` | `local` | `local`, `cloud`, or `mixed` endpoint routing |
| `LLM_BASE_URL` | `http://localhost:11434/v1` | Active OpenAI-compatible endpoint |
| `LLM_LOCAL_BASE_URL` | `http://localhost:11434/v1` | Local Ollama endpoint |
| `LLM_CLOUD_BASE_URL` | `https://ollama.com/v1` | Cloud Ollama endpoint |
| `LLM_API_KEY` | _(empty)_ | Provider key (not needed for local Ollama) |
| `LLM_MODEL` | `llama3.2:3b` | Default chat model |
| `LLM_BENCHMARK_MODELS` | five small models | Comma-separated benchmark candidates |
| `LLM_CLOUD_MODELS` | `beam` | Bare cloud model tags |
| `DATABASE_PATH` | `data/inventory.db` | SQLite file location |
| `DEFAULT_MIN_STOCK` | `20` | Default minimum stock threshold |
| `REORDER_SAFETY_FACTOR` | `1.5` | Safety stock multiplier |
| `REORDER_LEAD_TIME_DAYS` | `7` | Supplier lead time |
| `FORECAST_HORIZON_DAYS` | `7` | Forecast horizon |
| `FORECAST_VALIDATION_DAYS` | `14` | Validation split size |
| `AGENT_MAX_ITERATIONS` | `8` | Max agent tool-call loops |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8000` | API bind address |

### Switching from local to Ollama Cloud later

The agent, benchmark runner, prompts, tools, database, forecasting, and reorder
workflows are model-agnostic. To move from local Ollama to Ollama Cloud, update
only these environment variables (no code changes):

- `LLM_MODE=cloud` (or keep `mixed` and use a `-cloud` suffix)
- `LLM_LOCAL_BASE_URL` / `LLM_CLOUD_BASE_URL` if your endpoints differ
- `LLM_API_KEY` / `OLLAMA_API_KEY` for cloud credentials
- `LLM_MODEL` / `OLLAMA_MODEL` to the cloud model name (e.g. `gemma4:31b-cloud`)
- `LLM_BENCHMARK_MODELS` / `OLLAMA_BENCHMARK_MODELS` for benchmark candidates
- `LLM_CLOUD_MODELS` for bare cloud tags (default `beam`)

When provider, endpoint, and credentials are already configured, changing only
`LLM_MODEL` is sufficient. Local benchmarking remains available with
`LLM_MODE=local`.

---

## Project structure

```text
InventraAI/
├── .env.example            # environment template
├── .gitignore
├── LICENSE
├── PHASES.md               # phase/branch plan
├── README.md
├── requirements.txt
├── scripts/
│   ├── init_db.py          # DB init / seed entrypoint
│   └── run_app.py          # one-command backend + frontend launcher
├── src/
│   ├── __init__.py
│   ├── config.py           # env-driven configuration
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py  # SQLite connection helper
│   │   ├── schema.sql     # table definitions
│   │   └── seed_data.py   # dummy data generator
│   ├── services/           # (Phase 2+)
│   ├── tools/              # (Phase 2+)
│   ├── agent/              # (Phase 4)
│   ├── api/                # (Phase 5)
│   └── benchmark/          # (Phase 6)
├── frontend/               # (Phase 5) HTML/JS dashboard
├── frontend-react/         # (Phase 6) React + Vite dashboard — see its README
├── tests/
│   └── test_phase1_smoke.py
└── data/                   # SQLite DB (gitignored)
```

---

## Database schema

- **products** — `product_id, sku, name, category, price, cost, min_stock_threshold, supplier, created_at`
- **inventory** — `product_id (PK/FK), current_stock, last_updated`
- **sales** — `sale_id, product_id (FK), quantity, unit_price, sale_date, channel`
- **reorder_history** — `rec_id, product_id (FK), recommended_qty, reason, created_at, status`
- **llm_providers / llm_models** — DB-backed provider and model settings managed from the Settings page.
- **chat_conversations / chat_messages** — persistent chat turns, model identity, tools, charts, latency, token source, cost, and status for single-model and multi-model comparisons.

Indexes on `sales(product_id, sale_date)`, `products(category)`, `llm_models(provider_id)`, and chat message lookup columns. All new tables use `CREATE TABLE IF NOT EXISTS`, so existing databases are upgraded additively.

---

## Dummy data

`src/database/seed_data.py` generates realistic sample e-commerce data:

- 100 products across 8 categories (Electronics, Clothing, Home & Kitchen, Beauty,
  Sports, Books, Toys, Groceries)
- Varied stock levels: ~8% out of stock, ~17% low stock, rest healthy
- 90 days of sales with fast/medium/slow movers and some increasing-demand trends

Seeding is **idempotent** — re-running skips if data already exists. Use `--reset`
to wipe and re-seed.

---

## Testing

```bash
python -m pytest -q
```

The suite covers configuration, schema/seeding, inventory and sales services,
forecasting, reorder/what-if logic, agent tools, API routes, LLM settings,
benchmark runner/statistics/export, chat model selection and comparison,
chat persistence, product create/edit, and embedded Excel charts. Current
result on this checkout: **144 passed**.

---

## Git workflow / phases

Each phase lives on its own branch. `main` holds the integrated build.

| Phase | Branch | Scope |
|---|---|---|
| 1 | `phase-1-foundation` | Scaffold, config, schema, dummy data |
| 2 | `phase-2-inventory-tools` | DB access layer, alerts, validation |
| 3 | `phase-3-sales-forecast` | Sales analysis, demand forecasting |
| 4 | `phase-4-agent-reorder` | LangGraph agent, reorder recommendations |
| 5 | `phase-5-dashboard` | FastAPI + HTML dashboard |
| 6 | `phase-6-benchmark` | Multi-model benchmarking, optimization |

```bash
# Work on a phase
git checkout phase-1-foundation

# Push a phase branch
git push -u origin phase-1-foundation
```

---

## Troubleshooting

- **`ModuleNotFoundError`** — ensure your venv is activated and `pip install -r requirements.txt` ran.
- **DB not found** — run `python scripts/init_db.py`; check `DATABASE_PATH` in `.env`.
- **Re-seed from scratch** — `python scripts/init_db.py --reset`.
- **Ollama errors** — verify `OLLAMA_API_KEY` and `OLLAMA_BASE_URL` in `.env`; the model
  name must be available on your Ollama Cloud account.
- **Tests fail on import** — run from the project root so `src` is importable.

---

## License

MIT — see [LICENSE](LICENSE).