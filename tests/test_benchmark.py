"""Offline unit tests for the Phase-6 benchmark runner (no network)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark.dataset import BENCHMARK_PROMPTS, BENCHMARK_PROMPTS_V2, BENCHMARK_SUITES, DEFAULT_SUITE
from src.benchmark.runner import (
    _aggregate,
    _estimate_tokens,
    _guardrail_ok,
    _percentile,
    _score_tools,
    run_single,
)
from langchain_core.messages import AIMessage, ToolMessage


class _FakeToolAgent:
    """Minimal agent.invoke: optional tool round, then a final answer."""

    def __init__(self, answer, tool_names=None):
        self.answer = answer
        self.tool_names = tool_names or []

    def invoke(self, payload, config=None):
        msgs = []
        if self.tool_names:
            msgs.append(AIMessage(content="", tool_calls=[
                {"name": name, "args": {}, "id": f"call-{i}"}
                for i, name in enumerate(self.tool_names)
            ]))
            msgs.append(ToolMessage(content="{}", name=self.tool_names[0], tool_call_id="call-0"))
        msgs.append(AIMessage(content=self.answer))
        return {"messages": payload["messages"] + msgs}


_PROMPT = {"id": "t01", "question": "Show inventory summary", "category": "inventory",
           "expected_tools": ["inventory_summary"], "expected_any": []}


def test_success_requires_a_tool_call():
    row = run_single(_FakeToolAgent("There are 100 products."), _PROMPT, "m1")
    assert row["success"] is False  # an answer without tools is not a success
    assert row["status"] == "failed"


def test_success_with_tool_call():
    row = run_single(_FakeToolAgent("There are 100 products.", ["inventory_summary"]), _PROMPT, "m1")
    assert row["success"] is True
    assert row["tool_accuracy"] is True
    assert row["status"] == "passed"


def test_guardrail_rejects_hallucinated_product():
    prompt = {"id": "c20", "question": "Research XYZ99999", "category": "guardrail",
              "expected_tools": [], "expected_any": [["search_products", "get_stock"]]}
    bad = run_single(_FakeToolAgent("XYZ99999 has 5 units in stock.", ["search_products"]), prompt, "m1")
    assert bad["guardrail_ok"] is False
    assert bad["success"] is False
    good = run_single(_FakeToolAgent("XYZ99999 not found.", ["search_products"]), prompt, "m1")
    assert good["guardrail_ok"] is True
    assert good["success"] is True


def test_guardrail_helper_only_for_not_found_cases():
    assert _guardrail_ok({"id": "t01"}, "") is True
    assert _guardrail_ok({"id": "p20"}, "Product not found") is True
    assert _guardrail_ok({"id": "p20"}, "It has 3 units") is False


def test_aggregate_prefers_actual_tokens():
    rows = [
        {"latency_ms": 100, "steps": 1, "tokens_total": 40, "tokens_proxy": 999, "success": True, "tool_accuracy": True},
        {"latency_ms": 200, "steps": 2, "tokens_total": 60, "tokens_proxy": 1, "success": True, "tool_accuracy": True},
    ]
    agg = _aggregate(rows)
    assert agg["avg_tokens"] == 50.0
    assert agg["token_source"] == "actual"


def test_aggregate_labels_proxy_fallback():
    agg = _aggregate([{"latency_ms": 100, "steps": 1, "tokens_proxy": 12, "success": True, "tool_accuracy": True}])
    assert agg["avg_tokens"] == 12.0
    assert agg["token_source"] == "proxy"


def test_dataset_has_frozen_twenty_prompts():
    assert len(BENCHMARK_PROMPTS) == 20
    ids = [p["id"] for p in BENCHMARK_PROMPTS]
    assert ids == [f"p{i:02d}" for i in range(1, 21)]
    for p in BENCHMARK_PROMPTS:
        assert p["question"] and p["category"] and p["expected_tools"]


def test_dataset_v2_has_twenty_complex_prompts():
    assert len(BENCHMARK_PROMPTS_V2) == 20
    ids = [p["id"] for p in BENCHMARK_PROMPTS_V2]
    assert ids == [f"c{i:02d}" for i in range(1, 21)]
    assert DEFAULT_SUITE == "v2"
    for p in BENCHMARK_PROMPTS_V2:
        assert p["question"] and p["category"]
        # V2 is deliberately multi-step: not a shallow single-tool fixture.
        assert len(p.get("expected_tools", [])) >= 2 or bool(p.get("expected_any"))
    for suite in BENCHMARK_SUITES.values():
        assert len(suite["prompts"]) == 20


def test_score_tools_with_alternative_groups():
    assert _score_tools([], ["search_products"], [["search_products", "get_stock"]]) is True
    assert _score_tools([], ["sales_summary"], [["search_products", "get_stock"]]) is False
    assert _score_tools(["inventory_summary"], ["inventory_summary"], [["get_stock", "search_products"]]) is False
    assert _score_tools(["inventory_summary"], ["inventory_summary", "search_products"], [["get_stock", "search_products"]]) is True


def test_score_tools_subset_check():
    assert _score_tools(["get_stock"], ["get_stock"]) is True
    assert _score_tools(["top_sellers", "make_bar_chart"], ["top_sellers", "make_bar_chart"]) is True
    assert _score_tools(["top_sellers", "make_bar_chart"], ["top_sellers"]) is False
    assert _score_tools([], []) is True


def test_token_proxy_is_consistent():
    assert _estimate_tokens("abcd") == 1  # 4 chars -> 1 proxy token
    assert _estimate_tokens("") == 0


def test_percentile_p95():
    vals = list(range(1, 101))  # 1..100, p95 -> ~95.05
    p95 = _percentile([float(v) for v in vals], 95)
    assert 94.0 <= p95 <= 96.0
    assert _percentile([], 95) == 0.0


def test_aggregate_computes_median_p95_and_forecast():
    rows = [
        {"total": 1, "success": True, "tool_accuracy": True, "latency_ms": 100.0, "steps": 2, "tokens_proxy": 50,
         "forecast_metrics": {"mae": 1.0, "mape": 10.0}},
        {"total": 1, "success": False, "tool_accuracy": False, "latency_ms": 300.0, "steps": 4, "tokens_proxy": 70,
         "forecast_metrics": {"mae": 3.0, "mape": 30.0}},
    ]
    agg = _aggregate(rows)
    assert agg["total"] == 2
    assert agg["success_rate"] == 50.0
    assert agg["tool_accuracy"] == 50.0
    assert agg["median_latency_ms"] == 200.0
    assert agg["p95_latency_ms"] > 200.0
    assert agg["forecast_mae"] == 2.0
    assert agg["forecast_mape"] == 20.0
