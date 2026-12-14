#!/usr/bin/env python3
"""Check relative Markdown links and heading anchors in a repo's tracked .md files.

links.py <repo root>   prints `file:line: problem` per broken link; exit 1 when any
"""
from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from functools import cache
from pathlib import Path
from urllib.parse import unquote

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
INLINE_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
EXTERNAL = re.compile(r"^([a-z][a-z0-9+.-]*:|//)", re.IGNORECASE)
FENCE = ("```", "~~~")
CODE_SPAN = re.compile(r"`[^`]*`")


def tracked_markdown(root: Path) -> list[Path]:
    result = subprocess.run(["git", "-C", str(root), "ls-files", "*.md"], capture_output=True, text=True, check=True)
    return [root / line for line in result.stdout.splitlines()]


def outside_fences(path: Path) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    in_fence = False
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
        if line.lstrip().startswith(FENCE):
            in_fence = not in_fence
            continue
        if not in_fence:
            lines.append((number, line))
    return lines


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: link text kept, lowercased, punctuation dropped, spaces to hyphens."""
    text = INLINE_LINK.sub(r"\1", heading).lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


@cache
def anchors(path: Path) -> frozenset[str]:
    seen: Counter[str] = Counter()
    found: set[str] = set()
    for _, line in outside_fences(path):
        match = HEADING.match(line)
        if not match:
            continue
        base = slug(match.group(2))
        found.add(f"{base}-{seen[base]}" if seen[base] else base)
        seen[base] += 1
    return frozenset(found)


def problem(source: Path, target: str, root: Path) -> str | None:
    path_part, _, anchor = unquote(target).partition("#")
    resolved = (source.parent / path_part).resolve() if path_part else source
    if root.resolve() not in resolved.parents and resolved != root.resolve():
        return f"{target}: points outside the repo"
    if not resolved.exists():
        return f"{target}: no such file"
    if anchor and resolved.suffix == ".md" and anchor.lower() not in anchors(resolved):
        return f"{target}: no heading with anchor #{anchor}"
    return None


def check(root: Path) -> list[str]:
    problems = []
    for source in tracked_markdown(root):
        rel = source.relative_to(root)
        for number, line in outside_fences(source):
            for target in LINK.findall(CODE_SPAN.sub("", line)):
                if EXTERNAL.match(target):
                    continue
                found = problem(source, target, root)
                if found:
                    problems.append(f"{rel}:{number}: {found}")
    return problems


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: links.py <repo root>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).expanduser().resolve()
    problems = check(root)
    print("\n".join(problems) or "no broken links")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
