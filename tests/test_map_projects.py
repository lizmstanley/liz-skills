"""Tests for map-projects' script. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "map-projects" / "scripts" / "project_map.py"
GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.com",
}


class Home:
    """A temp home with a clone root, agent folders, and a config."""

    def __init__(self, base: Path) -> None:
        self.home = base / "home"
        self.root = self.home / "src"
        self.root.mkdir(parents=True)
        self.config = self.home / ".config" / "project-map" / "config.toml"
        self.env = {
            **{key: value for key, value in os.environ.items() if key not in {"CODEX_HOME", "COPILOT_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME"}},
            **GIT_IDENTITY,
            "HOME": str(self.home),
            "PROJECT_MAP_CONFIG": str(self.config),
        }
        self.write_config('roots = ["~/src"]\n')

    def write_config(self, text: str) -> None:
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(text)

    def repo(self, relative: str, readme: str = "", remote: str = "") -> Path:
        path = self.root / relative
        path.mkdir(parents=True)
        self.git(path, "init", "-q", "-b", "main")
        if readme:
            (path / "README.md").write_text(readme)
        if remote:
            self.git(path, "remote", "add", "origin", remote)
        (path / "f").write_text("x")
        self.git(path, "add", ".")
        self.git(path, "commit", "-qm", "init")
        return path

    def git(self, path: Path, *args: str) -> None:
        subprocess.run(["git", "-C", str(path), *args], env=self.env, check=True, capture_output=True)

    def run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["python3", str(SCRIPT), *args], env=self.env, capture_output=True, text=True, check=False)

    def scan(self) -> dict[str, dict]:
        result = self.run("scan")
        assert result.returncode == 0, result.stderr
        return {Path(row["path"]).name: row for row in json.loads(result.stdout)["projects"]}

    def install(self, *agents: str) -> None:
        for agent in agents:
            folder = self.home / ".config" / "github-copilot" / "intellij" if agent == "copilot-jetbrains" else self.home / f".{agent}"
            folder.mkdir(parents=True, exist_ok=True)

    def map_text(self) -> str:
        return (self.config.parent / "PROJECTS.md").read_text()


class MapProjectsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Home(Path(self.tmp.name))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_scan_finds_git_and_manifest_projects_and_skips_empty_and_excluded(self) -> None:
        self.h.repo("api", "# api\n\nOrder service for the shop. More text here.\n", "git@github.com:acme/api.git")
        (self.h.root / "tool").mkdir()
        (self.h.root / "tool" / "package.json").write_text('{"description": "CLI that renames photos"}')
        (self.h.root / "empty").mkdir()
        self.h.repo("old")
        self.h.write_config('roots = ["~/src"]\nexclude = ["old"]\n')

        found = self.h.scan()

        self.assertEqual(sorted(found), ["api", "tool"])
        self.assertEqual(found["api"]["remote"], "github.com/acme/api")
        self.assertEqual(found["api"]["description"], "Order service for the shop.")
        self.assertEqual(found["api"]["description_source"], "README.md")
        self.assertEqual(found["tool"]["description"], "CLI that renames photos")
        self.assertEqual(found["tool"]["stack"], ["Node.js"])

    def test_depth_reaches_owner_folders_only_as_deep_as_configured(self) -> None:
        self.h.repo("acme/api")
        self.h.write_config('roots = ["~/src"]\ndepth = 1\n')
        self.assertEqual(self.h.scan(), {})
        self.h.write_config('roots = ["~/src"]\ndepth = 2\n')
        self.assertEqual(sorted(self.h.scan()), ["api"])

    def test_worktree_is_listed_under_its_main_repo(self) -> None:
        main = self.h.repo("api")
        self.h.git(main, "worktree", "add", "-q", "-b", "feature", str(self.h.root / "api-feature"))

        found = self.h.scan()

        self.assertEqual(sorted(found), ["api"])
        self.assertEqual(found["api"]["worktrees"], [{"path": str((self.h.root / "api-feature").resolve()), "branch": "feature"}])

    def test_config_overrides_description_aliases_and_hide(self) -> None:
        self.h.repo("api", "# api\n\nAuto text.\n")
        self.h.repo("scratch")
        self.h.write_config(
            'roots = ["~/src"]\n'
            '[projects."~/src/api"]\ndescription = "Shop API"\naliases = ["checkout"]\n'
            '[projects."~/src/scratch"]\nhide = true\n'
        )
        self.assertEqual(self.h.run("build").returncode, 0)

        text = self.h.map_text()

        self.assertIn("Shop API Also called: checkout.", text)
        self.assertNotIn("Auto text", text)
        self.assertNotIn("scratch", text)

    def test_link_keeps_user_text_and_relinking_replaces_the_block(self) -> None:
        self.h.repo("api")
        self.h.install("claude", "codex", "gemini", "copilot", "copilot-jetbrains")
        claude = self.h.home / ".claude" / "CLAUDE.md"
        claude.write_text("# Mine\n\nKeep this.\n")
        self.h.run("build")
        self.h.run("link")
        self.h.repo("web")
        self.h.run("build")

        self.h.run("link")

        text = claude.read_text()
        self.assertTrue(text.startswith("# Mine\n\nKeep this.\n\n<!-- project-map:start -->"))
        self.assertEqual(text.count("project-map:start"), 1)
        self.assertIn(f"@{self.h.config.parent / 'PROJECTS.md'}", text)
        codex = (self.h.home / ".codex" / "AGENTS.md").read_text()
        self.assertIn("**web**", codex)
        copilot = (self.h.home / ".copilot" / "instructions" / "project-map.instructions.md").read_text()
        self.assertTrue(copilot.startswith('---\napplyTo: "**"\n---\n'))
        jetbrains = (self.h.home / ".config" / "github-copilot" / "intellij" / "global-copilot-instructions.md").read_text()
        self.assertEqual(jetbrains.count("project-map:start"), 1)
        self.assertIn("**web**", jetbrains)

    def test_unlink_restores_original_files(self) -> None:
        self.h.repo("api")
        gemini = self.h.home / ".gemini" / "GEMINI.md"
        gemini.parent.mkdir()
        gemini.write_text("Be brief.\n")
        self.h.run("build")
        self.h.run("link")

        self.h.run("unlink")

        self.assertEqual(gemini.read_text(), "Be brief.\n")
        self.assertFalse((self.h.home / ".copilot" / "instructions" / "project-map.instructions.md").exists())

    def test_gemini_and_codex_targets_follow_their_settings(self) -> None:
        self.h.repo("api")
        gemini_dir = self.h.home / ".gemini"
        gemini_dir.mkdir()
        (gemini_dir / "settings.json").write_text('{"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}}')
        codex_dir = self.h.home / ".codex"
        codex_dir.mkdir()
        (codex_dir / "AGENTS.override.md").write_text("Override rules.\n")
        self.h.run("build")

        self.h.run("link")

        self.assertIn("**api**", (gemini_dir / "AGENTS.md").read_text())
        self.assertIn("**api**", (codex_dir / "AGENTS.override.md").read_text())
        self.assertFalse((codex_dir / "AGENTS.md").exists())

    def test_check_fails_after_a_new_clone_and_passes_after_refresh(self) -> None:
        self.h.repo("api")
        self.h.install("claude", "codex")
        self.h.run("build")
        self.h.run("link")
        self.assertEqual(self.h.run("check").returncode, 0)

        self.h.repo("web")
        stale = self.h.run("check")

        self.assertEqual(stale.returncode, 1)
        self.assertIn("PROJECTS.md: stale", stale.stdout)
        self.assertIn("codex map block stale", stale.stdout)
        self.assertNotIn("claude", stale.stdout)

    def test_links_only_installed_agents_unless_targets_are_set(self) -> None:
        self.h.repo("api")
        self.h.install("codex", "gemini")
        self.h.run("build")

        linked = self.h.run("link").stdout

        self.assertEqual([line.split(":")[0] for line in linked.splitlines()], ["codex", "gemini"])
        self.assertFalse((self.h.home / ".claude").exists())
        self.h.write_config('roots = ["~/src"]\ntargets = ["claude"]\n')
        self.assertEqual(self.h.run("link").stdout.split(":")[0], "claude")
        self.assertTrue((self.h.home / ".claude" / "CLAUDE.md").is_file())

    def test_bad_config_exits_2_with_named_key(self) -> None:
        self.h.write_config('roots = ["~/src"]\ntargets = ["windsurf"]\n')
        result = self.h.run("scan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown targets ['windsurf']", result.stderr)


if __name__ == "__main__":
    unittest.main()
