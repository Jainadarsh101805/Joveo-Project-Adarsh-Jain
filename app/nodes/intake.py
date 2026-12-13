"""Intake node: normalizes the incoming hiring request into typed state."""

from __future__ import annotations

from typing import Any

from app.schemas import HiringRequest
from app.state import AgentState


def intake(state: AgentState) -> dict[str, Any]:
    """Validate and normalize the initial hiring request and initialize run state."""
    raw_req = state.get("request") or {}
    req = HiringRequest.model_validate(raw_req)

    return {
        "request": req.model_dump(),
        "needs_clarification": False,
        "questions": state.get("questions", []),
        "answers": state.get("answers", []),
        "clarification_rounds": state.get("clarification_rounds", 0),
        "assumptions": state.get("assumptions", []),
        "postings": state.get("postings", []),
        "total_matching_count": state.get("total_matching_count", 0),
        "retries": state.get("retries", 0),
        "tool_calls_count": state.get("tool_calls_count", 0),
        "run_log": [
            f"intake: accepted role='{req.role}', location='{req.location}'"
        ],
    }
