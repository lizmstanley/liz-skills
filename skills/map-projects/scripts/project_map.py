#!/usr/bin/env python3
"""Map local projects so every coding agent knows them by name.

project_map.py scan            JSON of every project found, with auto descriptions, for review
project_map.py build           write the map file
project_map.py check           exit 1 when the map file is stale or a linked agent file lacks it
project_map.py link [--dry-run]    put the map into each target agent's global instructions
project_map.py unlink [--dry-run]  remove it again

Config: $PROJECT_MAP_CONFIG, else $XDG_CONFIG_HOME/project-map/config.toml, else ~/.config/project-map/config.toml.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

BLOCK_START = "<!-- project-map:start -->"
BLOCK_END = "<!-- project-map:end -->"
BLOCK = re.compile(re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END) + r"\n?", re.DOTALL)
ALL_TARGETS = ("claude", "codex", "gemini", "copilot", "copilot-jetbrains")
COPILOT_FRONTMATTER = '---\napplyTo: "**"\n---\n\n'
MAX_DEPTH = 5
MAX_DESCRIPTION = 160
CODEX_LIMIT_BYTES = 32 * 1024
STACK_MARKERS = (
    ("tsconfig.json", "TypeScript"),
    ("package.json", "Node.js"),
    ("pyproject.toml", "Python"),
    ("setup.py", "Python"),
    ("requirements.txt", "Python"),
    ("go.mod", "Go"),
    ("Cargo.toml", "Rust"),
    ("Gemfile", "Ruby"),
    ("pom.xml", "Java"),
    ("build.gradle", "JVM"),
    ("build.gradle.kts", "Kotlin"),
    ("composer.json", "PHP"),
    ("pubspec.yaml", "Dart"),
    ("wrangler.toml", "Cloudflare Workers"),
    ("wrangler.jsonc", "Cloudflare Workers"),
    ("astro.config.mjs", "Astro"),
    ("astro.config.ts", "Astro"),
    ("main.tf", "Terraform"),
)
PROJECT_MARKERS = {"README.md", "AGENTS.md", "CLAUDE.md"} | {name for name, _ in STACK_MARKERS}
NOT_PROSE = re.compile(r"^(#|!\[|\[!\[|<|```|---|\||>|- |\* |\d+\. )")


class ConfigError(Exception):
    """project_map: the config file is missing a value or holds one of the wrong type."""


@dataclass(frozen=True)
class Config:
    path: Path
    roots: tuple[Path, ...]
    depth: int
    exclude: tuple[str, ...]
    output: Path
    targets: tuple[str, ...]
    projects: dict[str, dict] = field(default_factory=dict)


@dataclass(frozen=True)
class Worktree:
    path: Path
    branch: str


@dataclass(frozen=True)
class Project:
    name: str
    path: Path
    root: Path
    remote: str
    stack: tuple[str, ...]
    description: str
    description_source: str
    aliases: tuple[str, ...]
    worktrees: tuple[Worktree, ...]


def config_path() -> Path:
    if os.environ.get("PROJECT_MAP_CONFIG"):
        return Path(os.environ["PROJECT_MAP_CONFIG"]).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "project-map" / "config.toml"


def expand(raw: str) -> Path:
    return Path(os.path.expandvars(raw)).expanduser().resolve()


def require_strings(raw: dict, key: str, default: list[str]) -> tuple[str, ...]:
    value = raw.get(key, default)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"project_map: `{key}` must be a list of strings")
    return tuple(value)


def load_config() -> Config:
    path = config_path()
    if not path.is_file():
        raise ConfigError(f"project_map: no config at {path}; create it with at least `roots = [\"~/src\"]`")
    raw = tomllib.loads(path.read_text())
    roots = require_strings(raw, "roots", [])
    if not roots:
        raise ConfigError("project_map: `roots` must name at least one folder")
    depth = raw.get("depth", 2)
    if not isinstance(depth, int) or not 1 <= depth <= MAX_DEPTH:
        raise ConfigError(f"project_map: `depth` must be an integer from 1 to {MAX_DEPTH}")
    targets = require_strings(raw, "targets", list(installed_targets()))
    unknown = set(targets) - set(ALL_TARGETS)
    if unknown:
        raise ConfigError(f"project_map: unknown targets {sorted(unknown)}; choose from {list(ALL_TARGETS)}")
    output = raw.get("output", str(path.parent / "PROJECTS.md"))
    if not isinstance(output, str):
        raise ConfigError("project_map: `output` must be a path string")
    projects = raw.get("projects", {})
    if not isinstance(projects, dict):
        raise ConfigError("project_map: `[projects]` must be a table keyed by project path")
    return Config(
        path=path,
        roots=tuple(expand(root) for root in roots),
        depth=depth,
        exclude=require_strings(raw, "exclude", []),
        output=expand(output),
        targets=targets,
        projects={str(expand(key)): value for key, value in projects.items()},
    )


def git(path: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def short_remote(url: str) -> str:
    match = re.search(r"(?:@|://)(?:[^@/]+@)?([^:/]+)[:/](.+?)(?:\.git)?/?$", url)
    return f"{match.group(1)}/{match.group(2)}" if match else url


def main_repo_of_worktree(path: Path) -> Path | None:
    """A linked worktree's `.git` is a file: `gitdir: <main>/.git/worktrees/<name>`."""
    git_file = path / ".git"
    if not git_file.is_file():
        return None
    gitdir = Path(git_file.read_text().removeprefix("gitdir:").strip())
    if gitdir.parent.name != "worktrees":
        return None
    return gitdir.parent.parent.parent.resolve()


def is_project(path: Path) -> bool:
    return (path / ".git").exists() or any((path / marker).exists() for marker in PROJECT_MARKERS)


def is_excluded(path: Path, exclude: tuple[str, ...]) -> bool:
    return path.name.startswith(".") or any(fnmatch.fnmatch(path.name, pattern) for pattern in exclude)


def find_project_dirs(root: Path, depth: int, exclude: tuple[str, ...]) -> list[Path]:
    found: list[Path] = []
    level = [root]
    for _ in range(depth):
        children = sorted(child for parent in level for child in parent.iterdir() if child.is_dir() and not is_excluded(child, exclude))
        found += [child for child in children if is_project(child)]
        level = [child for child in children if not is_project(child)]
    return found


def first_paragraph(markdown: str) -> str:
    lines: list[str] = []
    for line in markdown.splitlines():
        text = line.strip()
        if lines and (not text or NOT_PROSE.match(text)):
            break
        if text and not NOT_PROSE.match(text):
            lines.append(text)
    return " ".join(lines)


def manifest_description(path: Path) -> str:
    package = path / "package.json"
    if package.is_file():
        try:
            value = json.loads(package.read_text()).get("description", "")
        except json.JSONDecodeError:
            value = ""
        if isinstance(value, str) and value:
            return value
    pyproject = path / "pyproject.toml"
    if pyproject.is_file():
        try:
            value = tomllib.loads(pyproject.read_text()).get("project", {}).get("description", "")
        except tomllib.TOMLDecodeError:
            value = ""
        if isinstance(value, str) and value:
            return value
    return ""


def first_sentence(text: str) -> str:
    sentence = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return sentence if len(sentence) <= MAX_DESCRIPTION else sentence[: MAX_DESCRIPTION - 1].rstrip() + "…"


def auto_description(path: Path) -> tuple[str, str]:
    manifest = manifest_description(path)
    if manifest:
        return first_sentence(manifest), "manifest"
    for name in ("AGENTS.md", "README.md"):
        doc = path / name
        paragraph = first_paragraph(doc.read_text(errors="replace")) if doc.is_file() else ""
        if paragraph:
            return first_sentence(paragraph), name
    return "", "none"


def stack_of(path: Path) -> tuple[str, ...]:
    labels = [label for marker, label in STACK_MARKERS if (path / marker).exists()]
    if "TypeScript" in labels:
        labels.remove("Node.js")
    return tuple(dict.fromkeys(labels))


def describe(path: Path, root: Path, override: dict, worktrees: tuple[Worktree, ...]) -> Project:
    description, source = auto_description(path)
    if isinstance(override.get("description"), str):
        description, source = override["description"], "config"
    aliases = override.get("aliases", [])
    if not isinstance(aliases, list) or not all(isinstance(alias, str) for alias in aliases):
        raise ConfigError(f"project_map: `aliases` for {path} must be a list of strings")
    return Project(
        name=str(override.get("name", path.name)),
        path=path,
        root=root,
        remote=short_remote(git(path, "remote", "get-url", "origin")),
        stack=stack_of(path),
        description=description,
        description_source=source,
        aliases=tuple(aliases),
        worktrees=worktrees,
    )


def scan(config: Config) -> list[Project]:
    candidates = [(root, path.resolve()) for root in config.roots if root.is_dir() for path in find_project_dirs(root, config.depth, config.exclude)]
    worktrees: dict[Path, list[Worktree]] = {}
    mains: list[tuple[Path, Path]] = []
    for root, path in candidates:
        main = main_repo_of_worktree(path)
        if main is None:
            mains.append((root, path))
        else:
            worktrees.setdefault(main, []).append(Worktree(path, git(path, "branch", "--show-current") or "detached"))
    projects = [
        describe(path, root, config.projects.get(str(path), {}), tuple(worktrees.get(path, [])))
        for root, path in mains
        if not config.projects.get(str(path), {}).get("hide", False)
    ]
    return projects


def project_line(project: Project) -> list[str]:
    parts = [f"- **{project.name}**: `{project.path}`"]
    parts += [project.remote] if project.remote else ["no git remote"]
    parts += [", ".join(project.stack)] if project.stack else []
    parts += [project.description] if project.description else []
    line = " · ".join(parts)
    if project.aliases:
        line += f" Also called: {', '.join(project.aliases)}."
    worktree_lines = [f"  - worktree `{tree.path}` on branch `{tree.branch}`" for tree in project.worktrees]
    return [line, *worktree_lines]


def render(config: Config, projects: list[Project]) -> str:
    lines = [
        "# Project map",
        "",
        "The user's local projects. When the user names a project, match it here by name, alias, or remote, then work in its path. Do not search the disk for it. If no entry matches, say so and ask for the path.",
        "",
        f"Generated by the map-projects skill from `{config.path}`. Edit that config, not this file.",
    ]
    for root in config.roots:
        in_root = [project for project in projects if project.root == root]
        if not in_root:
            continue
        lines += ["", f"## {root}", ""]
        lines += [line for project in in_root for line in project_line(project)]
    return "\n".join(lines) + "\n"


HOME_ENV = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "copilot": "COPILOT_HOME"}


def agent_home(target: str) -> Path:
    if target == "copilot-jetbrains":
        base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else ""
        return Path(base) / "github-copilot" / "intellij" if base else Path.home() / ".config" / "github-copilot" / "intellij"
    variable = HOME_ENV.get(target, "")
    if os.environ.get(variable):
        return Path(os.environ[variable]).expanduser()
    return Path.home() / f".{target}"


def installed_targets() -> tuple[str, ...]:
    return tuple(target for target in ALL_TARGETS if agent_home(target).is_dir())


def gemini_file() -> Path:
    home = agent_home("gemini")
    settings = home / "settings.json"
    names: object = ["GEMINI.md"]
    if settings.is_file():
        try:
            names = json.loads(settings.read_text()).get("context", {}).get("fileName", names)
        except json.JSONDecodeError as error:
            raise ConfigError(f"project_map: {settings} is not valid JSON") from error
    first = names if isinstance(names, str) else names[0]
    return home / first


def codex_file() -> Path:
    home = agent_home("codex")
    override = home / "AGENTS.override.md"
    return override if override.is_file() and override.read_text().strip() else home / "AGENTS.md"


def target_file(target: str) -> Path:
    if target == "claude":
        return agent_home("claude") / "CLAUDE.md"
    if target == "codex":
        return codex_file()
    if target == "gemini":
        return gemini_file()
    if target == "copilot-jetbrains":
        return agent_home(target) / "global-copilot-instructions.md"
    return agent_home("copilot") / "instructions" / "project-map.instructions.md"


def block_body(target: str, config: Config, map_text: str) -> str:
    """Claude Code imports the file. Codex has no import syntax, and Gemini CLI limits import folders, so they get the map inline."""
    if target == "claude":
        return f"@{config.output}\n"
    return map_text


def with_block(current: str, body: str) -> str:
    block = f"{BLOCK_START}\n{body}{BLOCK_END}\n"
    if BLOCK.search(current):
        return BLOCK.sub(lambda _: block, current, count=1)
    separator = "" if not current or current.endswith("\n\n") else ("\n" if current.endswith("\n") else "\n\n")
    return current + separator + block


def without_block(current: str) -> str:
    return re.sub(r"\n{2,}\Z", "\n", BLOCK.sub("", current))


def desired_text(target: str, config: Config, map_text: str, current: str) -> str:
    if target == "copilot":
        return COPILOT_FRONTMATTER + map_text
    return with_block(current, block_body(target, config, map_text))


def read(path: Path) -> str:
    return path.read_text() if path.is_file() else ""


def command_scan(config: Config) -> int:
    projects = scan(config)
    rows = [
        {
            "path": str(project.path),
            "name": project.name,
            "remote": project.remote,
            "stack": list(project.stack),
            "description": project.description,
            "description_source": project.description_source,
            "aliases": list(project.aliases),
            "worktrees": [{"path": str(tree.path), "branch": tree.branch} for tree in project.worktrees],
        }
        for project in projects
    ]
    missing_roots = [str(root) for root in config.roots if not root.is_dir()]
    print(json.dumps({"config": str(config.path), "missing_roots": missing_roots, "projects": rows}, indent=2))
    return 0


def command_build(config: Config) -> int:
    map_text = render(config, scan(config))
    config.output.parent.mkdir(parents=True, exist_ok=True)
    config.output.write_text(map_text)
    print(f"{config.output}: {len(map_text.splitlines())} lines, {len(map_text.encode())} bytes")
    if len(map_text.encode()) > CODEX_LIMIT_BYTES // 4 and "codex" in config.targets:
        print(f"warning: map is over a quarter of Codex's {CODEX_LIMIT_BYTES} byte instruction budget", file=sys.stderr)
    return 0


def command_check(config: Config) -> int:
    map_text = render(config, scan(config))
    problems = [] if read(config.output) == map_text else [f"{config.output}: stale or missing; run build"]
    for target in config.targets:
        path = target_file(target)
        if read(path) != desired_text(target, config, map_text, read(path)):
            problems.append(f"{path}: {target} map block stale or missing; run link")
    print("\n".join(problems) or "map and links are current")
    return 1 if problems else 0


def command_link(config: Config, dry_run: bool, remove: bool) -> int:
    map_text = read(config.output)
    if not map_text and not remove:
        raise ConfigError(f"project_map: {config.output} is missing; run build first")
    for target in config.targets:
        path = target_file(target)
        current = read(path)
        if remove:
            updated = "" if target == "copilot" else without_block(current)
        else:
            updated = desired_text(target, config, map_text, current)
        action = "unchanged" if updated == current else ("would write" if dry_run else "wrote")
        if updated != current and not dry_run:
            write_or_delete(path, updated, delete=remove and target == "copilot")
        print(f"{target}: {action} {path}")
    return 0


def write_or_delete(path: Path, text: str, delete: bool) -> None:
    if delete:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("scan", "build", "check", "link", "unlink"))
    parser.add_argument("--dry-run", action="store_true", help="link/unlink: report without writing")
    args = parser.parse_args()
    try:
        config = load_config()
        if args.command == "scan":
            return command_scan(config)
        if args.command == "build":
            return command_build(config)
        if args.command == "check":
            return command_check(config)
        return command_link(config, args.dry_run, remove=args.command == "unlink")
    except (ConfigError, tomllib.TOMLDecodeError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
