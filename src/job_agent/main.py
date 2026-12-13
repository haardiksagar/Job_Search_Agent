"""Interactive CLI runner for the Remotive Job Search LangGraph agent."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from langgraph.types import Command

from job_agent.graph import build_graph, make_thread_config


def _prompt_user_for_interrupt(payload: dict[str, Any]) -> dict[str, Any]:
    """Prompt the user in the terminal when the graph hits interrupt()."""
    print("\n--- Human Review Required ---")
    print(payload.get("message", "Review search results"))
    for title in payload.get("sample_titles", []):
        print(f"  * {title}")

    while True:
        choice = input("\nAction ([a]pprove / [r]efine / [c]ancel): ").strip().lower()
        if choice in ("a", "approve", ""):
            return {"action": "approve"}
        if choice in ("c", "cancel"):
            return {"action": "cancel"}
        if choice in ("r", "refine"):
            new_search = input("New search keyword (leave blank to keep current): ").strip()
            new_category = input("New category slug (leave blank to clear/keep): ").strip()
            resume_data: dict[str, Any] = {"action": "refine"}
            if new_search:
                resume_data["search"] = new_search
            if new_category:
                resume_data["category"] = new_category
            return resume_data
        print("Invalid choice. Please enter 'a', 'r', or 'c'.")


def run_cli(
    search: str = "python",
    category: str | None = None,
    limit: int = 20,
    auto_approve: bool = False,
    thread_id: str | None = None,
    out_path: str | None = None,
) -> str:
    """Execute the Job Search Agent graph end-to-end."""
    graph = build_graph()
    config = make_thread_config(thread_id)
    initial_state: dict[str, Any] = {
        "search": search,
        "category": category,
        "limit": limit,
        "retry_count": 0,
    }

    result = graph.invoke(initial_state, config=config)
    while "__interrupt__" in result and result["__interrupt__"]:
        if auto_approve:
            resume_payload: dict[str, Any] = {"action": "approve"}
        else:
            interrupt_obj = result["__interrupt__"][0]
            payload = getattr(interrupt_obj, "value", interrupt_obj)
            resume_payload = _prompt_user_for_interrupt(
                payload if isinstance(payload, dict) else {"message": str(payload)}
            )
        result = graph.invoke(Command(resume=resume_payload), config=config)

    report = result.get("report", "")
    if out_path:
        Path(out_path).write_text(report, encoding="utf-8")
    return report


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Remotive Job Search LangGraph Agent.")
    parser.add_argument("--search", type=str, default="python", help="Search keyword")
    parser.add_argument("--category", type=str, default=None, help="Remotive category slug")
    parser.add_argument("--limit", type=int, default=20, help="Max jobs to fetch")
    parser.add_argument("--yes", action="store_true", help="Auto-approve human review interrupt")
    parser.add_argument("--thread-id", type=str, default=None, help="Checkpoint thread ID")
    parser.add_argument("--out", type=str, default=None, help="Optional path to save Markdown report")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    report = run_cli(
        search=args.search,
        category=args.category,
        limit=args.limit,
        auto_approve=args.yes,
        thread_id=args.thread_id,
        out_path=args.out,
    )
    print(report)


if __name__ == "__main__":
    main()
