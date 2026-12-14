#!/usr/bin/env python3
"""Check a checkpoint's format. Prints `line N: problem` per failure; exit 1 when any.

lint.py <checkpoint.md>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HEADINGS = ("Goal", "Anchors", "Settled", "State", "Delivered", "Open", "Conflicts", "Next", "Bring back")
TAGGED = ("State", "Delivered")
MAX_WORDS = 500
TAG = re.compile(r"\[(git|file|pr|issue|ran|chat)\b[^\]]*\]\s*$")
ANCHOR = re.compile(
    r"^- (repo \S.* · branch \S+ · HEAD [0-9a-f]{40} · dirty \d+ · worktree [0-9a-f]{12}"
    r"|file \S.* · sha256 [0-9a-f]{12}"
    r"|pr https://github\.com/\S+ · state [A-Z]+ · head [0-9a-f]{40}"
    r"|issue https://github\.com/\S+ · state [A-Z]+)$"
)
STATUS = re.compile(r"^(settled|ruled out|replaced by (S\d+))$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CONFLICT = re.compile(r"^- C\d+ ")
RELATIVE_DATE = re.compile(r"\b(yesterday|today|tomorrow|last week|next week|this morning)\b", re.IGNORECASE)
Section = list[tuple[int, str]]


def sections(lines: list[str]) -> tuple[dict[str, Section], list[str]]:
    found: dict[str, Section] = {}
    order: list[str] = []
    current = None
    for number, line in enumerate(lines, start=1):
        if line.startswith("## "):
            current = line[3:].strip()
            order.append(current)
            found[current] = []
        elif current and line.strip():
            found[current].append((number, line.strip()))
    return found, order


def header_problems(lines: list[str]) -> list[str]:
    parts = lines[0].split(" · ") if lines else []
    if len(parts) != 3 or parts[0] != "CHECKPOINT" or not re.match(r"\d{4}-\d{2}-\d{2} ", parts[1]):
        return ["line 1: header is not `CHECKPOINT · <YYYY-MM-DD HH:MM TZ> · <label>`"]
    return []


def heading_problems(found: dict[str, Section], order: list[str]) -> list[str]:
    problems = [f"missing section: {name}" for name in HEADINGS if name not in found]
    problems += [f"empty section: {name}; write `none`" for name in HEADINGS if name in found and not found[name]]
    present = [name for name in order if name in HEADINGS]
    if present != [name for name in HEADINGS if name in present]:
        problems.append(f"sections out of order: {', '.join(present)}")
    return problems


def is_none(section: Section) -> bool:
    return len(section) == 1 and section[0][1].removeprefix("- ") == "none"


def anchor_problems(section: Section) -> list[str]:
    if is_none(section):
        return []
    return [f"line {number}: malformed anchor" for number, line in section if not ANCHOR.match(line)]


def tag_problems(found: dict[str, Section]) -> list[str]:
    return [
        f"line {number}: {name} line has no evidence tag at its end"
        for name in TAGGED
        if not is_none(found.get(name, []))
        for number, line in found.get(name, [])
        if not TAG.search(line)
    ]


def settled_problems(section: Section) -> list[str]:
    if is_none(section):
        return []
    rows = [(number, [cell.strip() for cell in line.strip("|").split("|")]) for number, line in section]
    rows = [(number, cells) for number, cells in rows if cells and re.match(r"^S\d+$", cells[0])]
    ids = [cells[0] for _, cells in rows]
    problems = [f"duplicate Settled ID: {i}" for i in sorted(set(ids)) if ids.count(i) > 1]
    for number, cells in rows:
        if len(cells) != 6:
            problems.append(f"line {number}: Settled row needs 6 cells, has {len(cells)}")
            continue
        status = STATUS.match(cells[2])
        if not status:
            problems.append(f"line {number}: status is not settled, ruled out, or replaced by S<n>")
        elif status.group(2) and status.group(2) not in ids:
            problems.append(f"line {number}: replaced by {status.group(2)}, which does not exist")
        if not DATE.match(cells[5]):
            problems.append(f"line {number}: date is not YYYY-MM-DD")
    return problems


def conflict_problems(section: Section) -> list[str]:
    if is_none(section):
        return []
    return [f"line {number}: conflict line does not start with `- C<n> `" for number, line in section if not CONFLICT.match(line)]


def text_problems(lines: list[str], found: dict[str, Section]) -> list[str]:
    anchor_numbers = {number for number, _ in found.get("Anchors", [])}
    words = sum(len(line.split()) for number, line in enumerate(lines, start=1) if number not in anchor_numbers)
    problems = [f"{words} words outside Anchors; cap is {MAX_WORDS}; cut State first"] if words > MAX_WORDS else []
    problems += [
        f"line {number}: relative date {match.group(0)!r}; use YYYY-MM-DD"
        for number, line in enumerate(lines, start=1)
        if number > 2 and (match := RELATIVE_DATE.search(line))
    ]
    return problems


def lint(text: str) -> list[str]:
    lines = text.strip("\n").splitlines()
    found, order = sections(lines)
    return [
        *header_problems(lines),
        *heading_problems(found, order),
        *anchor_problems(found.get("Anchors", [])),
        *tag_problems(found),
        *settled_problems(found.get("Settled", [])),
        *conflict_problems(found.get("Conflicts", [])),
        *text_problems(lines, found),
    ]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: lint.py <checkpoint.md>", file=sys.stderr)
        return 2
    problems = lint(Path(sys.argv[1]).expanduser().read_text(encoding="utf-8"))
    print("\n".join(problems) or "ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
