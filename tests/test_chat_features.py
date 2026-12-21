"""Chat model selection, comparison, persistence and Excel export (offline)."""
import os
import sys
from io import BytesIO

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl
import pytest
from fastapi.testclient import TestClient

import src.database.connection as connection
from src.api import main as api_main
from src.api.routes import chat as chat_routes
from src.services import chat_history_service, model_registry

client = TestClient(api_main.app)


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    path = str(tmp_path / "chat.db")
    monkeypatch.setattr(connection, "DATABASE_PATH", path)
    return path


def test_parameter_size_parsing_and_eligibility():
    assert model_registry.parse_parameter_size("3.2B") == 3.2
    assert model_registry.parse_parameter_size("600M") == 0.6
    assert model_registry.parse_parameter_size("3200000000") == 3.2
    assert model_registry.parse_parameter_size("unknown") is None
    assert model_registry.academic_eligibility(4.0) == "eligible"
    assert model_registry.academic_eligibility(120.0) == "ineligible"
    assert model_registry.academic_eligibility(None) == "unverified"


def test_verify_model_uses_provider_metadata(monkeypatch):
    monkeypatch.setattr(model_registry, "resolve_model", lambda name=None: {
        "model": "qwen3:4b", "provider": "Local Ollama",
        "base_url": "http://localhost:11434/v1", "api_key": "", "source": "env",
    })
    monkeypatch.setattr(model_registry, "_installed_model_names", lambda base, key: ["qwen3:4b", "llama3.2:3b"])
    monkeypatch.setattr(model_registry, "_parameter_metadata", lambda base, key, model: {
        "parameter_count_billions": 4.0,
        "parameter_size_text": "4.0B",
        "parameter_size_source": "ollama /api/show",
        "parameter_size_verified": True,
    })
    result = model_registry.verify_model("qwen3:4b")
    assert result["reachable"] is True
    assert result["available"] is True
    assert result["parameter_count_billions"] == 4.0
    assert result["academic_eligibility"] == "eligible"
    assert "api_key" not in result


def test_chat_uses_exact_selected_model(monkeypatch):
    captured = {}

    def fake(question, history, model=None):
        captured["model"] = model
        return {"answer": f"answer from {model}", "tools": ["inventory_summary"], "charts": [],
                "steps": 2, "model": model, "provider": "Test", "usage": {"total_tokens": 9}}

    monkeypatch.setattr(chat_routes, "run_question", fake)
    r = client.post("/api/chat", json={"message": "hello", "model": "qwen3:4b"})
    assert r.status_code == 200
    body = r.json()
    assert captured["model"] == "qwen3:4b"
    assert body["model"] == "qwen3:4b"
    assert body["answer"] == "answer from qwen3:4b"


def test_compare_models_keeps_successes_when_one_fails(monkeypatch):
    def fake(question, history, model=None):
        if model == "bad-model":
            raise RuntimeError("provider unavailable")
        return {"answer": f"ok {model}", "tools": ["inventory_summary"], "charts": [],
                "steps": 1, "model": model, "provider": "Test", "usage": {}}

    monkeypatch.setattr(chat_routes, "run_question", fake)
    r = client.post("/api/chat/compare", json={
        "message": "compare this",
        "models": ["m1", "bad-model"],
        "execution": "sequential",
    })
    assert r.status_code == 200
    results = r.json()["results"]
    assert [x["status"] for x in results] == ["success", "error"]
    assert results[0]["answer"] == "ok m1"
    assert "provider unavailable" in results[1]["error"]


def test_compare_models_parallel(monkeypatch):
    monkeypatch.setattr(chat_routes, "run_question", lambda q, h, model=None: {
        "answer": f"ok {model}", "tools": [], "charts": [], "steps": 1,
        "model": model, "provider": "Test", "usage": {},
    })
    r = client.post("/api/chat/compare", json={
        "message": "parallel", "models": ["m1", "m2"], "execution": "parallel",
    })
    assert r.status_code == 200
    assert {x["model"] for x in r.json()["results"]} == {"m1", "m2"}


def test_chat_stream_heartbeat_while_model_is_slow(monkeypatch):
    import time

    monkeypatch.setattr(chat_routes, "CHAT_HEARTBEAT_SECONDS", 0.05)

    def slow_stream(question, history):
        time.sleep(0.16)
        yield {"event": "result", "answer": "slow answer", "tools": [], "charts": [], "steps": 1}

    monkeypatch.setattr(chat_routes, "run_question_stream", slow_stream)
    response = client.post("/api/chat/stream", json={"message": "slow question"})
    assert response.status_code == 200
    assert ": heartbeat" in response.text
    assert '"answer": "slow answer"' in response.text


def test_chat_persistence_history_and_excel_export(temp_db, monkeypatch):
    monkeypatch.setattr(chat_routes, "run_question", lambda q, h, model=None: {
        "answer": "Stock is healthy.", "tools": ["inventory_summary"], "charts": [],
        "steps": 2, "model": model or "m1", "provider": "Test",
        "usage": {"input_tokens": 20, "output_tokens": 5, "total_tokens": 25},
    })
    payload = {
        "message": "How is stock?",
        "model": "m1",
        "conversation_id": "conv-test",
        "request_id": "req-1",
    }
    r = client.post("/api/chat", json=payload)
    assert r.status_code == 200
    assert r.json()["persisted"] is True

    # Idempotency: the same question id cannot be submitted twice.
    assert client.post("/api/chat", json=payload).status_code == 409

    history = client.get("/api/chat/history").json()["conversations"]
    assert history[0]["conversation_id"] == "conv-test"
    conversation = client.get("/api/chat/history/conv-test").json()
    assert [m["role"] for m in conversation["messages"]] == ["user", "assistant"]
    assert conversation["messages"][1]["model"] == "m1"
    assert conversation["messages"][1]["tokens_total"] == 25

    export = client.get("/api/chat/export/conv-test")
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("application/vnd.openxmlformats")
    wb = openpyxl.load_workbook(BytesIO(export.content))
    assert wb.sheetnames == [
        "Executive Summary", "Questions and Responses", "Model Comparison",
        "Latency Analysis", "Tool Usage", "Token Usage",
        "Errors and Failed Requests", "Experiment Metadata",
    ]
    chart_sheets = [ws.title for ws in wb.worksheets if ws._charts]
    assert {"Executive Summary", "Model Comparison", "Latency Analysis",
            "Tool Usage", "Token Usage"} <= set(chart_sheets)

    assert client.delete("/api/chat/history/conv-test").status_code == 200
    assert client.get("/api/chat/history/conv-test").status_code == 404


def test_export_rows_sql_filters_one_conversation(temp_db):
    chat_history_service.record_user_message("c1", "r1", "question one")
    chat_history_service.record_assistant_message("c1", "r1", "m1", "P", "answer one")
    chat_history_service.record_user_message("c2", "r2", "question two")
    chat_history_service.record_assistant_message("c2", "r2", "m2", "P", "answer two")
    rows = chat_history_service.export_rows("c1")
    assert len(rows) == 1
    assert rows[0]["question"] == "question one"
    assert rows[0]["content"] == "answer one"
