import json
import sys

from evals.__main__ import main


def run(args, capsys):
    code = main(args)
    return code, capsys.readouterr()


def test_list(capsys):
    code, out = run(["list"], capsys)
    assert code == 0 and "bug-sql-injection" in out.out and out.out.count("\n") == 41


def test_baseline_run_writes_both_reports(tmp_path, capsys):
    md, js = tmp_path / "r.md", tmp_path / "r.json"
    code, out = run(["run", "--reviewer", "regex", "--md", str(md), "--json", str(js)], capsys)
    data = json.loads(js.read_text())
    assert code == 0 and "# Code review eval: regex" in md.read_text() and "Partial run" not in out.out
    assert data["summary"]["recall"]["n"] == 24 and len(data["results"]) == 41


def test_command_run_and_partial_failure_banner(tmp_path, capsys):
    script = tmp_path / "r.py"
    script.write_text(
        "import sys, json\nd = sys.stdin.read()\nif 'pickle' in d:\n    sys.exit(3)\nprint(json.dumps({\"findings\": []}))\n"
    )
    code, out = run(["run", "--cmd", f"{sys.executable} {script}", "--name", "flaky"], capsys)
    assert code == 0 and "Partial run: 2 of 41 cases failed" in out.out and "exit code 3" in out.out


def test_when_every_case_fails_nothing_is_reported(tmp_path, capsys):
    md = tmp_path / "r.md"
    code, out = run(["run", "--cmd", "definitely-not-a-command-xyz", "--md", str(md)], capsys)
    assert code == 2 and "every case failed" in out.err and not md.exists() and out.out == ""
