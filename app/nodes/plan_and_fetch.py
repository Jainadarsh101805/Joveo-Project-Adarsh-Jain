"""Search planning and tool-calling fetch nodes."""

from __future__ import annotations

import json
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.types import interrupt

from app.config import get_settings
from app.llm import get_resilient_llm, get_structured_llm
from app.prompts.scout import FETCH_AGENT_SYSTEM_PROMPT, SEARCH_PLAN_SYSTEM_PROMPT
from app.schemas import SearchPlan
from app.state import AgentState
from app.tools.adzuna import AdzunaAPIError, AdzunaConfigError, resolve_country, search_jobs


def plan_search(state: AgentState) -> dict[str, Any]:
    """Draft the job search plan (title variants, location, country, days, target_count)."""
    settings = get_settings()
    req = state.get("request") or {}
    assumptions = state.get("assumptions") or []

    prompt_payload = {
        "request": req,
        "assumptions": assumptions,
    }
    structured_llm = get_structured_llm(SearchPlan, settings=settings)
    plan = structured_llm.invoke(
        [
            SystemMessage(content=SEARCH_PLAN_SYSTEM_PROMPT),
            HumanMessage(content=json.dumps(prompt_payload, ensure_ascii=False)),
        ]
    )

    # Ensure country code is consistent with resolved location hints
    resolved_country = resolve_country(plan.location or req.get("location", ""), plan.country)
    plan_dict = plan.model_copy(update={"country": resolved_country}).model_dump()

    return {
        "search_plan": plan_dict,
        "run_log": [
            f"plan_search: titles={plan_dict['titles']}, where='{plan_dict['location']}', "
            f"country='{plan_dict['country']}', days={plan_dict['days']}"
        ],
    }


def approve_plan(state: AgentState) -> dict[str, Any]:
    """Second human-in-the-loop pause: let the user approve or edit search_plan.

    Contains ONLY interrupt() before processing edits so resuming never duplicates work.
    """
    plan = dict(state.get("search_plan") or {})
    if state.get("auto_approve_plan", True):
        return {
            "plan_approved": True,
            "run_log": ["approve_plan: auto-approved search plan"],
        }

    edited = interrupt({"type": "approve_plan", "search_plan": plan})

    if isinstance(edited, dict):
        if isinstance(edited.get("titles"), list) and edited["titles"]:
            plan["titles"] = [str(t).strip() for t in edited["titles"] if str(t).strip()]
        if edited.get("location") is not None:
            plan["location"] = str(edited["location"]).strip()
        if edited.get("days") is not None:
            plan["days"] = max(1, min(90, int(edited["days"])))
        if edited.get("target_count") is not None:
            plan["target_count"] = max(1, min(300, int(edited["target_count"])))

    validated = SearchPlan.model_validate(plan).model_dump()
    return {
        "search_plan": validated,
        "plan_approved": True,
        "run_log": [
            f"approve_plan: user approved titles={validated['titles']}, "
            f"days={validated['days']}, target={validated['target_count']}"
        ],
    }


def fetch_agent(state: AgentState) -> dict[str, Any]:
    """LLM node bound to search_jobs @tool that decides what queries to run."""
    settings = get_settings()
    calls_used = state.get("tool_calls_count", 0)
    remaining = max(0, settings.max_tool_calls_per_run - calls_used)

    if remaining == 0:
        return {
            "messages": [AIMessage(content="Tool call budget reached; stopping fetch.")],
            "run_log": ["fetch_agent: tool call budget reached"],
        }

    plan = state.get("search_plan") or {}
    existing_messages = list(state.get("messages") or [])

    context_msg = HumanMessage(
        content=(
            f"Search plan: {json.dumps(plan, ensure_ascii=False)}\n"
            f"Remaining tool calls allowed: {remaining}\n"
            "Fetch postings for the planned titles using search_jobs."
        )
    )
    llm_with_tools = get_resilient_llm(settings=settings).bind_tools([search_jobs])
    response = llm_with_tools.invoke(
        [SystemMessage(content=FETCH_AGENT_SYSTEM_PROMPT), context_msg, *existing_messages]
    )

    return {
        "messages": [response],
        "run_log": [
            f"fetch_agent: generated {len(getattr(response, 'tool_calls', []) or [])} tool call(s)"
        ],
    }


def execute_tools(state: AgentState) -> dict[str, Any]:
    """Execute search_jobs tool calls, accumulate raw_postings, and cap call count."""
    settings = get_settings()
    messages = state.get("messages") or []
    last_msg = messages[-1] if messages else None
    tool_calls = getattr(last_msg, "tool_calls", None) or []

    calls_used = state.get("tool_calls_count", 0)
    remaining = max(0, settings.max_tool_calls_per_run - calls_used)

    tool_messages: list[ToolMessage] = []
    collected_postings: list[dict[str, Any]] = []
    errors: list[str] = []
    max_total_count = state.get("total_matching_count", 0)
    executed = 0

    for tc in tool_calls:
        tc_id = tc.get("id") or "tool_call"
        tc_name = tc.get("name", "search_jobs")
        if executed >= remaining:
            tool_messages.append(
                ToolMessage(
                    content=json.dumps({"error": "Tool call budget reached for this run."}),
                    tool_call_id=tc_id,
                    name=tc_name,
                )
            )
            continue

        if tc_name != "search_jobs":
            tool_messages.append(
                ToolMessage(
                    content=json.dumps({"error": f"Unknown tool: {tc_name}"}),
                    tool_call_id=tc_id,
                    name=tc_name,
                )
            )
            continue

        executed += 1
        try:
            result = search_jobs.invoke(tc.get("args") or {})
            postings = result.get("postings") or []
            collected_postings.extend(postings)
            max_total_count = max(
                max_total_count, int(result.get("total_matching_count") or 0)
            )
            summary = {
                "source": result.get("source"),
                "query_used": result.get("query_used"),
                "where_used": result.get("where_used"),
                "country": result.get("country"),
                "total_matching_count": result.get("total_matching_count"),
                "returned_count": result.get("returned_count"),
                "from_cache": result.get("from_cache"),
                "sample_titles": [p.get("title") for p in postings[:3]],
            }
            tool_messages.append(
                ToolMessage(
                    content=json.dumps(summary, ensure_ascii=False),
                    tool_call_id=tc_id,
                    name=tc_name,
                )
            )
        except (AdzunaConfigError, AdzunaAPIError, Exception) as exc:
            err_msg = f"search_jobs failed: {exc}"
            errors.append(err_msg)
            tool_messages.append(
                ToolMessage(
                    content=json.dumps({"error": err_msg}),
                    tool_call_id=tc_id,
                    name=tc_name,
                )
            )

    return {
        "messages": tool_messages,
        "raw_postings": collected_postings,
        "total_matching_count": max_total_count,
        "tool_calls_count": calls_used + executed,
        "errors": errors,
        "run_log": [
            f"tools: executed {executed} search_jobs call(s), collected {len(collected_postings)} posting(s)"
        ],
    }


def route_fetch(state: AgentState) -> Literal["tools", "done"]:
    """Route to tools if the model requested tool calls within budget, else finish."""
    settings = get_settings()
    if state.get("tool_calls_count", 0) >= settings.max_tool_calls_per_run:
        return "done"
    messages = state.get("messages") or []
    if not messages:
        return "done"
    last_msg = messages[-1]
    if getattr(last_msg, "tool_calls", None):
        return "tools"
    return "done"
