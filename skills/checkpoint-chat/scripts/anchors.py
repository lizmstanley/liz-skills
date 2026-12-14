#!/usr/bin/env python3
"""Write or check the anchors and evidence tags of a chat checkpoint.

anchors.py snapshot <path or GitHub URL> [...]   print anchor lines for repos, files, PRs, and issues
anchors.py check <checkpoint.md>                 compare anchors and tagged claims with now
                                                 exit 0 all same, 1 something changed or unchecked, 2 malformed
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

SEPARATOR = " · "
HASH_LENGTH = 12
SHORT_SHA = 7
CLAIM_PREVIEW = 60
GH_TIMEOUT = 30
GITHUB_ITEM = re.compile(r"^https://github\.com/[^/]+/[^/]+/(pull|issues)/\d+$")
GIT_TAG = re.compile(r"\[git (?P<repo>[^\]@\s]+)@(?P<sha>[0-9a-f]{7,40})(?: (?P<paths>[^\]]+))?\]")
FILE_TAG = re.compile(r"\[file (?P<path>\S+) sha256:(?P<hash>[0-9a-f]{12})\]")
ITEM_TAG = re.compile(r"\[(?P<kind>pr|issue) (?P<url>\S+) (?P<state>[A-Za-z]+)\]")
ANCHOR_KINDS = ("repo", "file", "pr", "issue")


@dataclass(frozen=True)
class RepoState:
    root: Path
    branch: str
    head: str
    dirty: int
    worktree: str

    def line(self) -> str:
        return SEPARATOR.join([
            f"- repo {self.root}", f"branch {self.branch}", f"HEAD {self.head}",
            f"dirty {self.dirty}", f"worktree {self.worktree}",
        ])


@dataclass(frozen=True)
class Result:
    status: str
    subject: str
    detail: str = ""

    def line(self) -> str:
        return f"{self.status:<10}{self.subject}" + (f": {self.detail}" if self.detail else "")


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)


def repo_root(path: Path) -> Path | None:
    start = path if path.is_dir() else path.parent
    result = git(start, "rev-parse", "--show-toplevel")
    return Path(result.stdout.strip()) if result.returncode == 0 else None


def worktree_hash(root: Path) -> str:
    """Changes to tracked files and the content of untracked ones, so two different edits never look the same."""
    digest = hashlib.sha256()
    diff = subprocess.run(["git", "-C", str(root), "diff", "HEAD", "--binary"], capture_output=True, check=False)
    digest.update(diff.stdout)
    for name in sorted(git(root, "ls-files", "--others", "--exclude-standard").stdout.splitlines()):
        digest.update(name.encode())
        digest.update((root / name).read_bytes())
    return digest.hexdigest()[:HASH_LENGTH]


def repo_state(root: Path) -> RepoState:
    branch = git(root, "branch", "--show-current").stdout.strip() or "detached"
    head = git(root, "rev-parse", "HEAD").stdout.strip()
    dirty = len(git(root, "status", "--porcelain").stdout.splitlines())
    return RepoState(root, branch, head, dirty, worktree_hash(root))


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:HASH_LENGTH]


def github_state(url: str) -> dict[str, str] | None:
    """State of a PR or issue from `gh`, or None when `gh` is missing or the call fails."""
    if shutil.which("gh") is None:
        return None
    kind = "pr" if "/pull/" in url else "issue"
    fields = "state,headRefOid" if kind == "pr" else "state"
    try:
        result = subprocess.run(
            ["gh", kind, "view", url, "--json", fields], capture_output=True, text=True, check=False, timeout=GH_TIMEOUT
        )
    except subprocess.TimeoutExpired:
        return None
    return json.loads(result.stdout) if result.returncode == 0 else None


def github_line(url: str) -> str | None:
    state = github_state(url)
    if state is None:
        return None
    kind = "pr" if "/pull/" in url else "issue"
    parts = [f"- {kind} {url}", f"state {state['state']}"]
    return SEPARATOR.join([*parts, f"head {state['headRefOid']}"] if kind == "pr" else parts)


def snapshot(targets: list[str]) -> list[str]:
    roots: list[Path] = []
    files: list[str] = []
    items: list[str] = []
    for target in targets:
        if GITHUB_ITEM.match(target):
            line = github_line(target)
            if line is None:
                raise SystemExit(f"anchors.py: cannot read {target} with gh")
            items.append(line)
            continue
        path = Path(target).expanduser().resolve()
        if not path.exists():
            raise SystemExit(f"anchors.py: no such path: {path}")
        root = repo_root(path)
        if root and root not in roots:
            roots.append(root)
        if path.is_file():
            files.append(f"- file {path}{SEPARATOR}sha256 {file_hash(path)}")
        elif root is None:
            print(f"anchors.py: skipped {path}: a directory outside any git repo", file=sys.stderr)
    return [*(repo_state(root).line() for root in roots), *files, *items]


def fields(line: str) -> dict[str, str]:
    """`- repo /x · branch main · HEAD abc` becomes {"repo": "/x", "branch": "main", "HEAD": "abc"}."""
    parts = line.removeprefix("- ").split(SEPARATOR)
    if any(" " not in part for part in parts):
        raise ValueError(f"anchors.py: malformed anchor: {line}")
    return dict(part.split(" ", 1) for part in parts)


def head_change(root: Path, old: str, new: str) -> str:
    ancestry = git(root, "merge-base", "--is-ancestor", old, new).returncode
    if ancestry == 0:
        ahead = git(root, "rev-list", "--count", f"{old}..{new}").stdout.strip()
        return f"HEAD {old[:SHORT_SHA]} -> {new[:SHORT_SHA]}, commits ahead: {ahead}"
    if ancestry == 1:
        return f"HEAD {old[:SHORT_SHA]} -> {new[:SHORT_SHA]}, old HEAD is not an ancestor (rebase, reset, or another branch)"
    return f"HEAD {old[:SHORT_SHA]} not found in this clone"


def check_repo(anchor: dict[str, str]) -> Result:
    root = Path(anchor["repo"])
    subject = f"repo {root}"
    if repo_root(root) != root:
        return Result("changed", subject, "missing: not a git repo root now")
    now = repo_state(root)
    changes = []
    if now.head != anchor.get("HEAD"):
        changes.append(head_change(root, anchor.get("HEAD", ""), now.head))
    if now.branch != anchor.get("branch"):
        changes.append(f"branch {anchor.get('branch')} -> {now.branch}")
    if now.worktree != anchor.get("worktree"):
        changes.append(f"uncommitted changes differ (dirty {anchor.get('dirty')} -> {now.dirty})")
    return Result("changed", subject, "; ".join(changes)) if changes else Result("same", subject)


def check_file(anchor: dict[str, str]) -> Result:
    path = Path(anchor["file"])
    subject = f"file {path}"
    if not path.is_file():
        return Result("changed", subject, "missing")
    now = file_hash(path)
    return Result("same", subject) if now == anchor.get("sha256") else Result("changed", subject, f"sha256 {anchor.get('sha256')} -> {now}")


def check_github(anchor: dict[str, str], kind: str) -> Result:
    url = anchor[kind]
    subject = f"{kind} {url}"
    state = github_state(url)
    if state is None:
        return Result("unchecked", subject, "gh is missing or the call failed")
    changes = []
    if state["state"] != anchor.get("state"):
        changes.append(f"state {anchor.get('state')} -> {state['state']}")
    if kind == "pr" and state["headRefOid"] != anchor.get("head"):
        changes.append(f"head {anchor.get('head', '')[:SHORT_SHA]} -> {state['headRefOid'][:SHORT_SHA]}")
    return Result("changed", subject, "; ".join(changes)) if changes else Result("same", subject)


def check_anchor(line: str) -> Result:
    anchor = fields(line)
    kind = next(kind for kind in ANCHOR_KINDS if kind in anchor)
    if kind == "repo":
        return check_repo(anchor)
    if kind == "file":
        return check_file(anchor)
    return check_github(anchor, kind)


def resolve_repo(name: str, roots: list[Path]) -> Path | None:
    if name.startswith("/"):
        return Path(name)
    matches = [root for root in roots if root.name == name]
    return matches[0] if len(matches) == 1 else None


def path_changed(root: Path, sha: str, paths: list[str]) -> str | None:
    """Why the paths differ from `sha` now, committed or not; None when they do not."""
    committed = git(root, "diff", "--quiet", sha, "--", *paths).returncode
    if committed == 128:
        return f"commit {sha} not found"
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "--", *paths).stdout.strip()
    if committed == 1:
        return f"changed since {sha}"
    return "new untracked files" if untracked else None


def check_git_claim(match: re.Match[str], roots: list[Path], subject: str) -> Result:
    root = resolve_repo(match["repo"], roots)
    if root is None or repo_root(root) != root:
        return Result("unchecked", subject, f"repo {match['repo']} not found among the anchors")
    if not match["paths"]:
        unchanged = git(root, "rev-parse", "HEAD").stdout.strip().startswith(match["sha"]) and git(
            root, "status", "--porcelain").stdout == ""
        return Result("same", subject) if unchanged else Result("unscoped", subject, "repo changed and the tag names no paths; check by hand")
    paths = [path.strip() for path in match["paths"].split(",")]
    reason = path_changed(root, match["sha"], paths)
    status = "unchecked" if reason and "not found" in reason else "stale" if reason else "same"
    return Result(status, subject, reason or "")


def check_claim(line: str, number: int, roots: list[Path]) -> Result | None:
    subject = f"claim line {number} \"{line.removeprefix('- ')[:CLAIM_PREVIEW]}\""
    if match := GIT_TAG.search(line):
        return check_git_claim(match, roots, subject)
    if match := FILE_TAG.search(line):
        path = Path(match["path"])
        if not path.is_file():
            return Result("stale", subject, "file missing")
        return Result("same", subject) if file_hash(path) == match["hash"] else Result("stale", subject, "file changed")
    if match := ITEM_TAG.search(line):
        state = github_state(match["url"])
        if state is None:
            return Result("unchecked", subject, "gh is missing or the call failed")
        same = state["state"].upper() == match["state"].upper()
        return Result("same", subject) if same else Result("stale", subject, f"state {match['state']} -> {state['state']}")
    return None


def check(checkpoint: Path) -> int:
    lines = [line.strip() for line in checkpoint.read_text(encoding="utf-8").splitlines()]
    anchor_lines = [line for line in lines if line.startswith(tuple(f"- {kind} " for kind in ANCHOR_KINDS))]
    roots = [Path(fields(line)["repo"]) for line in anchor_lines if line.startswith("- repo ")]
    results = [check_anchor(line) for line in anchor_lines]
    claim_lines = [(number, line) for number, line in enumerate(lines, start=1) if line.startswith("- ") and line not in anchor_lines]
    results.extend(result for number, line in claim_lines if (result := check_claim(line, number, roots)))
    print("\n".join(result.line() for result in results) or "no anchors or tagged claims")
    return 0 if all(result.status == "same" for result in results) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Write or check checkpoint anchors.")
    commands = parser.add_subparsers(dest="command", required=True)
    snap = commands.add_parser("snapshot")
    snap.add_argument("targets", nargs="+")
    chk = commands.add_parser("check")
    chk.add_argument("checkpoint", type=Path)
    args = parser.parse_args()

    if args.command == "snapshot":
        print("\n".join(snapshot(args.targets)))
        return 0
    try:
        return check(args.checkpoint.expanduser())
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
