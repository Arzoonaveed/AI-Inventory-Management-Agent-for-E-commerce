"""Excel + Markdown export for benchmark evidence files.

Excel export produces a single .xlsx with 5 sheets:
  1. Summary     — per-model metrics + bar charts + line chart
  2. Statistics  — 95% CIs, cost, failure taxonomy, Pareto scatter
  3. Results     — every row (one model × one case × one repeat)
  4. By Case     — per-case view for Baseline vs Optimized compare
  5. Metadata    — hardware/settings snapshot (date, python, platform, models, mode)

Markdown export (build_markdown) renders the same evidence as a report
section you can paste into the FYP write-up; build_comparison_markdown
renders a paired Baseline-vs-Optimized comparison with significance tests.

Works on the JSON evidence dicts produced by runner.py (same shape whether
still running in memory or loaded from benchmark_results/*.json).
No formulas beyond simple cell references — keeps the file portable and
printable for the viva.
"""
from __future__ import annotations

import math
from io import BytesIO
from datetime import datetime, timezone
from typing import Any
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference, ScatterChart, Series
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter, column_index_from_string

from src.benchmark.stats import FAILURE_KINDS, analyze_results

_HDR_FILL = PatternFill("solid", fgColor="142630")
_HDR_FONT = Font(color="FFFFFF", bold=True, size=11, name="Segoe UI")
_SUBHDR_FILL = PatternFill("solid", fgColor="EAF1F0")
_ZEBRA = PatternFill("solid", fgColor="F4F8F7")
_OK_FILL = PatternFill("solid", fgColor="E7F2EB")
_WARN_FILL = PatternFill("solid", fgColor="FBF2DE")
_BAD_FILL = PatternFill("solid", fgColor="F8E9E5")
_THIN = Side(style="thin", color="DFE7E5")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _apply_header(ws, row: int, headers: list[str], start_col: int = 1) -> None:
    for i, h in enumerate(headers, start=start_col):
        c = ws.cell(row=row, column=i, value=h)
        c.fill = _HDR_FILL
        c.font = _HDR_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _BOX
    ws.row_dimensions[row].height = 28


def _auto_width(ws, widths: dict[int, float]) -> None:
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


def _zebra(ws, start_row: int, end_row: int, cols: list[int]) -> None:
    for r in range(start_row, end_row + 1):
        if r % 2 == 0:
            for c in cols:
                ws.cell(row=r, column=c).fill = _ZEBRA


def _fmt_title(ws, cell: str, text: str, size: int = 14) -> None:
    ws[cell] = text
    ws[cell].font = Font(bold=True, size=size, color="2B2B2B", name="Segoe UI")


def _write_summary(wb: Workbook, mode: str, metadata: dict, models: list[str], summary: dict[str, dict]) -> None:
    ws = wb.create_sheet("Executive Summary")
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A5"

    _fmt_title(ws, "A1", "InventraAI — Benchmark Summary")
    ws["A2"] = f"Mode: {mode}   |   Provider: {metadata.get('provider', '?')}   |   Base URL: {metadata.get('base_url', '?')}"
    ws["A2"].font = Font(size=10, italic=True, color="6B6B6B", name="Segoe UI")

    headers = ["Model", "Total runs", "Success %", "Tool accuracy %", "Median latency (ms)", "p95 latency (ms)",
               "Avg steps", "Avg tokens*", "Total time (s)"]
    _apply_header(ws, 4, headers)
    rows: list[list[Any]] = []
    for model in models:
        s = summary.get(model, {}) or {}
        total = int(s.get("total", 0) or 0)
        rows.append([
            model,
            total,
            s.get("success_rate") if total else None,
            s.get("tool_accuracy") if total else None,
            (s.get("median_latency_ms", s.get("avg_latency_ms")) if total else None),
            s.get("p95_latency_ms") if total else None,
            s.get("avg_steps") if total else None,
            s.get("avg_tokens") if total else None,
            round(float(s.get("avg_latency_ms", 0.0)) * total / 1000.0, 3) if total else None,
        ])
    for i, row in enumerate(rows, start=5):
        for j, val in enumerate(row, start=1):
            c = ws.cell(row=i, column=j, value=val)
            c.border = _BOX
            if j == 1:
                c.font = Font(bold=True, name="Consolas")
            elif j >= 2:
                c.alignment = Alignment(horizontal="center")
                if j in (3, 4):
                    c.number_format = '0.0"%"'
                elif j == 9:
                    c.number_format = '0.000" s"'
    end = 4 + len(rows)

    # Conditional highlight by tool accuracy (green >= 90, amber >= 60, red otherwise)
    for i in range(5, end + 1):
        acc = ws.cell(row=i, column=4).value
        if isinstance(acc, (int, float)):
            fill = _OK_FILL if acc >= 90 else (_WARN_FILL if acc >= 60 else _BAD_FILL)
            ws.cell(row=i, column=4).fill = fill
    _zebra(ws, 5, end, list(range(1, 10)))

    _auto_width(ws, {1: 26, 2: 14, 3: 13, 4: 18, 5: 24, 6: 22, 7: 12, 8: 14, 9: 16})
    ws.auto_filter.ref = f"A4:I{end}"

    # ---- Embedded charts (only when there is data to plot) ----
    if not rows:
        return
    chart_row = end + 2
    bar_latency = BarChart()
    bar_latency.type = "col"
    bar_latency.style = 10
    bar_latency.y_axis.title = "ms"
    bar_latency.x_axis.title = "Model"
    bar_latency.title = "Median latency per model"
    bar_latency.y_axis.delete = False
    bar_latency.x_axis.delete = False
    data = Reference(ws, min_col=5, max_col=5, min_row=4, max_row=end)
    cats = Reference(ws, min_col=1, min_row=5, max_row=end)
    bar_latency.add_data(data, titles_from_data=True)
    bar_latency.set_categories(cats)
    bar_latency.legend = None
    bar_latency.dLbls = DataLabelList()
    bar_latency.dLbls.showVal = True
    bar_latency.dLbls.numFmt = '#,##0" ms"'
    bar_latency.dLbls.position = "outEnd"
    # Headroom above the tallest bar so its label cannot collide with the title.
    max_latency = max([float(r[4] or 0) for r in rows] or [0.0])
    if max_latency > 0:
        bar_latency.y_axis.scaling.max = math.ceil(max_latency * 1.25 / 1000.0) * 1000.0
    bar_latency.height, bar_latency.width = 8, 16
    ws.add_chart(bar_latency, f"A{chart_row}")

    bar_success = BarChart()
    bar_success.type = "col"
    bar_success.style = 10
    bar_success.y_axis.title = "%"
    bar_success.x_axis.title = "Model"
    bar_success.title = "Task success vs Tool accuracy (%)"
    data2 = Reference(ws, min_col=3, max_col=4, min_row=4, max_row=end)
    bar_success.add_data(data2, titles_from_data=True)
    bar_success.set_categories(cats)
    bar_success.height, bar_success.width = 8, 16
    bar_success.y_axis.scaling.min = 0
    bar_success.y_axis.scaling.max = 100
    ws.add_chart(bar_success, f"F{chart_row}")

    ws[f"A{chart_row + 18}"] = "* tokens = chars ÷ 4 proxy (provider usage counts are not always returned). Formatted for viva printout."
    ws[f"A{chart_row + 18}"].font = Font(size=9, italic=True, color="6B6B6B")
    ws[f"A{chart_row + 19}"] = "Blank metric = no scored rows (missing), never plotted as zero. A displayed 0 is a real measured zero."
    ws[f"A{chart_row + 19}"].font = Font(size=9, italic=True, color="6B6B6B")


def _price_map(job: dict) -> dict:
    return (job.get("metadata") or {}).get("model_prices_usd_per_1m") or {}


def _stats_for(job: dict) -> dict:
    """Use the stats saved with the run, or compute them from its rows."""
    stats = job.get("stats") or {}
    if stats.get("models"):
        return stats
    return analyze_results(job.get("results") or [], models=job.get("models") or None,
                           price_map=_price_map(job))


def _ci_text(ci: dict, unit: str = "") -> str:
    if not ci or not ci.get("n"):
        return "n/a"
    suffix = f" {unit}" if unit else ""
    return f"{ci['estimate']:,.1f}{suffix} ({ci['ci_low']:,.1f}–{ci['ci_high']:,.1f})"


def _wilson_text(w: dict) -> str:
    if not w or not w.get("n"):
        return "n/a (no scored rows)"
    return f"{w['p']:.1f}% ({w['low']:.1f}–{w['high']:.1f})"


def _write_statistics(wb: Workbook, job: dict) -> None:
    """Statistics sheet: CIs, cost, failure taxonomy, Pareto scatter."""
    stats = _stats_for(job)
    models = job.get("models") or list(stats.get("models", {}).keys())
    pareto = stats.get("pareto") or {}
    ws = wb.create_sheet("Model Comparison")
    ws.sheet_view.showGridLines = False

    _fmt_title(ws, "A1", "Benchmark — Statistics (95% CIs, cost, Pareto)")
    ws["A2"] = ("CI = percentile bootstrap (2000 resamples, seeded) · proportions = Wilson score · "
                "Pareto = not dominated (max accuracy, min cost/latency)")
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")

    headers = ["Model", "Runs", "Success % (95% CI)", "Tool acc % (95% CI)",
               "Median latency ms (95% CI)", "Mean latency ms (95% CI)", "p95 ms",
               "Avg tokens", "Est. cost USD", "Cost / success USD",
               "Pareto (acc·tokens)", "Pareto (acc·latency)"]
    _apply_header(ws, 4, headers)
    for i, model in enumerate(models, start=5):
        s = stats.get("models", {}).get(model) or {}
        cost = s.get("cost_usd")
        cps = s.get("cost_per_success_usd")
        vals = [
            model,
            s.get("total", 0),
            _wilson_text(s.get("success_rate_pct") or {}),
            _wilson_text(s.get("tool_accuracy_pct") or {}),
            _ci_text(s.get("latency_median_ms") or {}, "ms"),
            _ci_text(s.get("latency_mean_ms") or {}, "ms"),
            s.get("p95_latency_ms") if s.get("total") else None,
            s.get("avg_tokens") if s.get("total") else None,
            cost if cost is not None else "n/a",
            cps if cps is not None else "n/a",
            "YES" if model in pareto.get("accuracy_vs_tokens", []) else "",
            "YES" if model in pareto.get("accuracy_vs_latency", []) else "",
        ]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=v)
            c.border = _BOX
            if j == 1:
                c.font = Font(bold=True, name="Consolas")
            else:
                c.alignment = Alignment(horizontal="center", vertical="center")
            if j in (9, 10) and isinstance(v, (int, float)):
                c.number_format = '"$"#,##0.0000'
            if j in (7, 8):
                c.number_format = "#,##0.0"
            if j in (11, 12) and v == "YES":
                c.fill = _OK_FILL
                c.font = Font(bold=True, color="3C6E47")
        acc = (s.get("tool_accuracy_pct") or {}).get("p", 0.0)
        ws.cell(row=i, column=4).fill = _OK_FILL if acc >= 80 else (_WARN_FILL if acc >= 50 else _BAD_FILL)
    last = 4 + len(models)

    # ---- failure taxonomy table ----
    frow = last + 3
    _fmt_title(ws, f"A{frow}", "Failure taxonomy", size=12)
    fhdr = frow + 1
    _apply_header(ws, fhdr, ["Model", *FAILURE_KINDS])
    for i, model in enumerate(models, start=fhdr + 1):
        failures = (stats.get("models", {}).get(model) or {}).get("failures") or {}
        c0 = ws.cell(row=i, column=1, value=model)
        c0.font = Font(bold=True, name="Consolas")
        c0.border = _BOX
        for j, kind in enumerate(FAILURE_KINDS, start=2):
            c = ws.cell(row=i, column=j, value=failures.get(kind, 0))
            c.border = _BOX
            c.alignment = Alignment(horizontal="center")
            if kind == "ok" and c.value:
                c.fill = _OK_FILL
            elif kind != "ok" and c.value:
                c.fill = _BAD_FILL
    f_last = fhdr + len(models)

    # ---- numeric block used by the charts ----
    nrow = f_last + 3
    _fmt_title(ws, f"A{nrow}", "Pareto data", size=12)
    nhdr = nrow + 1
    _apply_header(ws, nhdr, ["Model", "Avg tokens", "Tool accuracy %", "p95 ms"])
    for i, model in enumerate(models, start=nhdr + 1):
        s = stats.get("models", {}).get(model) or {}
        has_rows = bool(s.get("total"))
        vals = [model,
                s.get("avg_tokens") if has_rows else None,
                (s.get("tool_accuracy_pct") or {}).get("p") if has_rows else None,
                s.get("p95_latency_ms") if has_rows else None]
        for j, v in enumerate(vals, start=1):
            ws.cell(row=i, column=j, value=v).border = _BOX
    n_last = nhdr + len(models)

    _auto_width(ws, {1: 26, 2: 8, 3: 22, 4: 20, 5: 26, 6: 24, 7: 12, 8: 12,
                     9: 14, 10: 18, 11: 18, 12: 18})

    if not models:
        return

    # ---- Pareto scatter: accuracy vs token cost (one series per model) ----
    sc = ScatterChart()
    sc.title = "Pareto — tool accuracy vs token cost"
    sc.style = 13
    sc.x_axis.title = "Avg tokens"
    sc.y_axis.title = "Tool accuracy %"
    sc.y_axis.scaling.min = 0
    sc.y_axis.scaling.max = 100
    for r in range(nhdr + 1, n_last + 1):
        xref = Reference(ws, min_col=2, min_row=r, max_row=r)
        yref = Reference(ws, min_col=3, min_row=r, max_row=r)
        sc.series.append(Series(yref, xref, title=ws.cell(row=r, column=1).value))
    sc.height, sc.width = 9, 18
    sc.legend.position = "b"
    ws.add_chart(sc, "N4")

    # ---- stacked bar: failure taxonomy ----
    bar = BarChart()
    bar.type = "col"
    bar.grouping = "stacked"
    bar.overlap = 100
    bar.title = "Failure taxonomy per model"
    bar.y_axis.title = "Rows"
    bar.x_axis.title = "Model"
    data = Reference(ws, min_col=2, max_col=1 + len(FAILURE_KINDS), min_row=fhdr, max_row=f_last)
    cats = Reference(ws, min_col=1, min_row=fhdr + 1, max_row=f_last)
    bar.add_data(data, titles_from_data=True)
    bar.set_categories(cats)
    bar.height, bar.width = 9, 18
    ws.add_chart(bar, "N24")


def _write_results(wb: Workbook, rows: list[dict]) -> None:
    ws = wb.create_sheet("Raw Run Results")
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A5"
    _fmt_title(ws, "A1", "Benchmark — Every Row (evidence)")
    ws["A2"] = f"{len(rows)} rows · one row = one case × one model × one repeat"
    ws["A2"].font = Font(size=10, italic=True, color="6B6B6B")

    headers = ["#", "Model", "Mode", "Case", "Question", "Category", "Status", "Success",
               "Tool accuracy", "Tools called", "Steps", "Latency (ms)", "Execution time (s)", "Tokens*", "Repeat", "Answer preview"]
    _apply_header(ws, 4, headers)
    for i, r in enumerate(rows, start=5):
        vals = [
            i - 4, r.get("model"), r.get("mode", "baseline"), r.get("id"), r.get("question"),
             r.get("category"), r.get("status"), "Yes" if r.get("success") else "No",
             "Yes" if r.get("tool_accuracy") else "No",
             ", ".join(r.get("tools_called", []) or []),
             r.get("steps", 0), r.get("latency_ms", 0.0),
             round(float(r.get("latency_ms", 0.0)) / 1000.0, 3),
             r.get("tokens_proxy", 0), r.get("repeat", 1),
             (r.get("answer_preview") or r.get("error") or "")[:300],
        ]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=v)
            c.border = _BOX
            if j == 2:
                c.font = Font(bold=True, name="Consolas")
            elif j == 4:
                c.font = Font(bold=True)
            if j in (10, 16):
                c.alignment = Alignment(wrap_text=True, vertical="center")
            else:
                c.alignment = Alignment(vertical="center", wrap_text=(j >= 15))
            if j == 12:
                c.number_format = "#,##0.0"
            if j == 13:
                c.number_format = '0.000" s"'
            if j == 11:
                c.alignment = Alignment(horizontal="center", vertical="center")
            if j == 7:
                status = str(v or "").lower()
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.fill = _OK_FILL if status == "passed" else (_WARN_FILL if status == "success" else _BAD_FILL)
        ws.row_dimensions[i].height = 30
    end = 4 + len(rows)
    _auto_width(ws, {1: 5, 2: 22, 3: 10, 4: 8, 5: 42, 6: 12, 7: 11, 8: 9, 9: 14, 10: 38, 11: 8, 12: 12, 13: 14, 14: 10, 15: 8, 16: 90})
    ws.auto_filter.ref = f"A4:P{end}"
    _zebra(ws, 5, end, list(range(1, 17)))


def _write_by_case(wb: Workbook, rows: list[dict], models: list[str]) -> None:
    ws = wb.create_sheet("Per Task Analysis")
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "B5"
    _fmt_title(ws, "A1", "Benchmark — Per Case × Per Model")

    headers = ["Case"] + [m for m in models] + ["Winner (accuracy)", "Notes"]
    _apply_header(ws, 4, headers)
    store: dict[str, dict[str, dict]] = {}
    for r in rows:
        store.setdefault(r.get("id", "?"), {})[r.get("model", "?")] = r
    case_ids = sorted(store.keys())
    for i, cid in enumerate(case_ids, start=5):
        row = [cid]
        accs = []
        for m in models:
            r = store[cid].get(m)
            if r:
                row.append("P" if (r.get("tool_accuracy") and r.get("success")) else ("✓" if r.get("success") else "✗"))
                accs.append(r.get("tool_accuracy", False))
            else:
                row.append("—")
        best = ""
        if accs:
            best = "all" if all(accs) else ("none" if not any(accs) else "partial")
        row.append(best)
        q = next(iter(store[cid].values())).get("question", "")
        row.append(q)
        for j, v in enumerate(row, start=1):
            c = ws.cell(row=i, column=j, value=v)
            c.border = _BOX
            if j == 1:
                c.font = Font(bold=True)
            if 2 <= j <= 1 + len(models):
                c.alignment = Alignment(horizontal="center", vertical="center")
                if v == "P":
                    c.fill = _OK_FILL
                elif v == "✓":
                    c.fill = _WARN_FILL
                elif v == "✗":
                    c.fill = _BAD_FILL
        ws.row_dimensions[i].height = 18
    end = 4 + len(case_ids)
    _auto_width(ws, {1: 8, **{i + 2: 18 for i in range(len(models))}, len(models) + 2: 18, len(models) + 3: 70})
    ws.auto_filter.ref = f"A4:{get_column_letter(len(models) + 3)}{end}"


def _write_metadata(wb: Workbook, mode: str, metadata: dict, models: list[str], started: str, finished: str, file_name: str | None) -> None:
    ws = wb.create_sheet("Runtime Metadata")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Benchmark — Provenance & Settings")
    ws["A2"] = "Recorded automatically per run (see docs/PHASE6.md §5). Share this sheet with your report."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    rows = [
        ("Mode", mode),
        ("Provider", metadata.get("provider", "")),
        ("Base URL", metadata.get("base_url", "")),
        ("Models", ", ".join(models)),
        ("Default model", metadata.get("default_model", "")),
        ("Temperature", metadata.get("temperature", "")),
        ("Python", metadata.get("python", "")),
        ("Platform", metadata.get("platform", "")),
        ("Processor", metadata.get("processor", "")),
        ("Forecast horizon (days)", metadata.get("forecast_horizon_days", "")),
        ("Database path", metadata.get("database_path", "")),
        ("Run started", started or datetime.now(timezone.utc).isoformat()),
        ("Run finished", finished or ""),
        ("Source file", file_name or ""),
        ("Exported at", datetime.now(timezone.utc).isoformat()),
        ("Token proxy", "chars ÷ 4 (consistent proxy — no provider usage counts assumed)"),
        ("Experiment", "Baseline = original prompt · Optimized = shorter context (same cases/tools/success rules)"),
    ]
    row = 4
    for k, v in rows:
        ws.cell(row=row, column=1, value=k).font = Font(bold=True)
        ws.cell(row=row, column=1).border = _BOX
        c = ws.cell(row=row, column=2, value=str(v) if v is not None else "")
        c.border = _BOX
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[row].height = 18
        row += 1
    _auto_width(ws, {1: 26, 2: 90})


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    k = (len(ordered) - 1) * 0.95
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return float(ordered[int(k)])
    return float(ordered[lo] * (hi - k) + ordered[hi] * (k - lo))


def _row_tokens(row: dict) -> tuple[float, str]:
    if row.get("tokens_total") is not None:
        return float(row["tokens_total"]), "actual"
    if row.get("tokens_proxy") is not None:
        return float(row["tokens_proxy"]), "proxy"
    return 0.0, "missing"


def _mode_metrics(job: dict) -> list[dict]:
    rows = job.get("results") or []
    models = job.get("models") or sorted({r.get("model") for r in rows if r.get("model")})
    modes = sorted({str(r.get("mode") or job.get("mode") or "baseline") for r in rows}) or [job.get("mode", "baseline")]
    price_map = _price_map(job)
    out = []
    for mode_name in modes:
        mode_rows = [r for r in rows if str(r.get("mode") or job.get("mode") or "baseline") == mode_name]
        for model in models:
            mrows = [r for r in mode_rows if r.get("model") == model]
            if not mrows:
                continue
            latencies = [float(r.get("latency_ms") or 0.0) for r in mrows]
            token_pairs = [_row_tokens(r) for r in mrows]
            tokens = [t for t, source in token_pairs if source != "missing"]
            token_source = "actual" if any(s == "actual" for _, s in token_pairs) else ("proxy" if tokens else "missing")
            scored = [r for r in mrows if r.get("tool_accuracy") is not None]
            price = price_map.get(model)
            total_tokens = sum(tokens)
            out.append({
                "mode": mode_name,
                "model": model,
                "runs": len(mrows),
                "success_pct": round(sum(1 for r in mrows if r.get("success")) / len(mrows) * 100, 1),
                "tool_accuracy_pct": round(sum(1 for r in scored if r.get("tool_accuracy")) / len(scored) * 100, 1) if scored else None,
                "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
                "p95_latency_ms": round(_p95(latencies), 1) if latencies else None,
                "avg_tokens": round(total_tokens / len(mrows), 1) if mrows else None,
                "token_source": token_source,
                "cost_usd": round(total_tokens / 1_000_000 * price, 6) if (price and tokens) else None,
            })
    return out


def _write_strategy_comparison(wb: Workbook, job: dict) -> None:
    ws = wb.create_sheet("Strategy Comparison")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Strategy Comparison")
    ws["A2"] = "Baseline vs Optimized vs Routed - same frozen cases, tools, and success rules."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    rows = _mode_metrics(job)
    headers = ["Strategy", "Model", "Runs", "Success %", "Tool accuracy %", "Avg latency ms", "p95 ms", "Avg tokens", "Token source", "Cost USD"]
    _apply_header(ws, 4, headers)
    for i, r in enumerate(rows, start=5):
        vals = [r["mode"], r["model"], r["runs"], r["success_pct"], r["tool_accuracy_pct"],
                r["avg_latency_ms"], r["p95_latency_ms"], r["avg_tokens"], r["token_source"], r["cost_usd"]]
        for j, value in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            if j >= 3:
                c.alignment = Alignment(horizontal="center")
    end = 4 + len(rows)
    _zebra(ws, 5, end, list(range(1, len(headers) + 1)))
    _auto_width(ws, {1: 13, 2: 24, 3: 8, 4: 11, 5: 16, 6: 14, 7: 10, 8: 11, 9: 12, 10: 11})

    modes = sorted({r["mode"] for r in rows})
    models = sorted({r["model"] for r in rows})
    start = end + 3
    _fmt_title(ws, f"A{start}", "Success % pivot", size=12)
    pivot_hdr = start + 1
    _apply_header(ws, pivot_hdr, ["Model", *modes])
    for i, model in enumerate(models, start=pivot_hdr + 1):
        ws.cell(row=i, column=1, value=model).border = _BOX
        ws.cell(row=i, column=1).font = Font(bold=True, name="Consolas")
        for j, mode_name in enumerate(modes, start=2):
            found = next((r for r in rows if r["model"] == model and r["mode"] == mode_name), None)
            c = ws.cell(row=i, column=j, value=found["success_pct"] if found else None)
            c.border = _BOX
            c.alignment = Alignment(horizontal="center")
    pivot_end = pivot_hdr + len(models)

    if models:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Success rate by strategy and model (%)"
        chart.y_axis.title = "%"
        chart.x_axis.title = "Model"
        chart.y_axis.scaling.min = 0
        chart.y_axis.scaling.max = 100
        chart.height, chart.width = 8, 17
        chart.add_data(Reference(ws, min_col=2, max_col=1 + len(modes), min_row=pivot_hdr, max_row=pivot_end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=pivot_hdr + 1, max_row=pivot_end))
        ws.add_chart(chart, f"A{pivot_end + 3}")

    if len(modes) < 2:
        ws.cell(row=pivot_end + 20, column=1,
                value="Only one strategy is present in this experiment. Run Baseline, Optimized and Routed separately to populate the comparison.").font = Font(size=9, italic=True, color="6B6B6B")


def _write_tool_accuracy(wb: Workbook, job: dict) -> None:
    ws = wb.create_sheet("Tool Accuracy")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Tool Accuracy")
    ws["A2"] = "Measured against each frozen case's expected tools; unscored custom cases are excluded."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    rows = job.get("results") or []
    models = job.get("models") or sorted({r.get("model") for r in rows if r.get("model")})
    headers = ["Model", "Scored rows", "Correct tool sets", "Tool accuracy %", "Missing expected calls", "Extra calls", "Total tool calls"]
    _apply_header(ws, 4, headers)
    for i, model in enumerate(models, start=5):
        mrows = [r for r in rows if r.get("model") == model]
        scored = [r for r in mrows if r.get("tool_accuracy") is not None]
        correct = sum(1 for r in scored if r.get("tool_accuracy"))
        missing = extra = calls = 0
        for r in mrows:
            called = set(r.get("tools_called") or [])
            expected = set(r.get("expected_tools") or [])
            missing += len(expected - called)
            extra += len(called - expected)
            calls += len(called)
        vals = [model, len(scored), correct,
                round(correct / len(scored) * 100, 1) if scored else None,
                missing, extra, calls]
        for j, value in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            if j >= 2:
                c.alignment = Alignment(horizontal="center")
    end = 4 + len(models)
    _auto_width(ws, {1: 24, 2: 11, 3: 15, 4: 14, 5: 20, 6: 10, 7: 14})
    if models:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Tool selection accuracy per model (%)"
        chart.y_axis.title = "%"
        chart.x_axis.title = "Model"
        chart.y_axis.scaling.min = 0
        chart.y_axis.scaling.max = 100
        chart.height, chart.width = 8, 16
        chart.add_data(Reference(ws, min_col=4, min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        chart.legend = None
        ws.add_chart(chart, f"A{end + 3}")


def _write_latency(wb: Workbook, job: dict) -> None:
    ws = wb.create_sheet("Latency Analysis")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Latency Analysis")
    ws["A2"] = "Wall-clock latency per model with 95% bootstrap intervals where available."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    stats = _stats_for(job)
    models = job.get("models") or list(stats.get("models", {}).keys())
    _apply_header(ws, 4, ["Model", "Runs", "Mean ms", "Mean 95% CI", "Median ms", "Median 95% CI", "p95 ms"])
    for i, model in enumerate(models, start=5):
        s = stats.get("models", {}).get(model) or {}
        mean_ci = s.get("latency_mean_ms") or {}
        med_ci = s.get("latency_median_ms") or {}
        vals = [model, s.get("total", 0), mean_ci.get("estimate"), _ci_text(mean_ci, "ms"),
                med_ci.get("estimate"), _ci_text(med_ci, "ms"), s.get("p95_latency_ms")]
        for j, value in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            if j >= 2:
                c.alignment = Alignment(horizontal="center")
    end = 4 + len(models)
    _auto_width(ws, {1: 24, 2: 8, 3: 12, 4: 24, 5: 12, 6: 26, 7: 10})
    if models:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Mean, median and p95 latency per model (ms)"
        chart.y_axis.title = "ms"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 17
        chart.add_data(Reference(ws, min_col=3, max_col=3, min_row=4, max_row=end), titles_from_data=True)
        chart.add_data(Reference(ws, min_col=5, max_col=5, min_row=4, max_row=end), titles_from_data=True)
        chart.add_data(Reference(ws, min_col=7, max_col=7, min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        ws.add_chart(chart, f"A{end + 3}")


def _write_tokens(wb: Workbook, job: dict) -> None:
    ws = wb.create_sheet("Token Usage")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Token Usage")
    ws["A2"] = "Actual provider usage wins; chars/4 is a labelled proxy; missing telemetry stays blank."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    stats = _stats_for(job)
    rows = job.get("results") or []
    models = job.get("models") or list(stats.get("models", {}).keys())
    _apply_header(ws, 4, ["Model", "Rows", "Rows actual", "Rows proxy", "Rows missing", "Avg tokens", "Total tokens", "Token source"])
    for i, model in enumerate(models, start=5):
        mrows = [r for r in rows if r.get("model") == model]
        sources = [_row_tokens(r)[1] for r in mrows]
        s = stats.get("models", {}).get(model) or {}
        vals = [model, len(mrows), sources.count("actual"), sources.count("proxy"), sources.count("missing"),
                s.get("avg_tokens"), s.get("total_tokens"), s.get("token_source")]
        for j, value in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            if j >= 2:
                c.alignment = Alignment(horizontal="center")
    end = 4 + len(models)
    _auto_width(ws, {1: 24, 2: 8, 3: 11, 4: 10, 5: 11, 6: 11, 7: 13, 8: 12})
    if models:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Average token usage per model"
        chart.y_axis.title = "Tokens"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 16
        chart.add_data(Reference(ws, min_col=6, min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        chart.legend = None
        ws.add_chart(chart, f"A{end + 3}")


def _write_cost(wb: Workbook, job: dict) -> None:
    ws = wb.create_sheet("Cost Analysis")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Cost Analysis")
    ws["A2"] = "Only shown when BENCHMARK_MODEL_PRICES provides a price. n/a means not measurable."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    stats = _stats_for(job)
    models = job.get("models") or list(stats.get("models", {}).keys())
    _apply_header(ws, 4, ["Model", "Price / 1M", "Total tokens", "Token source", "Successes", "Cost USD", "Cost / success", "Tokens / success"])
    any_cost = False
    for i, model in enumerate(models, start=5):
        s = stats.get("models", {}).get(model) or {}
        cost = s.get("cost_usd")
        any_cost = any_cost or (cost is not None)
        vals = [model, s.get("price_usd_per_1m_tokens"), s.get("total_tokens"), s.get("token_source"),
                (s.get("success_rate_pct") or {}).get("n", 0), cost,
                s.get("cost_per_success_usd"), s.get("tokens_per_success")]
        for j, value in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=value if value is not None else "n/a")
            c.border = _BOX
            if j >= 2:
                c.alignment = Alignment(horizontal="center")
    end = 4 + len(models)
    _auto_width(ws, {1: 24, 2: 12, 3: 13, 4: 12, 5: 10, 6: 12, 7: 14, 8: 14})
    if any_cost:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Cost per correct answer (USD)"
        chart.y_axis.title = "USD"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 16
        chart.add_data(Reference(ws, min_col=7, min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        chart.legend = None
        ws.add_chart(chart, f"A{end + 3}")


def _write_failure(wb: Workbook, job: dict) -> None:
    ws = wb.create_sheet("Failure Analysis")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Failure Analysis")
    ws["A2"] = "Deterministic taxonomy: ok / wrong_tools / empty_answer / timeout / http_error / exception."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    stats = _stats_for(job)
    models = job.get("models") or list(stats.get("models", {}).keys())
    _apply_header(ws, 4, ["Model", *FAILURE_KINDS])
    for i, model in enumerate(models, start=5):
        failures = (stats.get("models", {}).get(model) or {}).get("failures") or {}
        ws.cell(row=i, column=1, value=model).border = _BOX
        ws.cell(row=i, column=1).font = Font(bold=True, name="Consolas")
        for j, kind in enumerate(FAILURE_KINDS, start=2):
            c = ws.cell(row=i, column=j, value=failures.get(kind, 0))
            c.border = _BOX
            c.alignment = Alignment(horizontal="center")
            if kind == "ok" and c.value:
                c.fill = _OK_FILL
            elif kind != "ok" and c.value:
                c.fill = _BAD_FILL
    end = 4 + len(models)
    _auto_width(ws, {1: 24, **{i: 13 for i in range(2, 2 + len(FAILURE_KINDS))}})
    if models:
        chart = BarChart()
        chart.type = "col"
        chart.grouping = "stacked"
        chart.overlap = 100
        chart.title = "Failure taxonomy per model"
        chart.y_axis.title = "Rows"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 17
        chart.add_data(Reference(ws, min_col=2, max_col=1 + len(FAILURE_KINDS), min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        ws.add_chart(chart, f"A{end + 3}")

    failed = [r for r in (job.get("results") or []) if not r.get("success") or r.get("error")]
    start = end + 22
    _fmt_title(ws, f"A{start}", f"Failed rows ({len(failed)})", size=12)
    _apply_header(ws, start + 1, ["Model", "Strategy", "Case", "Status", "Error", "Tools called"])
    for i, r in enumerate(failed, start=start + 2):
        vals = [r.get("model"), r.get("mode", ""), r.get("id"), r.get("status"), r.get("error") or "",
                ", ".join(r.get("tools_called") or [])]
        for j, value in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            c.alignment = Alignment(vertical="top", wrap_text=j in (5, 6))


def _write_charts(wb: Workbook, job: dict) -> None:
    ws = wb.create_sheet("Charts")
    ws.sheet_view.showGridLines = False
    _fmt_title(ws, "A1", "Charts - model, strategy and task performance")
    ws["A2"] = "Every chart is backed by the tables on this sheet or another sheet in this workbook."
    ws["A2"].font = Font(size=9, italic=True, color="6B6B6B")
    stats = _stats_for(job)
    models = job.get("models") or list(stats.get("models", {}).keys())

    _apply_header(ws, 4, ["Model", "Success %", "Tool accuracy %", "Mean ms", "Median ms", "p95 ms", "Avg tokens", "Cost USD", "Cost / success"])
    for i, model in enumerate(models, start=5):
        s = stats.get("models", {}).get(model) or {}
        vals = [model,
                (s.get("success_rate_pct") or {}).get("p"),
                (s.get("tool_accuracy_pct") or {}).get("p"),
                (s.get("latency_mean_ms") or {}).get("estimate"),
                (s.get("latency_median_ms") or {}).get("estimate"),
                s.get("p95_latency_ms"),
                s.get("avg_tokens"),
                s.get("cost_usd"),
                s.get("cost_per_success_usd")]
        for j, value in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            if j >= 2:
                c.alignment = Alignment(horizontal="center")
    end = 4 + len(models)

    def add_chart(title: str, cols: list[int], anchor: str, y_title: str = "", kind: str = "col", stacked: bool = False):
        chart = BarChart()
        chart.type = kind
        chart.title = title
        chart.y_axis.title = y_title
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 16
        if stacked:
            chart.grouping = "stacked"
            chart.overlap = 100
        for col in cols:
            chart.add_data(Reference(ws, min_col=col, min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        ws.add_chart(chart, anchor)

    if models:
        add_chart("Task success rate", [2], "A16", "%")
        add_chart("Tool accuracy", [3], "J16", "%")
        add_chart("Latency mean / median / p95", [4, 5, 6], "A34", "ms")
        add_chart("Average tokens", [7], "J34", "Tokens")
        if any(ws.cell(row=i, column=8).value is not None for i in range(5, end + 1)):
            add_chart("Cost per model", [8], "A52", "USD")
            add_chart("Cost per correct answer", [9], "J52", "USD")

    mode_rows = _mode_metrics(job)
    modes = sorted({r["mode"] for r in mode_rows})
    strategy_models = sorted({r["model"] for r in mode_rows})
    if len(modes) > 1 and strategy_models:
        _fmt_title(ws, "A70", "Strategy success % pivot", size=12)
        _apply_header(ws, 71, ["Model", *modes])
        for i, model in enumerate(strategy_models, start=72):
            ws.cell(row=i, column=1, value=model).border = _BOX
            ws.cell(row=i, column=1).font = Font(bold=True, name="Consolas")
            for j, mode_name in enumerate(modes, start=2):
                found = next((r for r in mode_rows if r["model"] == model and r["mode"] == mode_name), None)
                c = ws.cell(row=i, column=j, value=found["success_pct"] if found else None)
                c.border = _BOX
                c.alignment = Alignment(horizontal="center")
        send = 71 + len(strategy_models)
        chart = BarChart()
        chart.type = "col"
        chart.title = "Baseline vs Optimized vs Routed"
        chart.y_axis.title = "Success %"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 17
        chart.add_data(Reference(ws, min_col=2, max_col=1 + len(modes), min_row=71, max_row=send), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=72, max_row=send))
        ws.add_chart(chart, "J70")

    task_models = models
    task_ids = sorted({str(r.get("id")) for r in (job.get("results") or []) if r.get("id")})
    tstart = 90
    _fmt_title(ws, f"A{tstart}", "Per-task success %", size=12)
    _apply_header(ws, tstart + 1, ["Task", *task_models])
    for i, task_id in enumerate(task_ids, start=tstart + 2):
        ws.cell(row=i, column=1, value=task_id).border = _BOX
        for j, model in enumerate(task_models, start=2):
            rows = [r for r in (job.get("results") or []) if str(r.get("id")) == task_id and r.get("model") == model]
            value = round(sum(1 for r in rows if r.get("success")) / len(rows) * 100, 1) if rows else None
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            c.alignment = Alignment(horizontal="center")
    tend = tstart + 1 + len(task_ids)
    if task_ids and task_models:
        chart = LineChart()
        chart.title = "Per-task success rate by model"
        chart.y_axis.title = "%"
        chart.x_axis.title = "Task"
        chart.height, chart.width = 9, 18
        chart.add_data(Reference(ws, min_col=2, max_col=1 + len(task_models), min_row=tstart + 1, max_row=tend), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=tstart + 2, max_row=tend))
        ws.add_chart(chart, "J90")


def _model_stats_markdown(stats: dict, models: list[str]) -> list[str]:
    lines = [
        "| Model | Runs | Success % (95% CI) | Tool acc % (95% CI) | Median ms (95% CI) | p95 ms | Avg tokens | Est. cost USD | Cost/success |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for m in models:
        s = stats.get("models", {}).get(m) or {}
        cost = s.get("cost_usd")
        cps = s.get("cost_per_success_usd")
        has_rows = bool(s.get("total"))
        p95 = f"{s.get('p95_latency_ms'):,.1f}" if has_rows and s.get("p95_latency_ms") is not None else "n/a"
        tokens = f"{s.get('avg_tokens'):,.1f}" if has_rows and s.get("avg_tokens") is not None else "n/a"
        lines.append(
            f"| `{m}` | {s.get('total', 0)} | {_wilson_text(s.get('success_rate_pct') or {})} | "
            f"{_wilson_text(s.get('tool_accuracy_pct') or {})} | {_ci_text(s.get('latency_median_ms') or {})} | "
            f"{p95} | {tokens} | "
            f"{'$' + format(cost, '.4f') if cost is not None else 'n/a'} | "
            f"{'$' + format(cps, '.4f') if cps is not None else 'n/a'} |"
        )
    return lines


def build_markdown(job: dict) -> str:
    """Human-readable Markdown report for one run (paste into the FYP report)."""
    stats = _stats_for(job)
    models = job.get("models") or list(stats.get("models", {}).keys())
    rows = job.get("results") or []
    lines = [
        f"# Benchmark report — `{job.get('id', '?')}`",
        "",
        f"- **Mode:** `{job.get('mode', 'baseline')}` · **Suite:** `{job.get('suite', '?')}` · "
        f"**Repeats:** {job.get('repeats', 1)}",
        f"- **Models:** {', '.join(f'`{m}`' for m in models) or 'n/a'}",
        f"- **Rows:** {len(rows)} · **Started:** {job.get('started_at') or '?'} · "
        f"**Finished:** {job.get('finished_at') or '?'}",
        "",
        "## Per-model summary",
        "",
        *_model_stats_markdown(stats, models),
        "",
        "## Failure taxonomy",
        "",
        "| Model | " + " | ".join(FAILURE_KINDS) + " |",
        "|---|" + "---|" * len(FAILURE_KINDS),
    ]
    for m in models:
        failures = (stats.get("models", {}).get(m) or {}).get("failures") or {}
        lines.append(f"| `{m}` | " + " | ".join(str(failures.get(k, 0)) for k in FAILURE_KINDS) + " |")

    pareto = stats.get("pareto") or {}
    cost_front = pareto.get("accuracy_vs_cost") or []
    lines += [
        "",
        "## Pareto frontier",
        "",
        f"- **Accuracy vs token cost:** {', '.join(f'`{m}`' for m in pareto.get('accuracy_vs_tokens', [])) or 'n/a'}",
        f"- **Accuracy vs p95 latency:** {', '.join(f'`{m}`' for m in pareto.get('accuracy_vs_latency', [])) or 'n/a'}",
        f"- **Accuracy vs USD cost:** "
        f"{', '.join(f'`{m}`' for m in cost_front) if cost_front else 'n/a (set BENCHMARK_MODEL_PRICES)'}",
        "",
        "---",
        "_Generated from a saved evidence file. CI = 95% percentile bootstrap "
        "(2000 resamples, seeded) · proportions = Wilson score interval · "
        "Pareto = no other model is better on both axes._",
    ]
    return "\n".join(lines)


def _sig(p: float) -> str:
    return "\\*" if p is not None and p < 0.05 else ""


def _compare_row(label: str, block: dict) -> str:
    w = block.get("latency_wilcoxon") or {}
    sm = block.get("success_mcnemar") or {}
    tm = block.get("tool_accuracy_mcnemar") or {}
    lat = block.get("latency_delta_pct")
    tok = block.get("tokens_delta_pct")
    lat_txt = f"{lat:g}%" if lat is not None else "n/a"
    tok_txt = f"{tok:g}%" if tok is not None else "n/a"
    wp = w.get("p_value", 1.0)
    sp = sm.get("p_value", 1.0)
    tp = tm.get("p_value", 1.0)
    return (
        f"| {label} | {block.get('n_pairs', 0)} | "
        f"{block.get('latency_ms_baseline') or 0:g} → {block.get('latency_ms_optimized') or 0:g} "
        f"({lat_txt}) | {wp:.4f}{_sig(wp)} | "
        f"{block.get('latency_cohens_d', 0.0):g} | "
        f"{block.get('success_pct_baseline', 0.0):g}% → {block.get('success_pct_optimized', 0.0):g}% | "
        f"{sp:.4f}{_sig(sp)} | "
        f"{block.get('tool_accuracy_pct_baseline', 0.0):g}% → {block.get('tool_accuracy_pct_optimized', 0.0):g}% | "
        f"{tp:.4f}{_sig(tp)} | "
        f"{tok_txt} |"
    )


def build_comparison_markdown(cmp: dict) -> str:
    """Markdown for a compare_runs() result (Baseline vs Optimized)."""
    lines = [
        f"# Baseline vs Optimized — `{cmp.get('baseline_id')}` vs `{cmp.get('optimized_id')}`",
        "",
        f"Suite: `{cmp.get('suite') or '?'}` · paired on (model, case, repeat) · "
        "Wilcoxon = latency · McNemar = success / tool accuracy.",
        "",
        "| Model | Pairs | Latency ms base → opt (Δ%) | Wilcoxon p | d | Success base → opt | McNemar p | Tool acc base → opt | McNemar p | Tokens Δ% |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    models = cmp.get("models") or {}
    for model in sorted(models):
        lines.append(_compare_row(f"`{model}`", models[model]))
    lines.append(_compare_row("**All**", cmp.get("paired") or {}))
    lines += [
        "",
        "\\* p < 0.05 (significant at the 5% level).",
        "",
        "---",
        "_Negative latency/token Δ% means Optimized used less. Read the accuracy "
        "columns before claiming a speedup: a faster mode that loses accuracy is not better._",
    ]
    return "\n".join(lines)


def build_xlsx(job: dict[str, Any], file_name: str | None = None) -> bytes:
    """Build the .xlsx bytes for one benchmark job/run dict."""
    mode = job.get("mode", "baseline")
    models = job.get("models", [])
    summary = job.get("summary", {})
    results = job.get("results", []) or []
    metadata = job.get("metadata") or {}
    started = job.get("started_at", "")
    finished = job.get("finished_at", "")

    wb = Workbook()
    wb.remove(wb["Sheet"])  # start clean
    _write_summary(wb, mode, metadata, models, summary)
    _write_statistics(wb, job)
    _write_strategy_comparison(wb, job)
    _write_results(wb, results)
    _write_by_case(wb, results, models)
    _write_tool_accuracy(wb, job)
    _write_latency(wb, job)
    _write_tokens(wb, job)
    _write_cost(wb, job)
    _write_failure(wb, job)
    _write_metadata(wb, mode, metadata, models, started, finished, file_name)
    _write_charts(wb, job)

    # Page setup for printout
    for ws in wb.worksheets:
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = 5  # legal
        ws.page_margins.left = ws.page_margins.right = 0.4
        ws.page_margins.top = ws.page_margins.bottom = 0.35
        ws.oddFooter.left.text = "&D &T · InventraAI · Arzo Naveed"
        ws.oddFooter.left.size = 9
        ws.oddFooter.left.color = "6B6B6B"
        ws.oddFooter.center.text = "InventraAI — Benchmark"
        ws.oddFooter.center.size = 9
        ws.oddFooter.center.color = "6B6B6B"
        ws.oddFooter.right.text = "Page &P of &N"
        ws.oddFooter.right.size = 9
        ws.oddFooter.right.color = "6B6B6B"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


__all__ = ["build_xlsx", "build_markdown", "build_comparison_markdown"]
