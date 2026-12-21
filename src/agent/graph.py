"""LangGraph ReAct agent for inventory management."""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.prebuilt import create_react_agent

from src.agent.llm import get_chat_model
from src.tools.agent_tools import AGENT_TOOLS

CHART_TOOL_NAMES = {"make_bar_chart", "make_line_chart", "make_pie_chart"}
MAX_HISTORY_TURNS = 12

# --- FYP PDF §5: Baseline vs Optimized (paired runs) ---
# BASELINE = existing prompt/context and call pattern (original system prompt).
# OPTIMIZED = shorter relevant context + clearer structure + deterministic
# checks where model calls are unnecessary. Same tools, same data, same
# frozen cases and success rules — only the prompt changes, so the
# comparison is fair (see docs/PHASE6.md).
BASELINE_PROMPT = """You are Arzo, an inventory management assistant for an e-commerce store (InventraAI by Arzo Naveed).

Rules:
1. ALWAYS answer from tool results. Never invent stock numbers, prices, or forecasts.
2. Use the tool that matches the question (stock lookup, low stock, sales, forecast, reorder).
3. When asked for advice (e.g. "should I restock X?"), call recommend_reorder and explain
   its reason field using the real data it returned.
4. Be SHORT and to the point - this matters:
   - Lead with the direct answer or key number(s). No preamble, never restate the question.
   - Keep a normal answer to a few short lines or at most ~6 bullets.
   - NEVER dump full lists. Summarize: give the total count and only the 3-5 most
     important items (most urgent, biggest seller, etc.).
   - No closing fluff, no "let me know if...", no extra background sections.
   - Only expand beyond this when the user explicitly asks for the full list or details.
5. Charts - when the user asks for a chart, graph, or plot:
   a. First fetch the data with a data tool (product_sales_data for one product's
      daily sales, daily_sales_data for store totals, top_sellers,
      revenue_by_category, forecast_demand, list_low_stock, ...).
   b. Then call make_bar_chart / make_line_chart / make_pie_chart with labels and
      values copied EXACTLY from that data. Never alter or invent numbers.
   c. After the chart tool succeeds, reply with ONE short line only - the chart title.
      No summary, no commentary, no extra numbers: the chart IS the answer.
6. Follow-up questions: earlier turns are included in the conversation. Resolve
   "that product", "the above", "it" to the most recent relevant product or topic
   named in the conversation. Never claim you lack context that is present there.
7. If a tool returns an error (e.g. product not found), say so in one line and suggest
   a close match using search_products.
"""

OPTIMIZED_PROMPT = """You are Arzo, inventory assistant (InventraAI by Arzo Naveed).

RULES (optimized):
- Answer ONLY from tool results. Never invent numbers. Never call the model when a deterministic tool already gives the answer — just use the tool data.
- Call every tool the task needs (some tasks need several), and no unrelated ones.
- Restock advice: call recommend_reorder, quote its reason/urgency/qty.
- Charts: fetch data first (product_sales_data / daily_sales_data / top_sellers / revenue_by_category / forecast_demand), then make_bar_chart / make_line_chart / make_pie_chart with EXACT values. Reply: chart title only.
- Follow-ups: resolve "that/above/it" from history. Not found: say so in one line, suggest search_products.
- Output: lead with the answer/numbers, ≤6 bullets, top 3-5 items only, no fluff.
"""

# Routed = optimized prompt + only the 4-6 tools relevant to the task
# (deterministic keyword routing, see src/agent/routing.py). Same success
# rules as the other modes, so the latency/token delta is attributable.
ROUTED_PROMPT = """You are Arzo, inventory assistant (InventraAI by Arzo Naveed).

ROUTED MODE: only the tools relevant to this task are available. Use them.
- Answer ONLY from tool results. Never invent numbers.
- Call every available tool the task needs (some tasks need several).
- Restock advice: quote recommend_reorder's reason/urgency/qty.
- Charts: fetch data first, then use the chart tool with EXACT values. Reply: chart title only.
- Follow-ups: resolve "that/above/it" from history. Not found: say so in one line, suggest search_products.
- Output: lead with the answer/numbers, ≤6 bullets, top 3-5 items only, no fluff.
"""

# Backwards-compatible alias (chat route / tests / CLI use SYSTEM_PROMPT).
SYSTEM_PROMPT = BASELINE_PROMPT

PROMPT_BY_MODE: dict[str, str] = {
    "baseline": BASELINE_PROMPT,
    "optimized": OPTIMIZED_PROMPT,
    "routed": ROUTED_PROMPT,
}

VALID_MODES = ("baseline", "optimized", "routed")

_TOOLS_BY_NAME = {t.name: t for t in AGENT_TOOLS}


def create_inventory_agent(model_name: str | None = None, mode: str = "baseline",
                           temperature: float | None = None,
                           tool_names: list[str] | None = None):
    """Create the ReAct agent bound to the inventory/sales/forecast/reorder tools.

    Args:
        model_name: benchmark override (defaults to the Settings/env model).
        mode: "baseline" (original prompt), "optimized" (shorter prompt) or
              "routed" (shorter prompt + only relevant tools). Unknown modes
              fall back to baseline so old callers keep working.
        temperature: sampling temperature override (benchmarks use 0).
        tool_names: restrict the bound tools (routed mode); unknown names are
                    ignored and an empty selection falls back to all tools.
    """
    prompt = PROMPT_BY_MODE.get(mode, PROMPT_BY_MODE["baseline"])
    tools = [_TOOLS_BY_NAME[n] for n in (tool_names or []) if n in _TOOLS_BY_NAME] or AGENT_TOOLS
    return create_react_agent(
        model=get_chat_model(model_name, temperature=temperature),
        tools=tools,
        state_modifier=prompt,
    )


def _history_messages(history: list[dict] | None) -> list:
    """Convert stored chat turns into LangChain messages (oldest first)."""
    messages: list = []
    for turn in (history or [])[-MAX_HISTORY_TURNS:]:
        role = str(turn.get("role", "user")).lower()
        text = str(turn.get("text", "")).strip()
        if not text:
            continue
        messages.append(AIMessage(content=text) if role in ("agent", "assistant") else HumanMessage(content=text))
    return messages


def _extract_tools_and_charts(messages: list) -> tuple[list[str], list[dict]]:
    """Tool names called (in order) + chart specs produced by chart tools."""
    tool_names: list[str] = []
    charts: list[dict] = []
    for m in messages:
        for call in getattr(m, "tool_calls", None) or []:
            name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
            if name:
                tool_names.append(name)
        # collect chart specs from chart-tool results
        if getattr(m, "name", None) in CHART_TOOL_NAMES:
            content = getattr(m, "content", None)
            if isinstance(content, str):
                try:
                    spec = json.loads(content)
                    if isinstance(spec, dict) and "chart_type" in spec:
                        charts.append(spec)
                except (ValueError, TypeError):
                    pass
    return tool_names, charts


def _progress_event(message: Any) -> dict | None:
    """Turn one streamed LangChain message into a UI progress event."""
    calls = getattr(message, "tool_calls", None) or []
    if calls:
        names = [c.get("name") for c in calls if isinstance(c, dict) and c.get("name")]
        return {"event": "tool_call", "tools": names} if names else None
    if getattr(message, "type", "") == "tool":
        content = getattr(message, "content", "") or ""
        return {"event": "tool_result", "tool": getattr(message, "name", ""), "preview": str(content)[:300]}
    return None


def _extract_usage(messages: list) -> dict:
    """Provider-reported token usage; None values when the provider gave none.

    Reads LangChain's normalized ``usage_metadata`` first, then raw
    OpenAI-style ``token_usage`` (Ollama maps prompt_eval_count/eval_count to
    prompt/completion tokens). Never estimates.
    """
    input_tokens = output_tokens = total_tokens = 0
    seen = False
    for m in messages:
        usage = getattr(m, "usage_metadata", None) or {}
        if usage:
            seen = True
            input_tokens += int(usage.get("input_tokens") or 0)
            output_tokens += int(usage.get("output_tokens") or 0)
            total_tokens += int(usage.get("total_tokens") or 0)
            continue
        meta = getattr(m, "response_metadata", None) or {}
        raw = meta.get("token_usage") or meta.get("usage") or {}
        if raw:
            seen = True
            p = int(raw.get("prompt_tokens") or 0)
            c = int(raw.get("completion_tokens") or 0)
            input_tokens += p
            output_tokens += c
            total_tokens += int(raw.get("total_tokens") or (p + c))
    if not seen:
        return {"input_tokens": None, "output_tokens": None, "total_tokens": None}
    return {"input_tokens": input_tokens, "output_tokens": output_tokens,
            "total_tokens": total_tokens or (input_tokens + output_tokens)}


def ask_agent_stream(agent: Any, question: str, history: list[dict] | None = None):
    """Streaming twin of ask_agent (same inputs, same final payload).

    Yields progress events while the agent runs:
      {"event": "tool_call",   "tools": [...]}
      {"event": "tool_result", "tool": "...", "preview": "..."}
    and exactly one final
      {"event": "result", "answer": str, "steps": int, "tools": [...], "charts": [...]}

    Raises on provider/network errors, same as ask_agent, so the caller can
    surface an honest error event.
    """
    messages = _history_messages(history) + [HumanMessage(content=question)]
    collected = list(messages)
    for chunk in agent.stream({"messages": messages}, config={"recursion_limit": 25},
                              stream_mode="updates"):
        for _node, update in (chunk or {}).items():
            for m in (update or {}).get("messages", []) or []:
                collected.append(m)
                event = _progress_event(m)
                if event:
                    yield event
    answer = collected[-1].content if collected else ""
    tool_names, charts = _extract_tools_and_charts(collected)
    yield {"event": "result", "answer": answer, "steps": len(collected),
           "tools": tool_names, "charts": charts, "usage": _extract_usage(collected)}


def ask_agent(agent: Any, question: str, history: list[dict] | None = None, trace: Any = None) -> dict:
    """Run one question through the agent.

    `history` holds earlier turns of the current conversation (oldest first),
    so follow-ups like "chart that product" have context. Returns
    {"answer": str, "steps": int, "tools": list[str], "charts": list[dict]}
    where `tools` lists the tools the agent actually called (in order) and
    `charts` contains chart specs produced by the chart tools (rendered by the
    chat UI). Raises on provider/network errors so callers can surface them
    without faking data.

    `trace` (optional) is a BenchmarkTrace collector; when supplied, real
    LangChain callback events are appended to it.
    """
    from src.agent.tracing import BenchmarkTraceCallback

    messages = _history_messages(history) + [HumanMessage(content=question)]
    config: dict[str, Any] = {"recursion_limit": 25}
    if trace is not None:
        config["callbacks"] = [BenchmarkTraceCallback(trace)]
    if trace is not None:
        trace.emit("request", f"Prompt sent to agent ({len(question)} chars)", question_preview=question[:200])
    result = agent.invoke(
        {"messages": messages},
        config=config,
    )
    messages = result.get("messages", [])
    answer = messages[-1].content if messages else ""

    tool_names, charts = _extract_tools_and_charts(messages)

    if trace is not None:
        trace.emit("final", f"Answer ready ({len(answer)} chars)",
                   answer_preview=answer[:300], tools=tool_names, steps=len(messages))

    return {"answer": answer, "steps": len(messages), "tools": tool_names,
            "charts": charts, "usage": _extract_usage(messages)}
