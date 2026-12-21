"""Benchmark runner — FYP Roadmap §5 methodology, production-ready.

Pipeline (read this top-to-bottom to understand the whole experiment):
  1. Candidate selection: 5 Ollama (Cloud) model tags from .env
     LLM_BENCHMARK_MODELS. Exact tags + provider + base URL are recorded
     in every saved file (reproducibility).
  2. Repeatable cases: 20 frozen prompts in dataset.py, never changed
     between Baseline and Optimized runs.
  3. Two paired modes:
       - baseline  (original prompt — see src/agent/graph.py)
       - optimized (shorter context, clearer structure — same tools)
  4. Evidence per run: date, model tag, settings (temperature),
     case ID, output preview, measured values (latency, steps,
     token proxy), and errors. One bad model never kills the run.
  5. Metrics (per PDF):
       Task success  — non-empty answer without raising
       Quality       — tool_accuracy (expected tools subset check)
                       + forecast MAE/MAPE for forecast prompts
       Latency/usage — wall time mean/median/p95, steps (LLM calls),
                       token proxy = chars // 4 (consistent proxy)

Public API used by the dashboard + CLI:
  start_benchmark(models, prompt_ids, repeats, mode) -> job dict
  get_job(job_id) -> job dict | None  (polled live by the UI)
  latest_saved_result() -> dict | None
"""
from __future__ import annotations

import json
import math
import statistics
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.agent.graph import VALID_MODES, ask_agent, create_inventory_agent
from src.agent.routing import route_tools
from src.agent.tracing import BenchmarkTrace
from src.benchmark.dataset import BENCHMARK_PROMPTS, BENCHMARK_PROMPTS_V2, BENCHMARK_SUITES, DEFAULT_SUITE
from src.benchmark.stats import analyze_results
from src.config import (
    BENCHMARK_MODEL_PRICES,
    BENCHMARK_OUTPUT_DIR,
    BENCHMARK_TEMPERATURE,
    BENCHMARK_WARMUP,
    LLM_BENCHMARK_MODELS,
    build_run_metadata,
)
from src.services.llm_settings_service import is_local_url, list_model_names, resolve_model

# Typing helper
from typing import Any, Optional

_lock = threading.Lock()
_jobs: dict[str, dict] = {}
_cancel_events: dict[str, threading.Event] = {}
# Durability: a checkpoint JSON + an append-only rows JSONL per job, so a
# server restart never loses a long benchmark. Restored jobs come back as
# "interrupted" (a thread cannot be resumed) but their rows stay exportable.
_JOBS_DIR = Path(BENCHMARK_OUTPUT_DIR) / "jobs"
_MAX_RESTORED_JOBS = 20

# Prompts whose quality is judged by forecast error (deterministic Python,
# not LLM opinion). See forecast_service.validate_forecast().
_FORECAST_IDS = {"p10", "p11", "p12", "c07", "c08", "c19"}

# Anti-hallucination cases: a wrong answer must fail even if a tool ran.
_GUARDRAIL_IDS = {"p20", "c20"}
_NOT_FOUND_PHRASES = ("not found", "no product", "does not exist", "no matching product",
                      "couldn't find", "could not find")


# ---------------------------------------------------------------- helpers ---
def _score_tools(expected: list[str], called: list[str], expected_any: list[list[str]] | None = None) -> bool:
    """True when every mandatory tool is called and at least one tool per
    optional alternative group is called."""
    called_set = set(called)
    if expected:
        if not all(t in called_set for t in expected):
            return False
    for group in expected_any or []:
        if group and not any(t in called_set for t in group):
            return False
    return True


def _estimate_tokens(text: str) -> int:
    """Consistent token proxy: chars // 4 (matches PDF allowance).

    Used only when the provider does not return usage counts. It is
    compared between models/modes, never quoted as a vendor bill.
    """
    return max(0, len(text or "") // 4)


def _guardrail_ok(prompt: dict, answer: str) -> bool:
    """Anti-hallucination check for the not-found cases (p20/c20).

    The answer must say the product is absent; inventing stock/price for an
    unknown SKU fails the case even when a tool was called.
    """
    if prompt.get("id") not in _GUARDRAIL_IDS:
        return True
    lowered = (answer or "").lower()
    return any(phrase in lowered for phrase in _NOT_FOUND_PHRASES)


def _release_model(model: str) -> None:
    """Best-effort `ollama stop` for LOCAL models so VRAM is freed between
    candidates. No-op for cloud endpoints or when the Ollama CLI is absent."""
    try:
        base_url = resolve_model(model).get("base_url") or ""
        if not is_local_url(base_url):
            return
        subprocess.run(["ollama", "stop", model], capture_output=True, timeout=15, check=False)
    except Exception:
        pass


def _percentile(values: list[float], pct: float) -> float:
    """p95 style percentile without numpy (works on py3.9, no deps)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    k = (len(ordered) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(ordered[int(k)])
    return float(ordered[int(f)] * (c - k) + ordered[int(c)] * (k - f))


def _forecast_reference() -> dict:
    """Ground-truth MAE/MAPE for SKU-0001 (the forecast prompts' product).

    Computed deterministically from SQLite, so the report can state
    'forecast quality of the system' without trusting LLM prose.
    """
    try:
        from src.services.forecast_service import validate_forecast

        # SKU-0001 -> product row lookup is case-insensitive via tools,
        # but the service layer needs product_id; resolve via inventory tool.
        from src.tools.inventory_tools import tool_search_products

        found = tool_search_products("SKU-0001") or []
        if not found:
            return {}
        pid = found[0].get("product_id")
        if pid is None:
            return {}
        val = validate_forecast(pid)
        return val.get("metrics", {}) if isinstance(val, dict) else {}
    except Exception:
        return {}


def _aggregate(results: list[dict]) -> dict:
    """Mean/median/p95 + success/accuracy for one model's rows.

    Returns numbers the dashboard summary table renders directly.
    """
    empty = {
        "total": 0, "success_rate": 0.0, "tool_accuracy": None,
        "avg_latency_ms": 0.0, "median_latency_ms": 0.0, "p95_latency_ms": 0.0,
        "avg_steps": 0.0, "avg_tokens": 0.0, "token_source": "none",
        "forecast_mae": None, "forecast_mape": None,
    }
    if not results:
        return empty
    latencies = [float(r.get("latency_ms", 0.0)) for r in results]
    steps = [float(r.get("steps", 0)) for r in results]
    # Real provider counts win; the chars/4 proxy is a clearly-labelled fallback.
    actual_tokens = [float(r["tokens_total"]) for r in results if r.get("tokens_total") is not None]
    proxy_tokens = [float(r.get("tokens_proxy") or 0) for r in results]
    tokens = actual_tokens or proxy_tokens
    token_source = "actual" if actual_tokens else ("proxy" if proxy_tokens else "none")
    forecasts = [r for r in results if r.get("forecast_metrics")]
    forecast_mae = forecast_mape = None
    if forecasts:
        maes = [float(f["forecast_metrics"]["mae"]) for f in forecasts
                if f["forecast_metrics"].get("mae") is not None]
        mapes = [float(f["forecast_metrics"]["mape"]) for f in forecasts
                 if f["forecast_metrics"].get("mape") is not None]
        if maes:
            forecast_mae = round(statistics.mean(maes), 3)
        if mapes:
            forecast_mape = round(statistics.mean(mapes), 3)
    scored = [r for r in results if r.get("tool_accuracy") is not None]
    return {
        "total": len(results),
        "success_rate": round(sum(1 for r in results if r.get("success")) / len(results) * 100, 1),
        "tool_accuracy": round(sum(1 for r in scored if r.get("tool_accuracy")) / len(scored) * 100, 1) if scored else None,
        "avg_latency_ms": round(statistics.mean(latencies), 1) if latencies else 0.0,
        "median_latency_ms": round(statistics.median(latencies), 1) if latencies else 0.0,
        "p95_latency_ms": round(_percentile(latencies, 95), 1) if latencies else 0.0,
        "avg_steps": round(statistics.mean(steps), 2) if steps else 0.0,
        "avg_tokens": round(statistics.mean(tokens), 1) if tokens else 0.0,
        "token_source": token_source,
        "forecast_mae": forecast_mae,
        "forecast_mape": forecast_mape,
    }


# -------------------------------------------------------------- durability --
def _checkpoint_payload(job: dict) -> dict:
    """Compact, restart-safe view of a job (no rows, no trace events)."""
    summary = {}
    for model, s in (job.get("summary") or {}).items():
        summary[model] = {k: v for k, v in s.items() if k != "rows"}
    return {
        "id": job.get("id"),
        "status": job.get("status"),
        "mode": job.get("mode"),
        "modes": job.get("modes", []),
        "suite": job.get("suite"),
        "custom_questions": job.get("custom_questions", []),
        "models": job.get("models", []),
        "prompt_ids": job.get("prompt_ids", []),
        "repeats": job.get("repeats", 1),
        "total": job.get("total", 0),
        "done": job.get("done", 0),
        "progress_pct": job.get("progress_pct", 0.0),
        "current_model": job.get("current_model", ""),
        "current_prompt": job.get("current_prompt", ""),
        "cancel_requested": bool(job.get("cancel_requested")),
        "summary": summary,
        "stats": job.get("stats", {}),
        "metadata": job.get("metadata") or {},
        "error": job.get("error", ""),
        "file": job.get("file", ""),
        "started_at": job.get("started_at", ""),
        "finished_at": job.get("finished_at", ""),
    }


def _job_paths(job_id: str) -> tuple[Path, Path]:
    _JOBS_DIR.mkdir(parents=True, exist_ok=True)
    return _JOBS_DIR / f"{job_id}.json", _JOBS_DIR / f"{job_id}.rows.jsonl"


def _persist_checkpoint(job_id: str) -> None:
    """Atomically write the compact job checkpoint (best effort)."""
    with _lock:
        job = _jobs.get(job_id)
        if not job:
            return
        payload = _checkpoint_payload(job)
    try:
        path, _ = _job_paths(job_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass  # durability is best-effort; never kill a run over disk I/O


def _append_row(job_id: str, row: dict) -> None:
    """Append one finished row to the job's JSONL (trace excluded)."""
    try:
        _, path = _job_paths(job_id)
        clean = {k: v for k, v in row.items() if k != "trace"}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(clean, default=str) + "\n")
    except Exception:
        pass


def _restore_jobs() -> None:
    """Reload recent job checkpoints + rows after a restart."""
    try:
        if not _JOBS_DIR.is_dir():
            return
        files = sorted(_JOBS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime,
                       reverse=True)[:_MAX_RESTORED_JOBS]
        for path in files:
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            job_id = job.get("id")
            if not job_id or job_id in _jobs:
                continue
            results: list[dict] = []
            rows_path = path.with_name(f"{job_id}.rows.jsonl")
            if rows_path.is_file():
                for line in rows_path.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line:
                        try:
                            results.append(json.loads(line))
                        except Exception:
                            pass
            if job.get("status") in ("running", "queued"):
                job["status"] = "interrupted"
                job["error"] = ("Server restarted while this job was running. "
                                "Finished rows were kept; resume to continue.")
                job["cancel_requested"] = False
            job["results"] = results
            job["done"] = len(results)
            if job.get("status") == "interrupted":
                job["current_prompt"] = f"Interrupted after {len(results)} saved row(s). Resume to continue."
            models = job.get("models") or []
            if results:
                summary = {}
                for model in models:
                    model_rows = [r for r in results if r.get("model") == model]
                    summary[model] = {**_aggregate(model_rows), "rows": model_rows}
                job["summary"] = summary
                if not job.get("stats"):
                    try:
                        job["stats"] = analyze_results(
                            results, models=models, price_map=BENCHMARK_MODEL_PRICES)
                    except Exception:
                        job["stats"] = {}
            _jobs[job_id] = job
    except Exception:
        pass


# ------------------------------------------------------------------ engine --
def run_single(agent, prompt: dict, model: str, mode: str = "baseline", trace: Any = None) -> dict:
    """Run ONE prompt against ONE model. Never raises (records error instead).

    Each row = one evidence record: case ID, model, mode, measured values,
    tool list, answer preview, and (for forecast prompts) ground-truth error.
    """
    started = time.perf_counter()
    try:
        result = ask_agent(agent, prompt["question"], trace=trace)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        answer = (result.get("answer") or "").strip()
        tools = result.get("tools") or []
        usage = result.get("usage") or {}
        tool_ok = None if prompt.get("custom_question") else _score_tools(
            prompt.get("expected_tools") or [], tools, prompt.get("expected_any") or []
        )
        guard_ok = _guardrail_ok(prompt, answer)
        # Success = non-empty answer AND at least one real tool call AND the
        # anti-hallucination guardrail. A bare text answer is not success,
        # otherwise a model that ignores the tools scores 100%.
        ok = bool(answer) and bool(tools) and guard_ok
        forecast_metrics = _forecast_reference() if prompt["id"] in _FORECAST_IDS else {}
        return {
            "id": prompt["id"],
            "question": prompt["question"],
            "category": prompt.get("category", ""),
            "model": model,
            "mode": mode,
            "status": ("success (unscored)" if ok else "failed") if tool_ok is None else ("passed" if (ok and tool_ok) else ("success" if ok else "failed")),
            "success": ok,
            "tool_accuracy": tool_ok,
            "guardrail_ok": guard_ok,
            "tools_called": tools,
            "expected_tools": prompt.get("expected_tools") or [],
            "expected_any": prompt.get("expected_any") or [],
            "steps": result.get("steps", 0),
            "latency_ms": latency_ms,
            "tokens_in": usage.get("input_tokens"),
            "tokens_out": usage.get("output_tokens"),
            "tokens_total": usage.get("total_tokens"),
            "tokens_proxy": _estimate_tokens(prompt["question"] + " " + answer),
            "forecast_metrics": forecast_metrics,
            "answer_preview": answer[:400],
            "error": "",
        }
    except Exception as exc:  # benchmark must never crash on one bad model
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "id": prompt["id"],
            "question": prompt["question"],
            "category": prompt.get("category", ""),
            "model": model,
            "mode": mode,
            "status": "error",
            "success": False,
            # No model response means tool selection could not be scored.
            "tool_accuracy": None,
            "guardrail_ok": False,
            "tools_called": [],
            "expected_tools": prompt.get("expected_tools") or [],
            "expected_any": prompt.get("expected_any") or [],
            "steps": 0,
            "latency_ms": latency_ms,
            "tokens_in": None,
            "tokens_out": None,
            "tokens_total": None,
            "tokens_proxy": _estimate_tokens(prompt["question"]),
            "forecast_metrics": {},
            "answer_preview": "",
            "error": str(exc),
        }


def _resolve_suite_prompts(suite: str | None, custom_questions: Optional[list[str]] = None) -> tuple[list[dict], str]:
    """Return (prompts, resolved_suite) with safe fallback to default suite."""
    if custom_questions:
        prompts = []
        for i, q in enumerate(custom_questions, start=1):
            prompts.append({
                "id": f"u{i:02d}",
                "question": q,
                "category": "custom",
                "expected_tools": [],
                "expected_any": [],
                "custom_question": True,
                "notes": "Custom user prompt from chat UI.",
            })
        return prompts, "custom"
    chosen = suite if suite in BENCHMARK_SUITES else DEFAULT_SUITE
    return BENCHMARK_SUITES[chosen]["prompts"], chosen


def _save_run(job: dict) -> Path:
    """Write the full evidence file (metadata + summary + every row)."""
    out_dir = Path(BENCHMARK_OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"run_{stamp}_{job['id'][:8]}.json"
    payload = {
        "id": job["id"],
        "mode": job.get("mode", "baseline"),
        "modes": job.get("modes", []),
        "suite": job.get("suite", DEFAULT_SUITE),
        "custom_questions": job.get("custom_questions", []),
        "started_at": job.get("started_at", ""),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "metadata": build_run_metadata(),
        "models": job.get("models", []),
        "prompt_ids": job.get("prompt_ids", []),
        "repeats": job.get("repeats", 1),
        "summary": job.get("summary", {}),
        "stats": job.get("stats", {}),
        "results": job.get("results", []),
    }
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    job["file"] = str(path)
    return path


def run_benchmark_job(job_id: str, models: list[str], prompt_ids: list[str] | None = None,
                      repeats: int = 1, mode: str = "baseline", suite: str | None = None,
                      custom_questions: Optional[list[str]] = None,
                      modes: Optional[list[str]] = None, resume: bool = False) -> None:
    """Background thread body. Updates the job dict for live polling.

    ``modes`` runs several prompt strategies inside one durable experiment
    (e.g. baseline + optimized + routed). Rows keep their own mode field.
    ``resume`` continues an interrupted job from its saved rows.
    """
    mode_list = [m for m in (modes or [mode]) if m in VALID_MODES] or ["baseline"]
    suite_prompts, resolved_suite = _resolve_suite_prompts(suite, custom_questions)
    with _lock:
        job = _jobs[job_id]
        job["status"] = "running"
        job["mode"] = mode_list[0] if len(mode_list) == 1 else "full"
        job["modes"] = mode_list
        job["suite"] = resolved_suite
        job["error"] = ""
        job["finished_at"] = ""

    prompts = [p for p in suite_prompts if (not prompt_ids or p["id"] in prompt_ids)]
    total_runs = len(models) * len(prompts) * max(1, repeats) * len(mode_list)
    with _lock:
        job["total"] = total_runs

    cancel_event = _cancel_events.get(job_id)
    results: list[dict] = list(job.get("results") or []) if resume else []
    done = len(results)
    completed_keys = {
        (r.get("model"), r.get("mode"), r.get("id"), int(r.get("repeat") or 1))
        for r in results
    }
    agent_cache: dict[tuple, Any] = {}

    if resume:
        with _lock:
            for model in models:
                model_rows = [r for r in results if r.get("model") == model]
                job["summary"][model] = {**_aggregate(model_rows), "rows": model_rows}
                for run_mode in mode_list:
                    mode_rows = [r for r in model_rows if r.get("mode") == run_mode]
                    job.setdefault("summary_by_mode", {})[f"{run_mode}::{model}"] = _aggregate(mode_rows)
            job["done"] = done
            job["progress_pct"] = round(done / total_runs * 100, 1) if total_runs else 0.0

    def agent_for(model: str, prompt: dict, run_mode: str) -> Any:
        """One agent per (model, strategy, routed tool set); LLM clients are cached."""
        tools = tuple(route_tools(prompt["question"])) if run_mode == "routed" else ()
        key = (model, run_mode, tools)
        if key not in agent_cache:
            agent_cache[key] = create_inventory_agent(
                model_name=model,
                mode=run_mode,
                temperature=BENCHMARK_TEMPERATURE,
                tool_names=list(tools) or None,
            )
        return agent_cache[key]

    warmup_prompt = {"id": "warmup", "question": "Warm-up. Reply with the single word OK.",
                     "category": "warmup", "expected_tools": [], "expected_any": []}
    try:
        for run_mode in mode_list:
            if cancel_event is not None and cancel_event.is_set():
                break
            for model in models:
                if cancel_event is not None and cancel_event.is_set():
                    break
                with _lock:
                    if model not in job["summary"]:
                        job["summary"][model] = {**_aggregate([]), "rows": []}
                    job["current_model"] = model
                    job["current_prompt"] = f"[{resolved_suite}/{run_mode}] [{model}] warm-up (excluded)"
                # Warm-up call: never recorded, so model loading / cold start
                # is not counted as task time.
                if BENCHMARK_WARMUP:
                    try:
                        run_single(agent_for(model, warmup_prompt, run_mode), warmup_prompt, model, mode=run_mode)
                    except Exception:
                        pass
                for _rep in range(1, max(1, repeats) + 1):
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    for prompt in prompts:
                        if cancel_event is not None and cancel_event.is_set():
                            break
                        if (model, run_mode, prompt["id"], _rep) in completed_keys:
                            continue
                        with _lock:
                            job["current_prompt"] = (
                                f"[{resolved_suite}/{run_mode}] [{model}] rep {_rep}/{max(1, repeats)} · "
                                f"{prompt['id']}: {prompt['question']}"
                            )
                        trace_events: list[dict] = []
                        trace = BenchmarkTrace(model=model, prompt_id=prompt["id"], shared_events=trace_events)
                        with _lock:
                            job["trace"] = trace_events
                        row = run_single(agent_for(model, prompt, run_mode), prompt, model, mode=run_mode, trace=trace)
                        row["repeat"] = _rep
                        row["suite"] = resolved_suite
                        row["trace"] = list(trace_events)
                        done += 1
                        with _lock:
                            results.append(row)
                            job["results"] = results
                            job["done"] = done
                            job["progress_pct"] = round(done / total_runs * 100, 1) if total_runs else 100.0
                            model_rows = [r for r in results if r["model"] == model]
                            job["summary"][model] = {**_aggregate(model_rows), "rows": model_rows}
                            mode_rows = [r for r in results if r["model"] == model and r.get("mode") == run_mode]
                            job.setdefault("summary_by_mode", {})[f"{run_mode}::{model}"] = _aggregate(mode_rows)
                            job["current_prompt"] = ""
                        completed_keys.add((model, run_mode, prompt["id"], _rep))
                        # Durability: one row line + one compact checkpoint per row.
                        _append_row(job_id, row)
                        _persist_checkpoint(job_id)
                _release_model(model)
    except Exception as exc:  # noqa: BLE001 — record and still save evidence
        with _lock:
            job["error"] = str(exc)

    # Statistical analysis (CIs, cost, failure taxonomy, Pareto). Computed
    # outside the lock so live polling keeps responding; additive to the
    # existing summary so the dashboard contract does not change.
    stats_block: dict = {}
    try:
        stats_block = analyze_results(results, models=job.get("models") or models,
                                      price_map=BENCHMARK_MODEL_PRICES)
    except Exception:  # noqa: BLE001 — stats must never lose the evidence file
        stats_block = {}

    cancelled = bool(cancel_event is not None and cancel_event.is_set())
    with _lock:
        job["stats"] = stats_block
        try:
            _save_run(job)
        except Exception:
            pass
        if cancelled and not job.get("error"):
            job["status"] = "cancelled"
        else:
            job["status"] = "done" if not job.get("error") else "failed"
        job["done"] = done
        if not cancelled:
            job["progress_pct"] = 100.0
        job["current_prompt"] = ""
        job["finished_at"] = datetime.now(timezone.utc).isoformat()
    _persist_checkpoint(job_id)
    _cancel_events.pop(job_id, None)


def start_benchmark(models: list[str] | None = None, prompt_ids: list[str] | None = None,
                    repeats: int = 1, mode: str = "baseline", suite: str | None = None,
                    custom_questions: Optional[list[str]] = None,
                    modes: Optional[list[str]] = None) -> dict:
    """Validate inputs, create a job, and launch it in a daemon thread.

    Pass ``modes`` for one full experiment across several prompt strategies.
    """
    import uuid

    mode = mode if mode in VALID_MODES else "baseline"
    mode_list = [m for m in (modes or [mode]) if m in VALID_MODES] or ["baseline"]
    suite_prompts, resolved_suite = _resolve_suite_prompts(suite, custom_questions)
    selected = models or list_model_names()
    job_id = uuid.uuid4().hex[:12]
    with _lock:
        active = next((j for j in _jobs.values() if j.get("status") in ("queued", "running")), None)
        if active is not None:
            raise RuntimeError(
                f"Benchmark {active['id']} is already running. "
                "Wait for it to finish or cancel it first."
            )
        _jobs[job_id] = {
            "id": job_id,
            "status": "queued",
            "mode": mode_list[0] if len(mode_list) == 1 else "full",
            "modes": mode_list,
            "suite": resolved_suite,
            "custom_questions": custom_questions or [],
            "models": selected,
            "prompt_ids": prompt_ids or [p["id"] for p in suite_prompts],
            "repeats": max(1, repeats),
            "total": 0,
            "done": 0,
            "progress_pct": 0.0,
            "current_model": "",
            "current_prompt": "",
            "results": [],
            "summary": {},
            "error": "",
            "file": "",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "metadata": build_run_metadata(),
        }
        _cancel_events[job_id] = threading.Event()
    _persist_checkpoint(job_id)
    t = threading.Thread(
        target=run_benchmark_job,
        args=(job_id, selected, prompt_ids, max(1, repeats), mode, resolved_suite, custom_questions, mode_list),
        daemon=True,
    )
    t.start()
    return _jobs[job_id]


def cancel_benchmark(job_id: str) -> dict | None:
    """Request cancellation; the worker stops after the current row."""
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return None
        if job.get("status") in ("queued", "running"):
            job["cancel_requested"] = True
        event = _cancel_events.get(job_id)
    if event is not None:
        event.set()
    return job


def resume_benchmark(job_id: str) -> dict | None:
    """Continue an interrupted/failed/cancelled job from its saved rows.

    Already-recorded (model, mode, case, repeat) rows are skipped, so evidence
    is never duplicated. Failed rows remain in the evidence file; start a new
    run to retry them.
    """
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return None
        if job.get("status") not in ("interrupted", "cancelled", "failed"):
            raise RuntimeError(f"Job {job_id} is {job.get('status')}; only interrupted, cancelled or failed jobs can resume.")
        active = next((j for j in _jobs.values() if j.get("status") in ("queued", "running")), None)
        if active is not None:
            raise RuntimeError(f"Benchmark {active['id']} is already running. Wait for it to finish or cancel it first.")
        models = job.get("models") or []
        prompt_ids = job.get("prompt_ids") or None
        repeats = int(job.get("repeats") or 1)
        suite = job.get("suite")
        custom = job.get("custom_questions") or None
        modes = job.get("modes") or ([job["mode"]] if job.get("mode") in VALID_MODES else ["baseline"])
        mode = modes[0]
        job["status"] = "queued"
        job["cancel_requested"] = False
        _cancel_events[job_id] = threading.Event()
    _persist_checkpoint(job_id)
    thread = threading.Thread(
        target=run_benchmark_job,
        args=(job_id, models, prompt_ids, repeats, mode, suite, custom, modes, True),
        daemon=True,
    )
    thread.start()
    return _jobs[job_id]


def list_jobs(limit: int = 20) -> list[dict]:
    """Recent jobs (restored ones included), newest first, without row payloads."""
    with _lock:
        jobs = sorted(_jobs.values(), key=lambda j: j.get("started_at") or "", reverse=True)[:limit]
        out = []
        for j in jobs:
            item = {k: v for k, v in j.items() if k not in ("results", "trace")}
            item["summary"] = {
                m: {k: v for k, v in s.items() if k != "rows"}
                for m, s in (j.get("summary") or {}).items()
            }
            out.append(item)
        return out


def get_job(job_id: str) -> dict | None:
    with _lock:
        return _jobs.get(job_id)


def latest_saved_result() -> dict | None:
    out_dir = Path(BENCHMARK_OUTPUT_DIR)
    if not out_dir.is_dir():
        return None
    files = sorted(out_dir.glob("run_*.json"), reverse=True) or sorted(out_dir.glob("*.json"), reverse=True)
    if not files:
        return None
    try:
        return json.loads(files[0].read_text(encoding="utf-8"))
    except Exception:
        return None


__all__ = ["start_benchmark", "cancel_benchmark", "resume_benchmark", "list_jobs", "get_job", "latest_saved_result", "run_single", "_aggregate", "_percentile", "_estimate_tokens", "_score_tools"]

# Restore recent jobs once at import so a restarted server still shows them.
_restore_jobs()
