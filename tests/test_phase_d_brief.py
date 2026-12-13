"""Unit tests for Phase D: >200 batch Send fan-out, verify_numbers, insufficient data, export."""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver

from app.export import brief_to_json, brief_to_markdown
from app.graph import build_graph
from app.nodes.analysis_nodes import BatchThemes
from app.nodes.brief_nodes import BriefNarrativeDraft
from app.nodes.clarify import ClarityAssessment
from app.schemas import Brief, SearchPlan


def test_over_200_postings_fan_out_in_parallel_batches_and_export(monkeypatch) -> None:
    class _Fake:
        def __init__(self, fn):
            self._fn = fn

        def invoke(self, *args, **kwargs):
            return self._fn(*args, **kwargs)

        def bind_tools(self, _tools):
            return self

    def fake_structured(schema, **_kwargs):
        name = schema.__name__
        if name == "ClarityAssessment":
            return _Fake(lambda _m: ClarityAssessment(is_clear=True, reason="Clear"))
        if name == "SearchPlan":
            return _Fake(
                lambda _m: SearchPlan(
                    titles=["Data Analyst"],
                    location="Bangalore",
                    country="in",
                    days=30,
                    target_count=250,
                )
            )
        if name == "BatchThemes":
            return _Fake(lambda _m: BatchThemes(key_themes=["SQL & BI"], seniority_mix="Mid"))
        if name == "BriefNarrativeDraft":
            return _Fake(
                lambda _m: BriefNarrativeDraft(
                    summary="Market scan across 230 Data Analyst postings in Bangalore on Adzuna.",
                    demand_insight_text="230 cleaned postings across 230 employers.",
                    salary_insight_text="Not enough disclosed salary data.",
                    skills_insight_text="SQL appears in 230 of 230 postings.",
                    recommended_title="Data Analyst",
                )
            )
        raise AssertionError(f"Unexpected schema: {name}")

    fake_postings = [
        {
            "id": f"p_{i}",
            "title": "Data Analyst",
            "company": f"Company_{i}",
            "location": "Bangalore",
            "description": "Requires SQL and Python.",
            "salary_is_predicted": False,
            "currency": "INR",
        }
        for i in range(230)
    ]

    monkeypatch.setattr("app.nodes.clarify.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.plan_and_fetch.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.analysis_nodes.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.brief_nodes.get_structured_llm", fake_structured)
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.get_resilient_llm",
        lambda **_k: _Fake(
            lambda msgs: AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "search_jobs",
                        "args": {"what": "Data Analyst", "where": "Bangalore"},
                    }
                ],
            )
            if not any(getattr(m, "type", "") == "tool" for m in msgs)
            else AIMessage(content="Done.")
        ),
    )
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.search_jobs",
        _Fake(
            lambda _a: {
                "source": "Adzuna Jobs API",
                "query_used": "Data Analyst",
                "where_used": "Bangalore",
                "country": "in",
                "total_matching_count": 230,
                "returned_count": 230,
                "from_cache": True,
                "postings": fake_postings,
            }
        ),
    )

    graph = build_graph(checkpointer=MemorySaver())
    result = graph.invoke(
        {"request": {"role": "Data Analyst", "location": "Bangalore"}},
        config={"configurable": {"thread_id": "batch-230"}},
    )

    assert len(result["batch_results"]) == 2  # 200 + 30
    assert result["stats"]["cleaned_count"] == 230
    brief_obj = Brief.model_validate(result["brief"])
    assert brief_obj.outlook == "Competitive"
    assert len(brief_obj.insights[0].posting_ids) == 230

    json_str = brief_to_json(brief_obj, result["stats"])
    md_str = brief_to_markdown(brief_obj, result["stats"])
    assert json.loads(json_str)["data_source"] == "Adzuna Jobs API"
    assert "# Talent Market Brief" in md_str
    assert "230/230 postings" in md_str


def test_verify_numbers_rejects_hallucination_and_falls_back(monkeypatch) -> None:
    class _Fake:
        def __init__(self, fn):
            self._fn = fn

        def invoke(self, *args, **kwargs):
            return self._fn(*args, **kwargs)

        def bind_tools(self, _tools):
            return self

    def fake_structured(schema, **_kwargs):
        name = schema.__name__
        if name == "ClarityAssessment":
            return _Fake(lambda _m: ClarityAssessment(is_clear=True, reason="Clear"))
        if name == "SearchPlan":
            return _Fake(
                lambda _m: SearchPlan(
                    titles=["Data Analyst"],
                    location="Bangalore",
                    country="in",
                    days=30,
                    target_count=50,
                )
            )
        if name == "BatchThemes":
            return _Fake(lambda _m: BatchThemes(key_themes=["SQL"], seniority_mix="Mid"))
        if name == "BriefNarrativeDraft":
            # Always hallucinates 999999
            return _Fake(
                lambda _m: BriefNarrativeDraft(
                    summary="There are 999999 fake jobs here.",
                    demand_insight_text="999999 postings.",
                    salary_insight_text="Not enough disclosed salary data.",
                    skills_insight_text="SQL is common.",
                    recommended_title="Data Analyst",
                )
            )
        raise AssertionError(f"Unexpected schema: {name}")

    postings = [
        {
            "id": f"x_{i}",
            "title": "Data Analyst",
            "company": f"Co_{i}",
            "location": "Bangalore",
            "description": "SQL",
            "salary_is_predicted": False,
        }
        for i in range(12)
    ]

    monkeypatch.setattr("app.nodes.clarify.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.plan_and_fetch.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.analysis_nodes.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.brief_nodes.get_structured_llm", fake_structured)
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.get_resilient_llm",
        lambda **_k: _Fake(
            lambda msgs: AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "search_jobs",
                        "args": {"what": "Data Analyst", "where": "Bangalore"},
                    }
                ],
            )
            if not any(getattr(m, "type", "") == "tool" for m in msgs)
            else AIMessage(content="Done.")
        ),
    )
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.search_jobs",
        _Fake(
            lambda _a: {
                "source": "Adzuna Jobs API",
                "query_used": "Data Analyst",
                "where_used": "Bangalore",
                "country": "in",
                "total_matching_count": 12,
                "returned_count": 12,
                "from_cache": True,
                "postings": postings,
            }
        ),
    )

    graph = build_graph(checkpointer=MemorySaver())
    result = graph.invoke(
        {"request": {"role": "Data Analyst", "location": "Bangalore"}},
        config={"configurable": {"thread_id": "verify-1"}},
    )

    assert "999999" not in result["brief"]["summary"]
    assert any("fell back to deterministic template" in line for line in result["run_log"])


def test_zero_postings_returns_insufficient_data_brief(monkeypatch) -> None:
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
                titles=["Rare Role"],
                location="Small Town, Texas",
                country="us",
                days=30,
                target_count=50,
            )
        )

    monkeypatch.setattr("app.nodes.clarify.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.plan_and_fetch.get_structured_llm", fake_structured)
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.get_resilient_llm",
        lambda **_k: _Fake(lambda _m: AIMessage(content="No results.")),
    )

    graph = build_graph(checkpointer=MemorySaver())
    result = graph.invoke(
        {"request": {"role": "Rare Role", "location": "Small Town, Texas"}},
        config={"configurable": {"thread_id": "zero-1"}},
    )

    assert result["retries"] == 2
    assert result["brief"]["outlook"] == "Insufficient data"
    assert "0 relevant postings" in result["brief"]["summary"]
