"""Offline unit tests for the CSV import service (no network, temp database)."""
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.services import import_service

SCHEMA = Path(__file__).resolve().parents[1] / "src" / "database" / "schema.sql"

PRODUCTS_CSV = """sku,name,category,price,cost,min_stock_threshold,supplier,current_stock
SKU-T001,Test Widget,Electronics,19.99,10.00,5,Acme,12
SKU-T002,Second Widget,Clothing,29.50,15.00,3,Acme,0
"""

SALES_CSV = """sku,quantity,unit_price,sale_date,channel
SKU-T001,2,19.99,2026-11-01,web
SKU-T001,1,19.99,2026-11-02,store
SKU-MISSING,4,5.00,2026-11-02,web
"""


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    db_path = tmp_path / "test_inventory.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    conn.commit()
    conn.close()
    monkeypatch.setattr(import_service, "DATABASE_PATH", str(db_path))
    return db_path


# ---------- parsing / validation ----------

def test_parse_products_accepts_aliases_and_defaults():
    csv_text = "Code,Product Name,Group,Selling Price,Stock\nSKU-A1,Alpha,Toys,10.5,7\n"
    parsed = import_service.parse_csv(csv_text, "products")
    assert parsed["errors"] == []
    row = parsed["rows"][0]
    assert row["sku"] == "SKU-A1"
    assert row["name"] == "Alpha"
    assert row["category"] == "Toys"
    assert row["price"] == 10.5
    assert row["current_stock"] == 7
    assert row["cost"] == pytest.approx(6.3)  # defaulted to 60% of price


def test_parse_products_reports_missing_header():
    parsed = import_service.parse_csv("name,category\nThing,Toys\n", "products")
    assert parsed["rows"] == []
    assert parsed["errors"][0]["field"] == "header"
    assert "sku" in parsed["errors"][0]["message"]


def test_parse_products_reports_bad_values_with_row_numbers():
    csv_text = "sku,name,category,price\nSKU-X,Thing,Toys,not-a-number\nSKU-Y,Thing,Toys,5\n"
    parsed = import_service.parse_csv(csv_text, "products")
    assert len(parsed["rows"]) == 1  # only the second row is valid
    assert parsed["rows"][0]["sku"] == "SKU-Y"
    assert [(e["row"], e["field"]) for e in parsed["errors"]] == [(2, "price")]


def test_parse_products_flags_duplicate_sku_inside_file():
    csv_text = "sku,name,category,price\nSKU-X,Thing,Toys,5\nSKU-X,Other,Toys,6\n"
    parsed = import_service.parse_csv(csv_text, "products")
    assert len(parsed["rows"]) == 1
    assert any(e["field"] == "sku" and "Duplicate" in e["message"] for e in parsed["errors"])


def test_parse_sales_rejects_bad_date():
    parsed = import_service.parse_csv(
        "sku,quantity,unit_price,sale_date\nSKU-A,2,5.0,01/11/2026\n", "sales"
    )
    assert parsed["rows"] == []
    assert parsed["errors"][0]["field"] == "sale_date"


def test_parse_empty_file():
    parsed = import_service.parse_csv("   ", "products")
    assert parsed["errors"][0]["field"] == "file"


# ---------- importing ----------

def test_import_products_inserts_inventory_and_skips_duplicates(temp_db):
    parsed = import_service.parse_csv(PRODUCTS_CSV, "products")
    first = import_service.import_products(parsed["rows"])
    assert first["inserted"] == 2
    assert first["skipped"] == 0
    assert Path(first["backup"]).exists()

    second = import_service.import_products(parsed["rows"], on_duplicate="skip")
    assert second["inserted"] == 0
    assert second["skipped"] == 2

    conn = sqlite3.connect(temp_db)
    stock = dict(conn.execute("SELECT sku, current_stock FROM products JOIN inventory USING(product_id)"))
    conn.close()
    assert stock == {"SKU-T001": 12, "SKU-T002": 0}


def test_import_products_update_mode_changes_fields(temp_db):
    parsed = import_service.parse_csv(PRODUCTS_CSV, "products")
    import_service.import_products(parsed["rows"])

    updated_csv = PRODUCTS_CSV.replace("Test Widget", "Renamed Widget").replace(",12", ",99")
    result = import_service.import_products(
        import_service.parse_csv(updated_csv, "products")["rows"], on_duplicate="update"
    )
    assert result["updated"] == 2

    conn = sqlite3.connect(temp_db)
    name, stock = conn.execute(
        "SELECT p.name, i.current_stock FROM products p JOIN inventory i USING(product_id) WHERE p.sku='SKU-T001'"
    ).fetchone()
    conn.close()
    assert name == "Renamed Widget"
    assert stock == 99


def test_import_sales_resolves_sku_and_skips_unknown(temp_db):
    import_service.import_products(import_service.parse_csv(PRODUCTS_CSV, "products")["rows"])
    result = import_service.import_sales(import_service.parse_csv(SALES_CSV, "sales")["rows"])
    assert result["inserted"] == 2
    assert result["skipped"] == 1
    assert result["unknown_skus"] == ["SKU-MISSING"]


def test_preview_counts_new_vs_existing(temp_db):
    parsed = import_service.parse_csv(PRODUCTS_CSV, "products")
    before = import_service.preview("products", parsed)
    assert before["new"] == 2 and before["existing"] == 0
    import_service.import_products(parsed["rows"])
    after = import_service.preview("products", parsed)
    assert after["new"] == 0 and after["existing"] == 2
