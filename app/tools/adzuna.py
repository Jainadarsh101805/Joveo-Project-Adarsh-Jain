"""Adzuna Jobs API client, disk cache, retry logic, and LangChain @tool."""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Callable

import httpx
from langchain_core.tools import tool

from app.config import (
    COUNTRY_CURRENCIES,
    LOCATION_COUNTRY_HINTS,
    Settings,
    get_settings,
)
from app.schemas import JobPosting, SearchJobsResult


class AdzunaConfigError(RuntimeError):
    """Raised when required Adzuna credentials are missing."""


class AdzunaAPIError(RuntimeError):
    """Raised when the Adzuna API fails after configured retries."""


def resolve_country(location: str, explicit_country: str | None = None) -> str:
    """Resolve a 2-letter Adzuna country code from an explicit code or location text."""
    if explicit_country:
        code = explicit_country.strip().lower()
        if code in COUNTRY_CURRENCIES:
            return code
        if code in LOCATION_COUNTRY_HINTS:
            return LOCATION_COUNTRY_HINTS[code]

    normalized = re.sub(r"[^a-z0-9\s]", " ", location.lower())
    tokens = normalized.split()

    # Check multi-word phrases first, then single tokens
    for phrase, code in sorted(
        LOCATION_COUNTRY_HINTS.items(), key=lambda kv: len(kv[0]), reverse=True
    ):
        if " " in phrase and phrase in normalized:
            return code
        if phrase in tokens:
            return code

    return "us"


def _parse_predicted_flag(value: Any) -> bool:
    """Normalize Adzuna's salary_is_predicted field ('0'/'1', 0/1, bool)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return int(value) == 1
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return False


def _normalize_posting(raw: dict[str, Any], country: str, fallback_where: str) -> JobPosting:
    """Convert one raw Adzuna result object into a validated JobPosting."""
    company_obj = raw.get("company") if isinstance(raw.get("company"), dict) else {}
    location_obj = raw.get("location") if isinstance(raw.get("location"), dict) else {}

    company_name = str(company_obj.get("display_name") or "Unknown").strip()
    location_name = str(
        location_obj.get("display_name") or fallback_where or country.upper()
    ).strip()

    salary_min = raw.get("salary_min")
    salary_max = raw.get("salary_max")

    return JobPosting(
        id=str(raw.get("id", "")).strip(),
        title=str(raw.get("title") or "").strip(),
        company=company_name,
        location=location_name,
        created=raw.get("created"),
        description=str(raw.get("description") or "").strip(),
        salary_min=float(salary_min) if salary_min is not None else None,
        salary_max=float(salary_max) if salary_max is not None else None,
        salary_is_predicted=_parse_predicted_flag(raw.get("salary_is_predicted", 0)),
        currency=COUNTRY_CURRENCIES.get(country, "USD"),
        contract_type=raw.get("contract_type"),
        contract_time=raw.get("contract_time"),
        redirect_url=raw.get("redirect_url"),
        source="Adzuna Jobs API",
        country=country,
    )


class AdzunaClient:
    """HTTP client for Adzuna job search with disk caching and backoff retries."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self._external_client = http_client
        self._sleep = sleep_fn

    def _require_credentials(self) -> tuple[str, str]:
        app_id = self.settings.adzuna_app_id.strip()
        app_key = self.settings.adzuna_app_key.strip()
        if not app_id or not app_key or app_id.startswith("your_"):
            raise AdzunaConfigError(
                "Missing ADZUNA_APP_ID or ADZUNA_APP_KEY in environment (.env)."
            )
        return app_id, app_key

    def _cache_path(self, country: str, page: int, query_params: dict[str, Any]) -> Path:
        cache_key_payload = {
            "country": country,
            "page": page,
            "params": {k: query_params[k] for k in sorted(query_params)},
        }
        digest = hashlib.sha256(
            json.dumps(cache_key_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return self.settings.adzuna_cache_dir / f"{country}_{digest[:24]}.json"

    def _read_cache(self, path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

        cached_at = cached.get("cached_at", 0)
        if time.time() - cached_at > self.settings.adzuna_cache_ttl_seconds:
            return None
        payload = cached.get("payload")
        return payload if isinstance(payload, dict) else None

    def _write_cache(self, path: Path, payload: dict[str, Any]) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            envelope = {"cached_at": time.time(), "payload": payload}
            path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
        except OSError:
            # Caching is best-effort; never fail a live run on cache write issues.
            pass

    def _retry_delay(self, attempt: int, response: httpx.Response | None = None) -> float:
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                return max(0.1, float(retry_after))
        return self.settings.adzuna_backoff_base_seconds * (2**attempt)

    def _request_with_retries(
        self, url: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        max_retries = self.settings.adzuna_max_http_retries
        last_error: Exception | None = None

        client_ctx = (
            self._external_client
            if self._external_client is not None
            else httpx.Client(timeout=self.settings.adzuna_timeout_seconds)
        )
        should_close = self._external_client is None

        try:
            for attempt in range(max_retries + 1):
                try:
                    response = client_ctx.get(url, params=params)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    if attempt < max_retries:
                        self._sleep(self._retry_delay(attempt))
                        continue
                    raise AdzunaAPIError(
                        f"Adzuna request timed out or failed after {max_retries + 1} attempts: {type(exc).__name__}"
                    ) from exc

                if response.status_code in (401, 403):
                    raise AdzunaAPIError(
                        f"Adzuna authentication failed with HTTP {response.status_code}. Check ADZUNA_APP_ID and ADZUNA_APP_KEY."
                    )

                if response.status_code == 429 or 500 <= response.status_code < 600:
                    last_error = AdzunaAPIError(
                        f"Adzuna returned HTTP {response.status_code}"
                    )
                    if attempt < max_retries:
                        self._sleep(self._retry_delay(attempt, response))
                        continue
                    raise AdzunaAPIError(
                        f"Adzuna failed with HTTP {response.status_code} after {max_retries + 1} attempts."
                    )

                if response.status_code >= 400:
                    raise AdzunaAPIError(
                        f"Adzuna returned unexpected HTTP {response.status_code}."
                    )

                try:
                    data = response.json()
                except ValueError as exc:
                    raise AdzunaAPIError("Adzuna returned invalid JSON.") from exc

                if not isinstance(data, dict):
                    raise AdzunaAPIError("Adzuna JSON root must be an object.")
                return data
        finally:
            if should_close:
                client_ctx.close()

        raise AdzunaAPIError(f"Adzuna request failed: {last_error}")

    def search(
        self,
        what: str,
        where: str = "",
        country: str | None = None,
        max_days_old: int = 30,
        results_per_page: int = 50,
        page: int = 1,
        use_cache: bool = True,
    ) -> SearchJobsResult:
        """Search Adzuna job postings and return normalized SearchJobsResult."""
        resolved_country = resolve_country(where, country)
        clamped_rpp = max(1, min(results_per_page, self.settings.adzuna_max_results_per_page))
        clamped_page = max(1, page)

        query_params: dict[str, Any] = {
            "what": what.strip(),
            "results_per_page": clamped_rpp,
            "max_days_old": max(1, max_days_old),
        }
        if where.strip():
            query_params["where"] = where.strip()

        cache_path = self._cache_path(resolved_country, clamped_page, query_params)
        from_cache = False
        raw_payload: dict[str, Any] | None = None

        if use_cache:
            raw_payload = self._read_cache(cache_path)
            if raw_payload is not None:
                from_cache = True

        if raw_payload is None:
            app_id, app_key = self._require_credentials()
            url = f"{self.settings.adzuna_base_url}/{resolved_country}/search/{clamped_page}"
            auth_params = {
                **query_params,
                "app_id": app_id,
                "app_key": app_key,
                "content-type": "application/json",
            }
            raw_payload = self._request_with_retries(url, auth_params)
            if use_cache:
                self._write_cache(cache_path, raw_payload)

        raw_results = raw_payload.get("results") or []
        postings = [
            _normalize_posting(item, resolved_country, where)
            for item in raw_results
            if isinstance(item, dict)
        ]
        total_count = int(raw_payload.get("count") or len(postings))

        return SearchJobsResult(
            source="Adzuna Jobs API",
            query_used=what.strip(),
            where_used=where.strip(),
            country=resolved_country,
            page=clamped_page,
            total_matching_count=total_count,
            returned_count=len(postings),
            from_cache=from_cache,
            postings=postings,
        )


@tool("search_jobs")
def search_jobs(
    what: str,
    where: str = "",
    country: str | None = None,
    max_days_old: int = 30,
    results_per_page: int = 50,
    page: int = 1,
) -> dict[str, Any]:
    """Search real job postings from the Adzuna Jobs API.

    Args:
        what: Job title or keywords to search (e.g., "Data Analyst", "Backend Engineer").
        where: City, state, or region name (e.g., "Bangalore", "Austin, Texas").
        country: Optional 2-letter Adzuna country code ("in" for India, "us" for USA, "gb" for UK).
        max_days_old: Only include postings created within this many days (1-90).
        results_per_page: Number of postings to fetch on this page (1-50).
        page: 1-based result page index.

    Returns:
        Dictionary with source attribution, total matching count, cache status, and normalized postings.
    """
    client = AdzunaClient()
    result = client.search(
        what=what,
        where=where,
        country=country,
        max_days_old=max_days_old,
        results_per_page=results_per_page,
        page=page,
    )
    return result.model_dump()
