"""Offline tests for deterministic tool routing (routed benchmark mode)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent.routing import route_tools


def test_routed_toolset_is_small_and_relevant():
    tools = route_tools("Restock SKU-0001 using the 7 day forecast")
    assert 4 <= len(tools) <= 6
    assert "recommend_reorder" in tools
    assert "forecast_demand" in tools


def test_chart_routing_includes_chart_and_data_tools():
    tools = route_tools("Make a bar chart of the top sellers")
    assert "make_bar_chart" in tools
    assert "top_sellers" in tools
    assert 4 <= len(tools) <= 6


def test_routing_is_deterministic_and_padded():
    a = route_tools("hello")
    b = route_tools("hello")
    assert a == b
    assert 4 <= len(a) <= 6  # padded when the question is too generic


def test_routing_never_returns_duplicates():
    tools = route_tools("low stock reorder summary chart of sales by category")
    assert len(tools) == len(set(tools))
    assert len(tools) <= 6


def test_what_if_question_routes_to_the_simulation_tool():
    tools = route_tools("What if SKU-0001 sells 12 per day for 14 days?")
    assert "what_if_simulate" in tools
