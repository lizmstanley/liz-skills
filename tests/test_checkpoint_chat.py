"""Tests for checkpoint-chat's scripts. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "checkpoint-chat" / "scripts"
GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.com",
}
PR_URL = "https://github.com/example/repo/pull/7"
FAKE_GH = """#!/bin/sh
[ -n "$FAKE_GH_FAIL" ] && exit 1
printf '%s' "$FAKE_GH_JSON"
"""


class Workspace:
    """A temp git repo, a fake `gh` on PATH, and helpers to run the scripts."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.repo = root / "repo"
        self.repo.mkdir()
        bin_dir = root / "bin"
        bin_dir.mkdir()
        (bin_dir / "gh").write_text(FAKE_GH)
        (bin_dir / "gh").chmod(0o755)
        self.env = {**os.environ, **GIT_IDENTITY, "PATH": f"{bin_dir}:{os.environ['PATH']}", "CHECKPOINT_DIR": str(root / "cp")}
        self.set_gh({"state": "OPEN", "headRefOid": "a" * 40})
        self.git("init", "-q")
        self.write("src/db.py", "one\n")
        self.write("docs/notes.md", "one\n")
        self.commit("first")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, check=True, env=self.env).stdout

    def write(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def set_gh(self, state: dict[str, str]) -> None:
        self.env["FAKE_GH_JSON"] = json.dumps(state)

    def run(self, script: str, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run(["python3", str(SCRIPTS / script), *args], capture_output=True, text=True, input=stdin, env=self.env)

    def checkpoint(self, body: str) -> Path:
        path = self.root / "checkpoint.md"
        path.write_text(body)
        return path


def checkpoint_text(anchors: str, state: str) -> str:
    return f"""CHECKPOINT · 2026-12-13 10:00 CST · test
Resume: check anchors.

## Goal
Ship the thing.

## Anchors
{anchors}

## Settled
| ID | Topic | Status | Choice | Why | Date |
| --- | --- | --- | --- | --- | --- |
| S1 | storage | replaced by S2 | files | simple | 2026-12-10 |
| S2 | storage | settled | sqlite | queries | 2026-12-12 |

## State
{state}

## Delivered
- none

## Open
- none

## Conflicts
- none

## Next
Write the migration.

## Bring back
- none
"""


class AnchorsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Workspace(Path(self.temp.name))

    def tearDown(self) -> None:
        self.temp.cleanup()

    def snapshot(self, *targets: str) -> str:
        result = self.ws.run("anchors.py", "snapshot", *targets)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def check(self, anchors: str, state: str = "- none") -> subprocess.CompletedProcess[str]:
        return self.ws.run("anchors.py", "check", str(self.ws.checkpoint(checkpoint_text(anchors, state))))

    def test_unchanged_repo_file_and_pr_report_same(self) -> None:
        anchors = self.snapshot(str(self.ws.repo), str(self.ws.repo / "src/db.py"), PR_URL)
        result = self.check(anchors)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.count("same"), 3)

    def test_different_uncommitted_edit_with_same_dirty_count_is_changed(self) -> None:
        self.ws.write("src/db.py", "edit A\n")
        anchors = self.snapshot(str(self.ws.repo))
        self.ws.write("src/db.py", "edit B\n")
        result = self.check(anchors)
        self.assertEqual(result.returncode, 1)
        self.assertIn("uncommitted changes differ (dirty 1 -> 1)", result.stdout)

    def test_claim_holds_when_commits_touch_other_paths(self) -> None:
        anchors = self.snapshot(str(self.ws.repo))
        claim = f"- schema has one table [git repo@{self.ws.head()[:7]} src/]"
        self.ws.write("docs/notes.md", "two\n")
        self.ws.commit("docs only")
        result = self.check(anchors, claim)
        self.assertRegex(result.stdout, r"same\s+claim line \d+ \"schema has one table")

    def test_claim_is_stale_when_its_path_changed_in_a_commit_or_the_worktree(self) -> None:
        anchors = self.snapshot(str(self.ws.repo))
        sha = self.ws.head()[:7]
        claims = f"- committed [git repo@{sha} src/db.py]\n- uncommitted [git repo@{sha} docs/]"
        self.ws.write("src/db.py", "two\n")
        self.ws.commit("touch db")
        self.ws.write("docs/notes.md", "dirty\n")
        result = self.check(anchors, claims)
        self.assertEqual(result.stdout.count("stale"), 2, result.stdout)

    def test_claim_without_paths_is_unscoped_after_a_change(self) -> None:
        anchors = self.snapshot(str(self.ws.repo))
        claim = f"- tests pass [git repo@{self.ws.head()[:7]}]"
        self.ws.write("docs/notes.md", "two\n")
        result = self.check(anchors, claim)
        self.assertIn("unscoped", result.stdout)

    def test_pr_state_and_head_changes_are_reported(self) -> None:
        anchors = self.snapshot(PR_URL)
        self.ws.set_gh({"state": "MERGED", "headRefOid": "b" * 40})
        result = self.check(anchors, f"- PR open for review [pr {PR_URL} OPEN]")
        self.assertIn("state OPEN -> MERGED; head aaaaaaa -> bbbbbbb", result.stdout)
        self.assertIn("stale", result.stdout)

    def test_pr_is_unchecked_when_gh_fails(self) -> None:
        anchors = self.snapshot(PR_URL)
        self.ws.env["FAKE_GH_FAIL"] = "1"
        result = self.check(anchors)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unchecked", result.stdout)

    def test_malformed_anchor_exits_2(self) -> None:
        result = self.check("- repo /x · branch")
        self.assertEqual(result.returncode, 2)


class LintTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Workspace(Path(self.temp.name))

    def tearDown(self) -> None:
        self.temp.cleanup()

    def lint(self, text: str) -> subprocess.CompletedProcess[str]:
        return self.ws.run("lint.py", str(self.ws.checkpoint(text)))

    def valid(self) -> str:
        anchors = self.ws.run("anchors.py", "snapshot", str(self.ws.repo)).stdout.strip()
        return checkpoint_text(anchors, "- migration drafted [chat]")

    def test_valid_checkpoint_passes(self) -> None:
        result = self.lint(self.valid())
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "ok"))

    def test_untagged_claim_bad_replacement_and_relative_date_fail(self) -> None:
        text = (self.valid()
                .replace("- migration drafted [chat]", "- migration drafted yesterday")
                .replace("replaced by S2", "replaced by S9"))
        result = self.lint(text)
        self.assertEqual(result.returncode, 1)
        self.assertIn("has no evidence tag", result.stdout)
        self.assertIn("replaced by S9, which does not exist", result.stdout)
        self.assertIn("relative date 'yesterday'", result.stdout)

    def test_missing_and_reordered_sections_fail(self) -> None:
        text = self.valid().replace("## Conflicts\n- none\n\n", "").replace("## Goal", "## Goalx")
        result = self.lint(text)
        self.assertIn("missing section: Conflicts", result.stdout)
        self.assertIn("missing section: Goal", result.stdout)


class HookTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Workspace(Path(self.temp.name))

    def tearDown(self) -> None:
        self.temp.cleanup()

    def transcript(self) -> Path:
        edit = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Edit", "input": {"file_path": str(self.ws.repo / "src/db.py")}},
            {"type": "tool_use", "name": "Write", "input": {"file_path": str(self.ws.root / "deleted.txt")}},
        ]}}
        mention = {"type": "user", "message": {"content": f"see {PR_URL}"}}
        path = self.ws.root / "session.jsonl"
        path.write_text("\n".join(json.dumps(entry) for entry in (edit, mention)) + "\n")
        return path

    def event(self) -> str:
        return json.dumps({"session_id": "abcdef1234", "cwd": str(self.ws.repo), "transcript_path": str(self.transcript()),
                           "hook_event_name": "PreCompact", "trigger": "auto"})

    def test_pre_compact_saves_a_lint_clean_checkpoint_and_prints_summary_instructions(self) -> None:
        result = self.ws.run("hook.py", "pre-compact", stdin=self.event())
        saved = self.ws.root / "cp" / "auto-abcdef12.md"
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"saved to {saved}", result.stdout)
        text = saved.read_text()
        self.assertIn(f"- file {self.ws.repo / 'src/db.py'}", text)
        self.assertIn(f"- pr {PR_URL}", text)
        self.assertNotIn("deleted.txt", text)
        self.assertEqual(self.ws.run("lint.py", str(saved)).stdout.strip(), "ok")

    def test_after_compact_names_the_saved_checkpoint(self) -> None:
        self.ws.run("hook.py", "pre-compact", stdin=self.event())
        result = self.ws.run("hook.py", "after-compact", stdin=json.dumps({"session_id": "abcdef1234", "source": "compact"}))
        self.assertIn("auto-abcdef12.md", result.stdout)

    def test_bad_input_never_blocks_compaction(self) -> None:
        result = self.ws.run("hook.py", "pre-compact", stdin="{}")
        self.assertEqual(result.returncode, 0)
        self.assertIn("skipped", result.stderr)


if __name__ == "__main__":
    unittest.main()
