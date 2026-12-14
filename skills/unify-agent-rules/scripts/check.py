#!/usr/bin/env python3
"""Check a repo's agent instruction files. Prints `file:line: problem` per failure; exit 1 when any.

check.py <repo root> [--private <term>]...
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

MAX_LINES = 200
MAX_BYTES = 16 * 1024
INSTRUCTION_GLOBS = (
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/CLAUDE.md",
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".github/instructions/**/*.instructions.md",
    ".claude/rules/**/*.md",
)
CODE_SPAN = re.compile(r"`([^`\s]+)`")
HOME_PATH = re.compile(r"(~/|/home/[^/\s]+/|/Users/[^/\s]+/|[A-Z]:\\Users\\)")
NOT_A_PATH = re.compile(r"^[-/~$@]|^\.[A-Za-z0-9]+$|[*<>{}|=:]")
FILE_EXTENSION = re.compile(
    r"\.(md|mdc|json|jsonc|ya?ml|toml|ini|cfg|txt|lock|env|sh|bash|py|ts|tsx|js|jsx|mjs|cjs|go|rs|rb|java|kt|swift|sql|css|scss|html)$"
)


def tracked_paths(root: Path) -> set[str]:
    result = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=True)
    return set(result.stdout.splitlines())


def instruction_files(root: Path) -> list[Path]:
    found = {path for pattern in INSTRUCTION_GLOBS for path in root.glob(pattern) if path.is_file()}
    return sorted(found)


def looks_like_path(token: str) -> bool:
    return not NOT_A_PATH.search(token) and ("/" in token or bool(FILE_EXTENSION.search(token)))


def is_ignored(root: Path, relative: str) -> bool:
    return subprocess.run(["git", "-C", str(root), "check-ignore", "-q", relative], check=False).returncode == 0


def path_exists(token: str, root: Path, tracked: set[str]) -> bool:
    """True for a path on disk, a tracked path ending in the token, or a path git ignores (build output)."""
    relative = token.removeprefix("./").rstrip("/")
    if (root / relative).exists() or is_ignored(root, token.removeprefix("./")):
        return True
    as_file = "/" + relative
    as_dir = as_file + "/"
    return any(f"/{path}".endswith(as_file) or as_dir in f"/{path}" for path in tracked)


def size_problems(path: Path, rel: str) -> list[str]:
    data = path.read_bytes()
    lines = data.count(b"\n")
    if lines > MAX_LINES or len(data) > MAX_BYTES:
        return [f"{rel}:1: {lines} lines, {len(data)} bytes; cap is {MAX_LINES} lines and {MAX_BYTES} bytes"]
    return []


def claude_md_problems(root: Path) -> list[str]:
    claude = root / "CLAUDE.md"
    if not claude.is_file():
        return ["CLAUDE.md:1: missing; create it with `@AGENTS.md` on line 1"]
    first = (claude.read_text(encoding="utf-8").splitlines() or [""])[0].strip()
    return [] if first == "@AGENTS.md" else [f"CLAUDE.md:1: line 1 is {first!r}, not @AGENTS.md"]


def gemini_problems(root: Path) -> list[str]:
    settings = root / ".gemini" / "settings.json"
    if not settings.is_file():
        return [".gemini/settings.json:1: missing; Gemini CLI reads GEMINI.md, not AGENTS.md"]
    try:
        names = json.loads(settings.read_text(encoding="utf-8")).get("context", {}).get("fileName", [])
    except json.JSONDecodeError as error:
        return [f".gemini/settings.json:{error.lineno}: does not parse: {error.msg}"]
    names = [names] if isinstance(names, str) else names
    return [] if "AGENTS.md" in names else [".gemini/settings.json:1: context.fileName does not list AGENTS.md"]


def line_problems(path: Path, rel: str, root: Path, tracked: set[str], private: list[str]) -> list[str]:
    problems: list[str] = []
    in_fence = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        if HOME_PATH.search(line):
            problems.append(f"{rel}:{number}: home-directory path")
        problems.extend(f"{rel}:{number}: private reference {term!r}" for term in private if term.lower() in line.lower())
        if in_fence:
            continue
        missing = [t for t in CODE_SPAN.findall(line) if looks_like_path(t) and not path_exists(t, root, tracked)]
        problems.extend(f"{rel}:{number}: `{token}` not found in the repo" for token in missing)
    return problems


def check(root: Path, private: list[str]) -> list[str]:
    tracked = tracked_paths(root)
    problems: list[str] = []
    if not (root / "AGENTS.md").is_file():
        problems.append("AGENTS.md:1: missing")
    problems.extend(claude_md_problems(root))
    problems.extend(gemini_problems(root))
    for path in instruction_files(root):
        rel = str(path.relative_to(root))
        if rel in ("AGENTS.md", "CLAUDE.md"):
            problems.extend(size_problems(path, rel))
        problems.extend(line_problems(path, rel, root, tracked, private))
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a repo's agent instruction files.")
    parser.add_argument("root", type=Path)
    parser.add_argument("--private", action="append", default=[], help="a term that must not appear; repeat")
    args = parser.parse_args()

    root = args.root.expanduser().resolve()
    if not (root / ".git").exists():
        print(f"check.py: not a git repo root: {root}", file=sys.stderr)
        return 2
    problems = check(root, args.private)
    print("\n".join(problems) or "no problems found")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
