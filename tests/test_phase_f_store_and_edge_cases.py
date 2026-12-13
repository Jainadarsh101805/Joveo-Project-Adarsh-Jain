"""Tests for Phase F: plan approval interrupt, SQLite Store preferences, malformed LLM fallback."""

from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.graph import build_graph
from app.nodes.analysis_nodes import BatchThemes
from app.nodes.brief_nodes import BriefNarrativeDraft
from app.nodes.clarify import ClarityAssessment
from app.schemas import SearchPlan
from app.store import SqliteStore


def _patch_common(monkeypatch, *, malformed_brief: bool = False):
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
            if malformed_brief:
                def _raise(_m):
                    raise ValueError("Malformed JSON from LLM")

                return _Fake(_raise)
            return _Fake(
                lambda _m: BriefNarrativeDraft(
                    summary="Market scan for 10 Data Analyst postings in Bangalore.",
                    demand_insight_text="10 postings across 10 employers.",
                    salary_insight_text="Not enough disclosed salary data.",
                    skills_insight_text="SQL appears in 10 of 10 postings.",
                    recommended_title="Data Analyst",
                )
            )
        raise AssertionError(name)

    postings = [
        {
            "id": f"f_{i}",
            "title": "Data Analyst",
            "company": f"Co_{i}",
            "location": "Bangalore",
            "description": "SQL and Python",
            "salary_is_predicted": False,
        }
        for i in range(10)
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
                "total_matching_count": 10,
                "returned_count": 10,
                "from_cache": True,
                "postings": postings,
            }
        ),
    )


def test_approve_plan_interrupt_and_edit(monkeypatch, tmp_path: Path) -> None:
    _patch_common(monkeypatch)
    store = SqliteStore(tmp_path / "prefs.sqlite")
    graph = build_graph(checkpointer=MemorySaver(), store=store)
    config = {"configurable": {"thread_id": "plan-1"}}

    paused = graph.invoke(
        {
            "request": {"role": "Data Analyst", "location": "Bangalore"},
            "auto_approve_plan": False,
        },
        config=config,
    )
    assert "__interrupt__" in paused
    intr = paused["__interrupt__"][0].value
    assert intr["type"] == "approve_plan"

    done = graph.invoke(
        Command(resume={"titles": ["ML Data Analyst"], "days": 14, "target_count": 25}),
        config=config,
    )
    assert "__interrupt__" not in done
    assert done["search_plan"]["titles"] == ["ML Data Analyst"]
    assert done["search_plan"]["days"] == 14
    assert done["search_plan"]["target_count"] == 25
    assert done["plan_approved"] is True
    store.close()


def test_sqlite_store_persists_currency_across_runs(monkeypatch, tmp_path: Path) -> None:
    _patch_common(monkeypatch)
    db_file = tmp_path / "prefs.sqlite"
    store1 = SqliteStore(db_file)
    graph1 = build_graph(checkpointer=MemorySaver(), store=store1)

    run1 = graph1.invoke(
        {
            "request": {"role": "Data Analyst", "location": "Bangalore", "currency": "GBP"},
            "user_id": "recruiter-42",
        },
        config={"configurable": {"thread_id": "store-run-1"}},
    )
    assert run1["request"]["currency"] == "GBP"
    store1.close()

    # Fresh Store + fresh thread_id reads saved preference from SQLite
    store2 = SqliteStore(db_file)
    graph2 = build_graph(checkpointer=MemorySaver(), store=store2)
    run2 = graph2.invoke(
        {
            "request": {"role": "Data Analyst", "location": "Bangalore"},
            "user_id": "recruiter-42",
        },
        config={"configurable": {"thread_id": "store-run-2"}},
    )
    assert run2["request"]["currency"] == "GBP"
    assert any("saved currency preference 'GBP'" in a for a in run2["assumptions"])
    store2.close()


def test_malformed_llm_output_falls_back_gracefully(monkeypatch, tmp_path: Path) -> None:
    _patch_common(monkeypatch, malformed_brief=True)
    store = SqliteStore(tmp_path / "prefs.sqlite")
    graph = build_graph(checkpointer=MemorySaver(), store=store)

    done = graph.invoke(
        {"request": {"role": "Data Analyst", "location": "Bangalore"}},
        config={"configurable": {"thread_id": "malformed-1"}},
    )
    assert done["brief"]["outlook"] == "Favourable"
    assert any("used deterministic template" in line for line in done["run_log"])
    store.close()
