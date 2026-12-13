"""Brief generation, insufficient-data handling, and numeric verification nodes."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.analysis.confidence import confidence_from_n
from app.llm import get_structured_llm
from app.prompts.analysis import WRITE_BRIEF_SYSTEM_PROMPT
from app.schemas import Brief, Insight, Recommendation
from app.state import AgentState

_NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])\d[\d,]*(?:\.\d+)?(?![A-Za-z0-9_])")


class BriefNarrativeDraft(BaseModel):
    """LLM-authored narrative fields only; numbers/IDs are injected or verified in code."""

    summary: str = Field(..., description="2-3 sentences summarizing the market.")
    demand_insight_text: str = Field(..., description="1 sentence on demand & employer volume.")
    salary_insight_text: str = Field(..., description="1 sentence on disclosed compensation.")
    skills_insight_text: str = Field(..., description="1 sentence on top skills and coverage.")
    recommended_title: str = Field(..., description="Suggested job title to post.")


def _build_run_notes(state: AgentState, stats: dict[str, Any]) -> list[str]:
    notes: list[str] = ["Data source: Adzuna Jobs API (snippet-level job descriptions)."]
    questions = state.get("questions") or []
    answers = state.get("answers") or []
    if questions:
        q_texts = [q.get("question", "") for q in questions]
        notes.append(f"Clarifying questions asked: {q_texts}")
    if answers:
        notes.append(f"User clarification answers: {answers}")
    for assumption in state.get("assumptions") or []:
        notes.append(f"Assumption: {assumption}")
    notes.append(
        f"Postings analysed: {stats.get('cleaned_count', 0)} cleaned "
        f"(from {len(state.get('raw_postings') or [])} raw fetched, "
        f"{stats.get('total_matching_count', 0)} total matching on Adzuna)."
    )
    salary = stats.get("salary") or {}
    if salary.get("fx_note"):
        notes.append(salary["fx_note"])
    if salary.get("predicted_excluded_count"):
        notes.append(
            f"Excluded {salary['predicted_excluded_count']} posting(s) with predicted salaries."
        )
    return notes


def _format_salary_band(salary: dict[str, Any]) -> str:
    if salary.get("median") is None:
        return "Not enough disclosed salary data"
    cur = salary.get("currency", "USD")
    return (
        f"{cur} {salary['p25']:,.0f} – {salary['p75']:,.0f} annual "
        f"(median {cur} {salary['median']:,.0f}, n={salary['disclosed_count']})"
    )


def _template_brief(state: AgentState, stats: dict[str, Any]) -> Brief:
    """Deterministic fallback brief using only verified code-computed stats."""
    req = state.get("request") or {}
    role = req.get("role", "Target Role")
    location = req.get("location", "Target Location")
    cleaned = stats.get("cleaned_count", 0)
    total_matching = stats.get("total_matching_count", 0)
    employers = stats.get("distinct_employers", 0)
    salary = stats.get("salary") or {}
    top_skills = stats.get("top_skills") or []
    visible = stats.get("skills_visible_count", 0)

    salary_band = _format_salary_band(salary)
    demand_text = (
        f"Adzuna shows {total_matching} matching postings with {cleaned} unique relevant listings "
        f"across {employers} distinct employers in {location}."
    )
    if salary.get("median") is not None:
        pay_text = (
            f"Across {salary['disclosed_count']} disclosed annual salaries, median pay is "
            f"{salary['currency']} {salary['median']:,.0f} "
            f"(middle 50%: {salary['p25']:,.0f} to {salary['p75']:,.0f})."
        )
    else:
        pay_text = (
            f"Not enough disclosed salary data ({salary.get('disclosed_count', 0)} disclosed "
            f"after excluding {salary.get('predicted_excluded_count', 0)} predicted salaries)."
        )

    if top_skills:
        skill_parts = [f"{s['name']} ({s['count']}/{s['denominator']})" for s in top_skills[:5]]
        skills_text = (
            f"Skills are visible in {visible} of {cleaned} postings; top requested skills: "
            + ", ".join(skill_parts)
            + "."
        )
    else:
        skills_text = f"Skills were visible in {visible} of {cleaned} postings; not enough skill detail."

    insights = [
        Insight(
            text=demand_text,
            confidence=stats.get("overall_confidence", "Low"),
            n=cleaned,
            posting_ids=stats.get("all_posting_ids", []),
        ),
        Insight(
            text=pay_text,
            confidence=salary.get("confidence") or "Low",
            n=salary.get("disclosed_count", 0),
            posting_ids=salary.get("posting_ids", []),
        ),
        Insight(
            text=skills_text,
            confidence=confidence_from_n(visible),
            n=visible,
            posting_ids=top_skills[0]["posting_ids"] if top_skills else [],
        ),
    ]

    return Brief(
        summary=(
            f"Market scan for {role} in {location} based on {cleaned} cleaned Adzuna postings "
            f"({total_matching} total matches). Hiring outlook is {stats.get('outlook')}."
        ),
        insights=insights,
        recommendations=Recommendation(
            title=role,
            salary_band=salary_band,
            top_skills=[s["name"] for s in top_skills[:5]],
        ),
        outlook=stats.get("outlook", "Competitive"),
        outlook_reason=stats.get("outlook_reason", ""),
        run_notes=_build_run_notes(state, stats),
        data_source="Adzuna Jobs API",
    )


def _draft_to_brief(
    draft: BriefNarrativeDraft, state: AgentState, stats: dict[str, Any]
) -> Brief:
    salary = stats.get("salary") or {}
    top_skills = stats.get("top_skills") or []
    cleaned = stats.get("cleaned_count", 0)
    visible = stats.get("skills_visible_count", 0)

    insights = [
        Insight(
            text=draft.demand_insight_text,
            confidence=stats.get("overall_confidence", "Low"),
            n=cleaned,
            posting_ids=stats.get("all_posting_ids", []),
        ),
        Insight(
            text=draft.salary_insight_text,
            confidence=salary.get("confidence") or "Low",
            n=salary.get("disclosed_count", 0),
            posting_ids=salary.get("posting_ids", []),
        ),
        Insight(
            text=draft.skills_insight_text,
            confidence=confidence_from_n(visible),
            n=visible,
            posting_ids=top_skills[0]["posting_ids"] if top_skills else [],
        ),
    ]

    return Brief(
        summary=draft.summary,
        insights=insights,
        recommendations=Recommendation(
            title=draft.recommended_title,
            salary_band=_format_salary_band(salary),
            top_skills=[s["name"] for s in top_skills[:5]],
        ),
        outlook=stats.get("outlook", "Competitive"),
        outlook_reason=stats.get("outlook_reason", ""),
        run_notes=_build_run_notes(state, stats),
        data_source="Adzuna Jobs API",
    )


def _find_unverified_numbers(brief_dict: dict[str, Any], allowed: set[str]) -> list[str]:
    texts: list[str] = [
        brief_dict.get("summary", ""),
        brief_dict.get("outlook_reason", ""),
        (brief_dict.get("recommendations") or {}).get("salary_band", ""),
    ]
    for ins in brief_dict.get("insights") or []:
        texts.append(ins.get("text", ""))

    bad: list[str] = []
    for text in texts:
        for match in _NUMBER_TOKEN_RE.findall(text):
            normalized = match.replace(",", "")
            if match not in allowed and normalized not in allowed:
                bad.append(match)
    return bad


def write_brief(state: AgentState) -> dict[str, Any]:
    """Generate structured Brief from code-computed stats."""
    stats = state.get("stats") or {}
    req = state.get("request") or {}

    compact_stats = {k: v for k, v in stats.items() if k != "posting_lookup"}
    prompt_payload = {"request": req, "stats": compact_stats}

    try:
        llm = get_structured_llm(BriefNarrativeDraft)
        draft = llm.invoke(
            [
                SystemMessage(content=WRITE_BRIEF_SYSTEM_PROMPT),
                HumanMessage(content=json.dumps(prompt_payload, ensure_ascii=False)),
            ]
        )
        brief = _draft_to_brief(draft, state, stats)
        log_msg = "write_brief: generated structured Brief via LLM"
    except Exception as exc:
        brief = _template_brief(state, stats)
        log_msg = f"write_brief: LLM failed ({type(exc).__name__}); used deterministic template"

    return {
        "brief": brief.model_dump(),
        "run_log": [log_msg],
    }


def verify_numbers(state: AgentState) -> dict[str, Any]:
    """Reject any number in brief prose not present in stats; retry once, then template."""
    stats = state.get("stats") or {}
    brief_dict = dict(state.get("brief") or {})
    allowed = set(stats.get("allowed_numbers") or [])

    bad = _find_unverified_numbers(brief_dict, allowed)
    if not bad:
        return {
            "run_log": ["verify_numbers: all numbers verified against stats"],
        }

    # Retry once with explicit feedback
    req = state.get("request") or {}
    compact_stats = {k: v for k, v in stats.items() if k != "posting_lookup"}
    retry_payload = {
        "request": req,
        "stats": compact_stats,
        "rejected_numbers": bad,
        "instruction": "Rewrite without any numbers outside stats.",
    }
    try:
        llm = get_structured_llm(BriefNarrativeDraft)
        draft = llm.invoke(
            [
                SystemMessage(content=WRITE_BRIEF_SYSTEM_PROMPT),
                HumanMessage(content=json.dumps(retry_payload, ensure_ascii=False)),
            ]
        )
        retried_brief = _draft_to_brief(draft, state, stats).model_dump()
        bad_after_retry = _find_unverified_numbers(retried_brief, allowed)
        if not bad_after_retry:
            return {
                "brief": retried_brief,
                "run_log": [
                    f"verify_numbers: caught unverified {bad}; retry succeeded"
                ],
            }
    except Exception:
        pass

    fallback = _template_brief(state, stats).model_dump()
    return {
        "brief": fallback,
        "run_log": [
            f"verify_numbers: caught unverified {bad}; fell back to deterministic template"
        ],
    }


def insufficient_brief(state: AgentState) -> dict[str, Any]:
    """Return an honest Insufficient data brief when 0 postings remain after 2 retries."""
    req = state.get("request") or {}
    role = req.get("role", "Target Role")
    location = req.get("location", "Target Location")
    stats = {
        "total_matching_count": state.get("total_matching_count", 0),
        "cleaned_count": 0,
        "distinct_employers": 0,
        "skills_visible_count": 0,
        "salary": {
            "currency": req.get("currency") or "USD",
            "period": "annual",
            "disclosed_count": 0,
            "total_postings": 0,
            "predicted_excluded_count": 0,
            "p25": None,
            "median": None,
            "p75": None,
            "confidence": None,
            "posting_ids": [],
        },
        "top_skills": [],
        "top_employers": [],
        "posting_lookup": {},
        "allowed_numbers": ["0"],
    }
    brief = Brief(
        summary=(
            f"Insufficient data: 0 relevant postings were found for {role} in {location} "
            "on Adzuna after broadening retries."
        ),
        insights=[
            Insight(
                text="Not enough data: 0 relevant job postings matched after broadening.",
                confidence="Low",
                n=0,
                posting_ids=[],
            )
        ],
        recommendations=Recommendation(
            title=role,
            salary_band="Not enough disclosed salary data",
            top_skills=[],
        ),
        outlook="Insufficient data",
        outlook_reason="Zero relevant postings remained after search and broadening retries.",
        run_notes=_build_run_notes(state, stats),
        data_source="Adzuna Jobs API",
    )
    return {
        "stats": stats,
        "brief": brief.model_dump(),
        "run_log": ["insufficient_brief: returned honest Insufficient data brief"],
    }
