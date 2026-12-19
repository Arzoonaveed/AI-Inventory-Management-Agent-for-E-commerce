# Project Phases

This project is delivered in 6 phases, each on its own git branch.
Final `main` merges all phases.

| Phase | Branch | Status |
|---|---|---|
| 1 | phase-1-foundation | Done (pushed) |
| 2 | phase-2-inventory-tools | Done (pushed) |
| 3 | phase-3-sales-forecast | Done (pushed) |
| 4 | phase-4-agent-reorder | Done (pushed) |
| 5 | phase-5-dashboard | Done (pushed) |
| 6 | phase-6-benchmark | Done (in this tree — dashboard page + CLI + evidence + tests + React UI) |

## Phase 1 - Foundation
Repo structure, configuration via .env, SQLite schema, dummy data (100 products, 90 days sales),
README and run instructions.

## Phase 2 - Inventory Tools
DB access layer, inventory queries, low-stock/out-of-stock detection, validation guardrails.

## Phase 3 - Sales Analysis & Demand Forecasting
Sales summaries, top/slow sellers, trend analysis, demand forecasting with validation + MAE/MAPE.

## Phase 4 - Agentic LLM + Reorder Recommendations
LangGraph agent with tool-calling, reorder recommendation engine, natural-language interaction via Ollama Cloud.

## Phase 5 - HTML Dashboard
FastAPI backend + HTML/JS/Chart.js dashboard: stock, alerts, sales, forecasts, reorder recs, chat.

## Phase 6 - Benchmarking & Optimization
Multi-model benchmark harness (5 Ollama Cloud candidates × 20 frozen cases ×
Baseline vs Optimized), live dashboard page with row-by-row progress, evidence
files in `benchmark_results/` (date, model tag, hardware, settings, case ID,
output, median/p95 latency, steps, token proxy, forecast MAE/MAPE, errors),
CLI twin + offline tests. Also adds `frontend-react/`: a professional React + Vite
client covering all ten views (neutral theme, no gradients, code-split,
accessible), with the same benchmark flow and an offline snapshot fallback.
See `docs/PHASE6.md` and `frontend-react/README.md` (Roadmap §5, T15–T18).
