"""FastAPI + Server-Sent Events (SSE) backend for Talent Market Scout."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Iterator

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.export import brief_to_json, brief_to_markdown
from app.graph import build_graph
from app.llm import get_structured_llm
from app.schemas import Brief
from app.store import SqliteStore

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(
    title="Talent Market Scout",
    description="Human-in-the-loop LangGraph agent backed by Adzuna Jobs API.",
    version="0.1.0",
)

# Shared checkpointer and SQLite Store so paused runs and preferences persist
_CHECKPOINTER = MemorySaver()
_STORE = SqliteStore()
_GRAPH = build_graph(checkpointer=_CHECKPOINTER, store=_STORE)


class StartRunRequest(BaseModel):
    """Payload to start a new Talent Market Scout run."""

    role: str = Field(..., min_length=1)
    location: str = Field(..., min_length=1)
    seniority: str | None = None
    work_mode: str | None = None
    currency: str | None = None
    user_id: str = "default"
    auto_approve_plan: bool = False


class ResumeRunRequest(BaseModel):
    """Payload to resume an interrupted run on the same thread."""

    answer: Any


class CopilotRequest(BaseModel):
    """Natural-language or voice command sent to the website-wide Scout Copilot."""

    message: str = Field(..., min_length=1)
    current_page: str = "scout"
    active_summary: str | None = None


class CopilotDecision(BaseModel):
    """Structured action + concise reply returned by Scout Copilot."""

    reply: str
    action_type: str = Field(
        default="none",
        description="One of: none, navigate, run_scout, open_proof",
    )
    target_page: str | None = Field(
        default=None, description="When action_type=navigate: scout, benchmarks, bangalore, texas"
    )
    role: str | None = Field(default=None, description="When action_type=run_scout: job role.")
    location: str | None = Field(default=None, description="When action_type=run_scout: city/region/country.")


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _stream_graph(
    graph_input: Any,
    thread_id: str,
) -> Iterator[str]:
    config = {"configurable": {"thread_id": thread_id}}
    yield _sse_event("started", {"thread_id": thread_id})

    interrupt_payload: dict[str, Any] | None = None

    try:
        for chunk in _GRAPH.stream(graph_input, config=config, stream_mode="updates"):
            if not isinstance(chunk, dict):
                continue

            if "__interrupt__" in chunk:
                raw_intr = chunk["__interrupt__"]
                first = raw_intr[0] if isinstance(raw_intr, (list, tuple)) and raw_intr else raw_intr
                interrupt_payload = getattr(first, "value", first)
                yield _sse_event(
                    "interrupt",
                    {"thread_id": thread_id, "payload": interrupt_payload},
                )
                return

            for node_name, delta in chunk.items():
                log_entries = (
                    delta.get("run_log", []) if isinstance(delta, dict) else []
                )
                yield _sse_event(
                    "node",
                    {
                        "thread_id": thread_id,
                        "node": node_name,
                        "run_log": log_entries,
                    },
                )

        snapshot = _GRAPH.get_state(config)
        values = snapshot.values if snapshot else {}

        # Also check snapshot.interrupts in case stream ended on an interrupt
        intr_list = getattr(snapshot, "interrupts", None) or []
        if intr_list:
            payload = getattr(intr_list[0], "value", intr_list[0])
            yield _sse_event("interrupt", {"thread_id": thread_id, "payload": payload})
            return

        yield _sse_event(
            "complete",
            {
                "thread_id": thread_id,
                "brief": values.get("brief"),
                "stats": values.get("stats"),
                "run_log": values.get("run_log", []),
                "assumptions": values.get("assumptions", []),
                "search_plan": values.get("search_plan"),
                "errors": values.get("errors", []),
            },
        )
    except Exception as exc:
        yield _sse_event("error", {"thread_id": thread_id, "message": str(exc)})


@app.get("/api/health")
def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "data_source": "Adzuna Jobs API"}


@app.get("/api/samples/{sample_name}")
def get_sample(sample_name: str) -> dict[str, Any]:
    """Return a pre-computed sample run JSON for instant UI preview."""
    allowed = {
        "data_analyst_bangalore": "data_analyst_bangalore.json",
        "engineer_texas": "engineer_texas.json",
    }
    filename = allowed.get(sample_name)
    if not filename:
        raise HTTPException(status_code=404, detail="Sample not found.")
    sample_path = Path(__file__).resolve().parent.parent / "samples" / filename
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="Sample file missing.")
    data = json.loads(sample_path.read_text(encoding="utf-8"))
    evidence = data.pop("evidence_stats", {})
    return {"brief": data, "stats": evidence, "sample_name": sample_name}


@app.get("/api/proof-vault")
def get_default_proof_vault() -> dict[str, Any]:
    """Return real Adzuna postings from saved samples for the Proof Vault."""
    samples_dir = Path(__file__).resolve().parent.parent / "samples"
    combined_lookup: dict[str, Any] = {}
    all_ids: list[str] = []
    for fname in ("data_analyst_bangalore.json", "engineer_texas.json"):
        fpath = samples_dir / fname
        if not fpath.exists():
            continue
        data = json.loads(fpath.read_text(encoding="utf-8"))
        lookup = (data.get("evidence_stats") or {}).get("posting_lookup") or {}
        for pid, post in lookup.items():
            if pid not in combined_lookup:
                combined_lookup[pid] = post
                all_ids.append(pid)
    return {"count": len(all_ids), "all_posting_ids": all_ids, "posting_lookup": combined_lookup}


def _fast_copilot_route(msg: str) -> CopilotDecision | None:
    lower = msg.lower().strip()
    if any(k in lower for k in ("compare", "difference", "vs", "benchmark")):
        return CopilotDecision(
            reply="Opening Benchmarks & Graphs so you can compare Bangalore (Data Analyst) and Austin, TX (Software Engineer) side by side.",
            action_type="navigate",
            target_page="benchmarks",
        )
    if any(k in lower for k in ("bangalore", "bengaluru")) and not any(
        k in lower for k in ("run ", "search ", "find ", "scout ")
    ):
        return CopilotDecision(
            reply="Opening the dedicated Bangalore (IN) Data Analyst market page.",
            action_type="navigate",
            target_page="bangalore",
        )
    if any(k in lower for k in ("texas", "austin")) and not any(
        k in lower for k in ("run ", "search ", "find ", "scout ")
    ):
        return CopilotDecision(
            reply="Opening the dedicated Austin, TX (US) Software Engineer market page.",
            action_type="navigate",
            target_page="texas",
        )
    if "proof" in lower or "vault" in lower:
        return CopilotDecision(
            reply="Opening the Proof Vault with real Adzuna postings.",
            action_type="open_proof",
        )
    return None


@app.post("/api/copilot")
def copilot_chat(body: CopilotRequest) -> dict[str, Any]:
    """Website-wide AI Copilot that answers questions, navigates pages, or launches searches."""
    fast = _fast_copilot_route(body.message)
    if fast is not None:
        return fast.model_dump()

    system_prompt = (
        "You are Scout Copilot, the AI assistant embedded inside Talent Market Scout. "
        "You know the whole app: 4 pages (scout, benchmarks, bangalore, texas), the 13-node LangGraph StateGraph "
        "(intake, check_clarity, ask_user interrupt, plan_search, approve_plan interrupt, fetch_agent, tools, "
        "clean_dedupe, broaden max 2 retries, analyse_batch via Send, merge_stats, write_brief, verify_numbers), "
        "MemorySaver checkpointer, SqliteStore preferences, Adzuna Jobs API (global markets: us, in, gb, ca, au, sg, de, fr, etc.), "
        "and Proof Vault. "
        "If the user asks to view/open a page or compare the two markets, set action_type='navigate' and target_page. "
        "If the user asks to search/find/check ANY role and location (any domain, any city/country), set action_type='run_scout' with role and location. "
        "If they ask to see postings/proof, set action_type='open_proof'. Otherwise set action_type='none' and answer concisely."
    )
    user_payload = json.dumps(
        {
            "message": body.message,
            "current_page": body.current_page,
            "active_summary": body.active_summary,
        },
        ensure_ascii=False,
    )
    try:
        decision = get_structured_llm(CopilotDecision).invoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=user_payload)]
        )
        return decision.model_dump()
    except Exception:
        return CopilotDecision(
            reply="I can navigate to Scout Workspace, Benchmarks & Graphs, Bangalore (IN), Austin, TX (US), open Proof Vault, or run a live search like 'Search Registered Nurse in London'.",
            action_type="none",
        ).model_dump()


@app.post("/api/runs")
def start_run(body: StartRunRequest) -> StreamingResponse:
    """Start a new scout run and stream LangGraph node events over SSE."""
    thread_id = f"run-{uuid.uuid4().hex[:10]}"
    req_dict: dict[str, Any] = {
        "role": body.role.strip(),
        "location": body.location.strip(),
        "seniority": body.seniority.strip() if body.seniority else None,
        "work_mode": body.work_mode if body.work_mode in {"remote", "hybrid", "onsite", "any"} else None,
        "currency": body.currency.strip().upper() if body.currency else None,
    }
    return StreamingResponse(
        _stream_graph(
            {
                "request": req_dict,
                "user_id": body.user_id.strip() or "default",
                "auto_approve_plan": body.auto_approve_plan,
            },
            thread_id,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/runs/{thread_id}/resume")
def resume_run(thread_id: str, body: ResumeRunRequest) -> StreamingResponse:
    """Resume a paused run on the same thread_id using Command(resume=...)."""
    return StreamingResponse(
        _stream_graph(Command(resume=body.answer), thread_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/runs/{thread_id}/export")
def export_run(
    thread_id: str,
    format: str = Query("md", pattern="^(md|json)$"),
) -> Response:
    """Export a completed run's Brief in JSON or Markdown format."""
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = _GRAPH.get_state(config)
    values = snapshot.values if snapshot else {}
    brief_dict = values.get("brief")
    if not brief_dict:
        raise HTTPException(status_code=404, detail="Brief not found for this thread.")

    brief = Brief.model_validate(brief_dict)
    stats = values.get("stats") or {}

    if format == "json":
        return Response(
            content=brief_to_json(brief, stats),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="market_brief_{thread_id}.json"'
            },
        )

    return Response(
        content=brief_to_markdown(brief, stats),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="market_brief_{thread_id}.md"'
        },
    )


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def index() -> FileResponse:
    """Serve the Radar Control Room UI."""
    index_path = WEB_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="web/index.html not found.")
    return FileResponse(index_path)
