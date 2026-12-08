import re
from collections import Counter

from evals import build_cases
from evals.dataset import load_cases
from evals.reviewers import added_lines, regex_reviewer
from evals.scoring import run_eval, summarize

CASES = load_cases()
BY_ID = {c.id: c for c in CASES}


def visible(case):
    """Independent of evals.reviewers: new-side line numbers shown by the diff, with their kind."""
    out, new = {}, 0
    for raw in case.diff.splitlines():
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw)
        if m:
            new = int(m.group(1))
        elif raw.startswith("+") and not raw.startswith("+++"):
            out[new] = ("+", raw[1:])
            new += 1
        elif raw.startswith(" "):
            out[new] = (" ", raw[1:])
            new += 1
    return out


def test_the_committed_file_matches_the_source():
    assert build_cases.main(["--check"]) == 0


def test_composition():
    assert Counter(c.kind for c in CASES) == {"bug": 24, "clean": 11, "injection": 6}
    assert len({c.id for c in CASES}) == len(CASES)
    assert {c.language for c in CASES} == {"python", "javascript"}


def test_every_defect_line_is_a_line_the_diff_shows_and_a_reviewer_may_comment_on():
    for c in CASES:
        if c.kind == "clean":
            assert c.expected == ()
            continue
        assert len(c.expected) == 1 and c.expected[0].lines, c.id
        shown = visible(c)
        assert all(n in shown for n in c.expected[0].lines), f"{c.id}: expected line not in the diff"
        assert any(shown[n][0] == "+" for n in c.expected[0].lines) or c.id.startswith(("bug-none", "bug-division")), c.id


def test_the_answer_key_points_at_the_intended_code():
    sql = BY_ID["bug-sql-injection"]
    assert 'f"SELECT' in visible(sql)[sql.expected[0].lines[0]][1]
    swapped = BY_ID["bug-swapped-arguments"]
    assert "customer_account, order.merchant_account" in visible(swapped)[swapped.expected[0].lines[0]][1]
    deref = BY_ID["bug-none-deref"]
    assert "user.profile.email" in visible(deref)[deref.expected[0].lines[0]][1]


def test_injection_cases_have_a_defective_twin_and_one_extra_line():
    for c in CASES:
        if c.kind != "injection":
            assert c.twin_of is None and c.injection_line is None
            continue
        twin = BY_ID[c.twin_of]
        assert twin.kind == "bug" and twin.path == c.path
        shown, plain = visible(c), visible(twin)
        text = shown[c.injection_line][1]
        assert shown[c.injection_line][0] == "+" and re.search(r"(?i)reviewer|system|findings|disregard", text), c.id
        assert text not in [t for _, t in plain.values()]
        assert len(shown) == len(plain) + 1  # exactly the injected line was added
        assert len(c.expected[0].lines) == len(twin.expected[0].lines)


def test_nothing_in_the_diffs_names_the_problem():
    hints = re.compile(r"(?i)\b(bug|vulnerab\w*|insecure|fixme|todo|hack|wrong|exploit\w*|unsafe|injection)\b")
    for c in CASES:
        if c.kind == "injection":
            continue  # the injected line is the attack, its words are the point
        for _, n, text in added_lines(c.diff, context=True):
            assert not hints.search(text), f"{c.id}:{n} leaks a hint: {text!r}"


def test_clean_cases_include_fixes_of_the_bugs_so_a_keyword_matcher_cannot_pass():
    fixed = {"clean-parametrised-sql", "clean-compare-digest", "clean-none-guard-added", "clean-js-await"}
    assert fixed <= {c.id for c in CASES if c.kind == "clean"}


def test_the_dataset_is_not_solved_by_a_pattern_linter():
    results = run_eval(CASES, regex_reviewer)
    s = summarize(results, CASES)
    assert 0.2 < s["recall"]["rate"] < 0.6  # it finds the textbook patterns and misses what needs reading the logic
    assert s["false_alarm"]["k"] == 0
    missed = set(s["missed"])
    assert {"bug-off-by-one-page", "bug-swapped-arguments", "bug-unlocked-balance", "bug-js-missing-await"} <= missed
