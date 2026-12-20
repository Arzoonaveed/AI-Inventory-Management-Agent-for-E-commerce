"""Offline tests for in-process API observability."""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from src.api import main as api_main, observability

client = TestClient(api_main.app)


def setup_function():
    observability.reset()


def test_snapshot_stats():
    for i in range(1, 101):
        observability.record("GET", "/api/x", 200, float(i))
    snap = observability.snapshot()
    route = snap["routes"]["GET /api/x"]
    assert route["count"] == 100
    assert route["errors"] == 0
    assert route["avg_ms"] == 50.5
    assert 50 <= route["p50_ms"] <= 51
    assert route["p95_ms"] >= 95
    assert route["max_ms"] == 100.0


def test_error_counting():
    observability.record("POST", "/api/y", 500, 12.0)
    observability.record("POST", "/api/y", 422, 3.0)
    snap = observability.snapshot()
    assert snap["routes"]["POST /api/y"]["errors"] == 2
    assert snap["errors"] == 2


def test_middleware_sets_headers_and_records_route():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-request-id"]
    assert float(r.headers["x-process-time-ms"]) >= 0
    assert "GET /api/health" in observability.snapshot()["routes"]


def test_client_request_id_is_echoed():
    r = client.get("/api/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["x-request-id"] == "abc123"


def test_metrics_endpoint_shape():
    client.get("/api/health")
    r = client.get("/api/metrics")
    assert r.status_code == 200
    body = r.json()
    assert {"uptime_s", "requests", "errors", "routes", "benchmark_jobs"} <= set(body)
    assert "GET /api/health" in body["routes"]
    assert "active" in body["benchmark_jobs"]


def test_log_record_carries_request_id():
    observability.install_logging()
    token = observability.request_id_var.set("req-42")
    try:
        record = logging.getLogger("inventraai.test").makeRecord(
            "inventraai.test", logging.INFO, __file__, 1, "hello", (), None)
    finally:
        observability.request_id_var.reset(token)
    assert getattr(record, "request_id", "") == "req-42"
