# Phase 6 — Benchmarking & Optimization (FYP Roadmap §5)

> **Branch:** `phase-6-benchmark`
> **Status:** Complete — dashboard page + CLI + evidence files
> **Owner:** Arzo Naveed (inventory workstream T08–T11, shared T15–T18)
> **Maps to:** Roadmap 5 Oct – 27 Nov 2026 · 5 model candidates · 60% checkpoint

This phase turns the agent into a **measurable system**. It does not add new
inventory features — it proves which model + prompt is most cost-efficient,
with evidence you can show in a viva.

---

## The idea in one paragraph (viva answer)

> "We froze 20 inventory tasks, ran them on 5 Ollama Cloud models in two
> modes — **Baseline** (original prompt) and **Optimized** (shorter context) —
> using the same cases, settings, and success rules. For each run we logged
> task success, tool accuracy, forecast error, latency (median/p95), LLM
> steps, and a token proxy, plus the date, model tag, hardware, and settings.
> A model is 'better' only if it is faster/cheaper **without** losing accuracy."

That is exactly the PDF method (Roadmap p.9, T15–T18).

---

## What was built

| File | Purpose |
|---|---|
| `src/benchmark/dataset.py` | 20 **frozen** prompts `p01..p20` with category + expected tools. Never edit between Baseline/Optimized runs. |
| `src/benchmark/runner.py` | The experiment engine. Background thread, live polling, evidence files. |
| `src/benchmark/stats.py` | CIs, paired tests (Wilcoxon/McNemar), failure taxonomy, Pareto, cost analysis. |
| `src/agent/graph.py` | `BASELINE_PROMPT` (original) + `OPTIMIZED_PROMPT` (shorter). `create_inventory_agent(model, mode)` picks one. |
| `src/config.py` | `build_run_metadata()` — hardware + settings snapshot saved per run. |
| `src/api/routes/benchmark.py` | `GET /config`, `POST /run`, `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/cancel`, `GET /results/latest`, `GET /export/latest`, `GET /export/{id}`, `GET /report/latest`, `GET /report/{id}` |
| `frontend/js/benchmark.js` | Benchmarking page: models, prompts, mode, live rows, summary |
| `frontend-react/` | React + Vite frontend: all ten views, professional neutral theme, code-split, accessible (see below) |
| `scripts/benchmark_report.py` | Markdown report CLI (single run or paired `--compare` with significance tests) |
| `scripts/run_benchmark.py` | CLI twin of the page (`--mode`, `--smoke`) |
| `tests/test_benchmark.py` | Offline unit tests (scoring + aggregation, no network) |

### 1 — Candidate selection (T03/T15)

Five tags from `.env → LLM_BENCHMARK_MODELS` (verified live at
ollama.com/library on 2026-11-05 — API names below, CLI uses `-cloud`):

```ini
LLM_BENCHMARK_MODELS=gpt-oss:20b,gemma4:31b,nemotron-3-nano:30b,beam,gemma4:cloud
```

**Verification verdict:**
| Tag you wanted | On Ollama? | Verdict |
|---|---|---|
| `gpt-oss:20b-cloud` | ✅ exists (`gpt-oss:20b-cloud`) | Use API name `gpt-oss:20b` with `https://ollama.com/v1` |
| `gemma4:31b-cloud` | ✅ exists (`gemma4:31b-cloud`) | Use API name `gemma4:31b` |
| `nemotron-3-nano:30b-cloud` | ✅ exists | Use API name `nemotron-3-nano:30b` |
| `qwen3.5:35b-cloud` | ❌ **404 — does not exist** | `qwen3.5:35b` is local-only (22 GB); true cloud Qwen 3.5 is `qwen3.5:cloud` (397B) |
| `clef:27b-cloud` | ✅ exists but **decision-only** | Uses `/v1/systemone`, NOT chat/tool-calling — moved to separate `clef` check. |
| `deepseek-v4.1-flash` | ❌ exists but **not available free** | Account API returned 402 (usage credits required) |
| `beam:cloud` | ✅ exists, marked **free** | Cloud tools+thinking replacement |
| `gemma4:cloud` | ✅ exists (Gemma 4 cloud endpoint) | Smaller Gemma cloud replacement |

Clef is still usable, but correctly: `python scripts/check_clef.py` or
`POST /api/benchmark/clef/check` (System One). It is **not** in the
20-prompt chat benchmark.

**Verify the exact tag** at `ollama.com/models` before a demo. If a tag is
wrong, its rows come back as `error` and the rest still run — the report
must disclose which runs were feasible (PDF: "Start with a smoke set").

Why cloud? Roadmap Risk #1 is "model downloads/inference exceed hardware
capacity". Cloud removes RAM/VRAM as a blocker, at the cost of network
latency being included. Record it in the final report (hardware is still
logged per run via `build_run_metadata()`).

### 2 — Repeatable cases (frozen)


Two frozen suites are shipped in `dataset.py`:

- **v1** — legacy 20 simple one-tool prompts (`p01..p20`) for regression compares.
- **v2** — active 20 multi-step inventory-decision prompts (`c01..c20`) with mixed stock/sales/
  forecast/reorder/chart evidence, recommendations, and anti-hallucination guardrails. The dashboard
  and CLI default to v2; v1 remains selectable for regression comparison.

Both suites are immutable once runs are recorded. Do not retune a prompt mid-comparison.

`BENCHMARK_SUITES` exposes both:
```ini
v1 → v1 — Basic router (legacy)
v2 → v2 — Complex inventory decisions
```

Cases include cross-functional decision evidence, e.g.:
- c01 board-ready inventory reset with stock + replenishment + sales evidence
- c02 ranked low-stock procurement actions
- c07 restock SKU-0001 using stock, forecast, MAE/MAPE and recommendation
- c12 chart + concentration risk
- c20 missing product must return exactly `XYZ99999 not found` (no hallucination)

### 3 — Baseline vs Optimized (T17)

| Mode | Prompt | What changes |
|---|---|---|
| `baseline` | Original `BASELINE_PROMPT` | Existing context + call pattern |
| `optimized` | `OPTIMIZED_PROMPT` | Shorter context, clearer structure, "no extra tool calls" |

Same models, same 20 cases, same tools, same success rules — only the
prompt differs, so the delta is attributable. Run both modes and compare
**accuracy vs latency**, not just latency alone.

### 4 — Metrics (PDF p.9 table)

Per row (one model × one case × one repeat):

- **Task success** — non-empty answer, no exception
- **Quality** — `tool_accuracy` (expected tools subset) + forecast
  **MAE/MAPE** ground truth for p10–p12 (from `validate_forecast`)
- **Latency/usage** — wall time (mean / **median** / **p95**), `steps`
  (LLM calls), **token proxy** = chars ÷ 4 (consistent proxy)

Per model summary (`_aggregate`): success %, accuracy %, median/p95
latency, avg steps, avg tokens, forecast MAE/MAPE.

### 5 — Evidence files

Every run writes `benchmark_results/run_*.json`:

```json
{
  "id": "...", "mode": "optimized",
  "started_at": "...", "finished_at": "...",
  "metadata": { "python": "...", "platform": "...", "provider": "ollama",
                "base_url": "...", "temperature": 0.2, ... },
  "models": ["..."], "prompt_ids": ["p01", ...], "repeats": 1,
  "summary": { "<model>": { success_rate, tool_accuracy, median_latency_ms,
                            p95_latency_ms, avg_steps, avg_tokens, ... } },
  "results": [ { "id": "p01", "model": "...", "status": "passed",
                 "latency_ms": 1234.5, "steps": 3, "tokens_proxy": 120,
                 "tools_called": ["inventory_summary"],
                 "answer_preview": "...", "error": "" } ]
}
```

Never contains the API key. This file *is* the viva evidence.

### 6 — Statistical analysis (defensibility layer)

A single run is noisy, so every evidence file now also stores a `stats`
block (`src/benchmark/stats.py`, pure stdlib, seeded → reproducible):

- **95% CIs** for mean/median latency via percentile bootstrap (2000 resamples);
  success/accuracy proportions use the **Wilson score interval**.
- **Pareto frontier** per axis (accuracy vs tokens, vs p95 latency, vs USD cost) —
  a model is on the frontier only if no other model is better on both axes.
- **Failure taxonomy** per model: `ok / wrong_tools / empty_answer / timeout /
  http_error / exception` (stacked-bar chart in Excel).
- **Cost** when `BENCHMARK_MODEL_PRICES` is set in `.env` (blended USD per 1M
  tokens, JSON) → cost per successful task. No invented prices: unset means
  token/latency analysis only.
- **Paired significance tests** when comparing two runs: **Wilcoxon** signed-rank
  for latency, **McNemar** for success/tool accuracy (both paired per case),
  plus Cohen's *d* effect size.

```bash
# Markdown report from one run (summary + failure taxonomy + Pareto)
python scripts/benchmark_report.py benchmark_results/run_xxx.json

# Paired Baseline vs Optimized comparison with p-values
python scripts/benchmark_report.py base.json opt.json --compare --out docs/t18_compare.md

# Machine-readable analysis block
python scripts/benchmark_report.py benchmark_results/run_xxx.json --json
```

The Excel export gained a **Statistics** sheet (CI table, failure taxonomy,
Pareto scatter) next to the existing Summary/Results/By Case/Metadata sheets.
Caveat to state in the report: with n < 10 pairs the Wilcoxon p-value is
indicative only; use `--repeats 3` and the full 20-case suite.

---

### 7 — Scoring v2, real tokens, routed mode (reliability pass)

These changes make the benchmark stricter; **runs recorded before them are
not comparable** to new ones. Start a new series.

- **Success is no longer "non-empty answer".** A row succeeds only when the
  answer is non-empty, **at least one tool was called**, and the
  anti-hallucination guardrail passed. `passed` additionally requires the
  case's expected tools. This removes the misleading 100% success / 2-step rows.
- **Guardrail cases** (p20/c20, unknown SKU): the answer must say the product
  is not found (`not found` / `no product` / `does not exist`); inventing stock
  or a price fails the case even if a tool ran.
- **Fair comparison:** one warm-up call per model (excluded from results),
  temperature 0 (`BENCHMARK_TEMPERATURE`), 3 repeats by default, and
  `ollama stop <model>` after each model when the endpoint is local
  (frees GPU memory between candidates).
- **Real token counts:** `tokens_in` / `tokens_out` / `tokens_total` come from
  the provider (`usage_metadata` or OpenAI-style `token_usage`, which Ollama
  maps from `prompt_eval_count` / `eval_count`). `tokens_proxy` (chars ÷ 4)
  remains only as a clearly-labelled fallback; unavailable values stay `None`.
- **Routed mode (third mode):** shorter prompt + only the 4-6 tools relevant
  to the question (`src/agent/routing.py`, deterministic keyword routing that
  never reads the case's expected tools). Compare Baseline vs Optimized vs
  Routed on the same cases.
- **Optimized prompt fix:** "Do not call extra tools" was removed because it
  suppressed multi-tool tasks; it now says to call every tool the task needs.

---

## How to run

```bash
# 1. Dashboard (live rows + progress)
uvicorn src.api.main:app --host 127.0.0.1 --port 8000
# → http://127.0.0.1:8000 → Benchmarking → pick models/prompts/mode → Start

# 2. CLI (same engine) — v2 complex suite is the default
python scripts/run_benchmark.py --mode baseline --smoke
python scripts/run_benchmark.py --mode optimized
python scripts/run_benchmark.py --suite v1 --mode baseline --smoke
python scripts/run_benchmark.py --models gemma4:31b --prompts c01,c07,c12 --repeats 3 --mode baseline

# 3. Offline tests (no network)
python -m pytest tests/test_benchmark.py tests/test_benchmark_stats.py tests/test_benchmark_export.py tests/test_agent.py -q
```

Recommended sequence (PDF):
1. **Smoke** (p01–p05, all models) — confirm tags/keys work.
2. **Baseline** full (20 × 5) — your T16 record.
3. **Optimized** full (20 × 5) — your T17 matched comparison.
4. Write the cost-efficiency report from the two JSON files (T18).

---

## React frontend (Phase 6 UI upgrade)

`frontend-react/` is a **React 19 + Vite 6** client for the same API. It does not
replace the HTML dashboard — both are supported:

```bash
cd frontend-react
npm install
npm run dev                       # http://localhost:5173, /api proxied to :8000
npm run build                     # → frontend-react/dist/

# Optional: serve the React build from FastAPI instead of frontend/
FRONTEND_DIR=frontend-react/dist uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Covers all views (Dashboard, Products, Import CSV, Low Stock, Out of Stock,
Top Sellers, Sales, Reorder Advice, Chat, Benchmarking, Settings), the same benchmark run
flow (models/prompts/suite/mode/repeats → progress → live trace → summary →
result rows → `.xlsx` export), product forecast drill-down, markdown chat with
inline agent charts, and a bundled offline snapshot when the backend is down.
The Benchmarking view also shows 95% CI columns, a failure-taxonomy stacked bar,
a Pareto scatter (accuracy vs tokens), a cancel button for running jobs, and
Markdown report downloads.

Jobs are durable: `benchmark_results/jobs/{id}.json` (checkpoint) +
`{id}.rows.jsonl` (append-only rows) let a restarted server list past jobs as
`interrupted` with their finished rows intact, instead of returning 404.

UI/UX decisions: a cool "inventory ledger" identity — `#edf1f3` canvas, white
surfaces, `#142630` navy sidebar, `#1b2a33` ink, one deep-teal signal colour
(`#12655f`), IBM Plex Sans + Mono (self-hosted), sharp corners, **no gradients
or decorative colour**, colour used only for status, 4 px spacing grid,
tabular numerals, paginated tables, visible focus rings, focus-managed and
Escape-closable dialogs, `prefers-reduced-motion`, collapsible/mobile sidebar,
and code-split views for a small initial bundle. See
`frontend-react/README.md`.

### CSV import

`src/services/import_service.py` + `POST /api/import/preview|commit` +
`GET /api/import/template` let the dashboard bulk-load **products** (with stock)
and **sales history** from CSV:

- flexible header aliases (`stock`, `quantity`, `selling_price`, …),
- row-by-row validation with CSV row numbers; bad rows never block good ones,
- a preview (valid/new/existing/error counts + parsed rows) before writing,
- timestamped database backup to `data/backups/` and one transaction per import,
- duplicate SKU policy: skip or update,
- unknown SKUs in sales files are reported and skipped.
- offline tests: `tests/test_import.py`

## Design rules

- **Frozen cases.** Never retune a prompt in the dataset mid-comparison.
- **One row = one evidence record.** No row, no claim.
- **Errors are data.** A failed model row stays in the file as `error`.
- **Token proxy disclaimer.** Adapters don't always return usage, so we use
  chars÷4 consistently and label it `tokens_proxy` everywhere.
- **Deterministic tools.** All numbers come from SQLite/Python tools;
  the LLM only routes and narrates, so accuracy deltas come from the
  model/prompt, not the data.

## What comes next (W8)

- T18 matched comparison table (Baseline vs Optimized per model).
- Whole-project Cost-Efficiency Report (all 3 agents, shared format).
- Model recommendation grounded in measured rows — no savings claim
  unless the JSON supports it.

---

## Glossary

- **Baseline / Optimized** — the two prompt modes compared head-to-head.
- **Smoke set** — p01–p05 quick run to validate tags/keys before the full run.
- **Tool accuracy** — did the agent call every tool the case expects?
- **p95 latency** — 95% of runs were faster than this; the tail users feel.
- **Token proxy** — estimated tokens (chars ÷ 4) used as a fair cost proxy.
- **Evidence file** — the JSON in `benchmark_results/` with full provenance.
