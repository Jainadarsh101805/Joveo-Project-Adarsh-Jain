"""Typed LangGraph state definition for the Talent Market Scout agent."""

from __future__ import annotations

import operator
from typing import Annotated, Any
from typing_extensions import TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class AgentState(TypedDict, total=False):
    """Shared state passed between LangGraph nodes.

    Every list that accumulates across tool loops, parallel Send batches, or nodes
    uses an explicit reducer (`add_messages` or `operator.add`) so parallel updates
    and loops never overwrite prior history.
    """

    request: dict[str, Any]
    user_id: str
    auto_approve_plan: bool
    needs_clarification: bool
    questions: list[dict[str, Any]]
    answers: list[dict[str, Any]]
    clarification_rounds: int
    assumptions: list[str]
    search_plan: dict[str, Any]
    plan_approved: bool
    messages: Annotated[list[AnyMessage], add_messages]
    raw_postings: Annotated[list[dict[str, Any]], operator.add]
    postings: list[dict[str, Any]]
    total_matching_count: int
    retries: int
    tool_calls_count: int
    batch_results: Annotated[list[dict[str, Any]], operator.add]
    stats: dict[str, Any]
    brief: dict[str, Any] | None
    errors: Annotated[list[str], operator.add]
    run_log: Annotated[list[str], operator.add]
