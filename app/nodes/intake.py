"""Intake node: normalizes hiring request and syncs user preferences with Store."""

from typing import Any

from langgraph.store.base import BaseStore

from app.schemas import HiringRequest
from app.state import AgentState


def intake(state: AgentState, store: BaseStore = None) -> dict[str, Any]:
    """Validate incoming hiring request and load/save currency preference in Store."""
    raw_req = state.get("request") or {}
    req = HiringRequest.model_validate(raw_req)
    user_id = str(state.get("user_id") or "default").strip() or "default"
    assumptions = list(state.get("assumptions") or [])
    notes: list[str] = [f"intake: accepted role='{req.role}', location='{req.location}'"]

    if store is not None:
        namespace = ("preferences", user_id)
        if req.currency:
            clean_cur = req.currency.strip().upper()
            req = req.model_copy(update={"currency": clean_cur})
            store.put(namespace, "currency", {"currency": clean_cur})
            notes.append(f"intake: saved preferred currency '{clean_cur}' for user '{user_id}'")
        else:
            saved = store.get(namespace, "currency")
            if saved and isinstance(saved.value, dict) and saved.value.get("currency"):
                saved_cur = str(saved.value["currency"]).upper()
                req = req.model_copy(update={"currency": saved_cur})
                assumptions.append(
                    f"Used saved currency preference '{saved_cur}' from long-term memory."
                )
                notes.append(f"intake: loaded preferred currency '{saved_cur}' for user '{user_id}'")

    return {
        "request": req.model_dump(),
        "user_id": user_id,
        "needs_clarification": False,
        "questions": state.get("questions", []),
        "answers": state.get("answers", []),
        "clarification_rounds": state.get("clarification_rounds", 0),
        "assumptions": assumptions,
        "postings": state.get("postings", []),
        "total_matching_count": state.get("total_matching_count", 0),
        "retries": state.get("retries", 0),
        "tool_calls_count": state.get("tool_calls_count", 0),
        "run_log": notes,
    }
