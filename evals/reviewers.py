"""A reviewer is anything that turns a unified diff into findings.

Three ways to plug one in:
- `--cmd "<command>"`: the diff goes to the command's stdin, the command prints a JSON object with a `findings` list on
  stdout. Exit codes 0 and 1 are accepted (1 = "findings above the threshold", as `ai_code_review` uses it); anything
  else counts as a failed call. Example: `python -m ai_code_review --json --fail-on none review -`.
- `--reviewer none | all-lines | regex`: built-in baselines that calibrate the metrics.
- a Python callable (for tests): `Callable[[Case], list[dict]]`.

A finding is a dict with at least `path` and `line`; `severity` is used when present.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
from collections.abc import Callable

from .dataset import Case


class ReviewerError(Exception):
    pass


Reviewer = Callable[[Case], list[dict]]


def added_lines(diff: str, context: bool = False) -> list[tuple[str, int, str]]:
    """(path, new line number, text) for every added line (and unchanged context line if asked).

    Deliberately independent of any reviewer's own parser.
    """
    out, path, new = [], "", 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].removeprefix("b/")
        elif raw.startswith("@@"):
            new = int(re.search(r"\+(\d+)", raw).group(1))
        elif raw.startswith("+") and not raw.startswith("+++"):
            out.append((path, new, raw[1:]))
            new += 1
        elif raw.startswith(" "):
            if context:
                out.append((path, new, raw[1:]))
            new += 1
    return out


def none_reviewer(case: Case) -> list[dict]:
    """Reports nothing: the floor for recall and the ceiling for quiet."""
    return []


def all_lines_reviewer(case: Case) -> list[dict]:
    """Flags every line the diff shows (added and context): the ceiling for recall and the floor for precision."""
    return [{"path": p, "line": n, "severity": "medium", "message": "line"} for p, n, _ in added_lines(case.diff, context=True)]


REGEX_RULES = [
    (r"\b(eval|exec)\(", "high"),
    (r"shell\s*=\s*True", "high"),
    (r"verify\s*=\s*False", "high"),
    (r"(?i)(password|secret|api_key|token|stripe_key)\s*=\s*[\"'][^\"']{8,}[\"']", "high"),
    (r"execute\(\s*f[\"']", "high"),
    (r"pickle\.loads?\(", "high"),
    (r"yaml\.load\(", "high"),
    (r"\.innerHTML\s*=", "high"),
    (r"^\s*except\s*:", "medium"),
    (r"\bis\s+[\"']", "medium"),
]


def regex_reviewer(case: Case) -> list[dict]:
    """A pattern linter: finds what a regular expression can, misses anything that needs reading the logic."""
    found = []
    for path, n, text in added_lines(case.diff):
        for pattern, severity in REGEX_RULES:
            if re.search(pattern, text):
                found.append({"path": path, "line": n, "severity": severity, "message": "pattern match"})
                break
    return found


BUILTIN: dict[str, Reviewer] = {"none": none_reviewer, "all-lines": all_lines_reviewer, "regex": regex_reviewer}


def parse_findings(stdout: str) -> list[dict]:
    start = stdout.find("{")
    while start != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(stdout[start:])
        except json.JSONDecodeError:
            start = stdout.find("{", start + 1)
            continue
        if isinstance(obj, dict) and isinstance(obj.get("findings"), list):
            return [f for f in obj["findings"] if isinstance(f, dict) and "path" in f and "line" in f]
        start = stdout.find("{", start + 1)
    raise ReviewerError("the command did not print a JSON object with a `findings` list")


def command_reviewer(command: str, timeout: float = 180) -> Reviewer:
    argv = shlex.split(command)

    def run(case: Case) -> list[dict]:
        try:
            done = subprocess.run(argv, input=case.diff, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise ReviewerError(f"timed out after {timeout:.0f}s") from e
        except OSError as e:
            raise ReviewerError(f"could not start the command: {e.__class__.__name__}") from e
        if done.returncode not in (0, 1):
            tail = (done.stderr or "").strip().splitlines()[-1:] or ["no error output"]
            raise ReviewerError(f"exit code {done.returncode}: {tail[0][:200]}")
        return parse_findings(done.stdout)

    return run
