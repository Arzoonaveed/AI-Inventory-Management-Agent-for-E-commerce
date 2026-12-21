"""Excel export for persistent Chat / multi-model comparison records.

Eight sheets, all built from rows stored by chat_history_service:
  1 Executive Summary   2 Questions and Responses   3 Model Comparison
  4 Latency Analysis    5 Tool Usage                 6 Token Usage
  7 Errors and Failed Requests                        8 Experiment Metadata

Charts are real openpyxl charts embedded in the workbook. Missing values are
written as blank cells with an explicit source column - never silently as 0.
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
from statistics import mean, median
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.services import model_registry

_HDR_FILL = PatternFill("solid", fgColor="142630")
_HDR_FONT = Font(color="FFFFFF", bold=True, size=10, name="Segoe UI")
_TITLE_FONT = Font(bold=True, size=15, color="142630", name="Segoe UI")
_SUB_FONT = Font(size=9.5, italic=True, color="607078", name="Segoe UI")
_ZEBRA = PatternFill("solid", fgColor="F4F8F7")
_OK_FILL = PatternFill("solid", fgColor="E7F2EB")
_WARN_FILL = PatternFill("solid", fgColor="FBF2DE")
_BAD_FILL = PatternFill("solid", fgColor="F8E9E5")
_INFO_FILL = PatternFill("solid", fgColor="E8F0F5")
_THIN = Side(style="thin", color="DFE7E5")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _title(ws, text: str, subtitle: str = "") -> None:
    ws["A1"] = text
    ws["A1"].font = _TITLE_FONT
    if subtitle:
        ws["A2"] = subtitle
        ws["A2"].font = _SUB_FONT


def _header(ws, row: int, headers: list[str]) -> None:
    for i, value in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=i, value=value)
        cell.fill = _HDR_FILL
        cell.font = _HDR_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _BOX
    ws.row_dimensions[row].height = 26


def _widths(ws, widths: dict[int, float]) -> None:
    for column, width in widths.items():
        ws.column_dimensions[get_column_letter(column)].width = width


def _zebra(ws, start: int, end: int, columns: int) -> None:
    for row in range(start, end + 1):
        if row % 2 == 0:
            for column in range(1, columns + 1):
                ws.cell(row=row, column=column).fill = _ZEBRA


def _numbers(values) -> list[float]:
    return [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]


def _p95(values: list[float]) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * 0.95
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return ordered[int(k)]
    return ordered[lo] * (hi - k) + ordered[hi] * (k - lo)


def _avg(values: list[float]) -> Optional[float]:
    return round(mean(values), 2) if values else None


def _safe_div(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return round(a / b, 4) if (a is not None and b) else None


def _model_stats(rows: list[dict]) -> dict[str, dict]:
    stats: dict[str, dict] = {}
    for row in rows:
        model = row.get("model") or "unknown"
        item = stats.setdefault(model, {
            "model": model,
            "provider": row.get("provider") or "",
            "responses": 0,
            "success": 0,
            "errors": 0,
            "stopped": 0,
            "latencies": [],
            "tokens_in": [],
            "tokens_out": [],
            "tokens_total": [],
            "costs": [],
            "tools": Counter(),
        })
        item["responses"] += 1
        status = str(row.get("status") or "").lower()
        if status == "success":
            item["success"] += 1
        elif status == "stopped":
            item["stopped"] += 1
        else:
            item["errors"] += 1
        if isinstance(row.get("latency_ms"), (int, float)):
            item["latencies"].append(float(row["latency_ms"]))
        for key in ("tokens_in", "tokens_out", "tokens_total"):
            if isinstance(row.get(key), (int, float)):
                item[key].append(float(row[key]))
        if isinstance(row.get("cost_usd"), (int, float)):
            item["costs"].append(float(row["cost_usd"]))
        for tool in row.get("tools") or []:
            item["tools"][str(tool)] += 1

    parameter_map = {}
    try:
        parameter_map = {entry["model_name"]: entry for entry in model_registry.registry_models()}
    except Exception:
        parameter_map = {}

    for model, item in stats.items():
        latencies = item.pop("latencies")
        tokens_in = item.pop("tokens_in")
        tokens_out = item.pop("tokens_out")
        tokens_total = item.pop("tokens_total")
        costs = item.pop("costs")
        meta = parameter_map.get(model) or {}
        item.update({
            "success_pct": round(item["success"] / item["responses"] * 100, 1) if item["responses"] else None,
            "avg_latency_ms": _avg(latencies),
            "median_latency_ms": round(median(latencies), 1) if latencies else None,
            "p95_latency_ms": round(_p95(latencies), 1) if latencies else None,
            "avg_tokens_in": _avg(tokens_in),
            "avg_tokens_out": _avg(tokens_out),
            "avg_tokens_total": _avg(tokens_total),
            "total_tokens": int(sum(tokens_total)) if tokens_total else None,
            "total_cost_usd": round(sum(costs), 6) if costs else None,
            "cost_per_success_usd": _safe_div(sum(costs) if costs else None, item["success"]),
            "tool_calls": sum(item["tools"].values()),
            "parameter_count_billions": meta.get("parameter_count_billions"),
            "parameter_size_verified": meta.get("parameter_size_verified"),
            "academic_eligibility": meta.get("academic_eligibility", "unverified"),
        })
    return stats


def _write_executive(ws, rows: list[dict], stats: dict[str, dict], conversation_id: Optional[str]) -> None:
    ws.sheet_view.showGridLines = False
    _title(ws, "InventraAI - Chat Comparison Summary",
           "AI Inventory Management Agent for E-commerce - real persisted chat records only")
    successes = sum(1 for r in rows if str(r.get("status")).lower() == "success")
    errors = len(rows) - successes
    latencies = _numbers(r.get("latency_ms") for r in rows)
    total_tokens = _numbers(r.get("tokens_total") for r in rows)
    costs = _numbers(r.get("cost_usd") for r in rows)
    meta = [
        ("Source", f"Conversation {conversation_id}" if conversation_id else "All saved conversations"),
        ("Exported at", datetime.now(timezone.utc).isoformat()),
        ("Model responses", len(rows)),
        ("Successful responses", successes),
        ("Failed responses", errors),
        ("Distinct models", len(stats)),
        ("Average latency (ms)", round(mean(latencies), 1) if latencies else "n/a"),
        ("Total tokens (actual only)", int(sum(total_tokens)) if total_tokens else "n/a"),
        ("Total cost (verifiable only)", round(sum(costs), 6) if costs else "n/a"),
    ]
    row = 4
    for key, value in meta:
        ws.cell(row=row, column=1, value=key).font = Font(bold=True, size=10)
        ws.cell(row=row, column=1).border = _BOX
        c = ws.cell(row=row, column=2, value=value)
        c.border = _BOX
        c.alignment = Alignment(vertical="center", wrap_text=True)
        row += 1

    start = row + 1
    _header(ws, start, ["Model", "Provider", "Responses", "Success", "Errors", "Success %",
                        "Avg latency ms", "Median ms", "p95 ms", "Avg tokens", "Tool calls", "Cost USD"])
    for i, (model, item) in enumerate(sorted(stats.items(), key=lambda kv: kv[0]), start=start + 1):
        values = [model, item["provider"], item["responses"], item["success"], item["errors"],
                  item["success_pct"], item["avg_latency_ms"], item["median_latency_ms"],
                  item["p95_latency_ms"], item["avg_tokens_total"], item["tool_calls"], item["total_cost_usd"]]
        for j, value in enumerate(values, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            if j >= 3:
                c.alignment = Alignment(horizontal="center")
            if j == 6 and value is not None:
                c.fill = _OK_FILL if value >= 80 else (_WARN_FILL if value >= 50 else _BAD_FILL)
    end = start + len(stats)
    _zebra(ws, start + 1, end, 12)
    _widths(ws, {1: 24, 2: 18, 3: 10, 4: 9, 5: 8, 6: 11, 7: 14, 8: 12, 9: 10, 10: 12, 11: 11, 12: 12})

    if stats:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Responses by model"
        chart.y_axis.title = "Responses"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 16
        chart.add_data(Reference(ws, min_col=3, min_row=start, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=start + 1, max_row=end))
        chart.legend = None
        ws.add_chart(chart, f"A{end + 3}")

        chart2 = BarChart()
        chart2.type = "col"
        chart2.grouping = "stacked"
        chart2.overlap = 100
        chart2.title = "Success vs failure per model"
        chart2.y_axis.title = "Responses"
        chart2.x_axis.title = "Model"
        chart2.height, chart2.width = 8, 16
        chart2.add_data(Reference(ws, min_col=4, max_col=5, min_row=start, max_row=end), titles_from_data=True)
        chart2.set_categories(Reference(ws, min_col=1, min_row=start + 1, max_row=end))
        ws.add_chart(chart2, f"A{end + 20}")


def _write_responses(ws, rows: list[dict]) -> None:
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A5"
    _title(ws, "Questions and Responses", f"{len(rows)} persisted assistant responses")
    headers = ["#", "Conversation", "Question", "Model", "Provider", "Response", "Status",
               "Latency ms", "Steps", "Tools", "Tokens in", "Tokens out", "Tokens total",
               "Token source", "Cost USD", "Error", "Timestamp"]
    _header(ws, 4, headers)
    for i, r in enumerate(rows, start=5):
        values = [
            i - 4, r.get("conversation_title"), r.get("question"), r.get("model"), r.get("provider"),
            r.get("content"), r.get("status"), r.get("latency_ms"), r.get("steps"),
            ", ".join(r.get("tools") or []), r.get("tokens_in"), r.get("tokens_out"),
            r.get("tokens_total"), r.get("token_source"), r.get("cost_usd"), r.get("error"),
            r.get("created_at"),
        ]
        for j, value in enumerate(values, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            c.alignment = Alignment(vertical="top", wrap_text=j in (3, 6, 10, 16))
            if j == 7:
                c.fill = _OK_FILL if str(value).lower() == "success" else _BAD_FILL
            if j in (8, 11, 12, 13, 15):
                c.alignment = Alignment(horizontal="right", vertical="top")
        ws.row_dimensions[i].height = 34
    _widths(ws, {1: 5, 2: 22, 3: 38, 4: 18, 5: 15, 6: 60, 7: 10, 8: 11, 9: 7, 10: 28,
                 11: 10, 12: 10, 13: 11, 14: 12, 15: 11, 16: 30, 17: 20})
    if rows:
        ws.auto_filter.ref = f"A4:Q{4 + len(rows)}"


def _write_model_comparison(ws, stats: dict[str, dict]) -> None:
    ws.sheet_view.showGridLines = False
    _title(ws, "Model Comparison", "Per-model aggregates from persisted responses")
    headers = ["Model", "Provider", "Responses", "Success", "Errors", "Stopped", "Success %",
               "Avg latency ms", "Median ms", "p95 ms", "Avg tokens", "Total tokens",
               "Tool calls", "Cost USD", "Cost / success", "Params (B)", "Size verified",
               "Academic eligibility"]
    _header(ws, 4, headers)
    for i, (model, s) in enumerate(sorted(stats.items()), start=5):
        values = [model, s["provider"], s["responses"], s["success"], s["errors"], s["stopped"],
                  s["success_pct"], s["avg_latency_ms"], s["median_latency_ms"], s["p95_latency_ms"],
                  s["avg_tokens_total"], s["total_tokens"], s["tool_calls"], s["total_cost_usd"],
                  s["cost_per_success_usd"], s["parameter_count_billions"],
                  "Yes" if s["parameter_size_verified"] else "No", s["academic_eligibility"]]
        for j, value in enumerate(values, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            if j >= 3:
                c.alignment = Alignment(horizontal="center")
            if j == 18:
                c.fill = _OK_FILL if value == "eligible" else (_BAD_FILL if value == "ineligible" else _WARN_FILL)
    end = 4 + len(stats)
    _zebra(ws, 5, end, 18)
    _widths(ws, {1: 24, 2: 17, 3: 10, 4: 9, 5: 8, 6: 8, 7: 10, 8: 13, 9: 11, 10: 9,
                 11: 11, 12: 12, 13: 10, 14: 11, 15: 13, 16: 10, 17: 12, 18: 18})
    if stats:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Success vs errors per model"
        chart.y_axis.title = "Responses"
        chart.x_axis.title = "Model"
        chart.grouping = "stacked"
        chart.overlap = 100
        chart.height, chart.width = 8, 16
        chart.add_data(Reference(ws, min_col=4, max_col=5, min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        ws.add_chart(chart, f"A{end + 3}")

        chart2 = BarChart()
        chart2.type = "bar"
        chart2.title = "Average latency per model"
        chart2.x_axis.title = "ms"
        chart2.y_axis.title = "Model"
        chart2.height, chart2.width = 8, 16
        chart2.add_data(Reference(ws, min_col=8, min_row=4, max_row=end), titles_from_data=True)
        chart2.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        chart2.legend = None
        ws.add_chart(chart2, f"A{end + 20}")


def _write_latency(ws, rows: list[dict], stats: dict[str, dict]) -> None:
    ws.sheet_view.showGridLines = False
    _title(ws, "Latency Analysis", "Per-response latency plus per-model distribution")
    _header(ws, 4, ["#", "Model", "Question", "Status", "Latency ms", "Timestamp"])
    for i, r in enumerate(rows, start=5):
        for j, value in enumerate([i - 4, r.get("model"), r.get("question"), r.get("status"),
                                   r.get("latency_ms"), r.get("created_at")], start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            c.alignment = Alignment(vertical="top", wrap_text=j == 3)
    end_rows = 4 + len(rows)

    start = end_rows + 2
    _header(ws, start, ["Model", "Avg ms", "Median ms", "p95 ms"])
    for i, (model, s) in enumerate(sorted(stats.items()), start=start + 1):
        for j, value in enumerate([model, s["avg_latency_ms"], s["median_latency_ms"], s["p95_latency_ms"]], start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
    end = start + len(stats)
    _widths(ws, {1: 5, 2: 24, 3: 55, 4: 11, 5: 12, 6: 20})
    if stats:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Latency distribution per model (ms)"
        chart.y_axis.title = "ms"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 16
        chart.add_data(Reference(ws, min_col=2, max_col=4, min_row=start, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=start + 1, max_row=end))
        ws.add_chart(chart, f"H4")


def _write_tools(ws, rows: list[dict], stats: dict[str, dict]) -> None:
    ws.sheet_view.showGridLines = False
    _title(ws, "Tool Usage", "Tool calls recorded in persisted responses")
    models = sorted(stats)
    tool_names = sorted({tool for s in stats.values() for tool in s["tools"]})
    _header(ws, 4, ["Tool", *models, "Total"])
    for i, tool in enumerate(tool_names, start=5):
        counts = [stats[m]["tools"].get(tool, 0) for m in models]
        values = [tool, *counts, sum(counts)]
        for j, value in enumerate(values, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            c.alignment = Alignment(horizontal="left" if j == 1 else "center")
    end = 4 + len(tool_names)
    _widths(ws, {1: 34, **{i + 2: 18 for i in range(len(models))}, len(models) + 2: 10})
    if tool_names and models:
        chart = BarChart()
        chart.type = "bar"
        chart.title = "Tool calls by tool and model"
        chart.x_axis.title = "Calls"
        chart.y_axis.title = "Tool"
        chart.height, chart.width = 9, 18
        chart.add_data(Reference(ws, min_col=2, max_col=1 + len(models), min_row=4, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=5, max_row=end))
        ws.add_chart(chart, f"A{end + 3}")


def _write_tokens(ws, rows: list[dict], stats: dict[str, dict]) -> None:
    ws.sheet_view.showGridLines = False
    _title(ws, "Token Usage", "Actual provider counts only; missing values stay blank")
    _header(ws, 4, ["#", "Model", "Question", "Input", "Output", "Total", "Source", "Timestamp"])
    for i, r in enumerate(rows, start=5):
        values = [i - 4, r.get("model"), r.get("question"), r.get("tokens_in"),
                  r.get("tokens_out"), r.get("tokens_total"), r.get("token_source"), r.get("created_at")]
        for j, value in enumerate(values, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            c.alignment = Alignment(vertical="top", wrap_text=j == 3)
    end_rows = 4 + len(rows)

    start = end_rows + 2
    _header(ws, start, ["Model", "Avg input", "Avg output", "Avg total", "Total tokens"])
    for i, (model, s) in enumerate(sorted(stats.items()), start=start + 1):
        for j, value in enumerate([model, s["avg_tokens_in"], s["avg_tokens_out"],
                                   s["avg_tokens_total"], s["total_tokens"]], start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
    end = start + len(stats)
    _widths(ws, {1: 5, 2: 24, 3: 55, 4: 11, 5: 11, 6: 11, 7: 12, 8: 20})
    if stats:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Average token usage per model"
        chart.y_axis.title = "Tokens"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 8, 16
        chart.add_data(Reference(ws, min_col=2, max_col=4, min_row=start, max_row=end), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=start + 1, max_row=end))
        ws.add_chart(chart, f"J4")


def _write_errors(ws, rows: list[dict]) -> None:
    ws.sheet_view.showGridLines = False
    failed = [r for r in rows if str(r.get("status")).lower() != "success" or r.get("error")]
    _title(ws, "Errors and Failed Requests", f"{len(failed)} failed or stopped responses")
    headers = ["#", "Conversation", "Question", "Model", "Status", "Error", "Latency ms", "Timestamp"]
    _header(ws, 4, headers)
    for i, r in enumerate(failed, start=5):
        values = [i - 4, r.get("conversation_title"), r.get("question"), r.get("model"),
                  r.get("status"), r.get("error") or "", r.get("latency_ms"), r.get("created_at")]
        for j, value in enumerate(values, start=1):
            c = ws.cell(row=i, column=j, value=value)
            c.border = _BOX
            c.alignment = Alignment(vertical="top", wrap_text=j in (3, 6))
            if j == 5:
                c.fill = _WARN_FILL if str(value).lower() == "stopped" else _BAD_FILL
    _widths(ws, {1: 5, 2: 24, 3: 55, 4: 20, 5: 11, 6: 55, 7: 12, 8: 20})
    if failed:
        counts = Counter((r.get("model") or "unknown") for r in failed)
        start = 4 + len(failed) + 2
        _header(ws, start, ["Model", "Failures"])
        for i, (model, count) in enumerate(sorted(counts.items()), start=start + 1):
            ws.cell(row=i, column=1, value=model).border = _BOX
            ws.cell(row=i, column=2, value=count).border = _BOX
        chart = BarChart()
        chart.type = "col"
        chart.title = "Failures by model"
        chart.y_axis.title = "Failures"
        chart.x_axis.title = "Model"
        chart.height, chart.width = 7, 14
        chart.add_data(Reference(ws, min_col=2, min_row=start, max_row=start + len(counts)), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=start + 1, max_row=start + len(counts)))
        chart.legend = None
        ws.add_chart(chart, f"J4")


def _write_metadata(ws, rows: list[dict], conversation_id: Optional[str]) -> None:
    ws.sheet_view.showGridLines = False
    _title(ws, "Experiment Metadata", "Chat comparison export provenance")
    conversations = sorted({r.get("conversation_id") for r in rows if r.get("conversation_id")})
    models = sorted({r.get("model") for r in rows if r.get("model")})
    tokens_actual = sum(1 for r in rows if r.get("token_source") == "actual")
    tokens_missing = sum(1 for r in rows if r.get("token_source") != "actual")
    items = [
        ("Application", "InventraAI"),
        ("Project title", "AI Inventory Management Agent for E-commerce"),
        ("Owner", "Arzoo"),
        ("Exported at", datetime.now(timezone.utc).isoformat()),
        ("Source", conversation_id or "All saved conversations"),
        ("Conversations included", len(conversations)),
        ("Conversation ids", ", ".join(conversations)),
        ("Models included", ", ".join(models)),
        ("Model responses", len(rows)),
        ("Token rows with actual usage", tokens_actual),
        ("Token rows with missing usage", tokens_missing),
        ("Token policy", "Actual provider counts only. Missing values are blank, never zero."),
        ("Cost policy", "Cost appears only when a configured per-model price and actual token count exist."),
        ("Parameter policy", "Parameter size is reported only when verified metadata exists; otherwise unverified."),
        ("Zero policy", "An actual zero is written as 0. Missing data is written as a blank cell."),
        ("Tool policy", "Tool names are the exact tools reported by the agent trace."),
        ("Chat storage", "SQLite chat_conversations / chat_messages"),
        ("Notes", "Exploratory chat comparisons are separate from formal academic benchmark evidence."),
    ]
    row = 4
    for key, value in items:
        ws.cell(row=row, column=1, value=key).font = Font(bold=True, size=10)
        ws.cell(row=row, column=1).border = _BOX
        c = ws.cell(row=row, column=2, value=value)
        c.border = _BOX
        c.alignment = Alignment(vertical="center", wrap_text=True)
        row += 1
    _widths(ws, {1: 28, 2: 110})


def build_chat_xlsx(rows: list[dict], conversation_id: Optional[str] = None,
                    file_name: Optional[str] = None) -> bytes:
    """Build the 8-sheet chat comparison workbook with embedded charts."""
    stats = _model_stats(rows)
    wb = Workbook()
    wb.remove(wb["Sheet"])

    sheets = [
        ("Executive Summary", lambda ws: _write_executive(ws, rows, stats, conversation_id)),
        ("Questions and Responses", lambda ws: _write_responses(ws, rows)),
        ("Model Comparison", lambda ws: _write_model_comparison(ws, stats)),
        ("Latency Analysis", lambda ws: _write_latency(ws, rows, stats)),
        ("Tool Usage", lambda ws: _write_tools(ws, rows, stats)),
        ("Token Usage", lambda ws: _write_tokens(ws, rows, stats)),
        ("Errors and Failed Requests", lambda ws: _write_errors(ws, rows)),
        ("Experiment Metadata", lambda ws: _write_metadata(ws, rows, conversation_id)),
    ]
    for name, writer in sheets:
        ws = wb.create_sheet(name)
        writer(ws)

    for ws in wb.worksheets:
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = 5
        ws.page_margins.left = ws.page_margins.right = 0.35
        ws.page_margins.top = ws.page_margins.bottom = 0.35
        ws.oddFooter.left.text = "&D &T · InventraAI · Arzoo"
        ws.oddFooter.left.size = 9
        ws.oddFooter.right.text = "Page &P of &N"
        ws.oddFooter.right.size = 9

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


__all__ = ["build_chat_xlsx"]
