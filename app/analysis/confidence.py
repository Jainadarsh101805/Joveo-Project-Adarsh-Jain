"""Confidence level calculation from supporting posting count and spread."""

from __future__ import annotations

from app.config import ConfidenceThresholds, get_settings
from app.schemas import ConfidenceLevel


def confidence_from_n(
    n: int, thresholds: ConfidenceThresholds | None = None
) -> ConfidenceLevel:
    """Map supporting posting count n to High / Medium / Low confidence."""
    cfg = thresholds or get_settings().confidence
    if n >= cfg.high_min:
        return "High"
    if n >= cfg.medium_min:
        return "Medium"
    return "Low"


def downgrade_confidence(level: ConfidenceLevel) -> ConfidenceLevel:
    """Lower confidence by one tier (High -> Medium -> Low)."""
    if level == "High":
        return "Medium"
    return "Low"
