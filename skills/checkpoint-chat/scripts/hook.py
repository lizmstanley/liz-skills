#!/usr/bin/env python3
"""Claude Code hooks for checkpoint-chat. Reads the hook's JSON on stdin.

hook.py pre-compact     save an auto checkpoint with anchors; print instructions for the compaction summary
hook.py after-compact   print one line of context naming the auto checkpoint (SessionStart, matcher "compact")
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from anchors import github_line, snapshot

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
GITHUB_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/(?:pull|issues)/\d+")
MAX_FILES = 20
MAX_GITHUB_ITEMS = 5
SUMMARY_INSTRUCTIONS = """\
Keep these in the summary, with exact names, paths, URLs, and YYYY-MM-DD dates:
- The goal, as the user last stated it.
- Each choice the user made, accepted, ruled out, or reversed, with its one-line reason.
- The latest output delivered: path, PR, commit, or link.
- Open questions and unchecked claims.
- The next action, and whether the user named it.
Anchors for the repos, edited files, PRs, and issues were saved to {path}."""


def checkpoint_dir() -> Path:
    return Path(os.environ.get("CHECKPOINT_DIR", Path.home() / ".checkpoints")).expanduser()


def auto_path(session_id: str) -> Path:
    return checkpoint_dir() / f"auto-{session_id[:8]}.md"


def transcript_targets(transcript: Path) -> tuple[list[str], list[str]]:
    """Files edited in the session that still exist, most recently edited last, and the GitHub items it mentioned."""
    files: list[str] = []
    urls: list[str] = []
    with transcript.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            urls.extend(url for url in GITHUB_URL.findall(line) if url not in urls)
            entry = json.loads(line) if line.strip() else {}
            content = (entry.get("message") or {}).get("content")
            for block in content if entry.get("type") == "assistant" and isinstance(content, list) else []:
                path = block.get("input", {}).get("file_path") if block.get("name") in EDIT_TOOLS else None
                if path:
                    files = [*(kept for kept in files if kept != path), path]
    existing = [path for path in files if Path(path).is_file()]
    return existing[-MAX_FILES:], urls[-MAX_GITHUB_ITEMS:]


def auto_checkpoint(cwd: str, transcript: Path, trigger: str) -> str:
    files, urls = transcript_targets(transcript)
    anchor_lines = snapshot([cwd, *files]) + [line for url in urls if (line := github_line(url))]
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    return "\n".join([
        f"CHECKPOINT · {stamp} · auto before {trigger} compaction",
        "Resume: this is an auto checkpoint with anchors only. Fill in the other sections with checkpoint-chat Save.",
        "", "## Goal", "unknown", "", "## Anchors", *(anchor_lines or ["none"]),
        "", "## Settled", "none", "", "## State", "none", "", "## Delivered", "none",
        "", "## Open", "- every section but Anchors is empty · owner: agent", "", "## Conflicts", "none",
        "", "## Next", "Fill in this checkpoint with checkpoint-chat Save (confirm first)", "", "## Bring back", "none", "",
    ])


def pre_compact(event: dict) -> None:
    path = auto_path(event["session_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(auto_checkpoint(event["cwd"], Path(event["transcript_path"]), event.get("trigger", "auto")))
    print(SUMMARY_INSTRUCTIONS.format(path=path))


def after_compact(event: dict) -> None:
    path = auto_path(event["session_id"])
    if path.is_file():
        print(f"Before compaction, checkpoint anchors were saved to {path}. "
              "If the user wants to save or hand off this work, fill it in with checkpoint-chat Save.")


def main() -> int:
    handlers = {"pre-compact": pre_compact, "after-compact": after_compact}
    if len(sys.argv) != 2 or sys.argv[1] not in handlers:
        print(f"usage: hook.py {{{'|'.join(handlers)}}}", file=sys.stderr)
        return 1
    try:
        handlers[sys.argv[1]](json.load(sys.stdin))
    # Exit 2 would block compaction, and a crash here must never stop the session, so report and exit 0.
    except (OSError, KeyError, ValueError, SystemExit) as error:
        print(f"checkpoint-chat hook: skipped: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
