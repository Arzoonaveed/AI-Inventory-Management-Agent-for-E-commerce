"""Validated product create/update workflow on an isolated database copy."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

import src.database.connection as connection
from src.api import main as api_main
from src.database.schema import ensure_schema
from src.services.inventory_service import create_product, get_product, update_product

client = TestClient(api_main.app)


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    path = str(tmp_path / "inventory.db")
    monkeypatch.setattr(connection, "DATABASE_PATH", path)
    ensure_schema(path)
    return path


def test_create_and_update_product_service(temp_db):
    product = create_product("SKU-T1", "Test Product", "Testing", 10.5, 5.0, 3, "Test Supplier", 7)
    assert product["sku"] == "SKU-T1"
    assert product["current_stock"] == 7
    assert product["min_stock_threshold"] == 3

    with pytest.raises(ValueError):
        create_product("SKU-T1", "Duplicate", "Testing", 1.0)

    updated = update_product(product["product_id"], "SKU-T2", "Renamed", "Testing", 11.0, 5.5, 4, "Other", 1)
    assert updated["sku"] == "SKU-T2"
    assert updated["current_stock"] == 1
    assert get_product(sku="SKU-T2")["name"] == "Renamed"

    with pytest.raises(ValueError):
        update_product(99999, "X", "Missing", "Testing", 1.0)


def test_product_api_create_and_edit(temp_db):
    payload = {
        "sku": "SKU-A1", "name": "API Product", "category": "Testing",
        "price": 12.5, "cost": 6.0, "min_stock_threshold": 5,
        "supplier": "API Supplier", "current_stock": 10,
    }
    r = client.post("/api/products", json=payload)
    assert r.status_code == 200
    created = r.json()
    assert created["sku"] == "SKU-A1"

    r = client.put(f"/api/products/{created['product_id']}", json={**payload, "current_stock": 2, "name": "Edited"})
    assert r.status_code == 200
    assert r.json()["current_stock"] == 2
    assert r.json()["name"] == "Edited"

    assert client.post("/api/products", json=payload).status_code == 400
