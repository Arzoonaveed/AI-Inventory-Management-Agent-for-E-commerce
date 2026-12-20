"""Lightweight in-process observability for the FastAPI app.

No external dependency (no Prometheus client): per-route counters plus a
bounded sample of latencies are kept in memory and exposed as JSON at
/api/metrics. Every response carries ``X-Request-ID`` and
``X-Process-Time-Ms``; log lines include the request ID through a
contextvar-backed log record factory.

Why in-process: this is a single-node FYP deployment. A JSON snapshot is
enough to answer "which endpoint is slow?" during a benchmark run, and it
adds zero dependencies. Swap in prometheus_client if it ever scales out.
"""
from __future__ import annotations

import contextvars
import logging
import math
import threading
import time
import uuid
from collections import deque

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
logger = logging.getLogger("inventraai.api")

_lock = threading.Lock()
_started_at = time.time()
_routes: dict[str, dict] = {}
_MAX_SAMPLES = 500

_installed = False
_prev_factory = None


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def install_logging(level: int = logging.INFO) -> None:
    """Idempotent logging setup: every record gets a ``request_id`` field."""
    global _installed, _prev_factory
    if _installed:
        return
    _installed = True
    _prev_factory = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        record = _prev_factory(*args, **kwargs)
        record.request_id = request_id_var.get()
        return record

    logging.setLogRecordFactory(factory)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"))
    root = logging.getLogger()
    if not root.handlers:
        root.addHandler(handler)
    root.setLevel(level)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    k = (len(ordered) - 1) * (pct / 100.0)
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return float(ordered[int(k)])
    return float(ordered[int(f)] * (c - k) + ordered[int(c)] * (k - f))


def record(method: str, path: str, status_code: int, elapsed_ms: float) -> None:
    """Record one finished request against its route template."""
    key = f"{method} {path}"
    with _lock:
        item = _routes.setdefault(key, {
            "count": 0, "errors": 0, "total_ms": 0.0, "max_ms": 0.0,
            "samples": deque(maxlen=_MAX_SAMPLES),
        })
        item["count"] += 1
        item["total_ms"] += elapsed_ms
        item["max_ms"] = max(item["max_ms"], elapsed_ms)
        item["samples"].append(elapsed_ms)
        if status_code >= 400:
            item["errors"] += 1


def snapshot() -> dict:
    """JSON-safe view of the process: uptime + per-route latency stats."""
    with _lock:
        routes = {}
        for key, item in sorted(_routes.items()):
            samples = list(item["samples"])
            routes[key] = {
                "count": item["count"],
                "errors": item["errors"],
                "avg_ms": round(item["total_ms"] / item["count"], 1) if item["count"] else 0.0,
                "p50_ms": round(_percentile(samples, 50), 1),
                "p95_ms": round(_percentile(samples, 95), 1),
                "max_ms": round(item["max_ms"], 1),
            }
        total = sum(i["count"] for i in _routes.values())
        errors = sum(i["errors"] for i in _routes.values())
    return {
        "uptime_s": round(time.time() - _started_at, 1),
        "requests": total,
        "errors": errors,
        "routes": routes,
    }


def reset() -> None:
    """Clear collected metrics (tests, or a deliberate fresh window)."""
    with _lock:
        _routes.clear()


__all__ = ["request_id_var", "logger", "new_request_id", "install_logging",
           "record", "snapshot", "reset"]
