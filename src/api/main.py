"""InventraAI FastAPI application.

One command starts everything:

    uvicorn src.api.main:app --reload

Serves:
  - the dashboard frontend at /            (frontend/)
  - live data endpoints at /api/...        (SQLite through the service layer)
  - the LangGraph agent at POST /api/chat  (real tool-calling, no fallback)
  - interactive API docs at /docs
"""
from __future__ import annotations

import os
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.api import observability
from src.api.routes import benchmark, chat, dashboard, models, settings
from src.config import API_HOST, API_PORT, LLM_BASE_URL, LLM_MODEL, PROJECT_ROOT

observability.install_logging()

# Serve the original HTML dashboard by default. Set FRONTEND_DIR=frontend-react/dist
# to serve the React build instead (see frontend-react/README.md).
FRONTEND_DIR = PROJECT_ROOT / os.getenv("FRONTEND_DIR", "frontend")

app = FastAPI(
    title="InventraAI API",
    version="0.5.0",
    description="AI inventory management agent for e-commerce - live data and agent endpoints.",
)

# Local-first app: allow the dashboard to call the API even when it is opened
# as a static file (file:// sends an opaque Origin).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(chat.router)
app.include_router(benchmark.router)
app.include_router(settings.router)
app.include_router(models.router)


@app.get("/health")
def health_alias() -> dict:
    """Backwards-friendly alias for monitors; real endpoint remains /api/health."""
    return {"status": "ok", "note": "use /api/health"}


@app.get("/v1/models")
def models_alias() -> dict:
    """Minimal OpenAI-compatible model list for monitors/clients probing this port."""
    return {
        "object": "list",
        "data": [
            {
                "id": LLM_MODEL,
                "object": "model",
                "owned_by": "inventraai",
                "provider": "ollama",
                "base_url": LLM_BASE_URL,
            }
        ],
    }


@app.get("/api/metrics")
def metrics() -> dict:
    """In-process request metrics + benchmark job state (no dependency)."""
    data = observability.snapshot()
    try:
        from src.benchmark.runner import list_jobs

        jobs = list_jobs(limit=50)
        data["benchmark_jobs"] = {
            "recent": len(jobs),
            "active": sum(1 for j in jobs if j.get("status") in ("queued", "running")),
        }
    except Exception:  # noqa: BLE001
        data["benchmark_jobs"] = {"recent": 0, "active": 0}
    return data


@app.middleware("http")
async def no_cache_frontend(request, call_next):
    """Always serve fresh UI assets so a normal reload picks up new JS.

    Without this a browser can keep running a cached chat.js (and thus an
    older feature set) even after the server has new code.
    """
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith(("/js/", "/css/", "/vendor/", "/ms/")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.middleware("http")
async def observability_middleware(request, call_next):
    """Request ID + latency headers, access log, and per-route metrics.

    The route *template* (e.g. /api/benchmark/jobs/{job_id}) is used as the
    metric key, so IDs never explode the metrics map.
    """
    request_id = request.headers.get("x-request-id") or observability.new_request_id()
    token = observability.request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
        if request.url.path.startswith("/api/"):
            route = getattr(request.scope.get("route"), "path", "unmatched")
            observability.record(request.method, route, response.status_code, elapsed_ms)
            log = observability.logger.warning if response.status_code >= 400 else observability.logger.info
            log("%s %s -> %s in %.1f ms", request.method, route, response.status_code, elapsed_ms)
        return response
    except Exception:
        elapsed_ms = (time.perf_counter() - started) * 1000
        route = getattr(request.scope.get("route"), "path", "unmatched")
        observability.record(request.method, route, 500, elapsed_ms)
        observability.logger.exception("%s %s failed after %.1f ms", request.method, route, elapsed_ms)
        raise
    finally:
        observability.request_id_var.reset(token)


# Static dashboard (mounted last so /api routes take precedence).
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


def main() -> None:
    import uvicorn

    uvicorn.run("src.api.main:app", host=API_HOST, port=API_PORT)


if __name__ == "__main__":
    main()
