"""CSV import for products and sales.

Design rules:
  - Parse and validate before touching the database (dry-run uses the same parser).
  - One bad row never blocks the rest: it is reported with its CSV row number.
  - Imports are transactional and a timestamped DB backup is taken first.
  - The LLM is never involved — these are deterministic, auditable writes.
"""
from __future__ import annotations

import csv
import io
import shutil
from datetime import datetime
from pathlib import Path

from src.database.connection import get_connection

try:  # config is user-owned; keep a safe fallback if this setting is renamed
    from src.config import DATABASE_PATH, DEFAULT_MIN_STOCK
except Exception:  # pragma: no cover
    DATABASE_PATH = "data/inventory.db"
    DEFAULT_MIN_STOCK = 20


PRODUCT_FIELDS = ("sku", "name", "category", "price", "cost", "min_stock_threshold", "supplier", "current_stock")
SALES_FIELDS = ("sku", "quantity", "unit_price", "sale_date", "channel")

# Accept the column names people actually export from spreadsheets.
ALIASES = {
    "products": {
        "sku": ("sku", "product_sku", "item_sku", "code", "product_code"),
        "name": ("name", "product_name", "title", "item"),
        "category": ("category", "product_category", "group"),
        "price": ("price", "unit_price", "selling_price", "sell_price"),
        "cost": ("cost", "unit_cost", "purchase_price"),
        "min_stock_threshold": ("min_stock_threshold", "minimum_stock", "min_stock", "reorder_threshold", "minimum"),
        "supplier": ("supplier", "vendor", "supplier_name"),
        "current_stock": ("current_stock", "stock", "quantity", "qty", "units_in_stock", "stock_level"),
    },
    "sales": {
        "sku": ("sku", "product_sku", "item_sku", "code", "product_code"),
        "quantity": ("quantity", "qty", "units", "units_sold"),
        "unit_price": ("unit_price", "price", "selling_price"),
        "sale_date": ("sale_date", "date", "day", "transaction_date"),
        "channel": ("channel", "sales_channel", "source"),
    },
}

REQUIRED = {"products": {"sku", "name", "category", "price"}, "sales": {"sku", "quantity", "unit_price", "sale_date"}}


def _normalise_header(value: str) -> str:
    return (value or "").strip().lower().replace(" ", "_").replace("-", "_")


def _resolve_headers(fieldnames: list[str], kind: str) -> tuple[dict[str, str], list[str]]:
    lookup = {_normalise_header(name): name for name in fieldnames if name}
    resolved: dict[str, str] = {}
    for field, options in ALIASES[kind].items():
        for option in options:
            if option in lookup:
                resolved[field] = lookup[option]
                break
    missing = sorted(REQUIRED[kind] - set(resolved))
    return resolved, missing


def _float(value: str, field: str, row_no: int, errors: list[dict], required: bool = False, default: float = 0.0) -> float | None:
    raw = (value or "").strip().replace(",", "")
    if not raw:
        if required:
            errors.append({"row": row_no, "field": field, "message": f"{field} is required."})
            return None
        return default
    try:
        number = float(raw)
    except ValueError:
        errors.append({"row": row_no, "field": field, "message": f"'{value}' is not a number."})
        return None
    if number < 0:
        errors.append({"row": row_no, "field": field, "message": f"{field} cannot be negative."})
        return None
    return number


def _int(value: str, field: str, row_no: int, errors: list[dict], required: bool = False, default: int = 0) -> int | None:
    number = _float(value, field, row_no, errors, required, float(default))
    return int(number) if number is not None else None


def parse_csv(text: str, kind: str) -> dict:
    """Parse + validate CSV text. Returns rows ready to import and row errors."""
    if kind not in ALIASES:
        raise ValueError(f"Unknown import kind: {kind}")

    cleaned = (text or "").lstrip("\ufeff").strip()
    if not cleaned:
        return {"rows": [], "errors": [{"row": 0, "field": "file", "message": "The file is empty."}], "headers": []}

    reader = csv.DictReader(io.StringIO(cleaned))
    headers = [_normalise_header(h) for h in (reader.fieldnames or [])]
    resolved, missing = _resolve_headers(reader.fieldnames or [], kind)
    if missing:
        return {
            "rows": [],
            "errors": [{"row": 0, "field": "header", "message": f"Missing required column(s): {', '.join(missing)}."}],
            "headers": headers,
        }

    rows: list[dict] = []
    errors: list[dict] = []
    seen: set[str] = set()

    for index, raw_row in enumerate(reader, start=2):  # row 1 is the header
        if not any((v or "").strip() for v in raw_row.values() if isinstance(v, str)):
            continue  # skip blank lines

        def cell(field: str) -> str:
            column = resolved.get(field)
            return (raw_row.get(column) or "").strip() if column else ""

        item: dict = {}
        if kind == "products":
            sku = cell("sku")
            name = cell("name")
            category = cell("category")
            if not sku:
                errors.append({"row": index, "field": "sku", "message": "sku is required."})
            if not name:
                errors.append({"row": index, "field": "name", "message": "name is required."})
            if not category:
                errors.append({"row": index, "field": "category", "message": "category is required."})
            duplicate = bool(sku) and sku in seen
            if duplicate:
                errors.append({"row": index, "field": "sku", "message": f"Duplicate sku '{sku}' inside this file."})
            if sku:
                seen.add(sku)

            price = _float(cell("price"), "price", index, errors, required=True)
            cost = _float(cell("cost"), "cost", index, errors, default=round((price or 0) * 0.6, 2))
            min_stock = _int(cell("min_stock_threshold"), "min_stock_threshold", index, errors, default=DEFAULT_MIN_STOCK)
            stock = _int(cell("current_stock"), "current_stock", index, errors, default=0)

            item = {
                "sku": sku,
                "name": name,
                "category": category,
                "price": price,
                "cost": cost,
                "min_stock_threshold": min_stock,
                "supplier": cell("supplier"),
                "current_stock": stock,
            }
            valid = (
                bool(sku and name and category)
                and not duplicate
                and price is not None
                and min_stock is not None
                and stock is not None
            )
        else:  # sales
            sku = cell("sku")
            if not sku:
                errors.append({"row": index, "field": "sku", "message": "sku is required."})
            quantity = _int(cell("quantity"), "quantity", index, errors, required=True)
            unit_price = _float(cell("unit_price"), "unit_price", index, errors, required=True)
            raw_date = cell("sale_date")
            try:
                date_value = datetime.strptime(raw_date, "%Y-%m-%d").date().isoformat()
            except ValueError:
                date_value = ""
                errors.append({"row": index, "field": "sale_date", "message": f"'{raw_date}' is not a date in YYYY-MM-DD format."})
            item = {
                "sku": sku,
                "quantity": quantity,
                "unit_price": unit_price,
                "sale_date": date_value,
                "channel": cell("channel") or "web",
            }
            valid = bool(sku and date_value) and quantity is not None and unit_price is not None

        if valid:
            item["_row"] = index
            rows.append(item)

    return {"rows": rows, "errors": errors, "headers": headers}


def _backup_database() -> str:
    path = Path(DATABASE_PATH)
    if not path.exists():
        return ""
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    backup_dir = path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"{path.stem}_before_import_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    return str(target)


def _existing_skus(conn) -> set[str]:
    return {row[0] for row in conn.execute("SELECT sku FROM products")}


def import_products(rows: list[dict], on_duplicate: str = "skip") -> dict:
    """Insert/update products and their inventory in one transaction."""
    backup = _backup_database() if rows else ""
    conn = get_connection(DATABASE_PATH)
    inserted = updated = skipped = 0
    try:
        conn.execute("BEGIN")
        existing = _existing_skus(conn)
        for row in rows:
            sku = row["sku"]
            if sku in existing:
                if on_duplicate == "update":
                    conn.execute(
                        """UPDATE products SET name=?, category=?, price=?, cost=?,
                           min_stock_threshold=?, supplier=? WHERE sku=?""",
                        (row["name"], row["category"], row["price"], row["cost"],
                         row["min_stock_threshold"], row["supplier"], sku),
                    )
                    product_id = conn.execute("SELECT product_id FROM products WHERE sku=?", (sku,)).fetchone()[0]
                    conn.execute(
                        "UPDATE inventory SET current_stock=?, last_updated=datetime('now') WHERE product_id=?",
                        (row["current_stock"], product_id),
                    )
                    updated += 1
                else:
                    skipped += 1
                continue

            cursor = conn.execute(
                """INSERT INTO products (sku, name, category, price, cost,
                   min_stock_threshold, supplier) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (sku, row["name"], row["category"], row["price"], row["cost"],
                 row["min_stock_threshold"], row["supplier"]),
            )
            conn.execute(
                "INSERT INTO inventory (product_id, current_stock) VALUES (?, ?)",
                (cursor.lastrowid, row["current_stock"]),
            )
            existing.add(sku)
            inserted += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"inserted": inserted, "updated": updated, "skipped": skipped, "total": len(rows), "backup": backup}


def import_sales(rows: list[dict]) -> dict:
    """Insert sales rows, resolving SKUs to product IDs."""
    backup = _backup_database() if rows else ""
    conn = get_connection(DATABASE_PATH)
    inserted = skipped = 0
    unknown: list[str] = []
    try:
        conn.execute("BEGIN")
        product_ids = {row[0]: row[1] for row in conn.execute("SELECT sku, product_id FROM products")}
        for row in rows:
            product_id = product_ids.get(row["sku"])
            if product_id is None:
                skipped += 1
                if row["sku"] not in unknown:
                    unknown.append(row["sku"])
                continue
            conn.execute(
                """INSERT INTO sales (product_id, quantity, unit_price, sale_date, channel)
                   VALUES (?, ?, ?, ?, ?)""",
                (product_id, row["quantity"], row["unit_price"], row["sale_date"], row["channel"]),
            )
            inserted += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        "inserted": inserted,
        "skipped": skipped,
        "unknown_skus": unknown,
        "total": len(rows),
        "backup": backup,
    }


def preview(kind: str, parsed: dict) -> dict:
    """Describe what a commit would do, without writing anything."""
    conn = get_connection(DATABASE_PATH)
    try:
        existing = _existing_skus(conn)
    finally:
        conn.close()
    rows = parsed["rows"]
    if kind == "products":
        new = sum(1 for row in rows if row["sku"] not in existing)
        duplicates = len(rows) - new
        return {"new": new, "existing": duplicates, "errors": len(parsed["errors"]), "valid": len(rows)}
    known = set(existing)
    new = sum(1 for row in rows if row["sku"] in known)
    return {"new": new, "existing": len(rows) - new, "errors": len(parsed["errors"]), "valid": len(rows)}


TEMPLATES = {
    "products": "sku,name,category,price,cost,min_stock_threshold,supplier,current_stock\n"
                "SKU-9001,Example Product,Electronics,49.99,30.00,20,Example Supplier,100\n",
    "sales": "sku,quantity,unit_price,sale_date,channel\n"
             "SKU-0001,3,58.63,2026-11-01,web\n",
}
