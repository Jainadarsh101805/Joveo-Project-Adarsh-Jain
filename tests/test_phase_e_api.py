"""Tests for Phase E: FastAPI + SSE endpoints, pause/resume over HTTP, export, and zero-blue UI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.api import app
from app.nodes.analysis_nodes import BatchThemes
from app.nodes.brief_nodes import BriefNarrativeDraft
from app.nodes.clarify import ClarityAssessment
from app.schemas import ClarifyingQuestion, SearchPlan


def _parse_sse(raw_text: str) -> list[tuple[str, str]]:
    events: list[tuple[str, str]] = []
    for block in raw_text.strip().split("\n\n"):
        ev = "message"
        data = ""
        for line in block.split("\n"):
            if line.startswith("event: "):
                ev = line[7:].strip()
            elif line.startswith("data: "):
                data += line[6:]
        if data:
            events.append((ev, data))
    return events


def test_static_ui_served_and_zero_blue() -> None:
    client = TestClient(app)
    res = client.get("/")
    assert res.status_code == 200
    assert "Talent Market Scout" in res.text

    css = Path("web/styles.css").read_text(encoding="utf-8").lower()
    for forbidden in ("navy", "teal", "cyan", "blue"):
        assert forbidden not in css


def test_api_sse_pause_resume_and_export(monkeypatch) -> None:
    import json

    class _Fake:
        def __init__(self, fn):
            self._fn = fn

        def invoke(self, *args, **kwargs):
            return self._fn(*args, **kwargs)

        def bind_tools(self, _tools):
            return self

    clarity_calls = 0

    def clarity_fn(_m):
        nonlocal clarity_calls
        clarity_calls += 1
        if clarity_calls == 1:
            return ClarityAssessment(
                is_clear=False,
                reason="Broad role and state.",
                questions=[
                    ClarifyingQuestion(
                        id="q1",
                        question="Which discipline?",
                        choices=["Software", "Data"],
                    )
                ],
            )
        return ClarityAssessment(
            is_clear=True,
            reason="Clear now.",
            refined_role="Software Engineer",
            refined_location="Austin, Texas",
        )

    def fake_structured(schema, **_kwargs):
        name = schema.__name__
        if name == "ClarityAssessment":
            return _Fake(clarity_fn)
        if name == "SearchPlan":
            return _Fake(
                lambda _m: SearchPlan(
                    titles=["Software Engineer"],
                    location="Austin, Texas",
                    country="us",
                    days=30,
                    target_count=50,
                )
            )
        if name == "BatchThemes":
            return _Fake(lambda _m: BatchThemes(key_themes=["Cloud"], seniority_mix="Senior"))
        if name == "BriefNarrativeDraft":
            return _Fake(
                lambda _m: BriefNarrativeDraft(
                    summary="Market scan for 10 Software Engineer postings in Austin, Texas.",
                    demand_insight_text="10 cleaned postings across 10 employers.",
                    salary_insight_text="Not enough disclosed salary data.",
                    skills_insight_text="Python appears in 10 of 10 postings.",
                    recommended_title="Software Engineer",
                )
            )
        raise AssertionError(name)

    postings = [
        {
            "id": f"e_{i}",
            "title": "Software Engineer",
            "company": f"Co_{i}",
            "location": "Austin, TX",
            "description": "Python and AWS",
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
                        "args": {"what": "Software Engineer", "where": "Austin, TX"},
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
                "query_used": "Software Engineer",
                "where_used": "Austin, TX",
                "country": "us",
                "total_matching_count": 10,
                "returned_count": 10,
                "from_cache": True,
                "postings": postings,
            }
        ),
    )

    client = TestClient(app)
    r1 = client.post(
        "/api/runs",
        json={"role": "Engineer", "location": "Texas", "auto_approve_plan": True},
    )
    assert r1.status_code == 200
    events1 = _parse_sse(r1.text)
    ev_names1 = [name for name, _ in events1]
    assert "interrupt" in ev_names1

    interrupt_data = json.loads(dict(events1)["interrupt"])
    thread_id = interrupt_data["thread_id"]

    r2 = client.post(
        f"/api/runs/{thread_id}/resume",
        json={"answer": "Software Engineer in Austin, Texas"},
    )
    assert r2.status_code == 200
    events2 = _parse_sse(r2.text)
    ev_names2 = [name for name, _ in events2]
    assert "complete" in ev_names2

    md_res = client.get(f"/api/runs/{thread_id}/export?format=md")
    assert md_res.status_code == 200
    assert "# Talent Market Brief" in md_res.text

    json_res = client.get(f"/api/runs/{thread_id}/export?format=json")
    assert json_res.status_code == 200
    assert json_res.json()["data_source"] == "Adzuna Jobs API"


def test_proof_vault_and_copilot_navigation_and_global_domains(monkeypatch) -> None:
    from app.analysis.skills import aggregate_skills
    from app.api import CopilotDecision
    from app.tools.adzuna import resolve_country

    assert resolve_country("Toronto") == "ca"
    assert resolve_country("Munich") == "de"
    assert resolve_country("Singapore") == "sg"
    assert resolve_country("Sydney") == "au"

    skills, visible = aggregate_skills(
        [
            {"id": "h1", "title": "Registered Nurse", "description": "EHR, Epic, BLS, HIPAA."},
            {"id": "f1", "title": "Financial Analyst", "description": "GAAP and Financial Modeling."},
        ]
    )
    assert visible == 2
    names = {s.name for s in skills}
    assert "EHR / EMR" in names
    assert "GAAP" in names

    client = TestClient(app)
    pv = client.get("/api/proof-vault")
    assert pv.status_code == 200
    assert pv.json()["count"] > 0

    c1 = client.post("/api/copilot", json={"message": "compare this two data"})
    assert c1.status_code == 200
    assert c1.json()["action_type"] == "navigate"
    assert c1.json()["target_page"] == "benchmarks"

    c2 = client.post("/api/copilot", json={"message": "show me data of bangalore"})
    assert c2.json()["target_page"] == "bangalore"

    class _FakeCopilot:
        def invoke(self, _msgs):
            return CopilotDecision(
                reply="Launching live search for Registered Nurse in London.",
                action_type="run_scout",
                role="Registered Nurse",
                location="London",
            )

    monkeypatch.setattr("app.api.get_structured_llm", lambda *_a, **_k: _FakeCopilot())
    c3 = client.post("/api/copilot", json={"message": "Search Registered Nurse in London"})
    assert c3.status_code == 200
    assert c3.json()["action_type"] == "run_scout"
    assert c3.json()["role"] == "Registered Nurse"
    assert c3.json()["location"] == "London"
