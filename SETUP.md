# InventraAI — Setup & Run Guide

Everything needed to run the project from a clean checkout: backend, both
frontends, the database, the Settings page (LLM providers/models), tests, and
benchmarking.

---

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.9+ (3.12 tested) | `python --version` |
| Node.js | 18+ (24 tested) | only needed for the React frontend |
| npm | 9+ | ships with Node |
| Git | any | |

Windows, macOS, and Linux are supported. Windows commands are shown; Unix
differences are noted.

---

## 1) Install

```powershell
git clone <your-repo-url> InventraAI
cd InventraAI

python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux

pip install --upgrade pip
pip install -r requirements.txt
```

React frontend dependencies (separate folder):

```powershell
cd frontend-react
npm install
cd ..
```

---

## 2) Configure `.env`

```powershell
copy .env.example .env           # Windows
# cp .env.example .env          # macOS / Linux
```

Minimum for LLM features (chat, benchmarking):

```ini
LLM_PROVIDER=ollama
LLM_BASE_URL=https://ollama.com/v1
LLM_API_KEY=your-key-here
LLM_MODEL=gemma4:31b
```

Everything else has defaults (database path, forecasting, reorder rules,
benchmark models, API host/port). Any OpenAI-compatible provider works
(Ollama Cloud, Groq, OpenAI, local Ollama at `http://localhost:11434/v1`).

> `.env` is the **fallback**. Once you add providers/models on the Settings
> page, the database values take precedence (see §6).

---

## 3) Initialize the database

```powershell
python scripts/init_db.py
# wipe and re-seed (100 products, 90 days of sales):
python scripts/init_db.py --reset --products 100 --days 90
```

Creates `data/inventory.db` (SQLite, WAL mode). Re-running is idempotent.

---

## 4) Run the backend

```powershell
.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

- API + docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/health
- Metrics: http://127.0.0.1:8000/api/metrics
- The legacy HTML dashboard is served at http://127.0.0.1:8000/ by default.

`--reload` restarts the server automatically when Python files change.

---

## 5) Run a frontend

### Option A — React dashboard (recommended, dev server)

```powershell
cd frontend-react
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to `http://127.0.0.1:8000`,
so keep the backend running.

### Option B — legacy HTML dashboard

Just open http://127.0.0.1:8000/ while the backend runs (no build step).

### Option C — production build served by FastAPI

```powershell
cd frontend-react
npm run build
cd ..

$env:FRONTEND_DIR="frontend-react/dist"      # PowerShell
# export FRONTEND_DIR=frontend-react/dist    # bash
.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

http://127.0.0.1:8000 now serves the React build.

---

## 6) Settings page: models & API keys (stored in the database)

Open **Settings** in the React frontend. You can manage everything without
editing `.env`:

1. **Add provider** — name, base URL (e.g. `https://ollama.com/v1`), API key.
2. **Add model** — pick the provider, enter the model tag (e.g. `gemma4:31b`),
   optionally mark it as the default.
3. **Make default** / **delete** any model or provider from the list.

How it is stored:

| Table | Columns |
|---|---|
| `llm_providers` | `provider_id, name, base_url, api_key, created_at` |
| `llm_models` | `model_id, provider_id, model_name, label, is_default, enabled, created_at` |

Rules:

- **Database wins over `.env`** for the active model, endpoint, and key.
  If the database has no models, `.env` values are used (shown as
  `source: env` in the UI).
- Exactly one model is the default; deleting it promotes the next model.
- API keys are **never returned unmasked** (`sk-1…abcd`) and never written to
  benchmark evidence files or logs. They are stored in the local SQLite file,
  so protect `data/inventory.db` like any credential file.
- The chat agent, the benchmark model picker, and `/api/health` all resolve
  through these settings. Changing them rebuilds the cached chat agent
  automatically.

API endpoints (used by the page): `GET /api/settings/llm`,
`POST/PUT/DELETE /api/settings/providers[/{id}]`,
`POST/DELETE /api/settings/models[/{id}]`,
`POST /api/settings/models/{id}/default`.

---

## 7) Tests & quality checks

```powershell
# All offline tests (no network / LLM required)
.venv\Scripts\python.exe -m pytest -q

# Focused suites
.venv\Scripts\python.exe -m pytest tests/test_benchmark_stats.py tests/test_benchmark_export.py tests/test_llm_settings.py -q

# Frontend typecheck + production build
cd frontend-react
npm run typecheck
npm run build
```

---

## 8) Benchmarking

Dashboard: **Benchmarking** page → pick suite/models/cases/mode/repeats → Start.
The model list comes from Settings (or `.env` when the database is empty).

CLI (same engine):

```powershell
python scripts/run_benchmark.py --mode baseline --smoke
python scripts/run_benchmark.py --mode optimized
python scripts/run_benchmark.py --models gemma4:31b --prompts c01,c07,c12 --repeats 3
```

Reports from saved evidence (`benchmark_results/run_*.json`):

```powershell
# Markdown report with 95% CIs, failure taxonomy, Pareto frontier
python scripts/benchmark_report.py benchmark_results/run_xxx.json

# Paired Baseline vs Optimized comparison (Wilcoxon / McNemar p-values)
python scripts/benchmark_report.py base.json opt.json --compare --out docs/t18_compare.md
```

Optional cost columns: set `BENCHMARK_MODEL_PRICES` (JSON, USD per 1M tokens)
in `.env` or add prices before a run.

---

## 9) Ports and stopping servers (Windows)

```powershell
# who is using the ports?
Get-NetTCPConnection -LocalPort 8000,5173 -State Listen |
  Select-Object LocalPort, OwningProcess

# stop a process by id
Stop-Process -Id <pid> -Force
```

| Service | Default URL |
|---|---|
| FastAPI backend | http://127.0.0.1:8000 |
| React dev server | http://localhost:5173 |

---

## 10) Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: src` | Run commands from the project root (or install the package). |
| `database is locked` | WAL + busy timeout are enabled; close other writers (imports/benchmarks) or retry. |
| DB not found / empty dashboard | `python scripts/init_db.py` |
| Chat/benchmark errors about API key | Add a provider with a key in Settings, or set `LLM_API_KEY` in `.env`. |
| Model 404 / not available | Verify the exact tag on the provider; use Settings to add the right model name. |
| Port already in use | Stop the old process (see §9) or use another port. |
| React page loads but API calls fail | Backend not running, or not on port 8000 (Vite proxy target). |
| `npm run build` TypeScript errors | `npm run typecheck` and fix the reported file. |
| Stale UI after code changes | Backend `--reload` restarts; Vite hot-reloads; hard-refresh the browser. |

---

## Project layout (short)

```text
InventraAI/
├── SETUP.md                 # this file
├── README.md                # project overview
├── requirements.txt
├── .env.example
├── scripts/                 # init_db, run_benchmark, benchmark_report, chat_cli
├── src/
│   ├── agent/               # LangGraph agent, LLM client, tracing
│   ├── api/                 # FastAPI app, routes, schemas, observability
│   ├── benchmark/           # dataset, runner, stats, export
│   ├── database/            # connection, schema.sql, seed data
│   ├── services/            # inventory, sales, forecast, reorder, import, llm settings
│   └── tools/               # agent tools
├── frontend/                # legacy HTML/JS dashboard
├── frontend-react/          # React 19 + Vite + TypeScript (incremental)
├── tests/                   # pytest (offline)
├── data/                    # SQLite DB + backups (gitignored)
└── benchmark_results/       # evidence JSON + Excel/Markdown reports
```
