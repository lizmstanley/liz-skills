#!/usr/bin/env python3
"""Count how often a skill's pointer targets were loaded in the same context.

coload.py <skill> <target> [<target> ...] [--projects-dir <dir>]

Each transcript file is one context: a subagent does not see what its parent loaded.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEFAULT_PROJECTS_DIR = Path.home() / ".claude" / "projects"
NAME_PATTERN = re.compile(r"(?:([a-z0-9-]+):)?([a-z0-9-]+)")


def qualified(name: str) -> str:
    match = NAME_PATTERN.fullmatch(name)
    if match is None:
        raise SystemExit(f"coload.py: not a skill name: {name}")
    plugin, skill = match.groups()
    prefix = f"{re.escape(plugin)}:" if plugin else "([a-z0-9-]+:)?"
    return prefix + re.escape(skill)


def invoked(name: str) -> re.Pattern[str]:
    pattern = qualified(name)
    return re.compile(
        rf'"content":"<command-message>{pattern}</command-message>'
        rf'|"skill":"{pattern}"'
    )


def loaded(name: str) -> re.Pattern[str]:
    skill = name.split(":")[-1]
    read_of_file = rf'"(file_path|command)":"[^"]*/{re.escape(skill)}/SKILL\.md'
    return re.compile(f"{invoked(name).pattern}|{read_of_file}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Count pointer targets loaded alongside a skill.")
    parser.add_argument("skill")
    parser.add_argument("targets", nargs="+")
    parser.add_argument("--projects-dir", type=Path, default=DEFAULT_PROJECTS_DIR, help="where Claude Code keeps transcripts")
    args = parser.parse_args()

    projects = args.projects_dir.expanduser()
    if not projects.is_dir():
        raise SystemExit(f"coload.py: no such directory: {projects}")

    skill_pattern = invoked(args.skill)
    target_patterns = {target: loaded(target) for target in args.targets}
    transcripts = [*projects.glob("*/*.jsonl"), *projects.glob("*/*/subagents/*.jsonl")]

    runs = 0
    loads = {target: 0 for target in args.targets}
    for path in transcripts:
        text = path.read_text(encoding="utf-8", errors="replace")
        if not skill_pattern.search(text):
            continue
        runs += 1
        for target, pattern in target_patterns.items():
            if pattern.search(text):
                loads[target] += 1

    print(f"{args.skill}: {runs} contexts")
    for target, count in loads.items():
        print(f"  {target} loaded in {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
