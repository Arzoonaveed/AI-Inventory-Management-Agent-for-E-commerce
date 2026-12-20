"""Offline tests for backend hardening: SQLite pragmas + durable jobs."""
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.benchmark.runner as runner
from src.database.connection import get_connection


# ------------------------------------------------------------- SQLite ------
def test_sqlite_pragmas(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    try:
        assert conn.execute("PRAGMA journal_mode;").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout;").fetchone()[0] == 5000
    finally:
        conn.close()


# --------------------------------------------------------- durable jobs ----
def _job(job_id="abc123", status="running"):
    return {
        "id": job_id, "status": status, "mode": "baseline", "suite": "v2",
        "models": ["m1"], "prompt_ids": ["c01"], "repeats": 1,
        "total": 1, "done": 0, "progress_pct": 0.0,
        "summary": {"m1": {"total": 0, "rows": []}},
        "results": [], "started_at": "2026-12-20T10:00:00+00:00",
        "metadata": {},
    }


def test_checkpoint_and_rows_restore_after_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(runner, "_jobs", {})

    job = _job()
    runner._jobs[job["id"]] = job
    runner._persist_checkpoint(job["id"])
    row = {"model": "m1", "id": "c01", "repeat": 1, "latency_ms": 123.0,
           "tokens_proxy": 10, "success": True, "tool_accuracy": True,
           "error": "", "forecast_metrics": {}, "trace": [{"big": "event"}]}
    runner._append_row(job["id"], row)

    runner._jobs.clear()
    runner._restore_jobs()

    restored = runner._jobs[job["id"]]
    assert restored["status"] == "interrupted"  # a dead thread cannot resume
    assert restored["done"] == 1
    assert restored["results"][0]["id"] == "c01"
    assert "trace" not in restored["results"][0]  # traces are live-only
    assert restored["summary"]["m1"]["total"] == 1


def test_cancel_benchmark_sets_event(monkeypatch):
    jobs = {"j1": _job("j1")}
    events = {"j1": threading.Event()}
    monkeypatch.setattr(runner, "_jobs", jobs)
    monkeypatch.setattr(runner, "_cancel_events", events)
    out = runner.cancel_benchmark("j1")
    assert out["cancel_requested"] is True
    assert events["j1"].is_set()
    assert runner.cancel_benchmark("missing") is None


def test_only_one_active_job(monkeypatch):
    monkeypatch.setattr(runner, "_jobs", {"j1": _job("j1")})
    monkeypatch.setattr(runner, "_cancel_events", {})
    try:
        runner.start_benchmark(models=["m1"], prompt_ids=["c01"])
    except RuntimeError as exc:
        assert "already running" in str(exc)
    else:
        raise AssertionError("expected RuntimeError for a second concurrent job")


def test_list_jobs_strips_payloads(monkeypatch):
    job = _job("j1")
    job["results"] = [{"id": "c01"}]
    job["trace"] = [{"x": 1}]
    job["summary"]["m1"]["rows"] = [{"id": "c01"}]
    monkeypatch.setattr(runner, "_jobs", {"j1": job})
    out = runner.list_jobs()
    assert out[0]["id"] == "j1"
    assert "results" not in out[0] and "trace" not in out[0]
    assert "rows" not in out[0]["summary"]["m1"]
