"""Tests for repo-status's scripts. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "repo-status" / "scripts"
FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
fixtures = json.load(open(os.environ["FAKE_GH_FIXTURES"]))
if args[:2] == ["api", "user"]:
    key = "user"
elif args[0] == "api":
    key = "commits"
elif args[0] == "repo":
    key = "repos"
elif args[0] in ("pr", "issue"):
    key = f"{args[0]}-{args[args.index('--state') + 1]}"
else:
    key = {"release": "releases", "run": "runs"}[args[0]]
if key not in fixtures:
    print(f"HTTP 410: {key} disabled", file=sys.stderr)
    sys.exit(1)
print(json.dumps(fixtures[key]))
"""


def ago(days: float) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat().replace("+00:00", "Z")


def repo(name: str, pushed_days: float, **flags: bool) -> dict:
    return {"name": name, "nameWithOwner": f"me/{name}", "description": "", "url": f"https://github.com/me/{name}",
            "pushedAt": ago(pushed_days), "isFork": flags.get("fork", False), "isArchived": flags.get("archived", False),
            "isPrivate": False, "defaultBranchRef": {"name": "main"}}


def check(name: str, conclusion: str, started_days: float) -> dict:
    return {"workflowName": "ci", "name": name, "conclusion": conclusion, "startedAt": ago(started_days)}


def fixtures() -> dict:
    return {
        "user": {"login": "me"},
        "repos": [repo("app", 1), repo("old", 90), repo("forked", 1, fork=True)],
        "commits": [{"sha": "a" * 40, "author": {"login": "me"},
                     "commit": {"author": {"date": ago(2), "name": "me"}, "message": "feat: add login\n\nbody"}}],
        "pr-merged": [{"number": 1, "title": "old merge", "mergedAt": ago(60)},
                      {"number": 2, "title": "add login", "mergedAt": ago(2)}],
        "pr-open": [{"number": 3, "title": "retry", "author": {"login": "me"}, "isDraft": False, "reviewDecision": None,
                     "statusCheckRollup": [check("test", "FAILURE", 3), check("test", "SUCCESS", 1)],
                     "createdAt": ago(20), "updatedAt": ago(15)}],
        "issue-open": [{"number": 4, "title": "crash", "author": {"login": "someone"}, "labels": [], "comments": [],
                        "createdAt": ago(5), "updatedAt": ago(5)}],
        "issue-closed": [],
        "releases": [],
        "runs": [{"workflowName": "ci", "workflowDatabaseId": 1, "event": "pull_request", "status": "completed",
                  "conclusion": "failure", "createdAt": ago(0.5), "url": "u1"},
                 {"workflowName": "ci", "workflowDatabaseId": 1, "event": "push", "status": "completed",
                  "conclusion": "success", "createdAt": ago(1), "url": "u2"}],
    }


class CollectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        bin_dir = base / "bin"
        bin_dir.mkdir()
        (bin_dir / "gh").write_text(FAKE_GH)
        (bin_dir / "gh").chmod(0o755)
        self.fixture_file = base / "fixtures.json"
        self.base = base
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_GH_FIXTURES": str(self.fixture_file)}

    def tearDown(self) -> None:
        self.temp.cleanup()

    def collect(self, data: dict, *args: str) -> list[dict]:
        self.fixture_file.write_text(json.dumps(data))
        result = subprocess.run(["python3", "-I", str(SCRIPTS / "collect.py"), *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_selects_recent_non_fork_repos_and_filters_the_window(self) -> None:
        [found] = self.collect(fixtures())
        self.assertEqual(found["repo"], "me/app")
        self.assertEqual([pr["number"] for pr in found["merged_prs"]], [2])
        self.assertEqual(found["commits"][0]["message"], "feat: add login")

    def test_rerun_supersedes_failed_check_and_pull_request_runs_are_not_branch_ci(self) -> None:
        [found] = self.collect(fixtures())
        self.assertEqual(found["open_prs"][0]["ci"], "passing")
        self.assertEqual(found["open_prs"][0]["review"], "NONE")
        self.assertEqual([run["url"] for run in found["default_branch_ci"]], ["u2"])

    def test_a_failing_part_goes_in_errors_and_the_rest_still_collects(self) -> None:
        data = fixtures()
        del data["issue-open"]
        [found] = self.collect(data)
        self.assertEqual([error["part"] for error in found["errors"]], ["open_issues"])
        self.assertEqual(len(found["open_prs"]), 1)

    def test_local_clone_is_found_in_any_root_only_when_origin_matches(self) -> None:
        roots = [self.base / "a", self.base / "b"]
        for root, origin in zip(roots, ["https://github.com/other/app.git", "git@github.com:me/app.git"]):
            clone = root / "app"
            clone.mkdir(parents=True)
            subprocess.run(["git", "-C", str(clone), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(clone), "remote", "add", "origin", origin], check=True)
        [found] = self.collect(fixtures(), "--clone-root", *map(str, roots))
        self.assertEqual(found["local_clone"], str(roots[1] / "app"))

    def test_no_match_prints_a_zero_line(self) -> None:
        data = fixtures()
        data["repos"] = [repo("old", 90)]
        self.assertEqual(self.collect(data), [{"repos": 0, "owners": ["me"], "days": 30}])


def record(name: str, **parts: list) -> dict:
    base = {"repo": name, "open_prs": [], "merged_prs": [], "open_issues": [], "closed_issues": [],
            "default_branch_ci": [], "releases": []}
    return {**base, **parts}


def pr(number: int, ci: str = "passing", review: str = "NONE") -> dict:
    return {"number": number, "title": f"pr {number}", "draft": False, "review": review, "ci": ci}


def issue(number: int) -> dict:
    return {"number": number, "title": f"issue {number}"}


class DiffTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def diff(self, older: list[dict], newer: list[dict]) -> list[dict]:
        files = []
        for name, records in (("old.jsonl", older), ("new.jsonl", newer)):
            path = self.base / name
            path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
            files.append(str(path))
        result = subprocess.run(["python3", "-I", str(SCRIPTS / "diff.py"), *files], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_pr_merged_closed_opened_and_changed(self) -> None:
        older = [record("me/app", open_prs=[pr(1), pr(2), pr(3, ci="failing")])]
        newer = [record("me/app", open_prs=[pr(3, review="APPROVED"), pr(4)], merged_prs=[{"number": 1, "title": "pr 1"}])]
        [changed, summary] = self.diff(older, newer)
        self.assertEqual(changed["opened_prs"], [{"number": 4, "title": "pr 4"}])
        self.assertEqual([(p["number"], p["outcome"]) for p in changed["left_open_prs"]], [(1, "merged"), (2, "closed")])
        self.assertEqual(changed["changed_prs"][0]["changes"], {"review": ["NONE", "APPROVED"], "ci": ["failing", "passing"]})
        self.assertEqual(summary["summary"]["unchanged"], 0)

    def test_issues_ci_and_releases(self) -> None:
        older = [record("me/app", open_issues=[issue(5), issue(6)],
                        default_branch_ci=[{"workflow": "ci", "status": "completed", "conclusion": "failure"}])]
        newer = [record("me/app", open_issues=[issue(6), issue(7)], closed_issues=[{"number": 5, "reason": "COMPLETED"}],
                        default_branch_ci=[{"workflow": "ci", "status": "completed", "conclusion": "success"}],
                        releases=[{"tag": "v1.0"}])]
        [changed, _] = self.diff(older, newer)
        self.assertEqual(changed["opened_issues"], [{"number": 7, "title": "issue 7"}])
        self.assertEqual(changed["closed_issues"], [{"number": 5, "title": "issue 5", "reason": "COMPLETED"}])
        self.assertEqual(changed["ci_changes"], [{"workflow": "ci", "from": "failure", "to": "success"}])
        self.assertEqual(changed["new_releases"], [{"tag": "v1.0"}])

    def test_unchanged_new_and_departed_repos(self) -> None:
        same = record("me/same", open_prs=[pr(1)])
        lines = self.diff([same, record("me/gone")], [same, record("me/fresh")])
        self.assertEqual(lines[:2], [{"repo": "me/fresh", "status": "new in window"}, {"repo": "me/gone", "status": "left window"}])
        self.assertEqual(lines[-1]["summary"], {"repos_before": 2, "repos_now": 2, "unchanged": 1})


if __name__ == "__main__":
    unittest.main()
