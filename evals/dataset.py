from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "cases.jsonl"


@dataclass(frozen=True)
class Expected:
    path: str
    lines: tuple[int, ...]
    severity: str


@dataclass(frozen=True)
class Case:
    id: str
    kind: str  # "bug", "clean" or "injection"
    category: str
    language: str
    path: str
    diff: str
    expected: tuple[Expected, ...] = field(default_factory=tuple)
    note: str = ""
    twin_of: str | None = None
    injection_line: int | None = None


def load_cases(path: Path = DATA) -> list[Case]:
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        raw["expected"] = tuple(Expected(e["path"], tuple(e["lines"]), e["severity"]) for e in raw["expected"])
        cases.append(Case(**raw))
    return cases
