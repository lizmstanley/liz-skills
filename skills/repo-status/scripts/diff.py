#!/usr/bin/env python3
"""Compare two collect.py outputs and print what changed, one JSON line per repo with changes.

diff.py <older.jsonl> <newer.jsonl>
The last line is a summary: {"summary": {...}}.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PR_FIELDS = ("draft", "review", "ci")


def load(path: Path) -> dict[str, dict]:
    repos = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line) if line.strip() else {}
        if "repo" in record:
            repos[record["repo"]] = record
    return repos


def by_number(items: list[dict]) -> dict[int, dict]:
    return {item["number"]: item for item in items}


def brief(item: dict) -> dict:
    return {"number": item["number"], "title": item["title"]}


def pr_changes(old: dict, new: dict) -> dict:
    old_open, new_open = by_number(old.get("open_prs", [])), by_number(new.get("open_prs", []))
    merged = by_number(new.get("merged_prs", []))
    changed = []
    for number in sorted(old_open.keys() & new_open.keys()):
        fields = {f: [old_open[number][f], new_open[number][f]] for f in PR_FIELDS if old_open[number][f] != new_open[number][f]}
        if fields:
            changed.append({**brief(new_open[number]), "changes": fields})
    return {
        "opened_prs": [brief(new_open[n]) for n in sorted(new_open.keys() - old_open.keys())],
        "left_open_prs": [{**brief(old_open[n]), "outcome": "merged" if n in merged else "closed"}
                          for n in sorted(old_open.keys() - new_open.keys())],
        "changed_prs": changed,
    }


def issue_changes(old: dict, new: dict) -> dict:
    old_open, new_open = by_number(old.get("open_issues", [])), by_number(new.get("open_issues", []))
    closed = by_number(new.get("closed_issues", []))
    return {
        "opened_issues": [brief(new_open[n]) for n in sorted(new_open.keys() - old_open.keys())],
        "closed_issues": [{**brief(old_open[n]), "reason": closed.get(n, {}).get("reason", "unknown")}
                          for n in sorted(old_open.keys() - new_open.keys())],
    }


def ci_state(run: dict) -> str:
    return run.get("conclusion") or run.get("status") or "unknown"


def ci_changes(old: dict, new: dict) -> list[dict]:
    old_runs = {run["workflow"]: ci_state(run) for run in old.get("default_branch_ci", [])}
    new_runs = {run["workflow"]: ci_state(run) for run in new.get("default_branch_ci", [])}
    return [{"workflow": name, "from": old_runs.get(name, "none"), "to": state}
            for name, state in sorted(new_runs.items()) if old_runs.get(name, "none") != state]


def new_releases(old: dict, new: dict) -> list[dict]:
    seen = {release["tag"] for release in old.get("releases", [])}
    return [release for release in new.get("releases", []) if release["tag"] not in seen]


def repo_changes(old: dict, new: dict) -> dict:
    found = {**pr_changes(old, new), **issue_changes(old, new),
             "ci_changes": ci_changes(old, new), "new_releases": new_releases(old, new)}
    return {key: value for key, value in found.items() if value}


def compare(older: dict[str, dict], newer: dict[str, dict]) -> tuple[list[dict], dict]:
    lines = [{"repo": name, "status": "new in window"} for name in sorted(newer.keys() - older.keys())]
    lines += [{"repo": name, "status": "left window"} for name in sorted(older.keys() - newer.keys())]
    unchanged = 0
    for name in sorted(older.keys() & newer.keys()):
        changes = repo_changes(older[name], newer[name])
        if changes:
            lines.append({"repo": name, "status": "changed", **changes})
        else:
            unchanged += 1
    return lines, {"repos_before": len(older), "repos_now": len(newer), "unchanged": unchanged}


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: diff.py <older.jsonl> <newer.jsonl>", file=sys.stderr)
        return 2
    lines, summary = compare(load(Path(sys.argv[1])), load(Path(sys.argv[2])))
    for line in lines:
        print(json.dumps(line, separators=(",", ":")))
    print(json.dumps({"summary": summary}, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
