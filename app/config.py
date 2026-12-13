"""Centralized configuration and tunable thresholds for Talent Market Scout."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class ConfidenceThresholds:
    """Evidence-count thresholds for confidence badges."""

    high_min: int = 30
    medium_min: int = 10
    pay_iqr_spread_penalty_ratio: float = 0.6


@dataclass(frozen=True)
class OutlookThresholds:
    """Demand-side thresholds for classifying hiring outlook."""

    hard_to_fill_min_total_matches: int = 150
    hard_to_fill_min_stale_share: float = 0.35
    competitive_min_distinct_employers: int = 12
    competitive_min_total_matches: int = 40
    stale_posting_days: int = 30


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    # LLM configuration
    gemini_api_key: str = field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY", "")
    )
    primary_model: str = field(
        default_factory=lambda: os.getenv("PRIMARY_MODEL", "gemini-3.5-flash")
    )
    fallback_model: str = field(
        default_factory=lambda: os.getenv("FALLBACK_MODEL", "gemini-3.5-flash-lite")
    )

    # Adzuna API configuration
    adzuna_app_id: str = field(default_factory=lambda: os.getenv("ADZUNA_APP_ID", ""))
    adzuna_app_key: str = field(default_factory=lambda: os.getenv("ADZUNA_APP_KEY", ""))
    adzuna_base_url: str = "https://api.adzuna.com/v1/api/jobs"
    adzuna_timeout_seconds: float = 15.0
    adzuna_max_http_retries: int = 3
    adzuna_backoff_base_seconds: float = 1.0
    adzuna_max_results_per_page: int = 50
    adzuna_cache_dir: Path = field(
        default_factory=lambda: Path(os.getenv("ADZUNA_CACHE_DIR", ".cache/adzuna"))
    )
    preferences_db_path: Path = field(
        default_factory=lambda: Path(os.getenv("PREFERENCES_DB_PATH", ".cache/preferences.sqlite"))
    )
    adzuna_cache_ttl_seconds: int = 6 * 3600  # 6 hours

    # Graph / agent limits
    max_clarification_rounds: int = 2
    max_clarification_questions: int = 3
    max_broaden_retries: int = 2
    min_postings_threshold: int = 10
    max_tool_calls_per_run: int = 12
    analysis_batch_size: int = 200

    # Compensation rules
    min_disclosed_salaries_for_band: int = 5
    annual_hours_assumption: int = 2080
    annual_months_assumption: int = 12
    # Fixed reference FX rates to USD/INR with explicit date for transparency
    fx_rates_to_usd: dict[str, float] = field(
        default_factory=lambda: {
            "USD": 1.0,
            "INR": 1.0 / 85.0,
            "GBP": 1.27,
            "EUR": 1.08,
        }
    )
    fx_rate_date: str = "2026-12-01"

    # Threshold groups
    confidence: ConfidenceThresholds = field(default_factory=ConfidenceThresholds)
    outlook: OutlookThresholds = field(default_factory=OutlookThresholds)


COUNTRY_CURRENCIES: dict[str, str] = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
}

LOCATION_COUNTRY_HINTS: dict[str, str] = {
    "india": "in",
    "in": "in",
    "bangalore": "in",
    "bengaluru": "in",
    "hyderabad": "in",
    "mumbai": "in",
    "pune": "in",
    "chennai": "in",
    "delhi": "in",
    "gurgaon": "in",
    "gurugram": "in",
    "noida": "in",
    "kolkata": "in",
    "us": "us",
    "usa": "us",
    "united states": "us",
    "texas": "us",
    "austin": "us",
    "dallas": "us",
    "houston": "us",
    "san antonio": "us",
    "california": "us",
    "new york": "us",
    "seattle": "us",
    "uk": "gb",
    "gb": "gb",
    "united kingdom": "gb",
    "london": "gb",
}


def get_settings() -> Settings:
    """Return a fresh Settings snapshot from current environment variables."""
    return Settings()
