"""Chat endpoints - one agent, exact per-request model selection.

POST /api/chat           single model (defaults to the active registry model)
POST /api/chat/stream    same, streamed as SSE
POST /api/chat/compare   the same question across several models
GET  /api/chat/history   persisted conversations
GET  /api/chat/export    Excel workbook for all persisted chat records

The agent is the single source of answers: it calls the validated Python
tools and explains their real data. Provider errors surface as HTTP 502 or
per-model error cards - there is no fabricated fallback.
"""
from __future__ import annotations

import json
import queue
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response, StreamingResponse

from src.agent.graph import ask_agent, ask_agent_stream, create_inventory_agent
from src.api.schemas import (
    ChatCompareRequest,
    ChatCompareResponse,
    ChatCompareResult,
    ChatRequest,
    ChatResponse,
)
from src.services import chat_history_service
from src.services.chat_export import build_chat_xlsx
from src.services.llm_settings_service import resolve_model, settings_version

router = APIRouter(prefix="/api", tags=["chat"])

# A slow model gets a keep-alive every 10 s instead of being mistaken for a
# dead connection. The provider client still owns the real request timeout.
CHAT_HEARTBEAT_SECONDS = 10.0

_agent_lock = threading.Lock()
_agents: dict[str, Any] = {}
_agents_version = -1


def _get_agent(model_name: Optional[str] = None) -> Any:
    """One cached agent per exact model; rebuilt when Settings change."""
    global _agents_version
    resolved = resolve_model(model_name)["model"]
    version = settings_version()
    with _agent_lock:
        if version != _agents_version:
            _agents.clear()
            _agents_version = version
        if resolved not in _agents:
            _agents[resolved] = create_inventory_agent(model_name=resolved)
        return _agents[resolved]


def run_question(question: str, history: Optional[list[dict]] = None,
                 model_name: Optional[str] = None) -> dict:
    """Run one question through the real agent (tests monkeypatch this)."""
    result = ask_agent(_get_agent(model_name), question, history=history)
    cfg = resolve_model(model_name)
    result.setdefault("model", cfg["model"])
    result.setdefault("provider", cfg["provider"])
    return result


def run_question_stream(question: str, history: Optional[list[dict]] = None,
                        model_name: Optional[str] = None):
    """Stream one question through the real agent (tests monkeypatch this)."""
    yield from ask_agent_stream(_get_agent(model_name), question, history=history)


def _call_question(question: str, history: list[dict], model_name: Optional[str]) -> dict:
    if model_name:
        return run_question(question, history, model_name)
    return run_question(question, history)


def _call_stream(question: str, history: list[dict], model_name: Optional[str]):
    if model_name:
        yield from run_question_stream(question, history, model_name)
    else:
        yield from run_question_stream(question, history)


def _sse(event: dict) -> str:
    """One Server-Sent Event frame."""
    return f"data: {json.dumps(event, default=str)}\n\n"


def _persist_user(conversation_id: Optional[str], request_id: str, question: str) -> str:
    if not conversation_id:
        return ""
    try:
        chat_history_service.record_user_message(conversation_id, request_id, question)
        return ""
    except Exception as exc:  # persistence must not destroy a valid answer
        return str(exc)


def _persist_assistant(
    conversation_id: Optional[str],
    request_id: str,
    model: str,
    provider: str,
    answer: str,
    *,
    status: str,
    latency_ms: float,
    steps: int = 0,
    tools: Optional[list] = None,
    charts: Optional[list] = None,
    usage: Optional[dict] = None,
    error: str = "",
) -> tuple[bool, str]:
    if not conversation_id:
        return False, ""
    try:
        chat_history_service.record_assistant_message(
            conversation_id,
            request_id,
            model,
            provider,
            answer,
            status=status,
            latency_ms=latency_ms,
            steps=steps,
            tools=tools,
            charts=charts,
            usage=usage,
            error=error,
        )
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _reject_duplicate(conversation_id: Optional[str], request_id: Optional[str],
                      model: Optional[str] = None) -> None:
    if not conversation_id or not request_id:
        return
    exists = (
        chat_history_service.request_model_exists(conversation_id, request_id, model)
        if model
        else chat_history_service.request_exists(conversation_id, request_id)
    )
    if exists:
        raise HTTPException(status_code=409, detail="Duplicate request_id for this conversation/model.")


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    started = time.perf_counter()
    resolved = resolve_model(payload.model)
    request_id = payload.request_id or uuid.uuid4().hex
    _reject_duplicate(payload.conversation_id, payload.request_id, resolved["model"])
    persistence_error = _persist_user(payload.conversation_id, request_id, payload.message)
    history = [{"role": turn.role, "text": turn.text} for turn in payload.history]

    try:
        result = _call_question(payload.message, history, payload.model)
    except Exception as exc:  # network/provider/agent errors -> honest 502
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        detail = f"Agent error: {exc}"
        lowered = str(exc).lower()
        if any(key in lowered for key in ("connection", "connect", "refused", "unreachable", "timeout")):
            detail += (
                f" Provider '{resolved['provider']}' at {resolved['base_url']} is unreachable."
                " Start Ollama or check the provider URL/key."
            )
        _persist_assistant(
            payload.conversation_id, request_id, resolved["model"], resolved["provider"],
            "", status="error", latency_ms=latency_ms, error=detail,
        )
        raise HTTPException(status_code=502, detail=detail) from exc

    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    model = result.get("model") or resolved["model"]
    provider = result.get("provider") or resolved["provider"]
    persisted, save_error = _persist_assistant(
        payload.conversation_id,
        request_id,
        model,
        provider,
        result.get("answer", ""),
        status="success",
        latency_ms=latency_ms,
        steps=int(result.get("steps") or 0),
        tools=result.get("tools") or [],
        charts=result.get("charts") or [],
        usage=result.get("usage") or {},
    )
    return ChatResponse(
        answer=result.get("answer", ""),
        tools=result.get("tools", []),
        charts=result.get("charts", []),
        steps=result.get("steps", 0),
        latency_ms=latency_ms,
        model=model,
        provider=provider,
        usage=result.get("usage") or {},
        conversation_id=payload.conversation_id,
        request_id=request_id,
        persisted=persisted,
        persistence_error=persistence_error or save_error,
    )


@router.post("/chat/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    """Same agent, streamed as Server-Sent Events.

    Frames: tool_call -> tool_result -> ... -> result (or error).
    The final `result` frame carries the same payload as POST /api/chat.
    """
    history = [{"role": turn.role, "text": turn.text} for turn in payload.history]
    resolved = resolve_model(payload.model)
    request_id = payload.request_id or uuid.uuid4().hex
    _reject_duplicate(payload.conversation_id, payload.request_id, resolved["model"])
    persistence_error = _persist_user(payload.conversation_id, request_id, payload.message)

    def generate():
        started = time.perf_counter()
        final: Optional[dict] = None
        error_text = ""
        events: queue.Queue = queue.Queue()
        stop_event = threading.Event()

        def worker() -> None:
            try:
                for item in _call_stream(payload.message, history, payload.model):
                    if stop_event.is_set():
                        break
                    events.put(("event", item))
            except Exception as exc:  # provider/network/agent failure
                events.put(("error", str(exc)))
            finally:
                events.put(("done", None))

        threading.Thread(target=worker, daemon=True, name=f"chat-stream-{request_id}").start()
        try:
            while True:
                try:
                    kind, item = events.get(timeout=CHAT_HEARTBEAT_SECONDS)
                except queue.Empty:
                    if stop_event.is_set():
                        break
                    # SSE comment: proves the connection is alive without
                    # inventing a progress percentage or execution stage.
                    yield ": heartbeat\n\n"
                    continue
                if kind == "error":
                    error_text = f"Agent error: {item}"
                    yield _sse({"event": "error", "detail": error_text})
                    continue
                if kind == "done":
                    break
                event = item
                if event.get("event") == "result":
                    event["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
                    event["model"] = event.get("model") or resolved["model"]
                    event["provider"] = event.get("provider") or resolved["provider"]
                    event["conversation_id"] = payload.conversation_id
                    event["request_id"] = request_id
                    final = event
                elif event.get("event") == "error":
                    error_text = event.get("detail", "")
                yield _sse(event)
        finally:
            stop_event.set()
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            if final:
                _persist_assistant(
                    payload.conversation_id, request_id, final.get("model", resolved["model"]),
                    final.get("provider", resolved["provider"]), final.get("answer", ""),
                    status="success", latency_ms=latency_ms,
                    steps=int(final.get("steps") or 0),
                    tools=final.get("tools") or [], charts=final.get("charts") or [],
                    usage=final.get("usage") or {},
                )
            elif error_text:
                _persist_assistant(
                    payload.conversation_id, request_id, resolved["model"], resolved["provider"],
                    "", status="error", latency_ms=latency_ms, error=error_text,
                )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/compare", response_model=ChatCompareResponse)
def chat_compare(payload: ChatCompareRequest) -> ChatCompareResponse:
    """Run the exact same question against several models.

    Sequential is the default for laptop/local models. Parallel is supported
    for providers that can handle it; each response is saved independently.
    """
    request_id = payload.request_id or uuid.uuid4().hex
    _reject_duplicate(payload.conversation_id, payload.request_id)
    _persist_user(payload.conversation_id, request_id, payload.message)
    history = [{"role": turn.role, "text": turn.text} for turn in payload.history]
    models = list(dict.fromkeys(m.strip() for m in payload.models if m and m.strip()))

    def run_one(model: str) -> ChatCompareResult:
        started = time.perf_counter()
        cfg = resolve_model(model)
        try:
            result = _call_question(payload.message, history, model)
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            actual_model = result.get("model") or cfg["model"]
            provider = result.get("provider") or cfg["provider"]
            persisted, _ = _persist_assistant(
                payload.conversation_id, request_id, actual_model, provider,
                result.get("answer", ""), status="success", latency_ms=latency_ms,
                steps=int(result.get("steps") or 0), tools=result.get("tools") or [],
                charts=result.get("charts") or [], usage=result.get("usage") or {},
            )
            return ChatCompareResult(
                model=actual_model,
                provider=provider,
                status="success",
                answer=result.get("answer", ""),
                tools=result.get("tools", []),
                charts=result.get("charts", []),
                steps=result.get("steps", 0),
                latency_ms=latency_ms,
                usage=result.get("usage") or {},
                persisted=persisted,
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            detail = str(exc)
            lowered = detail.lower()
            if any(key in lowered for key in ("connection", "connect", "refused", "unreachable", "timeout")):
                detail += (
                    f" Provider '{cfg['provider']}' at {cfg['base_url']} is unreachable."
                    " Start Ollama or check the provider URL/key."
                )
            _persist_assistant(
                payload.conversation_id, request_id, cfg["model"], cfg["provider"],
                "", status="error", latency_ms=latency_ms, error=detail,
            )
            return ChatCompareResult(
                model=cfg["model"],
                provider=cfg["provider"],
                status="error",
                latency_ms=latency_ms,
                error=detail,
            )

    if payload.execution == "parallel":
        with ThreadPoolExecutor(max_workers=min(len(models), 4)) as pool:
            results = list(pool.map(run_one, models))
    else:
        results = [run_one(model) for model in models]

    return ChatCompareResponse(
        question=payload.message,
        execution=payload.execution,
        conversation_id=payload.conversation_id,
        request_id=request_id,
        results=results,
    )


@router.get("/chat/history")
def chat_history(limit: int = Query(default=50, ge=1, le=200), full: bool = False) -> dict:
    conversations = chat_history_service.list_conversations(limit=limit)
    if full:
        loaded = [chat_history_service.get_conversation(c["conversation_id"]) for c in conversations]
        return {"conversations": [c for c in loaded if c]}
    return {"conversations": conversations}


@router.get("/chat/history/{conversation_id}")
def chat_conversation(conversation_id: str) -> dict:
    conversation = chat_history_service.get_conversation(conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.delete("/chat/history/{conversation_id}")
def delete_chat_conversation(conversation_id: str) -> dict:
    if not chat_history_service.delete_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True, "conversation_id": conversation_id}


def _chat_export_response(conversation_id: Optional[str]) -> Response:
    rows = chat_history_service.export_rows(conversation_id)
    if not rows:
        raise HTTPException(status_code=404, detail="No persisted chat responses to export yet.")
    filename = f"InventraAI_chat_{conversation_id or 'all'}.xlsx"
    try:
        payload = build_chat_xlsx(rows, conversation_id=conversation_id, file_name=filename)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Chat Excel export failed: {exc}") from exc
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/chat/export")
def chat_export_all() -> Response:
    return _chat_export_response(None)


@router.get("/chat/export/{conversation_id}")
def chat_export_conversation(conversation_id: str) -> Response:
    return _chat_export_response(conversation_id)
