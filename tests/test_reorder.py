import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

import src.services.reorder_service as reorder_service
from src.services.inventory_service import get_all_products
from src.services.reorder_service import recommend_all, recommend_reorder, reorder_summary


def _first_product_id() -> int:
    """Real product id from the DB — ids are not guaranteed to start at 1
    (CSV import / re-seed can renumber them)."""
    products = get_all_products()
    if not products:
        pytest.skip("database is empty")
    return products[0]["product_id"]


def _fake_rec(pid: int, urgency: str = "HIGH", qty: int = 10, should: bool = True) -> dict:
    return {"product_id": pid, "urgency": urgency, "recommended_reorder_qty": qty,
            "should_reorder": should}


class _FakeConn:
    def __init__(self, ids):
        self.ids = ids

    def execute(self, _sql):
        return self

    def fetchall(self):
        return [(i,) for i in self.ids]

    def close(self):
        pass


def test_single_real_product():
    r = recommend_reorder(_first_product_id())
    assert "recommended_reorder_qty" in r
    assert r["recommended_reorder_qty"] >= 0
    assert r["urgency"] in {"CRITICAL", "HIGH", "MEDIUM", "LOW"}


def test_all_filters_errors_and_sorts_by_urgency(monkeypatch):
    recs = {
        1: _fake_rec(1, "LOW", 5),
        2: _fake_rec(2, "CRITICAL", 50),
        3: _fake_rec(3, "HIGH", 20),
        4: _fake_rec(4, "HIGH", 5, should=False),  # filtered: not needed
        5: {"product_id": 5, "error": "Product 5 not found."},  # skipped: error
    }
    monkeypatch.setattr(reorder_service, "get_connection", lambda: _FakeConn([1, 2, 3, 4, 5]))
    monkeypatch.setattr(reorder_service, "recommend_reorder", lambda pid: recs[pid])
    out = recommend_all(only_needed=True)
    assert [r["product_id"] for r in out] == [2, 3, 1]  # CRITICAL, HIGH(20), LOW


def test_summary_aggregates(monkeypatch):
    recs = [
        _fake_rec(1, "CRITICAL", 10),
        _fake_rec(2, "HIGH", 5),
        _fake_rec(3, "LOW", 0, should=False),
    ]
    monkeypatch.setattr(reorder_service, "recommend_all", lambda only_needed=False: recs)
    s = reorder_summary()
    assert s["total_products"] == 3
    assert s["products_needing_reorder"] == 2
    assert s["critical"] == 1
    assert s["high"] == 1
    assert s["total_recommended_units"] == 15
