"""Offline tests for benchmark export (Excel + Markdown), no network."""
import os
import sys
from io import BytesIO

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl
from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api.routes import benchmark as benchmark_routes
from src.benchmark.export import build_comparison_markdown, build_markdown, build_xlsx
from src.benchmark.stats import compare_runs

client = TestClient(api_main.app)


def _row(model, pid, repeat, latency, tokens, success=True, tool=True, error=""):
    return {
        "id": pid, "question": f"Question for {pid}", "category": "inventory",
        "model": model, "mode": "baseline", "status": "passed" if success and tool else "failed",
        "success": success, "tool_accuracy": tool, "tools_called": ["inventory_summary"] if tool else [],
        "expected_tools": ["inventory_summary"], "expected_any": [], "steps": 2,
        "latency_ms": latency, "tokens_proxy": tokens, "forecast_metrics": {},
        "answer_preview": "answer", "error": error, "repeat": repeat, "suite": "v2",
    }


def _job(run_id="testrun01", mode="baseline", offset=0.0):
    results = []
    for model in ("m1", "m2"):
        for i in range(1, 4):
            for repeat in (1, 2):
                results.append(_row(
                    model, f"c{i:02d}", repeat,
                    latency=1000.0 + i * 100 + repeat * 50 + offset,
                    tokens=100 + i * 10,
                    success=(i != 3 or model == "m1"),
                    tool=(i != 3),
                    error="" if i != 3 else "Request timed out.",
                ))
    return {
        "id": run_id, "mode": mode, "suite": "v2", "repeats": 2,
        "models": ["m1", "m2"],
        "started_at": "2026-12-20T10:00:00+00:00", "finished_at": "2026-12-20T10:30:00+00:00",
        "metadata": {"provider": "test", "base_url": "http://test", "model_prices_usd_per_1m": {"m1": 0.2}},
        "summary": {},
        "results": results,
    }


def test_build_xlsx_smoke():
    data = build_xlsx(_job())
    assert data[:2] == b"PK"  # xlsx is a zip container
    assert len(data) > 1000
    wb = openpyxl.load_workbook(BytesIO(data))
    assert wb.sheetnames == [
        "Executive Summary", "Model Comparison", "Strategy Comparison",
        "Raw Run Results", "Per Task Analysis", "Tool Accuracy",
        "Latency Analysis", "Token Usage", "Cost Analysis",
        "Failure Analysis", "Runtime Metadata", "Charts",
    ]
    chart_sheets = {ws.title for ws in wb.worksheets if ws._charts}
    assert {"Executive Summary", "Model Comparison", "Tool Accuracy",
            "Latency Analysis", "Token Usage", "Failure Analysis", "Charts"} <= chart_sheets
    assert len(wb["Charts"]._charts) >= 4


def test_benchmark_excel_download_endpoint(monkeypatch):
    monkeypatch.setattr(benchmark_routes, "latest_saved_result", lambda: _job())
    r = client.get("/api/benchmark/export/latest")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "InventraAI_benchmark_latest.xlsx" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert "Charts" in wb.sheetnames
    assert wb["Charts"]._charts


def test_build_markdown_contains_report_sections():
    md = build_markdown(_job())
    assert "# Benchmark report" in md
    assert "| Model | Runs |" in md
    assert "## Failure taxonomy" in md
    assert "## Pareto frontier" in md
    assert "`timeout`" not in md  # taxonomy values are counts, not names in the summary table


def test_build_comparison_markdown_has_significance_columns():
    cmp = compare_runs(_job("base01", "baseline", offset=0.0),
                       _job("opt01", "optimized", offset=-300.0))
    md = build_comparison_markdown(cmp)
    assert "Baseline vs Optimized" in md
    assert "Wilcoxon p" in md
    assert "McNemar p" in md
    assert "**All**" in md
