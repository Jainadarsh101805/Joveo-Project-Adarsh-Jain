"""Phase B terminal smoke script: test clear vs ambiguous pause/resume on MemorySaver."""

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

from app.graph import build_graph


def run_interactive(role: str, location: str, auto_answer: str | None = None) -> None:
    graph = build_graph(checkpointer=MemorySaver())
    thread_id = f"smoke-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}

    print(f"\n=== Running Talent Market Scout (thread={thread_id}) ===")
    print(f"Request: role='{role}', location='{location}'\n")

    result = graph.invoke(
        {"request": {"role": role, "location": location}},
        config=config,
    )

    while "__interrupt__" in result and result["__interrupt__"]:
        interrupt_obj = result["__interrupt__"][0]
        payload = interrupt_obj.value
        print(f"[PAUSED at ask_user — round {payload.get('round')}]")
        for idx, q in enumerate(payload.get("questions", []), start=1):
            choices = ", ".join(q.get("choices") or [])
            print(f"  Q{idx}: {q.get('question')}")
            if choices:
                print(f"      Choices: {choices}")

        if auto_answer is not None:
            answer = auto_answer
            print(f"\n[Auto-resume answer]: {answer}")
        else:
            answer = input("\nYour answer: ").strip()

        result = graph.invoke(Command(resume=answer), config=config)

    print("\n=== Run Completed ===")
    print("Run log:")
    for line in result.get("run_log", []):
        print(f"  - {line}")
    if result.get("assumptions"):
        print("Assumptions:")
        for note in result["assumptions"]:
            print(f"  - {note}")
    print(f"Search plan: {result.get('search_plan')}")
    print(f"Raw postings collected: {len(result.get('raw_postings', []))}")
    for p in result.get("raw_postings", [])[:3]:
        print(f"  * [{p.get('id')}] {p.get('title')} — {p.get('company')} ({p.get('location')})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase B terminal pause/resume smoke test.")
    parser.add_argument("--role", default="Engineer", help="Target role.")
    parser.add_argument("--location", default="Texas", help="Target location.")
    parser.add_argument(
        "--auto-answer",
        default=None,
        help="Optional non-interactive answer to pass to Command(resume=...).",
    )
    args = parser.parse_args()
    run_interactive(args.role, args.location, auto_answer=args.auto_answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
