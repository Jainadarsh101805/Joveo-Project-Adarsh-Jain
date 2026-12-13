"""Unit tests for Phase C: dedupe/cleaning, broaden loop, salary, skills, confidence, outlook."""

from __future__ import annotations

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.analysis.cleaning import clean_and_dedupe_postings
from app.analysis.outlook import compute_outlook
from app.analysis.salary import compute_salary_stats
from app.analysis.skills import aggregate_skills
from app.graph import build_graph
from app.nodes.clarify import ClarityAssessment
from app.schemas import SearchPlan


def test_cleaning_dedupes_and_filters_irrelevant() -> None:
    raw = [
        {"id": "1", "title": "Data Analyst", "company": "Acme", "location": "Bangalore"},
        {"id": "1", "title": "Data Analyst", "company": "Acme", "location": "Bangalore"},
        {"id": "2", "title": "Data Analyst!", "company": "Acme", "location": "Bangalore"},
        {"id": "3", "title": "Delivery Driver", "company": "FastShip", "location": "Bangalore"},
        {"id": "4", "title": "BI Analyst", "company": "Beta", "location": "Bangalore"},
    ]
    cleaned, metrics = clean_and_dedupe_postings(
        raw, requested_role="Data Analyst", planned_titles=["Data Analyst", "BI Analyst"]
    )
    assert metrics["raw_count"] == 5
    assert metrics["dupes_removed"] == 2
    assert metrics["irrelevant_removed"] == 1
    assert metrics["cleaned_count"] == 2
    assert [p["id"] for p in cleaned] == ["1", "4"]


def test_salary_excludes_predicted_and_requires_five_disclosed() -> None:
    postings = [
        {
            "id": "p1",
            "title": "Data Analyst",
            "description": "",
            "salary_min": 80000,
            "salary_max": 100000,
            "salary_is_predicted": True,
            "currency": "USD",
        },
        {
            "id": "p2",
            "title": "Data Analyst",
            "description": "",
            "salary_min": 90000,
            "salary_max": 110000,
            "salary_is_predicted": False,
            "currency": "USD",
        },
        {
            "id": "p3",
            "title": "Data Analyst",
            "description": "No salary",
            "salary_min": None,
            "salary_max": None,
            "salary_is_predicted": False,
            "currency": "USD",
        },
    ]
    stats = compute_salary_stats(postings, target_currency="USD")
    assert stats.predicted_excluded_count == 1
    assert stats.disclosed_count == 1
    assert stats.p25 is None
    assert stats.median is None
    assert stats.p75 is None
    assert stats.confidence is None


def test_salary_hourly_annualization_and_percentiles() -> None:
    postings = [
        # $50/hr -> $104,000/yr
        {
            "id": "h1",
            "title": "Data Analyst",
            "description": "$40 - $60 per hour",
            "salary_min": 40,
            "salary_max": 60,
            "salary_is_predicted": False,
            "currency": "USD",
        },
        # Implausible $5 -> rejected
        {
            "id": "bad1",
            "title": "Data Analyst",
            "description": "annual",
            "salary_min": 5,
            "salary_max": 5,
            "salary_is_predicted": False,
            "currency": "USD",
        },
        {"id": "a1", "title": "Data Analyst", "description": "", "salary_min": 80000, "salary_max": 80000, "salary_is_predicted": False, "currency": "USD"},
        {"id": "a2", "title": "Data Analyst", "description": "", "salary_min": 90000, "salary_max": 90000, "salary_is_predicted": False, "currency": "USD"},
        {"id": "a3", "title": "Data Analyst", "description": "", "salary_min": 100000, "salary_max": 100000, "salary_is_predicted": False, "currency": "USD"},
        {"id": "a4", "title": "Data Analyst", "description": "", "salary_min": 120000, "salary_max": 120000, "salary_is_predicted": False, "currency": "USD"},
    ]
    stats = compute_salary_stats(postings, target_currency="USD")
    assert stats.disclosed_count == 5
    assert stats.median == 100000.0
    assert stats.p25 == 90000.0
    assert stats.p75 == 104000.0
    assert stats.confidence == "Low"  # n=5 < 10
    assert set(stats.posting_ids) == {"h1", "a1", "a2", "a3", "a4"}


def test_salary_iqr_spread_downgrades_confidence() -> None:
    # 10 postings -> normally Medium, but wide IQR/median > 0.6 downgrades to Low
    salaries = [30000, 35000, 40000, 45000, 50000, 55000, 120000, 130000, 140000, 150000]
    postings = [
        {
            "id": f"s{i}",
            "title": "Engineer",
            "description": "",
            "salary_min": val,
            "salary_max": val,
            "salary_is_predicted": False,
            "currency": "USD",
        }
        for i, val in enumerate(salaries)
    ]
    stats = compute_salary_stats(postings, target_currency="USD")
    assert stats.disclosed_count == 10
    assert stats.confidence == "Low"


def test_skills_alias_merging_and_text_grounding() -> None:
    postings = [
        {
            "id": "p1",
            "title": "Data Engineer",
            "description": "Postgres, PostgreSQL, and PSQL with Python.",
        },
        {
            "id": "p2",
            "title": "Software Engineer",
            "description": "Go and Postgres experience required.",
        },
        {
            "id": "p3",
            "title": "Product Manager",
            "description": "No listed technical keywords here.",
        },
    ]
    skills, visible_count = aggregate_skills(postings)
    assert visible_count == 2
    by_name = {s.name: s for s in skills}
    assert by_name["PostgreSQL"].count == 2
    assert by_name["PostgreSQL"].denominator == 3
    assert by_name["PostgreSQL"].posting_ids == ["p1", "p2"]
    assert by_name["Go"].count == 1
    assert "R" not in by_name  # "required" / "Engineer" must not match R


def test_outlook_classification() -> None:
    label_zero, _ = compute_outlook(0, 0, 0.0, cleaned_count=0)
    assert label_zero == "Insufficient data"

    label_hard, _ = compute_outlook(200, 20, 0.45, cleaned_count=40)
    assert label_hard == "Hard to fill"

    label_comp, _ = compute_outlook(60, 15, 0.10, cleaned_count=30)
    assert label_comp == "Competitive"

    label_fav, _ = compute_outlook(15, 5, 0.05, cleaned_count=12)
    assert label_fav == "Favourable"


def test_niche_role_retries_at_most_twice(monkeypatch) -> None:
    class _Fake:
        def __init__(self, fn):
            self._fn = fn

        def invoke(self, *args, **kwargs):
            return self._fn(*args, **kwargs)

        def bind_tools(self, _tools):
            return self

    def fake_structured(schema, **_kwargs):
        if schema.__name__ == "ClarityAssessment":
            return _Fake(lambda _m: ClarityAssessment(is_clear=True, reason="Clear"))
        return _Fake(
            lambda _m: SearchPlan(
                titles=["Underwater Basket Weaver"],
                location="Marfa, Texas",
                country="us",
                days=30,
                target_count=50,
            )
        )

    tool_calls_made = 0

    def fake_fetch(msgs):
        nonlocal tool_calls_made
        last = msgs[-1]
        # Trigger one tool call on initial pass and after each broaden message
        if getattr(last, "type", "") == "human":
            tool_calls_made += 1
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": f"call_{tool_calls_made}",
                        "name": "search_jobs",
                        "args": {"what": "Underwater Basket Weaver", "where": "Marfa, Texas"},
                    }
                ],
            )
        return AIMessage(content="Done fetching.")

    monkeypatch.setattr("app.nodes.clarify.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.plan_and_fetch.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.plan_and_fetch.get_resilient_llm", lambda **_k: _Fake(fake_fetch))
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.search_jobs",
        _Fake(
            lambda _a: {
                "source": "Adzuna Jobs API",
                "query_used": "Underwater Basket Weaver",
                "where_used": "Marfa, Texas",
                "country": "us",
                "total_matching_count": 0,
                "returned_count": 0,
                "from_cache": False,
                "postings": [],
            }
        ),
    )

    graph = build_graph(checkpointer=MemorySaver())
    result = graph.invoke(
        {"request": {"role": "Underwater Basket Weaver", "location": "Marfa, Texas"}},
        config={"configurable": {"thread_id": "niche-1"}},
    )

    assert result["retries"] == 2
    assert len(result["postings"]) == 0
    assert tool_calls_made == 3  # initial + 2 broaden retries
