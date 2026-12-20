"""Offline tests for DB-backed LLM settings (no network)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

import src.database.connection as connection
from src.services import llm_settings_service as settings


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    """Point the connection layer at an isolated SQLite file."""
    monkeypatch.setattr(connection, "DATABASE_PATH", str(tmp_path / "settings.db"))
    return str(tmp_path / "settings.db")


def test_add_provider_and_model(temp_db):
    p = settings.save_provider("Ollama Cloud", "https://ollama.com/v1/", "sk-test-123456789")
    providers = settings.list_providers()
    assert len(providers) == 1
    assert providers[0]["base_url"] == "https://ollama.com/v1"  # trailing slash stripped
    assert providers[0]["has_api_key"] is True
    assert "sk-test-123456789" not in str(providers)  # never exposed raw
    assert providers[0]["api_key_masked"].startswith("sk-t")

    settings.add_model(p["provider_id"], "gemma4:31b")
    resolved = settings.resolve_model()
    assert resolved["source"] == "database"
    assert resolved["model"] == "gemma4:31b"  # first model becomes default
    assert resolved["base_url"] == "https://ollama.com/v1"
    assert resolved["api_key"] == "sk-test-123456789"


def test_default_model_switching_and_promotion(temp_db):
    p = settings.save_provider("P", "http://localhost:11434/v1", "")
    m1 = settings.add_model(p["provider_id"], "m1")
    settings.add_model(p["provider_id"], "m2", is_default=True)
    assert settings.resolve_model()["model"] == "m2"
    settings.set_default_model(m1["model_id"])
    assert settings.resolve_model()["model"] == "m1"
    # deleting the default promotes the remaining model
    settings.delete_model(m1["model_id"])
    assert settings.resolve_model()["model"] == "m2"


def test_delete_provider_cascades_models(temp_db):
    p = settings.save_provider("P", "http://localhost:11434/v1")
    settings.add_model(p["provider_id"], "m1")
    assert settings.delete_provider(p["provider_id"]) is True
    assert settings.list_models() == []
    assert settings.list_providers() == []


def test_duplicates_rejected(temp_db):
    p = settings.save_provider("P", "http://localhost:11434/v1")
    with pytest.raises(ValueError):
        settings.save_provider("P", "https://other.example/v1")
    settings.add_model(p["provider_id"], "m1")
    with pytest.raises(ValueError):
        settings.add_model(p["provider_id"], "m1")


def test_validation(temp_db):
    with pytest.raises(ValueError):
        settings.save_provider("", "http://x")
    with pytest.raises(ValueError):
        settings.save_provider("P", "not-a-url")
    settings.save_provider("P", "http://localhost:11434/v1")
    with pytest.raises(ValueError):
        settings.add_model(999, "m1")


def test_env_fallback_when_db_empty(temp_db):
    resolved = settings.resolve_model()
    assert resolved["source"] == "env"
    assert settings.list_model_names()  # falls back to .env benchmark models


def test_is_local_url_detection():
    from src.services.llm_settings_service import is_local_url

    assert is_local_url("http://localhost:11434/v1") is True
    assert is_local_url("http://127.0.0.1:8000/v1") is True
    assert is_local_url("https://ollama.com/v1") is False


def test_provider_payload_marks_local_vs_cloud(temp_db):
    settings.save_provider("Local Ollama", "http://localhost:11434/v1", "")
    settings.save_provider("Cloud", "https://ollama.com/v1", "sk-x-123456789")
    providers = {p["name"]: p for p in settings.list_providers()}
    assert providers["Local Ollama"]["is_local"] is True
    assert providers["Cloud"]["is_local"] is False
