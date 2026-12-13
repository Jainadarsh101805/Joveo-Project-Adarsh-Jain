"""LangGraph StateGraph definition for Talent Market Scout."""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.nodes.clarify import ask_user, check_clarity, route_clarity
from app.nodes.clean_and_broaden import broaden, clean_dedupe, route_after_clean
from app.nodes.intake import intake
from app.nodes.plan_and_fetch import execute_tools, fetch_agent, plan_search, route_fetch
from app.state import AgentState


def build_graph(checkpointer: Any | None = None):
    """Build and compile the Talent Market Scout StateGraph."""
    builder = StateGraph(AgentState)

    builder.add_node("intake", intake)
    builder.add_node("check_clarity", check_clarity)
    builder.add_node("ask_user", ask_user)
    builder.add_node("plan_search", plan_search)
    builder.add_node("fetch_agent", fetch_agent)
    builder.add_node("tools", execute_tools)
    builder.add_node("clean_dedupe", clean_dedupe)
    builder.add_node("broaden", broaden)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "check_clarity")
    builder.add_conditional_edges(
        "check_clarity",
        route_clarity,
        {
            "ask_user": "ask_user",
            "plan_search": "plan_search",
        },
    )
    builder.add_edge("ask_user", "check_clarity")
    builder.add_edge("plan_search", "fetch_agent")
    builder.add_conditional_edges(
        "fetch_agent",
        route_fetch,
        {
            "tools": "tools",
            "done": "clean_dedupe",
        },
    )
    builder.add_edge("tools", "fetch_agent")
    builder.add_conditional_edges(
        "clean_dedupe",
        route_after_clean,
        {
            "broaden": "broaden",
            "enough": END,
        },
    )
    builder.add_edge("broaden", "fetch_agent")

    return builder.compile(checkpointer=checkpointer or MemorySaver())
