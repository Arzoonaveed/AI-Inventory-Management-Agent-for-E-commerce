"""Offline tests for What-If inventory analysis (read-only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.services.reorder_service as reorder_service
from src.services.reorder_service import what_if_analysis

_PRODUCT = {
    "product_id": 1, "sku": "SKU-T1", "name": "Test Widget", "category": "Test",
    "price": 10.0, "current_stock": 40, "min_stock_threshold": 20,
}


def _patch_product(monkeypatch, product=_PRODUCT):
    monkeypatch.setattr(reorder_service, "get_product",
                        lambda **kwargs: dict(product) if product else None)


def test_known_example(monkeypatch):
    """40 on hand, 12/day for 14 days -> 168 expected, 47.6 safety, order 176."""
    _patch_product(monkeypatch)
    r = what_if_analysis(sku="SKU-T1", daily_sales=12, planning_days=14)
    assert r["expected_demand"] == 168.0
    assert r["safety_stock"] == 47.6
    assert r["target_stock"] == 215.6
    assert r["projected_stock_after"] == -128.0
    assert r["coverage_days"] == 3.3
    assert r["urgency"] == "HIGH"
    assert r["recommended_reorder_qty"] == 176
    assert r["stockout_risk"] is True
    assert "168" in r["explanation"]


def test_no_shortage(monkeypatch):
    _patch_product(monkeypatch, {**_PRODUCT, "current_stock": 5000})
    r = what_if_analysis(sku="SKU-T1", daily_sales=1, planning_days=7)
    assert r["recommended_reorder_qty"] == 0
    assert r["urgency"] == "LOW"


def test_zero_sales(monkeypatch):
    _patch_product(monkeypatch)
    r = what_if_analysis(sku="SKU-T1", daily_sales=0, planning_days=30)
    assert r["expected_demand"] == 0.0
    assert r["coverage_days"] is None
    assert r["recommended_reorder_qty"] == 0


def test_critical_when_stock_below_one_day(monkeypatch):
    _patch_product(monkeypatch, {**_PRODUCT, "current_stock": 5})
    r = what_if_analysis(sku="SKU-T1", daily_sales=10, planning_days=7)
    assert r["urgency"] == "CRITICAL"


def test_unknown_product(monkeypatch):
    _patch_product(monkeypatch, None)
    assert "error" in what_if_analysis(sku="NOPE", daily_sales=1, planning_days=7)


def test_invalid_inputs(monkeypatch):
    _patch_product(monkeypatch)
    assert "error" in what_if_analysis(sku="SKU-T1", daily_sales=-1, planning_days=7)
    assert "error" in what_if_analysis(sku="SKU-T1", daily_sales=1, planning_days=0)


def test_read_only_never_opens_a_write_connection(monkeypatch):
    _patch_product(monkeypatch)

    def _no_db(*args, **kwargs):
        raise AssertionError("what_if must not open a DB connection")

    monkeypatch.setattr(reorder_service, "get_connection", _no_db)
    r = what_if_analysis(sku="SKU-T1", daily_sales=12, planning_days=14)
    assert "error" not in r
