"""POST /api/chat - run questions through the LangGraph inventory agent.

The agent is the single source of answers: it calls the validated Python
tools and explains their real data. Provider errors surface as HTTP 502 -
there is no fabricated fallback.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from src.agent.graph import ask_agent, ask_agent_stream, create_inventory_agent
from src.api.schemas import ChatRequest, ChatResponse
from src.config import LLM_MODEL
from src.services.llm_settings_service import settings_version

router = APIRouter(prefix="/api", tags=["chat"])

_agent_lock = threading.Lock()
_agent: Any = None
_agent_version = -1


def _get_agent() -> Any:
    """Lazily create the shared agent; rebuilt when Settings change."""
    global _agent, _agent_version
    version = settings_version()
    if _agent is None or _agent_version != version:
        _agent = create_inventory_agent()
        _agent_version = version
    return _agent


def run_question(question: str, history: list[dict] | None = None) -> dict:
    """Run one question through the real agent (tests monkeypatch this)."""
    with _agent_lock:
        return ask_agent(_get_agent(), question, history=history)


def run_question_stream(question: str, history: list[dict] | None = None):
    """Stream one question through the real agent (tests monkeypatch this)."""
    with _agent_lock:
        yield from ask_agent_stream(_get_agent(), question, history=history)


def _sse(event: dict) -> str:
    """One Server-Sent Event frame."""
    return f"data: {json.dumps(event, default=str)}\n\n"


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    started = time.perf_counter()
    history = [{"role": turn.role, "text": turn.text} for turn in payload.history]
    try:
        result = run_question(payload.message, history)
    except Exception as exc:  # network/provider/agent errors -> honest 502
        raise HTTPException(status_code=502, detail=f"Agent error: {exc}") from exc

    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    return ChatResponse(
        answer=result.get("answer", ""),
        tools=result.get("tools", []),
        charts=result.get("charts", []),
        steps=result.get("steps", 0),
        latency_ms=latency_ms,
        model=LLM_MODEL,
    )


@router.post("/chat/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    """Same agent, streamed as Server-Sent Events.

    Frames: tool_call -> tool_result -> ... -> result (or error).
    The final `result` frame carries the same payload as POST /api/chat,
    plus latency_ms and model.
    """
    history = [{"role": turn.role, "text": turn.text} for turn in payload.history]

    def generate():
        started = time.perf_counter()
        try:
            for event in run_question_stream(payload.message, history):
                if event.get("event") == "result":
                    event["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
                    event["model"] = LLM_MODEL
                yield _sse(event)
        except Exception as exc:  # network/provider/agent errors -> honest error frame
            yield _sse({"event": "error", "detail": f"Agent error: {exc}"})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
