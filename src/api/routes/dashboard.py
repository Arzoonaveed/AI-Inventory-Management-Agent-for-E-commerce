"""Dashboard and data endpoints - live reads through the service layer."""
from __future__ import annotations

import os
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from src.api.schemas import HealthResponse
from src.services.import_service import TEMPLATES, import_products, import_sales, parse_csv, preview
from src.config import DATABASE_PATH, LLM_MODEL
from src.services.dashboard_service import build_dashboard_payload, list_products_with_sales
from src.services.forecast_service import forecast_demand, validate_forecast
from src.services.inventory_service import (
    create_product,
    get_product,
    list_low_stock,
    list_out_of_stock,
    update_product,
)
from src.services.llm_settings_service import resolve_model
from src.services.reorder_service import recommend_all, what_if_analysis
from src.services.sales_service import (
    daily_series,
    daily_totals,
    revenue_by_category,
    sales_summary,
    top_sellers,
)

router = APIRouter(prefix="/api", tags=["dashboard"])


class ImportPayload(BaseModel):
    kind: str = Field(pattern="^(products|sales)$")
    csv_text: str = Field(max_length=2_000_000)
    on_duplicate: str = Field(default="skip", pattern="^(skip|update)$")

# Reorder recommendations run a forecast per product; cache briefly so
# repeated dashboard loads stay snappy without serving stale-old data.
_reorder_cache: dict = {"ts": 0.0, "key": None, "items": None}
_REORDER_TTL_SECONDS = 30.0


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    ready = os.path.exists(DATABASE_PATH)
    return HealthResponse(
        status="ok",
        model=resolve_model()["model"] if ready else LLM_MODEL,
        database_ready=ready,
    )


@router.get("/dashboard")
def dashboard() -> dict:
    """Full dashboard payload (same shape as the offline data.js snapshot)."""
    return build_dashboard_payload()


class ProductPayload(BaseModel):
    sku: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=120)
    price: float = Field(ge=0)
    cost: float = Field(default=0, ge=0)
    min_stock_threshold: int = Field(default=20, ge=0)
    supplier: str = Field(default="", max_length=200)
    current_stock: int = Field(default=0, ge=0)


@router.get("/products")
def products() -> dict:
    return {"products": list_products_with_sales()}


@router.post("/products")
def create_product_endpoint(payload: ProductPayload) -> dict:
    try:
        return create_product(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/products/{product_id}")
def update_product_endpoint(product_id: int, payload: ProductPayload) -> dict:
    try:
        return update_product(product_id, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/low-stock")
def low_stock(threshold: Optional[int] = Query(default=None, ge=0)) -> dict:
    return {"items": list_low_stock(threshold=threshold)}


@router.get("/out-of-stock")
def out_of_stock() -> dict:
    return {"items": list_out_of_stock()}


@router.get("/top-sellers")
def top_sellers_endpoint(
    limit: int = Query(default=10, ge=1, le=100),
    days: Optional[int] = Query(default=None, ge=1, le=3650),
) -> dict:
    return {"items": top_sellers(n=limit, days=days)}


@router.get("/sales/summary")
def sales_summary_endpoint(days: Optional[int] = Query(default=None, ge=1, le=3650)) -> dict:
    return sales_summary(days=days)


@router.get("/sales/daily")
def sales_daily(days: int = Query(default=30, ge=7, le=365)) -> dict:
    return {"days": days, "series": daily_totals(days=days)}


@router.get("/sales/categories")
def sales_categories(days: Optional[int] = Query(default=None, ge=1, le=3650)) -> dict:
    return {"items": revenue_by_category(days=days)}


@router.get("/forecast/{sku}")
def forecast(sku: str, horizon: int = Query(default=7, ge=1, le=90)) -> dict:
    """History plus demand forecast for one product (by SKU)."""
    p = get_product(sku=sku) or get_product(sku=sku.upper())
    if not p:
        raise HTTPException(status_code=404, detail=f"SKU '{sku}' not found.")

    series = daily_series(p["product_id"], days=90)
    history = [{"date": idx.date().isoformat(), "units": int(v)} for idx, v in series.items()]
    f = forecast_demand(p["product_id"], horizon=horizon)
    validation = validate_forecast(p["product_id"])
    return {
        "sku": p["sku"],
        "name": p["name"],
        "category": p["category"],
        "price": p["price"],
        "current_stock": p["current_stock"],
        "min_stock_threshold": p["min_stock_threshold"],
        "method": f["method"],
        "history": history,
        "forecast": f["forecast"],
        "forecast_total": f["total_predicted"],
        "metrics": validation.get("metrics", {}),
    }


@router.get("/reorder")
def reorder(
    limit: int = Query(default=50, ge=1, le=200),
    only_needed: bool = Query(default=True),
) -> dict:
    """Reorder recommendations, most urgent first."""
    key = (limit, only_needed)
    now = time.time()
    if _reorder_cache["key"] == key and now - _reorder_cache["ts"] < _REORDER_TTL_SECONDS:
        return {"items": _reorder_cache["items"]}
    items = recommend_all(limit=limit, only_needed=only_needed)
    _reorder_cache.update({"ts": now, "key": key, "items": items})
    return {"items": items}


class WhatIfPayload(BaseModel):
    sku: Optional[str] = None
    product_id: Optional[int] = None
    daily_sales: float = Field(ge=0, le=1_000_000, description="Hypothetical units sold per day")
    planning_days: int = Field(default=30, ge=1, le=3650, description="Planning period in days")


@router.post("/what-if")
def what_if(payload: WhatIfPayload) -> dict:
    """Hypothetical demand vs real stock. Read-only: never writes to the DB."""
    result = what_if_analysis(product_id=payload.product_id, sku=payload.sku,
                              daily_sales=payload.daily_sales, planning_days=payload.planning_days)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@router.get("/import/template")
def import_template(kind: str = Query(default="products", pattern="^(products|sales)$")) -> dict:
    """Return a copy-paste CSV template for the requested import kind."""
    return {
        "kind": kind,
        "filename": f"inventraai_{kind}_template.csv",
        "csv": TEMPLATES[kind],
    }


@router.post("/import/preview")
def import_preview(payload: ImportPayload) -> dict:
    """Validate CSV and describe the import without writing anything."""
    parsed = parse_csv(payload.csv_text, payload.kind)
    return {
        "kind": payload.kind,
        "headers": parsed["headers"],
        "rows": parsed["rows"],
        "errors": parsed["errors"],
        "summary": preview(payload.kind, parsed),
    }


@router.post("/import/commit")
def import_commit(payload: ImportPayload) -> dict:
    """Validate again, then import in one transaction after a DB backup."""
    parsed = parse_csv(payload.csv_text, payload.kind)
    if parsed["errors"] or not parsed["rows"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Fix the validation errors before importing.",
                "errors": parsed["errors"],
            },
        )
    result = import_products(parsed["rows"], payload.on_duplicate) if payload.kind == "products" else import_sales(parsed["rows"])
    _reorder_cache.update({"ts": 0.0, "key": None, "items": None})
    return {"kind": payload.kind, **result}
