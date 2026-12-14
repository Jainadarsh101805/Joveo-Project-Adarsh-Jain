"""Compensation normalization and percentile calculation (pure code, zero LLM)."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.confidence import confidence_from_n, downgrade_confidence
from app.config import Settings, get_settings
from app.schemas import SalaryStats

# Plausible annual salary bounds per currency after period normalization
_PLAUSIBLE_ANNUAL_BOUNDS: dict[str, tuple[float, float]] = {
    "USD": (15_000.0, 1_000_000.0),
    "INR": (120_000.0, 25_000_000.0),
    "GBP": (15_000.0, 800_000.0),
    "EUR": (15_000.0, 800_000.0),
    "CAD": (20_000.0, 1_000_000.0),
    "AUD": (25_000.0, 1_000_000.0),
    "SGD": (20_000.0, 900_000.0),
    "NZD": (25_000.0, 900_000.0),
}

_HOURLY_PATTERN = re.compile(r"\b(per\s+hour|/\s*hr|/\s*hour|hourly)\b", re.IGNORECASE)
_MONTHLY_PATTERN = re.compile(r"\b(per\s+month|/\s*month|/\s*mo|monthly)\b", re.IGNORECASE)


def percentile(sorted_values: list[float], p: float) -> float:
    """Compute linear-interpolated percentile (0 <= p <= 100) on a non-empty sorted list."""
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


def _annualize_amount(
    amount: float,
    currency: str,
    text: str,
    settings: Settings,
) -> float:
    """Normalize hourly or monthly pay figures to an annual figure."""
    if amount <= 0:
        return amount

    # Explicit or obvious hourly pay (e.g., $20-$95/hr or <= 300 in USD/GBP/EUR)
    if _HOURLY_PATTERN.search(text) or (currency != "INR" and amount <= 300):
        return amount * settings.annual_hours_assumption

    # Explicit monthly pay
    if _MONTHLY_PATTERN.search(text) and (
        (currency == "INR" and amount < 1_000_000) or (currency != "INR" and amount < 25_000)
    ):
        return amount * settings.annual_months_assumption

    return amount


def _convert_currency(
    amount: float,
    from_currency: str,
    to_currency: str,
    settings: Settings,
) -> tuple[float, bool]:
    """Convert amount between supported currencies using configured reference FX rates."""
    src = (from_currency or "USD").upper()
    dst = (to_currency or "USD").upper()
    if src == dst:
        return amount, False

    rates = settings.fx_rates_to_usd
    if src not in rates or dst not in rates:
        return amount, False

    usd_value = amount * rates[src]
    return usd_value / rates[dst], True


def compute_salary_stats(
    postings: list[dict[str, Any]],
    target_currency: str,
    settings: Settings | None = None,
) -> SalaryStats:
    """Compute median, P25, P75, and confidence from non-predicted, plausible salaries."""
    cfg = settings or get_settings()
    dst_currency = target_currency.upper()

    predicted_excluded = 0
    disclosed_values: list[float] = []
    disclosed_ids: list[str] = []
    converted_any = False
    fx_pairs_used: set[str] = set()

    for p in postings:
        if p.get("salary_is_predicted"):
            predicted_excluded += 1
            continue

        s_min = p.get("salary_min")
        s_max = p.get("salary_max")
        if s_min is None and s_max is None:
            continue

        if s_min is not None and s_max is not None:
            midpoint = (float(s_min) + float(s_max)) / 2.0
        else:
            midpoint = float(s_min if s_min is not None else s_max)

        src_currency = str(p.get("currency") or dst_currency).upper()
        text = f"{p.get('title', '')} {p.get('description', '')}"
        annual = _annualize_amount(midpoint, src_currency, text, cfg)

        low, high = _PLAUSIBLE_ANNUAL_BOUNDS.get(src_currency, (10_000.0, 2_000_000.0))
        if annual < low or annual > high:
            continue

        converted, did_convert = _convert_currency(annual, src_currency, dst_currency, cfg)
        if did_convert:
            converted_any = True
            fx_pairs_used.add(f"{src_currency}->{dst_currency}")

        disclosed_values.append(round(converted, 2))
        if p.get("id"):
            disclosed_ids.append(str(p["id"]))

    fx_note: str | None = None
    if converted_any:
        pairs = ", ".join(sorted(fx_pairs_used))
        fx_note = (
            f"Converted {pairs} using fixed reference FX rates "
            f"(as of {cfg.fx_rate_date})."
        )

    n = len(disclosed_values)
    if n < cfg.min_disclosed_salaries_for_band:
        return SalaryStats(
            currency=dst_currency,
            disclosed_count=n,
            total_postings=len(postings),
            predicted_excluded_count=predicted_excluded,
            p25=None,
            median=None,
            p75=None,
            confidence=None,
            posting_ids=disclosed_ids,
            fx_note=fx_note,
        )

    sorted_vals = sorted(disclosed_values)
    p25 = round(percentile(sorted_vals, 25.0), 2)
    med = round(percentile(sorted_vals, 50.0), 2)
    p75 = round(percentile(sorted_vals, 75.0), 2)

    conf = confidence_from_n(n, cfg.confidence)
    if med > 0 and ((p75 - p25) / med) > cfg.confidence.pay_iqr_spread_penalty_ratio:
        conf = downgrade_confidence(conf)

    return SalaryStats(
        currency=dst_currency,
        disclosed_count=n,
        total_postings=len(postings),
        predicted_excluded_count=predicted_excluded,
        p25=p25,
        median=med,
        p75=p75,
        confidence=conf,
        posting_ids=disclosed_ids,
        fx_note=fx_note,
    )
