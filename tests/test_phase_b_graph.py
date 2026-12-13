"""Unit tests for Phase B: LangGraph routing, interrupt() pause/resume, and caps."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.graph import build_graph
from app.nodes.clarify import ClarityAssessment
from app.schemas import ClarifyingQuestion, SearchPlan


class _FakeRunnable:
    def __init__(self, fn):
        self._fn = fn

    def invoke(self, *args, **kwargs):
        return self._fn(*args, **kwargs)

    def bind_tools(self, _tools):
        return self


def _patch_phase_b(monkeypatch, clarity_fn, plan_fn=None, fetch_fn=None, search_fn=None):
    def fake_structured(schema, **_kwargs):
        if schema.__name__ == "ClarityAssessment":
            return _FakeRunnable(clarity_fn)
        if schema.__name__ == "SearchPlan":
            return _FakeRunnable(
                plan_fn
                or (
                    lambda _msgs: SearchPlan(
                        titles=["Data Analyst"],
                        location="Bangalore",
                        country="in",
                        days=30,
                        target_count=50,
                    )
                )
            )
        raise AssertionError(f"Unexpected schema: {schema}")

    monkeypatch.setattr("app.nodes.clarify.get_structured_llm", fake_structured)
    monkeypatch.setattr("app.nodes.plan_and_fetch.get_structured_llm", fake_structured)
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.get_resilient_llm",
        lambda **_kwargs: _FakeRunnable(
            fetch_fn
            or (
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
                else AIMessage(content="Fetched postings.")
            )
        ),
    )
    monkeypatch.setattr(
        "app.nodes.plan_and_fetch.search_jobs",
        _FakeRunnable(
            search_fn
            or (
                lambda _args: {
                    "source": "Adzuna Jobs API",
                    "query_used": "Data Analyst",
                    "where_used": "Bangalore",
                    "country": "in",
                    "total_matching_count": 120,
                    "returned_count": 1,
                    "from_cache": True,
                    "postings": [
                        {
                            "id": "p1",
                            "title": "Data Analyst",
                            "company": "Acme",
                            "location": "Bangalore",
                            "description": "SQL and Python",
                            "salary_is_predicted": False,
                        }
                    ],
                }
            )
        ),
    )


def test_clear_request_skips_pause(monkeypatch) -> None:
    _patch_phase_b(
        monkeypatch,
        clarity_fn=lambda _msgs: ClarityAssessment(
            is_clear=True,
            reason="Specific role and city.",
            questions=[],
        ),
    )

    graph = build_graph(checkpointer=MemorySaver())
    result = graph.invoke(
        {"request": {"role": "Data Analyst", "location": "Bangalore"}},
        config={"configurable": {"thread_id": "clear-1"}},
    )

    assert "__interrupt__" not in result
    assert result["clarification_rounds"] == 0
    assert len(result["raw_postings"]) == 1
    assert result["total_matching_count"] == 120


def test_ambiguous_request_pauses_and_resumes_on_same_thread(monkeypatch) -> None:
    calls = 0

    def clarity_fn(_msgs) -> ClarityAssessment:
        nonlocal calls
        calls += 1
        if calls == 1:
            return ClarityAssessment(
                is_clear=False,
                reason="Engineer and Texas are broad.",
                questions=[
                    ClarifyingQuestion(
                        id="q1",
                        question="Which engineering discipline?",
                        choices=["Software", "Civil", "Mechanical"],
                    ),
                    ClarifyingQuestion(
                        id="q2",
                        question="Whole Texas or a specific metro?",
                        choices=["Statewide", "Austin", "Dallas"],
                    ),
                ],
            )
        return ClarityAssessment(
            is_clear=True,
            reason="User specified Software Engineer in Austin, Texas.",
            refined_role="Software Engineer",
            refined_location="Austin, Texas",
        )

    _patch_phase_b(
        monkeypatch,
        clarity_fn=clarity_fn,
        plan_fn=lambda _msgs: SearchPlan(
            titles=["Software Engineer"],
            location="Austin, Texas",
            country="us",
            days=30,
            target_count=50,
        ),
    )

    graph = build_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "texas-1"}}

    paused = graph.invoke(
        {"request": {"role": "Engineer", "location": "Texas"}},
        config=config,
    )
    assert "__interrupt__" in paused
    interrupt_payload = paused["__interrupt__"][0].value
    assert interrupt_payload["type"] == "clarify"
    assert len(interrupt_payload["questions"]) == 2

    resumed = graph.invoke(
        Command(resume="Software Engineer in Austin, Texas"),
        config=config,
    )
    assert "__interrupt__" not in resumed
    assert resumed["clarification_rounds"] == 1
    assert resumed["request"]["role"] == "Software Engineer"
    assert resumed["request"]["location"] == "Austin, Texas"
    assert len(resumed["raw_postings"]) == 1


def test_vague_answers_cap_at_two_rounds_and_record_assumptions(monkeypatch) -> None:
    def always_unclear(_msgs) -> ClarityAssessment:
        return ClarityAssessment(
            is_clear=False,
            reason="Still broad.",
            questions=[
                ClarifyingQuestion(
                    id="q1",
                    question="Which discipline?",
                    choices=["Software", "Mechanical"],
                )
            ],
        )

    _patch_phase_b(monkeypatch, clarity_fn=always_unclear)
    graph = build_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "vague-1"}}

    first_pause = graph.invoke(
        {"request": {"role": "Engineer", "location": "Texas"}},
        config=config,
    )
    assert "__interrupt__" in first_pause

    second_pause = graph.invoke(Command(resume="anything"), config=config)
    assert "__interrupt__" in second_pause

    done = graph.invoke(Command(resume="whatever"), config=config)
    assert "__interrupt__" not in done
    assert done["clarification_rounds"] == 2
    assert len(done["assumptions"]) >= 1
    assert len(done["raw_postings"]) == 1
