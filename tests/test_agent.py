"""Tests for the agent wiring (no network required)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from src.agent.graph import SYSTEM_PROMPT, ask_agent, ask_agent_stream
from src.tools.agent_tools import AGENT_TOOLS


def test_agent_tools_defined():
    names = [t.name for t in AGENT_TOOLS]
    expected = {
        "get_stock", "list_low_stock", "list_out_of_stock", "inventory_summary",
        "search_products", "sales_summary", "top_sellers", "slow_movers",
        "revenue_by_category", "forecast_demand", "validate_forecast",
        "compare_forecast_methods", "recommend_reorder", "recommend_all_reorders",
        "reorder_summary",
    }
    assert expected.issubset(set(names))


def test_tool_schemas_have_descriptions():
    for t in AGENT_TOOLS:
        assert t.description, f"tool {t.name} missing description"


def test_tools_return_real_data():
    summary = next(t for t in AGENT_TOOLS if t.name == "inventory_summary").invoke({})
    assert summary["total_products"] > 0

    low = next(t for t in AGENT_TOOLS if t.name == "list_low_stock").invoke({})
    assert isinstance(low, list)

    rec = next(t for t in AGENT_TOOLS if t.name == "recommend_reorder").invoke(
        {"product_name_or_sku": "SKU-0001"}
    )
    assert "recommended_reorder_qty" in rec
    assert "urgency" in rec


def test_system_prompt_grounded_rules():
    assert "Never invent" in SYSTEM_PROMPT
    assert "tool" in SYSTEM_PROMPT.lower()
    assert "Arzo" in SYSTEM_PROMPT
    assert "product_sales_data" in SYSTEM_PROMPT


def test_prompt_modes_and_multi_tool_optimized():
    from src.agent.graph import OPTIMIZED_PROMPT, PROMPT_BY_MODE, ROUTED_PROMPT, VALID_MODES

    assert set(VALID_MODES) == {"baseline", "optimized", "routed"}
    assert PROMPT_BY_MODE["routed"] == ROUTED_PROMPT
    # Fix: the optimized prompt must not forbid multi-tool tasks.
    assert "Do not call extra tools" not in OPTIMIZED_PROMPT
    assert "every tool" in OPTIMIZED_PROMPT.lower()


def test_usage_extraction_prefers_provider_counts():
    from src.agent.graph import _extract_usage

    msg = AIMessage(content="x", usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
    assert _extract_usage([msg]) == {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    raw = AIMessage(content="x", response_metadata={"token_usage": {"prompt_tokens": 7, "completion_tokens": 3}})
    assert _extract_usage([raw]) == {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10}
    assert _extract_usage([AIMessage(content="x")]) == {
        "input_tokens": None, "output_tokens": None, "total_tokens": None,
    }


def test_what_if_tool_registered_and_works():
    tool = next(t for t in AGENT_TOOLS if t.name == "what_if_simulate")
    result = tool.invoke({"product_name_or_sku": "SKU-0001", "daily_sales": 5, "planning_days": 7})
    assert "recommended_reorder_qty" in result
    assert result["expected_demand"] == 35.0


class _FakeAgent:
    def __init__(self):
        self.seen = None

    def invoke(self, payload, config=None):
        self.seen = payload["messages"]
        return {"messages": payload["messages"] + [AIMessage(content="ok")]}


def test_ask_agent_includes_history_for_follow_ups():
    agent = _FakeAgent()
    out = ask_agent(
        agent,
        "chart the above book",
        history=[
            {"role": "user", "text": "which book sells most?"},
            {"role": "agent", "text": "Ultra Comic is the top-selling book."},
        ],
    )
    assert isinstance(agent.seen[0], HumanMessage)
    assert isinstance(agent.seen[1], AIMessage)
    assert agent.seen[-1].content == "chart the above book"
    assert out["answer"] == "ok"


def test_ask_agent_limits_history_and_skips_empty_turns():
    agent = _FakeAgent()
    history = [{"role": "user", "text": f"turn {i}"} for i in range(30)]
    history.insert(1, {"role": "user", "text": "   "})
    ask_agent(agent, "last question", history=history)
    assert len(agent.seen) == 13  # 12 history turns + the question
    assert agent.seen[-1].content == "last question"


class _FakeStreamAgent:
    """Mimics the LangGraph updates stream: agent -> tools -> agent."""

    def stream(self, payload, config=None, stream_mode="updates"):
        yield {"agent": {"messages": [AIMessage(
            content="",
            tool_calls=[{"name": "inventory_summary", "args": {}, "id": "call-1"}],
        )]}}
        yield {"tools": {"messages": [ToolMessage(
            content='{"total_products": 3}', name="inventory_summary", tool_call_id="call-1",
        )]}}
        yield {"agent": {"messages": [AIMessage(content="There are 3 products.")]}}


def test_ask_agent_stream_progress_then_result():
    events = list(ask_agent_stream(_FakeStreamAgent(), "how many products?"))
    kinds = [e["event"] for e in events]
    assert kinds[0] == "tool_call"
    assert events[0]["tools"] == ["inventory_summary"]
    assert "tool_result" in kinds
    final = events[-1]
    assert final["event"] == "result"
    assert final["answer"] == "There are 3 products."
    assert final["tools"] == ["inventory_summary"]
    assert final["steps"] >= 1