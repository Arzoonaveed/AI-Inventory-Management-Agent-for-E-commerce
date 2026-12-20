"""Offline unit tests for benchmark statistics (no network, no LLM)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark.stats import (
    FAILURE_KINDS,
    analyze_results,
    bootstrap_ci,
    classify_failure,
    cohens_d_paired,
    compare_runs,
    estimate_cost_usd,
    mcnemar_test,
    paired_wilcoxon,
    pareto_flags,
    wilson_interval,
)


# ------------------------------------------------------------ primitives ---
def test_bootstrap_ci_is_seeded_and_contains_estimate():
    vals = [100, 120, 90, 110, 130, 95, 105, 115, 125, 85]
    a = bootstrap_ci(vals)
    b = bootstrap_ci(vals)
    assert a == b  # seeded -> reproducible report numbers
    assert a["ci_low"] <= a["estimate"] <= a["ci_high"]
    assert abs(a["estimate"] - sum(vals) / len(vals)) < 1e-6


def test_bootstrap_ci_constant_data_is_tight():
    res = bootstrap_ci([50] * 10, stat="median")
    assert res["ci_low"] == res["ci_high"] == 50


def test_bootstrap_ci_edge_cases():
    assert bootstrap_ci([])["n"] == 0
    single = bootstrap_ci([7])
    assert single["ci_low"] == single["ci_high"] == 7


def test_wilson_interval_bounds_and_empty():
    w = wilson_interval(8, 10)
    assert 0 < w["low"] < w["p"] < w["high"] < 100
    empty = wilson_interval(0, 0)
    assert empty["p"] == 0.0 and empty["n"] == 0


# -------------------------------------------------------- significance -----
def test_paired_wilcoxon_detects_latency_improvement():
    base = [1000, 1200, 1100, 1300, 900, 1000, 1250, 1150, 1050, 950]
    opt = [800, 900, 850, 1000, 700, 780, 950, 880, 820, 760]
    res = paired_wilcoxon(base, opt)
    assert res["n"] == 10
    assert res["p_value"] < 0.05
    assert res["significant"] is True


def test_paired_wilcoxon_identical_samples():
    x = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    res = paired_wilcoxon(x, x)
    assert res["p_value"] == 1.0
    assert res["significant"] is False


def test_mcnemar_exact_detects_one_sided_improvement():
    before = [False] * 8 + [True] * 2
    after = [True] * 8 + [True] * 2  # 8 improved, 0 worsened
    res = mcnemar_test(before, after)
    assert res["c"] == 8 and res["b"] == 0
    assert res["p_value"] < 0.05
    assert res["method"] == "exact"


def test_mcnemar_symmetric_is_not_significant():
    before = [True, False, True, False]
    after = [False, True, False, True]
    res = mcnemar_test(before, after)
    assert res["p_value"] == 1.0


def test_cohens_d_paired():
    assert cohens_d_paired([1, 2, 3], [1, 2, 3]) == 0.0
    assert cohens_d_paired([10, 20, 30], [5, 10, 15]) > 1.0


# ---------------------------------------------------------- Pareto/cost ----
def test_pareto_flags_keeps_non_dominated():
    pts = [
        {"model": "a", "x": 10, "y": 90},  # dominated by d? no: d has more accuracy AND more cost -> both frontier
        {"model": "b", "x": 20, "y": 80},  # dominated by a (cheaper, more accurate)
        {"model": "c", "x": 5, "y": 70},   # cheapest -> frontier
        {"model": "d", "x": 15, "y": 95},  # most accurate -> frontier
    ]
    flags = pareto_flags(pts, "x", "y")
    assert flags == [True, False, True, True]


def test_pareto_flags_handles_missing_values():
    pts = [{"x": None, "y": 1}, {"x": 1, "y": 1}]
    assert pareto_flags(pts, "x", "y") == [False, True]


def test_estimate_cost_usd():
    assert estimate_cost_usd(1_000_000, 0.5) == 0.5
    assert estimate_cost_usd(1000, None) is None


# ----------------------------------------------------------- taxonomy ------
def test_classify_failure_buckets():
    assert classify_failure({"success": True, "tool_accuracy": True}) == "ok"
    assert classify_failure({"success": True, "tool_accuracy": False}) == "wrong_tools"
    assert classify_failure({"success": False, "error": "Request timed out."}) == "timeout"
    assert classify_failure({"success": False, "error": "HTTP 429 rate limited"}) == "http_error"
    assert classify_failure({"success": False, "error": "boom"}) == "exception"
    assert classify_failure({"success": False, "error": ""}) == "empty_answer"


# ----------------------------------------------------------- analysis ------
def _row(model="m1", pid="c01", repeat=1, latency=1000.0, tokens=100, success=True,
         tool=True, error=""):
    return {
        "model": model, "id": pid, "repeat": repeat, "latency_ms": latency,
        "tokens_proxy": tokens, "success": success, "tool_accuracy": tool, "error": error,
    }


def test_analyze_results_block_shape():
    rows = [
        _row(latency=1000, tokens=100),
        _row(pid="c02", latency=1200, tokens=140),
        _row(pid="c03", latency=3000, tokens=60, success=False, tool=False, error="Request timed out."),
    ]
    analysis = analyze_results(rows, price_map={"m1": 0.2})
    m1 = analysis["models"]["m1"]
    assert m1["total"] == 3
    assert m1["failures"]["ok"] == 2
    assert m1["failures"]["timeout"] == 1
    assert set(m1["failures"]) == set(FAILURE_KINDS)
    assert m1["cost_usd"] is not None
    assert m1["cost_per_success_usd"] is not None
    assert set(analysis["pareto"]) == {"accuracy_vs_tokens", "accuracy_vs_latency", "accuracy_vs_cost"}
    assert analysis["pareto"]["accuracy_vs_cost"]  # priced model is on the cost frontier


def test_analyze_results_without_prices_has_no_cost():
    analysis = analyze_results([_row()])
    assert analysis["models"]["m1"]["cost_usd"] is None
    assert analysis["pareto"]["accuracy_vs_cost"] == []


def test_compare_runs_pairs_rows_and_marks_faster_optimized():
    base = {"id": "a", "results": [_row(pid=f"c{i:02d}", latency=1000.0 + i * 50) for i in range(1, 11)]}
    opt = {"id": "b", "results": [_row(pid=f"c{i:02d}", latency=700.0 + i * 30) for i in range(1, 11)]}
    cmp = compare_runs(base, opt)
    paired = cmp["paired"]
    assert paired["n_pairs"] == 10
    assert paired["latency_delta_pct"] < 0  # optimized is faster
    assert paired["latency_wilcoxon"]["p_value"] < 0.05
    assert "m1" in cmp["models"]


def test_compare_runs_without_shared_pairs_is_safe():
    cmp = compare_runs({"id": "a", "results": [_row(pid="x")]},
                       {"id": "b", "results": [_row(pid="y")]})
    assert cmp["paired"]["n_pairs"] == 0
    assert cmp["paired"]["latency_wilcoxon"]["p_value"] == 1.0
