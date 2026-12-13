"""Parallel batch analysis (Send) and deterministic stats merging nodes."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.analysis.confidence import confidence_from_n
from app.analysis.outlook import compute_outlook
from app.analysis.salary import compute_salary_stats
from app.analysis.skills import (
    _compile_alias_patterns,
    extract_skills_from_text,
    load_skill_aliases,
)
from app.config import COUNTRY_CURRENCIES, get_settings
from app.llm import get_structured_llm
from app.prompts.analysis import BATCH_ANALYSIS_SYSTEM_PROMPT
from app.schemas import SkillStat
from app.state import AgentState


class BatchThemes(BaseModel):
    """Qualitative themes extracted from a batch of postings."""

    key_themes: list[str] = Field(default_factory=list)
    seniority_mix: str = Field(default="Not specified")


def analyse_batch(state: dict[str, Any]) -> dict[str, Any]:
    """Analyse one batch of up to 200 postings (invoked in parallel via Send)."""
    batch_index = int(state.get("batch_index", 0))
    batch_postings: list[dict[str, Any]] = state.get("batch_postings") or []

    aliases_map = load_skill_aliases()
    compiled = _compile_alias_patterns(aliases_map)

    posting_skills: dict[str, list[str]] = {}
    posting_ids: list[str] = []

    for idx, p in enumerate(batch_postings):
        pid = str(p.get("id") or f"b{batch_index}_{idx}")
        posting_ids.append(pid)
        text = f"{p.get('title', '')}\n{p.get('description', '')}"
        posting_skills[pid] = extract_skills_from_text(text, compiled)

    themes_list: list[str] = []
    seniority_mix = "Not specified"
    if batch_postings:
        sample_snippets = [
            {
                "id": p.get("id"),
                "title": p.get("title"),
                "company": p.get("company"),
                "snippet": str(p.get("description") or "")[:240],
            }
            for p in batch_postings[:25]
        ]
        try:
            llm = get_structured_llm(BatchThemes)
            themes = llm.invoke(
                [
                    SystemMessage(content=BATCH_ANALYSIS_SYSTEM_PROMPT),
                    HumanMessage(content=json.dumps(sample_snippets, ensure_ascii=False)),
                ]
            )
            themes_list = themes.key_themes[:4]
            seniority_mix = themes.seniority_mix
        except Exception:
            # Qualitative summary is optional; deterministic stats never fail on LLM hiccups
            themes_list = []

    return {
        "batch_results": [
            {
                "batch_index": batch_index,
                "posting_ids": posting_ids,
                "posting_skills": posting_skills,
                "themes": themes_list,
                "seniority_mix": seniority_mix,
            }
        ],
        "run_log": [
            f"analyse_batch[{batch_index}]: analysed {len(batch_postings)} posting(s)"
        ],
    }


def _is_older_than_days(created_str: str | None, days: int, now: datetime) -> bool:
    if not created_str:
        return False
    try:
        dt = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (now - dt).total_seconds() > days * 86400
    except ValueError:
        return False


def _collect_allowed_numbers(stats: dict[str, Any]) -> list[str]:
    """Build exact string representations of every number computed in stats."""
    nums: set[str] = set()

    def add_num(val: int | float | None) -> None:
        if val is None:
            return
        if isinstance(val, int) or float(val).is_integer():
            iv = int(round(float(val)))
            nums.add(str(iv))
            nums.add(f"{iv:,}")
        else:
            fv = float(val)
            nums.add(f"{fv:.1f}")
            nums.add(f"{fv:.2f}")
            nums.add(f"{fv:,.0f}")
            nums.add(f"{round(fv)}")
            nums.add(f"{round(fv):,}")

    for key in (
        "total_matching_count",
        "cleaned_count",
        "distinct_employers",
        "stale_over_30d_count",
        "skills_visible_count",
    ):
        add_num(stats.get(key))

    stale_share = stats.get("stale_over_30d_share", 0.0)
    add_num(round(float(stale_share) * 100.0, 1))
    add_num(30)  # "30 days" threshold reference

    salary = stats.get("salary") or {}
    for key in ("disclosed_count", "total_postings", "predicted_excluded_count", "p25", "median", "p75"):
        add_num(salary.get(key))

    for emp in stats.get("top_employers") or []:
        add_num(emp.get("count"))

    for sk in stats.get("top_skills") or []:
        add_num(sk.get("count"))
        add_num(sk.get("share_pct"))
        add_num(sk.get("denominator"))

    return sorted(nums)


def merge_stats(state: AgentState) -> dict[str, Any]:
    """Merge parallel batch outputs by posting ID and compute all market numbers."""
    settings = get_settings()
    postings = state.get("postings") or []
    batch_results = state.get("batch_results") or []
    req = state.get("request") or {}
    plan = state.get("search_plan") or {}

    country = str(plan.get("country") or "us").lower()
    target_currency = str(req.get("currency") or COUNTRY_CURRENCIES.get(country, "USD")).upper()

    # Merge skill extractions by posting_id
    merged_posting_skills: dict[str, list[str]] = {}
    batch_themes: list[str] = []
    for br in batch_results:
        for pid, skills in (br.get("posting_skills") or {}).items():
            merged_posting_skills[pid] = skills
        for theme in br.get("themes") or []:
            if theme not in batch_themes:
                batch_themes.append(theme)

    total = len(postings)
    skill_to_ids: dict[str, list[str]] = {}
    skills_visible_count = 0
    employer_to_ids: dict[str, list[str]] = {}
    stale_ids: list[str] = []
    posting_lookup: dict[str, dict[str, Any]] = {}
    all_posting_ids: list[str] = []

    now = datetime.now(timezone.utc)
    for idx, p in enumerate(postings):
        pid = str(p.get("id") or f"p_{idx}")
        all_posting_ids.append(pid)
        posting_lookup[pid] = {
            "id": pid,
            "title": p.get("title", ""),
            "company": p.get("company", "Unknown"),
            "location": p.get("location", ""),
            "created": p.get("created"),
            "salary_min": p.get("salary_min"),
            "salary_max": p.get("salary_max"),
            "salary_is_predicted": p.get("salary_is_predicted", False),
            "currency": p.get("currency"),
            "redirect_url": p.get("redirect_url"),
            "description": str(p.get("description") or "")[:360],
        }

        skills = merged_posting_skills.get(pid, [])
        if skills:
            skills_visible_count += 1
        for sk in skills:
            skill_to_ids.setdefault(sk, []).append(pid)

        comp = str(p.get("company") or "Unknown").strip()
        if comp and comp.lower() != "unknown":
            employer_to_ids.setdefault(comp, []).append(pid)

        if _is_older_than_days(p.get("created"), settings.outlook.stale_posting_days, now):
            stale_ids.append(pid)

    top_skills = [
        SkillStat(
            name=sk,
            count=len(ids),
            share_pct=round((len(ids) / total) * 100.0, 1) if total > 0 else 0.0,
            denominator=total,
            posting_ids=ids,
        ).model_dump()
        for sk, ids in sorted(skill_to_ids.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))[:12]
    ]

    top_employers = [
        {"name": name, "count": len(ids), "posting_ids": ids}
        for name, ids in sorted(employer_to_ids.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))[:8]
    ]

    distinct_employers = len(employer_to_ids)
    stale_count = len(stale_ids)
    stale_share = round(stale_count / total, 4) if total > 0 else 0.0
    total_matching = max(int(state.get("total_matching_count") or 0), total)

    salary_stats = compute_salary_stats(postings, target_currency=target_currency, settings=settings)
    outlook_label, outlook_reason = compute_outlook(
        total_matching_count=total_matching,
        distinct_employers=distinct_employers,
        stale_over_30d_share=stale_share,
        cleaned_count=total,
        thresholds=settings.outlook,
    )

    stats: dict[str, Any] = {
        "total_matching_count": total_matching,
        "cleaned_count": total,
        "overall_confidence": confidence_from_n(total, settings.confidence),
        "all_posting_ids": all_posting_ids,
        "distinct_employers": distinct_employers,
        "top_employers": top_employers,
        "stale_over_30d_count": stale_count,
        "stale_over_30d_share": stale_share,
        "stale_posting_ids": stale_ids,
        "skills_visible_count": skills_visible_count,
        "top_skills": top_skills,
        "salary": salary_stats.model_dump(),
        "outlook": outlook_label,
        "outlook_reason": outlook_reason,
        "batch_themes": batch_themes[:6],
        "posting_lookup": posting_lookup,
    }
    stats["allowed_numbers"] = _collect_allowed_numbers(stats)

    return {
        "stats": stats,
        "run_log": [
            f"merge_stats: cleaned={total}, employers={distinct_employers}, "
            f"disclosed_pay={salary_stats.disclosed_count}, top_skills={len(top_skills)}, outlook={outlook_label}"
        ],
    }
