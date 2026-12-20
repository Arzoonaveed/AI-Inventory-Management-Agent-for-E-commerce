"""DB-backed LLM provider + model settings (Settings page).

The database is the source of truth once it has entries; `.env` stays the
fallback so a fresh checkout works without setup. API keys are stored in the
local SQLite file and are **never** returned unmasked by the API or written
to logs/evidence files.

Resolution order for a model:
  1. llm_models / llm_providers rows (by exact model name, or the default)
  2. LLM_MODEL / LLM_BASE_URL / LLM_API_KEY from .env
"""
from __future__ import annotations

import sqlite3
from typing import Optional

from src.config import LLM_API_KEY, LLM_BASE_URL, LLM_BENCHMARK_MODELS, LLM_MODEL, LLM_PROVIDER
from src.database.connection import get_connection
from src.database.schema import ensure_schema

_version = 0


def settings_version() -> int:
    """Increments on every settings mutation (chat uses it to drop cached agents)."""
    return _version


def _bump_version() -> None:
    global _version
    _version += 1


def _mask(key: str) -> str:
    key = key or ""
    if not key:
        return ""
    if len(key) <= 8:
        return "••••"
    return f"{key[:4]}…{key[-4:]}"


def is_local_url(base_url: str) -> bool:
    """True when the endpoint runs on this machine (local Ollama).

    Local endpoints may run keyless and get `ollama stop` after a benchmark
    model finishes; remote/cloud endpoints never do.
    """
    url = (base_url or "").lower()
    return "localhost" in url or "127.0.0.1" in url or url.startswith("http://0.0.0.0")


def _db():
    ensure_schema()
    return get_connection()


# ------------------------------------------------------------- read side ---
def list_providers() -> list[dict]:
    """Providers with their models. API keys are masked, never returned raw."""
    conn = _db()
    try:
        providers = [dict(r) for r in conn.execute(
            "SELECT * FROM llm_providers ORDER BY provider_id;").fetchall()]
        models = [dict(r) for r in conn.execute(
            "SELECT * FROM llm_models ORDER BY model_id;").fetchall()]
    finally:
        conn.close()
    for p in providers:
        raw = p.pop("api_key", "") or ""
        p["has_api_key"] = bool(raw)
        p["api_key_masked"] = _mask(raw)
        p["is_local"] = is_local_url(p.get("base_url", ""))
        p["models"] = [_model_dict(m, p["name"]) for m in models if m["provider_id"] == p["provider_id"]]
    return providers


def list_models() -> list[dict]:
    conn = _db()
    try:
        rows = conn.execute(
            """SELECT m.*, p.name AS provider_name
               FROM llm_models m JOIN llm_providers p USING(provider_id)
               ORDER BY m.model_id;""").fetchall()
    finally:
        conn.close()
    return [_model_dict(dict(r)) for r in rows]


def _model_dict(m: dict, provider_name: Optional[str] = None) -> dict:
    return {
        "model_id": m["model_id"],
        "provider_id": m["provider_id"],
        "provider_name": provider_name or m.get("provider_name") or "",
        "model_name": m["model_name"],
        "label": m.get("label") or "",
        "is_default": bool(m.get("is_default")),
        "enabled": bool(m.get("enabled", 1)),
        "created_at": m.get("created_at") or "",
    }


def get_env_fallback() -> dict:
    """Non-secret .env snapshot shown in the UI."""
    return {
        "provider": LLM_PROVIDER,
        "model": LLM_MODEL,
        "base_url": LLM_BASE_URL,
        "has_api_key": bool(LLM_API_KEY),
        "benchmark_models": list(LLM_BENCHMARK_MODELS),
    }


def resolve_model(model_name: Optional[str] = None) -> dict:
    """Credentials + endpoint for a model: DB rows first, then .env."""
    conn = _db()
    try:
        if model_name:
            row = conn.execute(
                """SELECT m.model_name, m.is_default, p.name AS provider,
                          p.base_url, p.api_key
                   FROM llm_models m JOIN llm_providers p USING(provider_id)
                   WHERE m.model_name = ? AND m.enabled = 1
                   ORDER BY m.model_id DESC LIMIT 1;""", (model_name.strip(),)).fetchone()
        else:
            row = conn.execute(
                """SELECT m.model_name, m.is_default, p.name AS provider,
                          p.base_url, p.api_key
                   FROM llm_models m JOIN llm_providers p USING(provider_id)
                   WHERE m.is_default = 1 AND m.enabled = 1
                   ORDER BY m.model_id DESC LIMIT 1;""").fetchone()
    finally:
        conn.close()
    if row:
        return {
            "model": row["model_name"],
            "base_url": row["base_url"],
            "api_key": row["api_key"] or "",
            "provider": row["provider"],
            "source": "database",
        }
    return {
        "model": (model_name or LLM_MODEL).strip(),
        "base_url": LLM_BASE_URL,
        "api_key": LLM_API_KEY,
        "provider": LLM_PROVIDER,
        "source": "env",
    }


def list_model_names() -> list[str]:
    """Model names for the benchmark picker: DB models if any, else .env."""
    conn = _db()
    try:
        names = [r["model_name"] for r in conn.execute(
            "SELECT model_name FROM llm_models WHERE enabled = 1 ORDER BY model_id;").fetchall()]
    finally:
        conn.close()
    return names or list(LLM_BENCHMARK_MODELS)


# ------------------------------------------------------------ write side ---
def save_provider(name: str, base_url: str, api_key: Optional[str] = None,
                  provider_id: Optional[int] = None) -> dict:
    name = (name or "").strip()
    base_url = (base_url or "").strip().rstrip("/")
    if not name or not base_url:
        raise ValueError("Provider name and base URL are required.")
    if not base_url.startswith(("http://", "https://")):
        raise ValueError("Base URL must start with http:// or https://")
    conn = _db()
    try:
        if provider_id:
            existing = conn.execute(
                "SELECT api_key FROM llm_providers WHERE provider_id = ?;", (provider_id,)).fetchone()
            if not existing:
                raise ValueError(f"Provider {provider_id} not found.")
            # Blank key = keep the stored one (the UI only ever sees the mask).
            key = api_key if api_key else existing["api_key"]
            conn.execute(
                "UPDATE llm_providers SET name = ?, base_url = ?, api_key = ? WHERE provider_id = ?;",
                (name, base_url, key, provider_id))
        else:
            cur = conn.execute(
                "INSERT INTO llm_providers (name, base_url, api_key) VALUES (?, ?, ?);",
                (name, base_url, api_key or ""))
            provider_id = int(cur.lastrowid)
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"Provider name '{name}' already exists.") from exc
    finally:
        conn.close()
    _bump_version()
    return {"provider_id": provider_id, "name": name, "base_url": base_url}


def delete_provider(provider_id: int) -> bool:
    conn = _db()
    try:
        cur = conn.execute("DELETE FROM llm_providers WHERE provider_id = ?;", (provider_id,))
        conn.commit()
        deleted = cur.rowcount > 0
    finally:
        conn.close()
    if deleted:
        _promote_default()
        _bump_version()
    return deleted


def add_model(provider_id: int, model_name: str, label: str = "",
              is_default: bool = False) -> dict:
    model_name = (model_name or "").strip()
    if not model_name:
        raise ValueError("Model name is required.")
    conn = _db()
    try:
        provider = conn.execute(
            "SELECT name FROM llm_providers WHERE provider_id = ?;", (provider_id,)).fetchone()
        if not provider:
            raise ValueError(f"Provider {provider_id} not found.")
        has_any = conn.execute("SELECT COUNT(*) AS n FROM llm_models;").fetchone()["n"] > 0
        try:
            cur = conn.execute(
                "INSERT INTO llm_models (provider_id, model_name, label, is_default) VALUES (?, ?, ?, 0);",
                (provider_id, model_name, label or ""))
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Model '{model_name}' already exists.") from exc
        model_id = int(cur.lastrowid)
        conn.commit()
    finally:
        conn.close()
    if is_default or not has_any:
        set_default_model(model_id)
    _bump_version()
    return {"model_id": model_id, "provider_id": provider_id,
            "provider_name": provider["name"], "model_name": model_name}


def delete_model(model_id: int) -> bool:
    conn = _db()
    try:
        cur = conn.execute("DELETE FROM llm_models WHERE model_id = ?;", (model_id,))
        conn.commit()
        deleted = cur.rowcount > 0
    finally:
        conn.close()
    if deleted:
        _promote_default()
        _bump_version()
    return deleted


def set_default_model(model_id: int) -> dict:
    conn = _db()
    try:
        row = conn.execute("SELECT model_name FROM llm_models WHERE model_id = ?;", (model_id,)).fetchone()
        if not row:
            raise ValueError(f"Model {model_id} not found.")
        conn.execute("UPDATE llm_models SET is_default = CASE WHEN model_id = ? THEN 1 ELSE 0 END;", (model_id,))
        conn.commit()
    finally:
        conn.close()
    _bump_version()
    return {"model_id": model_id, "model_name": row["model_name"], "is_default": True}


def _promote_default() -> None:
    """Keep exactly one default when the previous one was deleted."""
    conn = _db()
    try:
        has_default = conn.execute(
            "SELECT 1 FROM llm_models WHERE is_default = 1 LIMIT 1;").fetchone()
        if has_default:
            return
        nxt = conn.execute(
            "SELECT model_id FROM llm_models WHERE enabled = 1 ORDER BY model_id LIMIT 1;").fetchone()
        if nxt:
            conn.execute("UPDATE llm_models SET is_default = 1 WHERE model_id = ?;", (nxt["model_id"],))
            conn.commit()
    finally:
        conn.close()


__all__ = [
    "settings_version", "is_local_url", "list_providers", "list_models", "get_env_fallback",
    "resolve_model", "list_model_names", "save_provider", "delete_provider",
    "add_model", "delete_model", "set_default_model",
]
