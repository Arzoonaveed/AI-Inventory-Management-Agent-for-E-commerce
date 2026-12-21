"""Statistical analysis for benchmark evidence.

Pure stdlib (math, random, statistics) so it runs on Python 3.9 without
extra dependencies, and every random routine is seeded -> identical output
on every machine (reproducible viva numbers).

Methods
-------
bootstrap_ci       percentile bootstrap CI for a mean or median (Efron)
wilson_interval    score CI for a success proportion (Wilson, 1927)
paired_wilcoxon    two-sided signed-rank test, normal approximation with
                   tie + continuity correction (Wilcoxon, 1945)
mcnemar_test       paired test for binary outcomes (exact binomial <= 200)
cohens_d_paired    effect size for the paired difference
pareto_flags       non-dominated points (max accuracy, min cost/latency)
classify_failure   one bucket per row for the failure-taxonomy chart
analyze_results    per-model stats block saved with every run file
compare_runs       paired Baseline-vs-Optimized comparison of two runs

All rates are percentages (0-100) to match runner._aggregate() and the UI.
"""
from __future__ import annotations

import math
import random
import statistics
from collections import Counter
from typing import Any, Iterable, Optional

# Fixed failure buckets so every report/chart has the same categories.
FAILURE_KINDS = ("ok", "wrong_tools", "empty_answer", "timeout", "http_error", "exception")

_BOOT_N = 2000
_BOOT_SEED = 42
_Z95 = 1.959963984540054


# ------------------------------------------------------------ primitives ---
def _percentile(values: list[float], pct: float) -> float:
    """Linear-interpolation percentile (same rule as runner._percentile)."""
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


def bootstrap_ci(values: Iterable[float], stat: str = "mean", confidence: float = 0.95,
                 n_boot: int = _BOOT_N, seed: int = _BOOT_SEED) -> dict:
    """Percentile-bootstrap confidence interval for the mean or median.

    Seeded on purpose: the same evidence file always yields the same CI,
    which is what makes the numbers in the report reproducible.
    """
    vals = [float(v) for v in values]
    n = len(vals)
    if n == 0:
        return {"n": 0, "estimate": 0.0, "ci_low": 0.0, "ci_high": 0.0, "confidence": confidence}
    fn = statistics.fmean if stat == "mean" else statistics.median
    estimate = fn(vals)
    if n == 1:
        return {"n": 1, "estimate": round(estimate, 3), "ci_low": round(estimate, 3),
                "ci_high": round(estimate, 3), "confidence": confidence}
    rng = random.Random(seed)
    boots = sorted(fn(rng.choices(vals, k=n)) for _ in range(n_boot))
    alpha = (1.0 - confidence) / 2.0
    lo = boots[int(alpha * (n_boot - 1))]
    hi = boots[int((1.0 - alpha) * (n_boot - 1))]
    return {"n": n, "estimate": round(estimate, 3), "ci_low": round(lo, 3),
            "ci_high": round(hi, 3), "confidence": confidence}


def wilson_interval(successes: int, n: int, z: float = _Z95) -> dict:
    """Wilson score interval for a binomial proportion, as percentages."""
    if n <= 0:
        return {"p": 0.0, "low": 0.0, "high": 0.0, "n": 0}
    p = successes / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return {
        "p": round(p * 100, 1),
        "low": round(max(0.0, centre - half) * 100, 1),
        "high": round(min(1.0, centre + half) * 100, 1),
        "n": n,
    }


# ----------------------------------------------------------- significance ---
def _rank_abs(diffs: list[float]) -> tuple[list[float], list[int]]:
    """Average ranks of |diff| (1-based), plus sizes of tie groups."""
    keyed = sorted(range(len(diffs)), key=lambda i: round(abs(diffs[i]), 9))
    ranks = [0.0] * len(diffs)
    tie_groups: list[int] = []
    i = 0
    while i < len(keyed):
        j = i
        while j + 1 < len(keyed) and round(abs(diffs[keyed[j + 1]]), 9) == round(abs(diffs[keyed[i]]), 9):
            j += 1
        avg = (i + j + 2) / 2.0  # ranks i+1 .. j+1, averaged
        for k in range(i, j + 1):
            ranks[keyed[k]] = avg
        tie_groups.append(j - i + 1)
        i = j + 1
    return ranks, tie_groups


def paired_wilcoxon(before: Iterable[float], after: Iterable[float]) -> dict:
    """Two-sided Wilcoxon signed-rank test on paired samples.

    Normal approximation with tie correction and continuity correction.
    With n < 10 treat the p-value as indicative only (documented limit).
    """
    diffs = [float(a) - float(b) for a, b in zip(before, after)]
    diffs = [d for d in diffs if d != 0.0]
    n = len(diffs)
    if n == 0:
        return {"n": 0, "w_plus": 0.0, "w_minus": 0.0, "z": 0.0, "p_value": 1.0, "significant": False}
    ranks, tie_groups = _rank_abs(diffs)
    w_plus = sum(r for r, d in zip(ranks, diffs) if d > 0)
    w_minus = sum(r for r, d in zip(ranks, diffs) if d < 0)
    mu = n * (n + 1) / 4.0
    sigma_sq = n * (n + 1) * (2 * n + 1) / 24.0 - sum(t ** 3 - t for t in tie_groups) / 48.0
    if sigma_sq <= 0:
        z = 0.0
        p = 0.0 if w_plus != mu else 1.0
    else:
        z = w_plus - mu
        z = z - 0.5 if z > 0 else (z + 0.5 if z < 0 else 0.0)  # continuity correction
        z /= math.sqrt(sigma_sq)
        p = math.erfc(abs(z) / math.sqrt(2.0))  # two-sided
    p = min(1.0, max(0.0, p))
    return {"n": n, "w_plus": round(w_plus, 1), "w_minus": round(w_minus, 1),
            "z": round(z, 3), "p_value": round(p, 4), "significant": p < 0.05}


def mcnemar_test(before: Iterable[bool], after: Iterable[bool]) -> dict:
    """McNemar test for paired binary outcomes (success / tool accuracy).

    b = correct before but not after; c = incorrect before but correct after.
    Exact two-sided binomial p for <= 200 discordant pairs, chi-square with
    continuity correction above that.
    """
    b = c = 0
    for x, y in zip(before, after):
        x, y = bool(x), bool(y)
        if x and not y:
            b += 1
        elif y and not x:
            c += 1
    n = b + c
    if n == 0:
        return {"n": 0, "b": 0, "c": 0, "p_value": 1.0, "significant": False, "method": "exact"}
    k = min(b, c)
    if n <= 200:
        tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
        p = min(1.0, 2.0 * tail)
        method = "exact"
    else:
        chi = (abs(b - c) - 1) ** 2 / n
        p = math.erfc(math.sqrt(chi / 2.0))  # chi-square df=1 survival
        method = "chi2"
    return {"n": n, "b": b, "c": c, "p_value": round(p, 4), "significant": p < 0.05, "method": method}


def cohens_d_paired(before: Iterable[float], after: Iterable[float]) -> float:
    """Cohen's d for paired samples (mean diff / sd of diffs)."""
    diffs = [float(a) - float(b) for a, b in zip(before, after)]
    if len(diffs) < 2:
        return 0.0
    sd = statistics.stdev(diffs)
    if sd == 0:
        return 0.0
    return round(statistics.fmean(diffs) / sd, 2)


# ------------------------------------------------------- cost / Pareto -----
def estimate_cost_usd(tokens: float, usd_per_1m_tokens: Optional[float]) -> Optional[float]:
    """Blended token cost in USD, or None when no price is configured."""
    if not usd_per_1m_tokens:
        return None
    return round(float(tokens) / 1_000_000.0 * float(usd_per_1m_tokens), 6)


def pareto_flags(points: list[dict], x_key: str, y_key: str,
                 minimize_x: bool = True, maximize_y: bool = True) -> list[bool]:
    """Non-dominated flags: True when no other point is better on both axes.

    Points with a missing (None) coordinate are never on the frontier.
    """
    flags: list[bool] = []
    for i, p in enumerate(points):
        px, py = p.get(x_key), p.get(y_key)
        if px is None or py is None:
            flags.append(False)
            continue
        dominated = False
        for j, q in enumerate(points):
            if i == j:
                continue
            qx, qy = q.get(x_key), q.get(y_key)
            if qx is None or qy is None:
                continue
            x_ok = qx <= px if minimize_x else qx >= px
            y_ok = qy >= py if maximize_y else qy <= py
            x_strict = qx < px if minimize_x else qx > px
            y_strict = qy > py if maximize_y else qy < py
            if x_ok and y_ok and (x_strict or y_strict):
                dominated = True
                break
        flags.append(not dominated)
    return flags


# ------------------------------------------------------------ taxonomy -----
def classify_failure(row: dict) -> str:
    """One bucket per evidence row: ok / wrong_tools / empty_answer /
    timeout / http_error / exception."""
    if row.get("success") and row.get("tool_accuracy"):
        return "ok"
    if row.get("success"):
        return "wrong_tools"
    err = str(row.get("error") or "").lower()
    if err:
        if "timeout" in err or "timed out" in err:
            return "timeout"
        if any(k in err for k in ("http", "status", "401", "403", "404", "429", "500", "502", "503", "504")):
            return "http_error"
        return "exception"
    return "empty_answer"


# ------------------------------------------------------------ analysis -----
def analyze_results(results: list[dict], models: Optional[list[str]] = None,
                    price_map: Optional[dict] = None) -> dict:
    """Per-model stats block (CIs, cost, failures, Pareto) for one run.

    Additive: the runner's live ``summary`` stays untouched; this richer
    block is saved next to it and rendered by the Excel / Markdown export.
    """
    rows = [r for r in (results or []) if isinstance(r, dict)]
    price_map = price_map or {}
    if models is None:
        models = sorted({str(r.get("model") or "?") for r in rows})

    per_model: dict[str, dict] = {}
    points: list[dict] = []
    for model in models:
        mrows = [r for r in rows if r.get("model") == model]
        n = len(mrows)
        latencies = [float(r.get("latency_ms") or 0.0) for r in mrows]
        # Real provider counts win; the chars/4 proxy is a labelled fallback.
        actual = [float(r["tokens_total"]) for r in mrows if r.get("tokens_total") is not None]
        tokens = actual or [float(r.get("tokens_proxy") or 0.0) for r in mrows]
        token_source = "actual" if actual else ("proxy" if tokens else "none")
        successes = sum(1 for r in mrows if r.get("success"))
        scored_tool = [r for r in mrows if r.get("tool_accuracy") is not None]
        accurate = sum(1 for r in scored_tool if r.get("tool_accuracy"))
        failures = Counter(classify_failure(r) for r in mrows)
        total_tokens = sum(tokens)
        avg_tokens = total_tokens / n if n else 0.0
        p95 = _percentile(latencies, 95)
        price = price_map.get(model)
        cost = estimate_cost_usd(total_tokens, price)
        per_model[model] = {
            "total": n,
            "success_rate_pct": wilson_interval(successes, n),
            "tool_accuracy_pct": wilson_interval(accurate, len(scored_tool)),
            "latency_median_ms": bootstrap_ci(latencies, "median"),
            "latency_mean_ms": bootstrap_ci(latencies, "mean"),
            "p95_latency_ms": round(p95, 1),
            "avg_tokens": round(avg_tokens, 1),
            "token_source": token_source,
            "total_tokens": round(total_tokens, 1),
            "price_usd_per_1m_tokens": price,
            "cost_usd": cost,
            "cost_per_success_usd": round(cost / successes, 6) if cost is not None and successes else None,
            "tokens_per_success": round(total_tokens / successes, 1) if successes else None,
            "failures": {k: failures.get(k, 0) for k in FAILURE_KINDS},
        }
        points.append({
            "model": model,
            "accuracy": round(accurate / n * 100, 1) if n else 0.0,
            "success": round(successes / n * 100, 1) if n else 0.0,
            "avg_tokens": round(avg_tokens, 1),
            "p95_latency_ms": round(p95, 1),
            "cost_usd": cost,
        })

    pareto = {
        "accuracy_vs_tokens": [p["model"] for p, keep in zip(points, pareto_flags(points, "avg_tokens", "accuracy")) if keep],
        "accuracy_vs_latency": [p["model"] for p, keep in zip(points, pareto_flags(points, "p95_latency_ms", "accuracy")) if keep],
        "accuracy_vs_cost": [p["model"] for p, keep in zip(points, pareto_flags(points, "cost_usd", "accuracy")) if keep],
    }
    return {"models": per_model, "points": points, "pareto": pareto}


# ----------------------------------------------------------- comparison ----
def _row_key(row: dict) -> tuple:
    return (str(row.get("model") or "?"), str(row.get("id") or "?"), int(row.get("repeat") or 1))


def _paired_block(base_rows: list[dict], opt_rows: list[dict]) -> dict:
    """Paired comparison stats for matched rows (same model/case/repeat)."""
    lat_a = [float(r.get("latency_ms") or 0.0) for r in base_rows]
    lat_b = [float(r.get("latency_ms") or 0.0) for r in opt_rows]
    tok_a = sum(float(r.get("tokens_proxy") or 0.0) for r in base_rows)
    tok_b = sum(float(r.get("tokens_proxy") or 0.0) for r in opt_rows)
    succ_a = sum(1 for r in base_rows if r.get("success"))
    succ_b = sum(1 for r in opt_rows if r.get("success"))
    acc_a = sum(1 for r in base_rows if r.get("tool_accuracy"))
    acc_b = sum(1 for r in opt_rows if r.get("tool_accuracy"))
    n = len(base_rows)
    mean_a = round(statistics.fmean(lat_a), 1) if lat_a else None
    mean_b = round(statistics.fmean(lat_b), 1) if lat_b else None
    latency_delta_pct = None
    if mean_a and mean_b is not None:
        latency_delta_pct = round((mean_b - mean_a) / mean_a * 100, 1)
    return {
        "n_pairs": n,
        "latency_ms_baseline": mean_a,
        "latency_ms_optimized": mean_b,
        "latency_delta_pct": latency_delta_pct,
        "latency_wilcoxon": paired_wilcoxon(lat_a, lat_b),
        "latency_cohens_d": cohens_d_paired(lat_a, lat_b),
        "success_pct_baseline": round(succ_a / n * 100, 1) if n else 0.0,
        "success_pct_optimized": round(succ_b / n * 100, 1) if n else 0.0,
        "success_mcnemar": mcnemar_test([bool(r.get("success")) for r in base_rows],
                                        [bool(r.get("success")) for r in opt_rows]),
        "tool_accuracy_pct_baseline": round(acc_a / n * 100, 1) if n else 0.0,
        "tool_accuracy_pct_optimized": round(acc_b / n * 100, 1) if n else 0.0,
        "tool_accuracy_mcnemar": mcnemar_test([bool(r.get("tool_accuracy")) for r in base_rows],
                                              [bool(r.get("tool_accuracy")) for r in opt_rows]),
        "tokens_baseline": round(tok_a, 1),
        "tokens_optimized": round(tok_b, 1),
        "tokens_delta_pct": round((tok_b - tok_a) / tok_a * 100, 1) if tok_a else None,
    }


def compare_runs(baseline: dict, optimized: dict) -> dict:
    """Paired Baseline-vs-Optimized comparison of two saved run dicts.

    Rows are matched on (model, case id, repeat), so both runs must have
    used the same frozen suite for a fair pair.
    """
    base = {_row_key(r): r for r in (baseline.get("results") or []) if isinstance(r, dict)}
    opt = {_row_key(r): r for r in (optimized.get("results") or []) if isinstance(r, dict)}
    shared = sorted(set(base) & set(opt))
    per_model = {}
    for model in sorted({k[0] for k in shared}):
        keys = [k for k in shared if k[0] == model]
        per_model[model] = _paired_block([base[k] for k in keys], [opt[k] for k in keys])
    return {
        "baseline_id": baseline.get("id"),
        "optimized_id": optimized.get("id"),
        "baseline_mode": baseline.get("mode", "baseline"),
        "optimized_mode": optimized.get("mode", "optimized"),
        "suite": optimized.get("suite") or baseline.get("suite"),
        "paired": _paired_block([base[k] for k in shared], [opt[k] for k in shared]),
        "models": per_model,
    }


__all__ = [
    "FAILURE_KINDS", "bootstrap_ci", "wilson_interval", "paired_wilcoxon",
    "mcnemar_test", "cohens_d_paired", "estimate_cost_usd", "pareto_flags",
    "classify_failure", "analyze_results", "compare_runs",
]
