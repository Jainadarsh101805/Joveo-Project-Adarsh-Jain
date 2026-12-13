"""LangGraph StateGraph definition for Talent Market Scout."""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.config import get_settings
from app.nodes.analysis_nodes import analyse_batch, merge_stats
from app.nodes.brief_nodes import insufficient_brief, verify_numbers, write_brief
from app.nodes.clarify import ask_user, check_clarity, route_clarity
from app.nodes.clean_and_broaden import broaden, clean_dedupe
from app.nodes.intake import intake
from app.nodes.plan_and_fetch import (
    approve_plan,
    execute_tools,
    fetch_agent,
    plan_search,
    route_fetch,
)
from app.state import AgentState
from app.store import SqliteStore


def route_after_clean_or_fanout(state: AgentState) -> str | list[Send]:
    """Broaden if too few, short-circuit on 0 after retries, or fan out batches via Send."""
    settings = get_settings()
    postings = state.get("postings") or []
    cleaned_count = len(postings)
    retries = state.get("retries", 0)

    if cleaned_count < settings.min_postings_threshold and retries < settings.max_broaden_retries:
        return "broaden"

    if cleaned_count == 0:
        return "insufficient_brief"

    batch_size = settings.analysis_batch_size
    chunks = [postings[i : i + batch_size] for i in range(0, cleaned_count, batch_size)]
    return [
        Send(
            "analyse_batch",
            {
                "batch_index": idx,
                "batch_postings": chunk,
                "request": state.get("request") or {},
            },
        )
        for idx, chunk in enumerate(chunks)
    ]


def build_graph(checkpointer: Any | None = None, store: Any | None = None):
    """Build and compile the Talent Market Scout StateGraph."""
    builder = StateGraph(AgentState)

    builder.add_node("intake", intake)
    builder.add_node("check_clarity", check_clarity)
    builder.add_node("ask_user", ask_user)
    builder.add_node("plan_search", plan_search)
    builder.add_node("approve_plan", approve_plan)
    builder.add_node("fetch_agent", fetch_agent)
    builder.add_node("tools", execute_tools)
    builder.add_node("clean_dedupe", clean_dedupe)
    builder.add_node("broaden", broaden)
    builder.add_node("insufficient_brief", insufficient_brief)
    builder.add_node("analyse_batch", analyse_batch)
    builder.add_node("merge_stats", merge_stats)
    builder.add_node("write_brief", write_brief)
    builder.add_node("verify_numbers", verify_numbers)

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
    builder.add_edge("plan_search", "approve_plan")
    builder.add_edge("approve_plan", "fetch_agent")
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
        route_after_clean_or_fanout,
        ["broaden", "insufficient_brief", "analyse_batch"],
    )
    builder.add_edge("broaden", "fetch_agent")
    builder.add_edge("insufficient_brief", END)
    builder.add_edge("analyse_batch", "merge_stats")
    builder.add_edge("merge_stats", "write_brief")
    builder.add_edge("write_brief", "verify_numbers")
    builder.add_edge("verify_numbers", END)

    return builder.compile(
        checkpointer=checkpointer or MemorySaver(),
        store=store or SqliteStore(),
    )
