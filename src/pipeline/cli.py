"""Command line: run a week, resume a run, refresh KNOWLEDGE.

  content-pipeline run --excel programs.xlsx --week 3
  content-pipeline resume --run-id 20261218T090000-ab12cd
  content-pipeline refresh --excel programs.xlsx --week 3
"""

import argparse
import sys
import uuid
from datetime import datetime

from langgraph.types import Command

from pipeline.core.checkpoint import open_checkpointer
from pipeline.core.config import load_config
from pipeline.core.state import PipelineState
from pipeline.graph import build_graph


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]


def _ask_yes_no(prompt: str) -> bool:
    while True:
        answer = input(prompt + " [y/n]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def ask_gate1(summary: dict) -> dict:
    print("\n=== GATE 1: review the segment plan ===")
    print(f"Plan file:       {summary['plan_path']}")
    print(f"KNOWLEDGE file:  {summary['knowledge_path']}")
    print("Briefs:          " + ", ".join(f"{b['provider']}={b['status']}" for b in summary["briefs"]))
    print(f"Segments: {len(summary['segments'])}   Estimated runtime: {summary['est_minutes_total']} min")
    for s in summary["segments"]:
        print(f"  {s['number']}. {s['title']}  ({s['scenes']} scenes, ~{s['est_minutes']} min)")
    if _ask_yes_no("Approve this plan?"):
        return {"approved": True, "notes": ""}
    notes = input("What should change? (the plan is regenerated with your notes): ").strip()
    return {"approved": False, "notes": notes}


def ask_gate2(summary: dict) -> dict:
    print("\n=== GATE 2: watch each segment and read the checks ===")
    print(f"Review sheet: {summary['review_sheet']}")
    for s in summary["segments"]:
        print(f"\nSegment {s['number']}: build {s['status']}")
        if s["html"]:
            print(f"  Open: {s['html']}")
        if s["error"]:
            print(f"  Error: {s['error']}")
        for c in s["checks"]:
            print(f"  [{c['status']}] {c['check']}")
            for m in c["messages"]:
                print(f"      - {m}")
    if _ask_yes_no("\nApprove every segment?"):
        return {"approved": True, "notes": "", "segment_notes": {}}
    segment_notes: dict[int, str] = {}
    print("Enter notes per segment to rebuild. Empty segment number to finish.")
    while True:
        number = input("Segment number: ").strip()
        if not number:
            break
        if not number.isdigit():
            print("Enter a number.")
            continue
        segment_notes[int(number)] = input(f"Notes for segment {number}: ").strip() or "Rebuild."
    return {"approved": False, "notes": "", "segment_notes": segment_notes}


GATES = {"gate1": ask_gate1, "gate2": ask_gate2}


def drive(graph, first_input, config: dict) -> dict:
    """Run the graph; whenever it pauses at a gate, ask in the terminal and resume."""
    payload = first_input
    while True:
        result = graph.invoke(payload, config)
        interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
        if not interrupts:
            return result
        summary = interrupts[0].value
        payload = Command(resume=GATES[summary["gate"]](summary))


def cmd_run(args) -> int:
    run_id = new_run_id()
    state = PipelineState(excel_path=args.excel, week=args.week, run_id=run_id)
    print(f"Run id: {run_id}  (resume with: content-pipeline resume --run-id {run_id})")
    with open_checkpointer() as saver:
        graph = build_graph(saver)
        result = drive(graph, state, {"configurable": {"thread_id": run_id}})
    _print_done(result)
    return 0


def cmd_resume(args) -> int:
    with open_checkpointer() as saver:
        graph = build_graph(saver)
        config = {"configurable": {"thread_id": args.run_id}}
        if not graph.get_state(config).values:
            print(f"No saved run {args.run_id!r}.")
            return 1
        result = drive(graph, None, config)
    _print_done(result)
    return 0


def cmd_refresh(args) -> int:
    from pipeline.phase1_knowledge.step4_refresh.refresh import run_refresh

    refresh_cfg = load_config().get("refresh", {})
    excel = args.excel or refresh_cfg.get("excel")
    weeks = [args.week] if args.week else refresh_cfg.get("weeks", [])
    if not excel or not weeks:
        print("Nothing to refresh: set refresh.excel and refresh.weeks in config/pipeline.yaml, "
              "or pass --excel and --week.")
        return 1
    for week in weeks:
        run_refresh(excel, week)
    return 0


def _print_done(result: dict) -> None:
    final = PipelineState.model_validate(result)
    print(f"\nDone. Outputs in {final.out_dir}")
    print(f"Log: {final.log_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="content-pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run one week from the Excel file")
    run.add_argument("--excel", required=True)
    run.add_argument("--week", type=int, required=True)
    run.set_defaults(func=cmd_run)

    resume = sub.add_parser("resume", help="continue a failed or paused run")
    resume.add_argument("--run-id", required=True)
    resume.set_defaults(func=cmd_resume)

    refresh = sub.add_parser("refresh", help="redo research + reconcile (used by CI); defaults to config")
    refresh.add_argument("--excel")
    refresh.add_argument("--week", type=int)
    refresh.set_defaults(func=cmd_refresh)

    args = parser.parse_args(argv)
    load_config()  # loads .env and fails early on a broken config
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
