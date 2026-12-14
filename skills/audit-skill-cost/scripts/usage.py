#!/usr/bin/env python3
"""Summarize token use for a skill's newest run, or for one transcript.

usage.py <skill-name | transcript.jsonl> [--top N]
usage.py <skill-name> --sessions N   tool calls by kind across the newest N sessions that used the skill
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

CLAUDE_DIR = Path.home() / ".claude"
PROJECTS_DIR = CLAUDE_DIR / "projects"
INSTALLED_PLUGINS = CLAUDE_DIR / "plugins" / "installed_plugins.json"
KNOWN_MARKETPLACES = CLAUDE_DIR / "plugins" / "known_marketplaces.json"
BASE_DIR_PREFIX = "Base directory for this skill: "
CHARS_PER_TOKEN = 4
NAME_PATTERN = re.compile(r"(?:([a-z0-9-]+):)?([a-z0-9-]+)")


@dataclass(frozen=True)
class SkillName:
    plugin: str | None
    skill: str


@dataclass(frozen=True)
class ApiCall:
    source: str
    model: str
    skill: str
    input_tokens: int
    cache_read: int
    cache_creation: int
    output_tokens: int
    tool_names: tuple[str, ...]

    @property
    def context_tokens(self) -> int:
        return self.input_tokens + self.cache_read + self.cache_creation


@dataclass(frozen=True)
class ToolResult:
    source: str
    tool: str
    summary: str
    chars: int


def invocation_pattern(name: SkillName) -> re.Pattern[str]:
    prefix = f"{re.escape(name.plugin)}:" if name.plugin else "([a-z0-9-]+:)?"
    qualified = prefix + re.escape(name.skill)
    return re.compile(
        rf'"content":"<command-message>{qualified}</command-message>'
        rf'|"skill":"{qualified}"'
    )


def session_of(transcript: Path) -> Path:
    if transcript.parent.name != "subagents":
        return transcript
    return transcript.parent.parent.with_suffix(".jsonl")


def transcripts_for(name: SkillName, limit: int, include_subagents: bool = True) -> list[Path]:
    """The newest `limit` sessions that invoked the skill, newest first."""
    pattern = invocation_pattern(name)
    candidates = [*PROJECTS_DIR.glob("*/*.jsonl"), *(PROJECTS_DIR.glob("*/*/subagents/*.jsonl") if include_subagents else [])]
    found: list[Path] = []
    for path in sorted(candidates, key=lambda p: p.stat().st_mtime, reverse=True):
        with path.open(encoding="utf-8", errors="replace") as lines:
            if not any(pattern.search(line) for line in lines):
                continue
        session = session_of(path)
        if session not in found:
            found.append(session)
        if len(found) == limit:
            break
    return found


def newest_transcript_for(name: SkillName) -> Path | None:
    found = transcripts_for(name, 1)
    return found[0] if found else None


def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def directory_marketplace_root(plugin: str, marketplace: str) -> Path | None:
    entry = read_json(KNOWN_MARKETPLACES).get(marketplace, {})
    if entry.get("source", {}).get("source") != "directory":
        return None
    location = Path(entry["installLocation"])
    manifest = read_json(location / ".claude-plugin" / "marketplace.json")
    for listed in manifest.get("plugins", []):
        if listed.get("name") == plugin and isinstance(listed.get("source"), str):
            return location / listed["source"]
    return None


def plugin_roots(plugin: str | None) -> list[Path]:
    roots: list[Path] = []
    for plugin_id, installs in read_json(INSTALLED_PLUGINS).get("plugins", {}).items():
        name, _, marketplace = plugin_id.partition("@")
        if plugin is not None and name != plugin:
            continue
        source_root = directory_marketplace_root(name, marketplace)
        roots.extend([source_root] if source_root else [Path(install["installPath"]) for install in installs])
    return roots


def declares_skill(skill_file: Path, skill: str) -> bool:
    if not skill_file.is_file():
        return False
    with skill_file.open(encoding="utf-8", errors="replace") as lines:
        return any(line.strip().replace('"', "").replace("'", "") == f"name: {skill}" for line in lines)


def installed_skill_file(name: SkillName) -> Path | None:
    user_roots = [] if name.plugin else [Path.cwd() / ".claude", CLAUDE_DIR]
    plugin_roots_found = plugin_roots(name.plugin)
    skill_files = [
        *(root / "skills" / name.skill / "SKILL.md" for root in user_roots),
        *(root / "skills" / name.skill / "SKILL.md" for root in plugin_roots_found),
        *(root / name.skill / "SKILL.md" for root in plugin_roots_found),
        *(root / "SKILL.md" for root in plugin_roots_found),
    ]
    for skill_file in skill_files:
        if declares_skill(skill_file, name.skill):
            return skill_file
    for root in [*user_roots, *plugin_roots_found]:
        command_file = root / "commands" / f"{name.skill}.md"
        if command_file.is_file():
            return command_file
    return None


def skill_file_in(transcript: Path, skill: str) -> Path | None:
    with transcript.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            start = line.find(BASE_DIR_PREFIX)
            if start == -1:
                continue
            skill_file = Path(line[start + len(BASE_DIR_PREFIX):].split("\\n", 1)[0]) / "SKILL.md"
            if declares_skill(skill_file, skill):
                return skill_file
    return None


def text_of(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(block.get("text", "") for block in content if isinstance(block, dict))
    return ""


def tool_summary(tool_input: dict) -> str:
    for key in ("command", "file_path", "pattern", "skill", "prompt", "url"):
        if key in tool_input:
            return str(tool_input[key]).replace("\n", " ")[:100]
    return json.dumps(tool_input)[:100]


def read_entries(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", errors="replace") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def parse(path: Path) -> tuple[list[ApiCall], list[ToolResult], float | None]:
    entries = read_entries(path)
    source = path.name
    latest_by_id: dict[str, dict] = {}
    skill_by_id: dict[str, str] = {}
    tools_by_id: dict[str, list[str]] = {}
    tool_uses: dict[str, tuple[str, str]] = {}
    results: list[ToolResult] = []
    cost: float | None = None

    for entry in entries:
        kind = entry.get("type")
        if kind == "cost-state":
            cost = entry.get("totalCostUSD")
        if kind == "assistant":
            message = entry["message"]
            message_id = message.get("id") or entry.get("uuid", "")
            latest_by_id[message_id] = message
            skill_by_id[message_id] = entry.get("attributionSkill") or "none"
            for block in message.get("content", []):
                if block.get("type") == "tool_use":
                    tools_by_id.setdefault(message_id, []).append(block["name"])
                    tool_uses[block["id"]] = (block["name"], tool_summary(block.get("input", {})))
        if kind == "user" and isinstance(entry["message"].get("content"), list):
            for block in entry["message"]["content"]:
                if block.get("type") != "tool_result":
                    continue
                tool, summary = tool_uses.get(block.get("tool_use_id", ""), ("?", ""))
                results.append(ToolResult(source, tool, summary, len(text_of(block.get("content")))))

    calls = [
        ApiCall(
            source=source,
            model=message.get("model", "?"),
            skill=skill_by_id[message_id],
            input_tokens=message["usage"].get("input_tokens", 0),
            cache_read=message["usage"].get("cache_read_input_tokens", 0),
            cache_creation=message["usage"].get("cache_creation_input_tokens", 0),
            output_tokens=message["usage"].get("output_tokens", 0),
            tool_names=tuple(tools_by_id.get(message_id, [])),
        )
        for message_id, message in latest_by_id.items()
        if "usage" in message
    ]
    return calls, results, cost


def with_subagents(transcript: Path) -> list[Path]:
    subagent_dir = transcript.with_suffix("") / "subagents"
    return [transcript, *sorted(subagent_dir.glob("*.jsonl"))]


@dataclass
class KindTotals:
    sessions: set[str]
    calls: int = 0
    turns: int = 0
    context: int = 0
    result_chars: int = 0


OPTIONS_WITH_VALUE = {"-C", "--prefix", "-R", "--repo"}


def command_kind(command: str) -> str:
    """`git -C /repo log -5` is `git log`; `gh pr view 3` is `gh pr view`; `gh api repos/o/r/pulls/3/reviews` is `gh api reviews`.

    The first word after the program that is not an option, or two for `gh`, whose subcommands come in pairs.
    A path keeps only its last part. A heuristic: an option whose value is a separate word is skipped only when listed.
    """
    words = [w for w in command.split() if "=" not in w.split("/")[0]] or ["?"]
    head = words[0].rsplit("/", 1)[-1]
    depth = 2 if head == "gh" else 1
    kept: list[str] = []
    rest = iter(words[1:])
    for word in rest:
        if len(kept) == depth:
            break
        if word in OPTIONS_WITH_VALUE:
            next(rest, None)
        elif not word.startswith("-"):
            kept.append(word.rstrip("/").rsplit("/", 1)[-1])
    return " ".join([head, *kept])


def tool_kind(name: str, tool_input: dict) -> str:
    return f"Bash: {command_kind(str(tool_input.get('command', '')))}" if name == "Bash" else name


def kinds_after_invocation(path: Path, pattern: re.Pattern[str], totals: dict[str, KindTotals]) -> None:
    """Adds each tool call made after the skill loaded in this session, and the context of the call that made it."""
    is_active = False
    turns: dict[str, tuple[int, set[str]]] = {}
    kind_by_use: dict[str, str] = {}
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if not line.strip():
                continue
            is_active = is_active or bool(pattern.search(line))
            entry = json.loads(line)
            message = entry.get("message") or {}
            if is_active and entry.get("type") == "assistant" and "usage" in message:
                usage = message["usage"]
                context = sum(usage.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                message_id = message.get("id") or entry.get("uuid", "")
                kinds = turns.get(message_id, (0, set()))[1]
                for block in message.get("content", []):
                    if block.get("type") == "tool_use" and block.get("name") != "Skill":
                        kind = tool_kind(block["name"], block.get("input", {}))
                        kinds.add(kind)
                        kind_by_use[block["id"]] = kind
                        totals.setdefault(kind, KindTotals(set())).calls += 1
                turns[message_id] = (context, kinds)
            if entry.get("type") == "user" and isinstance(message.get("content"), list):
                for block in message["content"]:
                    kind = kind_by_use.get(block.get("tool_use_id", "")) if block.get("type") == "tool_result" else None
                    if kind:
                        totals[kind].result_chars += len(text_of(block.get("content")))
    for context, kinds in turns.values():
        for kind in kinds:
            totals[kind].turns += 1
            totals[kind].context += context
            totals[kind].sessions.add(path.name)


def sessions_report(name: SkillName, limit: int, top: int) -> int:
    sessions = transcripts_for(name, limit, include_subagents=False)
    if not sessions:
        print("run record: none")
        return 1
    totals: dict[str, KindTotals] = {}
    for path in sessions:
        kinds_after_invocation(path, invocation_pattern(name), totals)
    count = len(sessions)
    print(f"sessions: {count} (main transcripts only, counted from where the skill loaded)")
    print("tool calls by kind, per session: turns, calls, avg context per turn, result chars, est. cache-read tokens")
    ranked = sorted(totals.items(), key=lambda item: item[1].context, reverse=True)[:top]
    for kind, t in ranked:
        avg_context = t.context // t.turns if t.turns else 0
        print(f"  {t.turns / count:>5.1f} {t.calls / count:>5.1f} {avg_context:>8} {t.result_chars // count:>7} {t.context // count:>9}"
              f"  {kind}  (in {len(t.sessions)} of {count} sessions)")
    return 0


def report(transcript: Path, skill_file: Path | None, top: int) -> None:
    calls: list[ApiCall] = []
    results: list[ToolResult] = []
    cost: float | None = None
    files = with_subagents(transcript)
    for path in files:
        file_calls, file_results, file_cost = parse(path)
        calls.extend(file_calls)
        results.extend(file_results)
        if path == transcript:
            cost = file_cost

    print(f"skill file: {skill_file or 'not found'}")
    print(f"run record: {transcript}")
    print(f"subagent transcripts: {len(files) - 1}")
    if cost is None:
        print("total cost: not recorded")
    else:
        print(f"total cost: ${cost:.4f} (session record; includes subagents, and may include compaction calls not listed below)")
    print(f"api calls: {len(calls)}")
    for model, count in Counter(call.model for call in calls).most_common():
        print(f"  {model}: {count}")
    print("calls by active skill: calls, context tokens, output tokens")
    for skill in sorted({call.skill for call in calls}):
        skill_calls = [call for call in calls if call.skill == skill]
        context = sum(call.context_tokens for call in skill_calls)
        output = sum(call.output_tokens for call in skill_calls)
        print(f"  {skill}: {len(skill_calls)}, {context}, {output}")
    print(
        "tokens: input %d, cache read %d, cache write %d, output %d"
        % (
            sum(c.input_tokens for c in calls),
            sum(c.cache_read for c in calls),
            sum(c.cache_creation for c in calls),
            sum(c.output_tokens for c in calls),
        )
    )

    print(f"\nlargest calls by context (top {top}): context, cache write, output, tools")
    for call in sorted(calls, key=lambda c: c.context_tokens, reverse=True)[:top]:
        tools = ", ".join(call.tool_names) or "-"
        source = f"  {call.source}" if len(files) > 1 else ""
        print(f"  {call.context_tokens:>8} {call.cache_creation:>8} {call.output_tokens:>6}{source}  {tools}")

    print(f"\nlargest tool results (top {top}): chars, est. tokens, tool, input")
    for result in sorted(results, key=lambda r: r.chars, reverse=True)[:top]:
        tokens = result.chars // CHARS_PER_TOKEN
        print(f"  {result.chars:>8} {tokens:>7}  {result.tool}  {result.summary}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize token use for a skill run.")
    parser.add_argument("target", help="skill name, or path to a transcript .jsonl")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--sessions", type=int, help="total tool calls by kind across this many recent sessions")
    args = parser.parse_args()

    target = Path(args.target).expanduser()
    if target.suffix == ".jsonl":
        if not target.is_file():
            print(f"usage.py: no such transcript: {target}", file=sys.stderr)
            return 1
        report(target, None, args.top)
        return 0

    match = NAME_PATTERN.fullmatch(args.target)
    if match is None:
        print(f"usage.py: not a skill name: {args.target}", file=sys.stderr)
        return 1
    name = SkillName(plugin=match.group(1), skill=match.group(2))
    if args.sessions:
        return sessions_report(name, args.sessions, args.top)

    transcript = newest_transcript_for(name)
    skill_file = (transcript and skill_file_in(transcript, name.skill)) or installed_skill_file(name)
    if transcript is None:
        print(f"skill file: {skill_file or 'not found'}")
        print("run record: none")
        return 0 if skill_file else 1
    report(transcript, skill_file, args.top)
    return 0


if __name__ == "__main__":
    sys.exit(main())
