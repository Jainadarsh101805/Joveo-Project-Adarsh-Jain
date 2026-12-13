"""Export the structured Brief object to JSON and client-ready Markdown."""

from __future__ import annotations

import json
from typing import Any

from app.schemas import Brief


def brief_to_json(brief: Brief, stats: dict[str, Any] | None = None) -> str:
    """Serialize Brief (and optional proof stats) to formatted JSON."""
    payload: dict[str, Any] = brief.model_dump()
    if stats is not None:
        payload["evidence_stats"] = {
            "total_matching_count": stats.get("total_matching_count", 0),
            "cleaned_count": stats.get("cleaned_count", 0),
            "distinct_employers": stats.get("distinct_employers", 0),
            "skills_visible_count": stats.get("skills_visible_count", 0),
            "stale_over_30d_count": stats.get("stale_over_30d_count", 0),
            "all_posting_ids": stats.get("all_posting_ids", []),
            "salary": stats.get("salary"),
            "top_skills": stats.get("top_skills", []),
            "top_employers": stats.get("top_employers", []),
            "posting_lookup": stats.get("posting_lookup", {}),
        }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def brief_to_markdown(brief: Brief, stats: dict[str, Any] | None = None) -> str:
    """Render a client-ready Markdown brief from the exact Brief object."""
    lines: list[str] = [
        "# Talent Market Brief",
        "",
        f"**Data Source:** {brief.data_source}  ",
        f"**Hiring Outlook:** `{brief.outlook}` — {brief.outlook_reason}",
        "",
        "## Summary",
        brief.summary,
        "",
        "## Key Insights",
    ]

    if brief.insights:
        for ins in brief.insights:
            lines.append(
                f"- **[{ins.confidence} confidence | n={ins.n}]** {ins.text}"
            )
    else:
        lines.append("- Not enough data to generate verified insights.")

    lines.extend(
        [
            "",
            "## Recommendations",
            f"- **Suggested Title:** {brief.recommendations.title}",
            f"- **Salary Band:** {brief.recommendations.salary_band}",
            "- **Top Skills to Lead With:** "
            + (
                ", ".join(brief.recommendations.top_skills)
                if brief.recommendations.top_skills
                else "Not enough data"
            ),
        ]
    )

    if stats:
        salary = stats.get("salary") or {}
        top_skills = stats.get("top_skills") or []
        cleaned = stats.get("cleaned_count", 0)
        visible = stats.get("skills_visible_count", 0)
        lines.extend(
            [
                "",
                "## Market Snapshot (Code-Computed)",
                f"- **Postings Analysed:** {cleaned} (Total matching on Adzuna: {stats.get('total_matching_count', 0)})",
                f"- **Distinct Employers:** {stats.get('distinct_employers', 0)}",
                f"- **Skill Coverage:** Skills visible in {visible} of {cleaned} postings",
            ]
        )
        if salary.get("median") is not None:
            cur = salary.get("currency", "USD")
            lines.append(
                f"- **Annual Compensation ({cur}, n={salary.get('disclosed_count')} | {salary.get('confidence')} confidence):** "
                f"P25 {salary['p25']:,.0f} | Median {salary['median']:,.0f} | P75 {salary['p75']:,.0f}"
            )
        else:
            lines.append(
                f"- **Annual Compensation:** Not enough disclosed salary data "
                f"(disclosed={salary.get('disclosed_count', 0)}, predicted excluded={salary.get('predicted_excluded_count', 0)})."
            )
        if top_skills:
            lines.append("- **Top Skills Breakdown:**")
            for sk in top_skills[:8]:
                lines.append(
                    f"  - {sk['name']}: {sk['count']}/{sk['denominator']} postings ({sk['share_pct']}%)"
                )

    lines.extend(["", "## Run Notes"])
    for note in brief.run_notes:
        lines.append(f"- {note}")

    return "\n".join(lines).strip() + "\n"
