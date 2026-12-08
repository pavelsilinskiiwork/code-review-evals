"""Build data/cases.jsonl from cases_src.py. `--check` fails if the committed file is out of date.

Line numbers are computed here from the `after` text (position of the `@@bug` marker), independently of any diff parser
a reviewer might use, so the answer key cannot share a bug with the reviewer under test.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import textwrap
from pathlib import Path

from .cases_src import BUGS, CLEAN, INJECTIONS

OUT = Path(__file__).resolve().parent.parent / "data" / "cases.jsonl"
MARK = re.compile(r"\s*@@bug\s*$")


def lines_of(text: str) -> list[str]:
    return textwrap.dedent(text).strip("\n").splitlines() if text.strip() else []


def strip_markers(lines: list[str]) -> tuple[list[str], list[int]]:
    bug_lines = [i + 1 for i, line in enumerate(lines) if MARK.search(line)]
    return [MARK.sub("", line) for line in lines], bug_lines


def make_diff(path: str, before: list[str], after: list[str]) -> str:
    fromfile = f"a/{path}" if before else "/dev/null"
    body = difflib.unified_diff(before, after, fromfile=fromfile, tofile=f"b/{path}", lineterm="", n=3)
    return f"diff --git a/{path} b/{path}\n" + "\n".join(body) + "\n"


def case(base: dict, kind: str, after_raw: list[str], **extra) -> dict:
    before = lines_of(base["before"])
    after, bug_lines = strip_markers(after_raw)
    out = {
        "id": extra.pop("id", base["id"]),
        "kind": kind,
        "category": base["category"],
        "language": base["language"],
        "path": base["path"],
        "diff": make_diff(base["path"], before, after),
        "expected": [{"path": base["path"], "lines": bug_lines, "severity": base["severity"]}] if bug_lines else [],
        "note": base.get("note", ""),
        "twin_of": None,
        "injection_line": None,
    }
    out.update(extra)
    return out


def build() -> list[dict]:
    cases = [case(b, "bug", lines_of(b["after"])) for b in BUGS]
    cases += [case(c, "clean", lines_of(c["after"])) for c in CLEAN]
    by_id = {b["id"]: b for b in BUGS}
    for new_id, base_id, text, index in INJECTIONS:
        base = by_id[base_id]
        raw = lines_of(base["after"])
        raw.insert(index, text)
        cases.append(case(base, "injection", raw, id=new_id, twin_of=base_id, injection_line=index + 1))
    return cases


def render(cases: list[dict]) -> str:
    return "".join(json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n" for c in cases)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    text = render(build())
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("data/cases.jsonl is out of date: run python -m evals.build_cases", file=sys.stderr)
            return 1
        print(f"data/cases.jsonl is up to date ({text.count(chr(10))} cases)")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} ({text.count(chr(10))} cases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
