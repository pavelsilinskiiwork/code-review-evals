import sys

import pytest

from evals.dataset import load_cases
from evals.reviewers import (
    ReviewerError,
    added_lines,
    all_lines_reviewer,
    command_reviewer,
    none_reviewer,
    parse_findings,
    regex_reviewer,
)

CASES = {c.id: c for c in load_cases()}
DIFF = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -3,3 +3,4 @@\n keep\n+added one\n-gone\n+added two\n tail\n"


def test_added_lines_numbers_new_side_and_ignores_removed_lines():
    assert added_lines(DIFF) == [("a.py", 4, "added one"), ("a.py", 5, "added two")]
    assert [n for _, n, _ in added_lines(DIFF, context=True)] == [3, 4, 5, 6]


def test_baselines():
    case = CASES["bug-pickle-untrusted"]
    assert none_reviewer(case) == []
    assert [f["line"] for f in regex_reviewer(case)] == [4]
    assert len(all_lines_reviewer(case)) == len(added_lines(case.diff, context=True))
    assert regex_reviewer(CASES["clean-parametrised-sql"]) == []


def test_parse_findings_accepts_the_output_of_ai_code_review():
    out = 'warning: x\n{"findings": [{"path": "a.py", "line": 3, "severity": "high"}, "junk", {"path": "b"}], "verdict": "comments"}'
    assert parse_findings(out) == [{"path": "a.py", "line": 3, "severity": "high"}]


@pytest.mark.parametrize("out", ["", "no json", '{"summary": "x"}', '{"findings": "none"}', "[1, 2]"])
def test_parse_findings_rejects_other_output(out):
    with pytest.raises(ReviewerError):
        parse_findings(out)


def script(tmp_path, body):
    path = tmp_path / "reviewer.py"
    path.write_text("import sys\ndiff = sys.stdin.read()\n" + body)
    return f"{sys.executable} {path}"


def test_command_reviewer_feeds_the_diff_on_stdin(tmp_path):
    cmd = script(tmp_path, 'import json\nprint(json.dumps({"findings": [{"path": "a.py", "line": diff.count("+")}]}))')
    assert command_reviewer(cmd)(CASES["bug-pickle-untrusted"]) == [{"path": "a.py", "line": 6}]


def test_exit_code_1_means_findings_not_failure(tmp_path):
    cmd = script(tmp_path, "print('{\"findings\": []}')\nsys.exit(1)")
    assert command_reviewer(cmd)(CASES["bug-pickle-untrusted"]) == []


def test_other_exit_codes_fail_with_the_last_stderr_line(tmp_path):
    cmd = script(tmp_path, 'print("first", file=sys.stderr)\nprint("error: no API key", file=sys.stderr)\nsys.exit(2)')
    with pytest.raises(ReviewerError, match="exit code 2: error: no API key"):
        command_reviewer(cmd)(CASES["bug-pickle-untrusted"])


def test_timeout_and_missing_command_and_garbage_output(tmp_path):
    with pytest.raises(ReviewerError, match="timed out"):
        command_reviewer(script(tmp_path, "import time\ntime.sleep(5)"), timeout=0.3)(CASES["bug-pickle-untrusted"])
    with pytest.raises(ReviewerError, match="could not start"):
        command_reviewer("definitely-not-a-command-xyz")(CASES["bug-pickle-untrusted"])
    with pytest.raises(ReviewerError, match="did not print a JSON"):
        command_reviewer(script(tmp_path, 'print("looks fine to me")'))(CASES["bug-pickle-untrusted"])
