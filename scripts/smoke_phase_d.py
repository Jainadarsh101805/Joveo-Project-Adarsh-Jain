"""Phase D terminal runner: run full graph and export JSON + Markdown briefs."""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.export import brief_to_json, brief_to_markdown
from app.graph import build_graph
from app.schemas import Brief


def run_full(
    role: str,
    location: str,
    auto_answer: str | None = None,
    out_prefix: str | None = None,
) -> None:
    graph = build_graph(checkpointer=MemorySaver())
    thread_id = f"phase-d-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}

    result = graph.invoke({"request": {"role": role, "location": location}}, config=config)

    while "__interrupt__" in result and result["__interrupt__"]:
        payload = result["__interrupt__"][0].value
        print(f"[PAUSED round {payload.get('round')}]")
        for idx, q in enumerate(payload.get("questions", []), start=1):
            print(f"  Q{idx}: {q.get('question')} ({', '.join(q.get('choices') or [])})")
        answer = auto_answer if auto_answer is not None else input("Your answer: ").strip()
        result = graph.invoke(Command(resume=answer), config=config)

    brief = Brief.model_validate(result["brief"])
    stats = result.get("stats") or {}
    md_text = brief_to_markdown(brief, stats)
    json_text = brief_to_json(brief, stats)

    print(md_text)

    if out_prefix:
        out_dir = Path("samples")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{out_prefix}.md").write_text(md_text, encoding="utf-8")
        (out_dir / f"{out_prefix}.json").write_text(json_text, encoding="utf-8")
        print(f"Saved samples/{out_prefix}.md and samples/{out_prefix}.json")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full Talent Market Scout graph.")
    parser.add_argument("--role", required=True)
    parser.add_argument("--location", required=True)
    parser.add_argument("--auto-answer", default=None)
    parser.add_argument("--out-prefix", default=None)
    args = parser.parse_args()
    run_full(args.role, args.location, args.auto_answer, args.out_prefix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
