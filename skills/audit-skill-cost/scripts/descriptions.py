#!/usr/bin/env python3
"""Rank skill descriptions by size. Every installed skill's description loads in every session.

descriptions.py <dir> [<dir> ...]   each dir is searched for */SKILL.md
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

CHARS_PER_TOKEN = 4
BLOCK_MARKERS = (">", "|", ">-", "|-", ">+", "|+")


@dataclass(frozen=True)
class Description:
    path: Path
    name: str
    text: str


def frontmatter(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    end = next((i for i, line in enumerate(lines[1:], start=1) if line.strip() == "---"), len(lines))
    return lines[1:end]


def field(lines: list[str], key: str) -> str:
    """A top-level YAML scalar: plain, quoted, or a `>` / `|` block."""
    for index, line in enumerate(lines):
        if not line.startswith(f"{key}:"):
            continue
        value = line.split(":", 1)[1].strip()
        if value not in BLOCK_MARKERS:
            return value.strip("'\"")
        block = []
        for following in lines[index + 1:]:
            if following and not following.startswith((" ", "\t")):
                break
            block.append(following.strip())
        return " ".join(part for part in block if part)
    return ""


def descriptions(dirs: list[Path]) -> list[Description]:
    found = []
    for skill_file in sorted({path for directory in dirs for path in directory.glob("**/SKILL.md")}):
        lines = frontmatter(skill_file)
        name = field(lines, "name") or skill_file.parent.name
        found.append(Description(skill_file, name, field(lines, "description")))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Rank skill descriptions by size.")
    parser.add_argument("dirs", nargs="+", type=Path)
    args = parser.parse_args()

    found = descriptions([directory.expanduser() for directory in args.dirs])
    if not found:
        print("no SKILL.md files found")
        return 1
    total = sum(len(item.text) for item in found)
    print(f"skills: {len(found)}; description chars: {total}; est. tokens per session: {total // CHARS_PER_TOKEN}")
    print("chars  est. tokens  name  path")
    for item in sorted(found, key=lambda d: len(d.text), reverse=True):
        print(f"{len(item.text):>5}  {len(item.text) // CHARS_PER_TOKEN:>11}  {item.name}  {item.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
