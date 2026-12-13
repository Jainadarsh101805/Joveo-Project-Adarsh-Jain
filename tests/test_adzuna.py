"""Unit tests for the Adzuna client, caching, retry behavior, and LangChain @tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.tools.adzuna import (
    AdzunaAPIError,
    AdzunaClient,
    AdzunaConfigError,
    resolve_country,
    search_jobs,
)


def _make_settings(tmp_path: Path, app_id: str = "test_id", app_key: str = "test_key") -> Settings:
    return Settings(
        adzuna_app_id=app_id,
        adzuna_app_key=app_key,
        adzuna_cache_dir=tmp_path / "cache",
        adzuna_max_http_retries=2,
        adzuna_backoff_base_seconds=0.01,
    )


def _sample_adzuna_payload() -> dict[str, Any]:
    return {
        "count": 42,
        "results": [
            {
                "id": "101",
                "title": "Senior Data Analyst",
                "company": {"display_name": "Acme Analytics"},
                "location": {"display_name": "Bangalore, Karnataka"},
                "created": "2026-12-10T09:00:00Z",
                "description": "SQL, Python, and Tableau required.",
                "salary_min": 1200000,
                "salary_max": 1800000,
                "salary_is_predicted": "0",
                "contract_time": "full_time",
                "redirect_url": "https://www.adzuna.in/jobs/land/ad/101",
            },
            {
                "id": "102",
                "title": "Data Analyst",
                "company": {"display_name": "Beta Corp"},
                "location": {"display_name": "Bangalore"},
                "created": "2026-12-11T09:00:00Z",
                "description": "Power BI and Excel.",
                "salary_min": 900000,
                "salary_max": 1100000,
                "salary_is_predicted": 1,
            },
        ],
    }


def test_resolve_country_hints() -> None:
    assert resolve_country("Bangalore") == "in"
    assert resolve_country("Austin, Texas") == "us"
    assert resolve_country("London") == "gb"
    assert resolve_country("Hyderabad", explicit_country="in") == "in"


def test_missing_credentials_raises_config_error(tmp_path: Path) -> None:
    client = AdzunaClient(settings=_make_settings(tmp_path, app_id="", app_key=""))
    with pytest.raises(AdzunaConfigError):
        client.search(what="Data Analyst", where="Bangalore")


def test_search_normalizes_postings_and_uses_disk_cache(tmp_path: Path) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert "/v1/api/jobs/in/search/1" in str(request.url)
        return httpx.Response(200, json=_sample_adzuna_payload())

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = AdzunaClient(
        settings=_make_settings(tmp_path),
        http_client=http_client,
        sleep_fn=lambda _: None,
    )

    first = client.search(what="Data Analyst", where="Bangalore")
    assert calls == 1
    assert first.from_cache is False
    assert first.country == "in"
    assert first.total_matching_count == 42
    assert first.returned_count == 2
    assert first.postings[0].salary_is_predicted is False
    assert first.postings[1].salary_is_predicted is True
    assert first.postings[0].currency == "INR"

    # Second identical search hits disk cache without calling HTTP again
    second = client.search(what="Data Analyst", where="Bangalore")
    assert calls == 1
    assert second.from_cache is True
    assert len(second.postings) == 2


def test_retries_on_429_and_timeout(tmp_path: Path) -> None:
    attempts = 0
    sleeps: list[float] = []

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ReadTimeout("timed out")
        if attempts == 2:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json=_sample_adzuna_payload())

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = AdzunaClient(
        settings=_make_settings(tmp_path),
        http_client=http_client,
        sleep_fn=sleeps.append,
    )

    result = client.search(what="Engineer", where="Texas", use_cache=False)
    assert attempts == 3
    assert len(sleeps) == 2
    assert result.country == "us"
    assert result.returned_count == 2


def test_exhausted_500_raises_api_error(tmp_path: Path) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = AdzunaClient(
        settings=_make_settings(tmp_path),
        http_client=http_client,
        sleep_fn=lambda _: None,
    )

    with pytest.raises(AdzunaAPIError, match="HTTP 503"):
        client.search(what="Engineer", where="Texas", use_cache=False)


def test_search_jobs_langchain_tool_metadata() -> None:
    assert search_jobs.name == "search_jobs"
    assert "what" in search_jobs.args
    assert "where" in search_jobs.args
