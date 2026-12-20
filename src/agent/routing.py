"""Deterministic tool routing for the 'routed' benchmark mode.

The point of routed mode is cost efficiency: a shorter prompt **and** only
the 4-6 tools a task plausibly needs, instead of all 20. Routing is done by
keyword matching on the question only - never on the expected tools of the
benchmark case, which would leak the answer key into the run.
"""
from __future__ import annotations

# Always available: resolve SKUs and read stock for any product-level question.
CORE = ["search_products", "get_stock"]

_CHART_TOOLS = ["make_bar_chart", "make_line_chart", "make_pie_chart"]
_CHART_WORDS = ("chart", "plot", "graph", "pie", "visuali")

# Ordered, specific-first rules: (keywords, tools). A question can match
# several rules (cross-functional cases); duplicates are dropped.
_RULES: list[tuple[tuple[str, ...], list[str]]] = [
    (("what if", "what-if", "hypothetical", "simulate"), ["what_if_simulate"]),
    (("daily", "over time", "last 30 days", "trend line"), ["daily_sales_data"]),
    (("top seller", "best seller", "most sold", "top-selling"), ["top_sellers"]),
    (("by category", "category revenue", "revenue by category"), ["revenue_by_category"]),
    (("slow mover", "least sold"), ["slow_movers"]),
    (("compare", "methods"), ["compare_forecast_methods"]),
    (("validate", "accuracy", "mae", "mape"), ["validate_forecast"]),
    (("forecast", "demand", "predict"), ["forecast_demand"]),
    (("reorder summary", "summary of reorder", "how urgent"), ["reorder_summary"]),
    (("restock", "reorder", "replenish", "procure", "what should i order"), ["recommend_reorder", "recommend_all_reorders"]),
    (("low stock", "below minimum", "low in stock"), ["list_low_stock"]),
    (("out of stock", "zero stock"), ["list_out_of_stock"]),
    (("inventory health", "inventory summary", "overall inventory"), ["inventory_summary"]),
    (("sales", "revenue", "units sold", "channel"), ["sales_summary"]),
    (("product sales", "sales for", "sold per day"), ["product_sales_data"]),
]

# Pad to the 4-6 tool window when a question is too generic to route.
_DEFAULT_EXTRA = ["inventory_summary", "list_low_stock"]
_MAX_TOOLS = 6
_MIN_TOOLS = 4


def route_tools(question: str) -> list[str]:
    """Pick 4-6 relevant tool names for a question (deterministic).

    Core lookup tools first, chart tools next when a chart is requested
    (so the data tool still fits in the budget), then specific data tools.
    """
    q = (question or "").lower()
    picked: list[str] = []

    def add(names: list[str]) -> None:
        for name in names:
            if name not in picked:
                picked.append(name)

    add(CORE)
    if any(w in q for w in _CHART_WORDS):
        add(_CHART_TOOLS)
    for keywords, tools in _RULES:
        if any(k in q for k in keywords):
            add(tools)
    for name in _DEFAULT_EXTRA:
        if len(picked) >= _MIN_TOOLS:
            break
        add([name])
    return picked[:_MAX_TOOLS]


__all__ = ["CORE", "route_tools"]
