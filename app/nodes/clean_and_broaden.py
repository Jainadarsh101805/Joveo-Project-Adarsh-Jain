"""Cleaning, deduplication, and search-broadening nodes."""

from __future__ import annotations

import re
from typing import Any, Literal

from langchain_core.messages import HumanMessage

from app.analysis.cleaning import clean_and_dedupe_postings
from app.config import get_settings
from app.state import AgentState

_SENIORITY_PREFIX = re.compile(
    r"^(senior|sr\.?|junior|jr\.?|lead|staff|principal|associate)\s+",
    re.IGNORECASE,
)


def clean_dedupe(state: AgentState) -> dict[str, Any]:
    """Deduplicate raw_postings and filter irrelevant titles."""
    req = state.get("request") or {}
    plan = state.get("search_plan") or {}
    raw_postings = state.get("raw_postings") or []

    cleaned, metrics = clean_and_dedupe_postings(
        raw_postings=raw_postings,
        requested_role=str(req.get("role") or ""),
        planned_titles=plan.get("titles") or [],
    )

    return {
        "postings": cleaned,
        "run_log": [
            f"clean_dedupe: raw={metrics['raw_count']}, dupes_removed={metrics['dupes_removed']}, "
            f"irrelevant_removed={metrics['irrelevant_removed']}, cleaned={metrics['cleaned_count']}"
        ],
    }


def broaden(state: AgentState) -> dict[str, Any]:
    """Widen search_plan when too few relevant postings were found (at most 2 retries)."""
    retries = state.get("retries", 0) + 1
    plan = dict(state.get("search_plan") or {})
    assumptions = list(state.get("assumptions") or [])

    titles = list(plan.get("titles") or [])
    location = str(plan.get("location") or "").strip()
    days = int(plan.get("days") or 30)

    if retries == 1:
        days = max(days, 60)
        expanded_titles: list[str] = list(titles)
        for t in titles:
            stripped = _SENIORITY_PREFIX.sub("", t).strip()
            if stripped and stripped not in expanded_titles:
                expanded_titles.append(stripped)
        plan["titles"] = expanded_titles[:4]
        plan["days"] = days
        plan["target_count"] = max(int(plan.get("target_count") or 50), 100)
        note = f"Broaden retry 1: widened lookback to {days} days and titles to {plan['titles']}."
    else:
        days = 90
        if "," in location:
            location = location.split(",")[-1].strip()
        else:
            location = ""
        plan["location"] = location
        plan["days"] = days
        plan["target_count"] = max(int(plan.get("target_count") or 50), 100)
        where_label = location or f"all of {plan.get('country', 'us').upper()}"
        note = f"Broaden retry 2: widened location to '{where_label}' and lookback to 90 days."

    if note not in assumptions:
        assumptions.append(note)

    return {
        "retries": retries,
        "search_plan": plan,
        "assumptions": assumptions,
        "messages": [
            HumanMessage(
                content=(
                    f"Too few relevant postings found. Retry {retries} with broadened plan: {plan}. "
                    "Call search_jobs using the updated location, titles, and max_days_old."
                )
            )
        ],
        "run_log": [f"broaden: {note}"],
    }


def route_after_clean(state: AgentState) -> Literal["broaden", "enough"]:
    """Broaden if postings are below threshold and retries remain; otherwise proceed."""
    settings = get_settings()
    cleaned_count = len(state.get("postings") or [])
    retries = state.get("retries", 0)

    if cleaned_count < settings.min_postings_threshold and retries < settings.max_broaden_retries:
        return "broaden"
    return "enough"
