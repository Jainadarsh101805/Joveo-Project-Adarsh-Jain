"""Demand-side hiring outlook classifier using configurable thresholds."""

from __future__ import annotations

from app.config import OutlookThresholds, get_settings
from app.schemas import OutlookLabel


def compute_outlook(
    total_matching_count: int,
    distinct_employers: int,
    stale_over_30d_share: float,
    cleaned_count: int,
    thresholds: OutlookThresholds | None = None,
) -> tuple[OutlookLabel, str]:
    """Classify demand-side hiring outlook and return a grounded one-line reason."""
    if cleaned_count == 0:
        return (
            "Insufficient data",
            "Zero relevant postings remained after search and broadening retries.",
        )

    cfg = thresholds or get_settings().outlook
    stale_pct = round(stale_over_30d_share * 100.0, 1)

    if (
        total_matching_count >= cfg.hard_to_fill_min_total_matches
        and stale_over_30d_share >= cfg.hard_to_fill_min_stale_share
    ):
        return (
            "Hard to fill",
            f"High demand ({total_matching_count} matching postings) with {stale_pct}% open >30 days (demand-side estimate).",
        )

    if (
        distinct_employers >= cfg.competitive_min_distinct_employers
        or total_matching_count >= cfg.competitive_min_total_matches
    ):
        return (
            "Competitive",
            f"{distinct_employers} distinct employers across {total_matching_count} matching postings competing for similar talent (demand-side estimate).",
        )

    return (
        "Favourable",
        f"Moderate demand ({total_matching_count} matching postings across {distinct_employers} employers; demand-side estimate).",
    )
