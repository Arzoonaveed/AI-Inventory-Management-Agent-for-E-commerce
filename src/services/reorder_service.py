"""Smart reorder recommendations based on stock, demand forecast, and stock rules."""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

from src.config import (
    FORECAST_HORIZON_DAYS,
    MAX_REORDER_QTY,
    MIN_REORDER_QTY,
    REORDER_LEAD_TIME_DAYS,
    REORDER_SAFETY_FACTOR,
)
from src.database.connection import get_connection
from src.services.forecast_service import forecast_demand, daily_series
from src.services.inventory_service import get_product


def _daily_stats(product_id: int, days: int = 90) -> tuple[float, float]:
    s = daily_series(product_id, days=days)
    vals = s.values.astype(float)
    if len(vals) == 0:
        return 0.0, 0.0
    return float(np.mean(vals)), float(np.std(vals))


def recommend_reorder(product_id: int, horizon: int | None = None,
                      method: str = "moving_average") -> dict:
    horizon = horizon or FORECAST_HORIZON_DAYS
    p = get_product(product_id=product_id)
    if not p:
        return {"error": f"Product {product_id} not found."}
    current = int(p["current_stock"])
    min_thr = int(p["min_stock_threshold"])
    avg_daily, std_daily = _daily_stats(product_id)
    # safety stock
    safety = REORDER_SAFETY_FACTOR * std_daily * math.sqrt(REORDER_LEAD_TIME_DAYS)
    # demand during lead time
    lead_demand = avg_daily * REORDER_LEAD_TIME_DAYS
    reorder_point = lead_demand + safety
    # forecasted demand over horizon
    f = forecast_demand(product_id, horizon=horizon, method=method)
    forecast_total = int(f["total_predicted"])
    # recommended order qty to cover horizon + safety - current
    needed = (forecast_total + int(round(safety))) - current
    if needed < 0:
        needed = 0
    # enforce min/max
    if needed > 0:
        needed = max(needed, MIN_REORDER_QTY)
        needed = min(needed, MAX_REORDER_QTY)
    # urgency
    if current <= 0:
        urgency = "CRITICAL"
    elif current < min_thr:
        urgency = "HIGH"
    elif current <= reorder_point:
        urgency = "MEDIUM"
    else:
        urgency = "LOW"

    recommend = needed > 0 and (current <= reorder_point or current < min_thr)
    reason = (
        f"current_stock={current}, min_threshold={min_thr}, "
        f"avg_daily_demand={round(avg_daily,2)}, std={round(std_daily,2)}, "
        f"lead_time_days={REORDER_LEAD_TIME_DAYS}, safety_stock={round(safety,1)}, "
        f"reorder_point={round(reorder_point,1)}, forecast_{horizon}d={forecast_total}."
    )
    return {
        "product_id": product_id,
        "sku": p["sku"],
        "name": p["name"],
        "category": p["category"],
        "price": p["price"],
        "current_stock": current,
        "min_stock_threshold": min_thr,
        "avg_daily_demand": round(avg_daily, 2),
        "std_daily_demand": round(std_daily, 2),
        "reorder_point": round(reorder_point, 1),
        "safety_stock": round(safety, 1),
        "forecast_horizon_days": horizon,
        "forecasted_demand": forecast_total,
        "recommended_reorder_qty": int(needed) if recommend else 0,
        "urgency": urgency,
        "should_reorder": bool(recommend),
        "reason": reason,
    }


def recommend_all(limit: int | None = None, only_needed: bool = True) -> list[dict]:
    conn = get_connection()
    try:
        ids = [r[0] for r in conn.execute("SELECT product_id FROM products ORDER BY product_id;").fetchall()]
    finally:
        conn.close()
    out = []
    for pid in ids:
        r = recommend_reorder(pid)
        if "error" in r:
            continue
        if only_needed and not r["should_reorder"]:
            continue
        out.append(r)
    # sort by urgency then recommended qty desc
    urgency_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    out.sort(key=lambda x: (urgency_rank.get(x["urgency"], 9), -x["recommended_reorder_qty"]))
    if limit:
        out = out[:limit]
    return out


def reorder_summary() -> dict:
    all_recs = recommend_all(only_needed=False)
    needed = [r for r in all_recs if r["should_reorder"]]
    return {
        "total_products": len(all_recs),
        "products_needing_reorder": len(needed),
        "critical": sum(1 for r in needed if r["urgency"] == "CRITICAL"),
        "high": sum(1 for r in needed if r["urgency"] == "HIGH"),
        "medium": sum(1 for r in needed if r["urgency"] == "MEDIUM"),
        "total_recommended_units": sum(r["recommended_reorder_qty"] for r in needed),
    }


def what_if_analysis(product_id: int | None = None, sku: str | None = None,
                     daily_sales: float = 0.0, planning_days: int = 30,
                     safety_factor: float | None = None) -> dict:
    """Hypothetical demand vs the product's REAL stock. READ-ONLY.

    "What if this product sells `daily_sales` units/day for `planning_days`?"

      expected demand = daily_sales x planning_days
      safety stock    = factor x daily_sales x sqrt(lead time)
      recommended     = clamp(expected + safety - current stock)

    Reuses get_product() and the same safety/min/max constants as
    recommend_reorder(), so the what-if number is consistent with the
    real reorder engine. It never writes to the database.
    """
    try:
        daily = float(daily_sales)
        days = int(planning_days)
    except (TypeError, ValueError):
        return {"error": "daily_sales and planning_days must be numbers."}
    if daily < 0 or days < 1:
        return {"error": "daily_sales must be >= 0 and planning_days >= 1."}

    p = get_product(product_id=product_id) if product_id is not None else get_product(sku=sku)
    if not p:
        return {"error": f"Product {sku or product_id} not found."}

    stock = int(p["current_stock"])
    min_thr = int(p.get("min_stock_threshold") or 0)
    factor = REORDER_SAFETY_FACTOR if safety_factor is None else float(safety_factor)

    expected = daily * days
    safety = factor * daily * math.sqrt(REORDER_LEAD_TIME_DAYS)
    target = expected + safety
    shortfall = max(0.0, target - stock)
    recommended = 0
    capped = False
    if shortfall > 0:
        recommended = max(int(math.ceil(shortfall)), MIN_REORDER_QTY)
        if recommended > MAX_REORDER_QTY:
            recommended = MAX_REORDER_QTY
            capped = True

    coverage = (stock / daily) if daily > 0 else None
    if daily > 0 and stock < daily:
        urgency = "CRITICAL"
    elif stock < expected:
        urgency = "HIGH"
    elif stock < target:
        urgency = "MEDIUM"
    else:
        urgency = "LOW"

    projected = stock - expected
    parts = [
        f"At {daily:g} units/day for {days} days, expected demand is {expected:g} units",
        f"(+ {safety:.1f} safety stock). On hand: {stock}.",
    ]
    parts.append(f"Current stock covers {coverage:.1f} days." if coverage is not None
                 else "No sales assumed, so stock is not consumed.")
    if recommended:
        parts.append(
            f"Projected stock after the period: {projected:.0f}. "
            f"Reorder {recommended} units ({urgency})"
            + (" [capped at MAX_REORDER_QTY]." if capped else ".")
        )
    else:
        parts.append(f"Projected stock after the period: {projected:.0f}. No reorder needed ({urgency}).")

    return {
        "sku": p["sku"],
        "name": p["name"],
        "category": p.get("category", ""),
        "current_stock": stock,
        "min_stock_threshold": min_thr,
        "hypothetical_daily_sales": daily,
        "planning_days": days,
        "expected_demand": round(expected, 1),
        "safety_stock": round(safety, 1),
        "target_stock": round(target, 1),
        "projected_stock_after": round(projected, 1),
        "coverage_days": round(coverage, 1) if coverage is not None else None,
        "stockout_risk": stock < expected,
        "urgency": urgency,
        "recommended_reorder_qty": recommended,
        "explanation": " ".join(parts),
    }