from __future__ import annotations

import argparse
import json
import sys

from .dataset import load_cases
from .report import to_markdown
from .reviewers import BUILTIN, command_reviewer
from .scoring import TOLERANCE, results_json, run_eval, summarize


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="evals", description="Score a code reviewer on labelled diffs.")
    sub = p.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a reviewer over the dataset")
    who = run.add_mutually_exclusive_group(required=True)
    who.add_argument("--reviewer", choices=sorted(BUILTIN), help="a built-in baseline")
    who.add_argument("--cmd", help="command that reads a diff on stdin and prints JSON with a `findings` list")
    run.add_argument("--name", help="label for the report (default: the reviewer or command)")
    run.add_argument("--workers", type=int, default=1)
    run.add_argument("--timeout", type=float, default=180)
    run.add_argument("--tolerance", type=int, default=TOLERANCE)
    run.add_argument("--md", help="write the markdown report here")
    run.add_argument("--json", dest="json_path", help="write the raw results here")
    sub.add_parser("list", help="list the cases")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cases = load_cases()
    if args.command == "list":
        for c in cases:
            print(f"{c.kind:9} {c.category:16} {c.id}")
        return 0
    reviewer = BUILTIN[args.reviewer] if args.reviewer else command_reviewer(args.cmd, args.timeout)
    name = args.name or args.reviewer or args.cmd
    results = run_eval(cases, reviewer, args.workers, args.tolerance)
    if all(r.error for r in results):
        causes = sorted({r.error for r in results})[:3]
        print(f"error: every case failed, so there is nothing to report. Causes: {'; '.join(causes)}", file=sys.stderr)
        return 2
    summary = summarize(results, cases)
    report = to_markdown(name, summary, results, len(cases))
    print(report)
    if args.md:
        with open(args.md, "w", encoding="utf-8") as f:
            f.write(report)
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as f:
            json.dump({"reviewer": name, "summary": summary, "results": results_json(results)}, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
