"""Clarity-checking node and pure-interrupt human-in-the-loop ask_user node."""

from __future__ import annotations

import json
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from app.config import get_settings
from app.llm import get_structured_llm
from app.prompts.scout import CLARITY_SYSTEM_PROMPT
from app.schemas import ClarifyingQuestion
from app.state import AgentState


class ClarityAssessment(BaseModel):
    """Structured output from the clarity evaluation step."""

    is_clear: bool = Field(..., description="True if role and location are clear enough to search.")
    reason: str = Field(..., description="Short explanation of why the request is clear or unclear.")
    questions: list[ClarifyingQuestion] = Field(
        default_factory=list,
        description="Up to 3 targeted clarifying questions if is_clear is False.",
    )
    assumptions_if_defaulted: list[str] = Field(
        default_factory=list,
        description="Explicit assumptions made when defaulting a vague answer.",
    )
    refined_role: str | None = Field(
        default=None, description="Updated role incorporating user answers."
    )
    refined_location: str | None = Field(
        default=None, description="Updated location incorporating user answers."
    )


def check_clarity(state: AgentState) -> dict[str, Any]:
    """Evaluate request clarity; cap clarification at max_clarification_rounds."""
    settings = get_settings()
    req = dict(state.get("request") or {})
    rounds = state.get("clarification_rounds", 0)
    existing_assumptions = list(state.get("assumptions") or [])
    answers = state.get("answers") or []

    if rounds >= settings.max_clarification_rounds:
        fallback_assumption = (
            f"Proceeded with role='{req.get('role')}' and location='{req.get('location')}' "
            f"after {rounds} clarification round(s)."
        )
        if fallback_assumption not in existing_assumptions:
            existing_assumptions.append(fallback_assumption)
        return {
            "needs_clarification": False,
            "questions": [],
            "assumptions": existing_assumptions,
            "run_log": [
                f"check_clarity: max rounds ({rounds}) reached; proceeding with assumptions"
            ],
        }

    payload = {
        "request": req,
        "clarification_rounds_completed": rounds,
        "previous_questions": state.get("questions", []),
        "user_answers": answers,
    }
    structured_llm = get_structured_llm(ClarityAssessment, settings=settings)
    assessment = structured_llm.invoke(
        [
            SystemMessage(content=CLARITY_SYSTEM_PROMPT),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ]
    )

    if assessment.refined_role:
        req["role"] = assessment.refined_role.strip()
    if assessment.refined_location:
        req["location"] = assessment.refined_location.strip()

    for note in assessment.assumptions_if_defaulted:
        clean_note = note.strip()
        if clean_note and clean_note not in existing_assumptions:
            existing_assumptions.append(clean_note)

    if assessment.is_clear:
        return {
            "request": req,
            "needs_clarification": False,
            "questions": [],
            "assumptions": existing_assumptions,
            "run_log": [f"check_clarity: clear ({assessment.reason})"],
        }

    capped_questions = [
        q.model_dump()
        for q in assessment.questions[: settings.max_clarification_questions]
    ]
    if not capped_questions:
        # Defensive guard: never enter ask_user with zero questions
        existing_assumptions.append(
            f"No specific questions generated; defaulted to '{req.get('role')}' in '{req.get('location')}'."
        )
        return {
            "request": req,
            "needs_clarification": False,
            "questions": [],
            "assumptions": existing_assumptions,
            "run_log": ["check_clarity: empty question list; proceeding with defaults"],
        }

    return {
        "request": req,
        "needs_clarification": True,
        "questions": capped_questions,
        "assumptions": existing_assumptions,
        "run_log": [
            f"check_clarity: unclear ({assessment.reason}); asking {len(capped_questions)} question(s)"
        ],
    }


def ask_user(state: AgentState) -> dict[str, Any]:
    """Human-in-the-loop pause node.

    Contains ONLY interrupt() before processing the resumed answer so that
    restarting the node on resume never duplicates LLM or API calls.
    """
    round_num = state.get("clarification_rounds", 0) + 1
    user_response = interrupt(
        {
            "type": "clarify",
            "round": round_num,
            "questions": state.get("questions", []),
        }
    )

    answers = list(state.get("answers") or [])
    answers.append({"round": round_num, "response": user_response})

    return {
        "answers": answers,
        "clarification_rounds": round_num,
        "needs_clarification": False,
        "run_log": [f"ask_user: resumed round {round_num} with user response"],
    }


def route_clarity(state: AgentState) -> Literal["ask_user", "plan_search"]:
    """Route to ask_user if clarification is needed, otherwise plan_search."""
    return "ask_user" if state.get("needs_clarification") else "plan_search"
