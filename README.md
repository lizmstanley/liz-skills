# liz-skills

A curated set of agent skills I built, in the open `SKILL.md` format. They share one idea: an agent checks its claims against the repo or GitHub before it writes or reports anything. Scripts do the mechanical work (fetching, hashing, diffing, counting); the model does the judgment. `tests/` covers the scripts for `checkpoint-chat`, `repo-status`, and `map-projects`, and `evals/` holds behavior cases.

| Skill | What it does |
| --- | --- |
| `checkpoint-chat` | Saves a chat's working state as claims backed by evidence. The next session checks those claims against git and GitHub before it acts. It can also combine several checkpoints, ordered by commit. |
| `unify-agent-rules` | Puts one `AGENTS.md` at the center, so Claude Code, Codex, Copilot, Gemini CLI, and Junie all load the same short rules. Has a check script and an audit mode. |
| `audit-skill-cost` | Finds what drives token cost in a skill or a headless job, ranks cuts by saving per period, and proves a cut with before-and-after runs. |
| `describe-pr` | Writes or refreshes a PR title and description. Every claim is checked against the diff, and `Closes` is used only when the diff meets the issue's whole goal. |
| `write-issue` | Writes one GitHub issue. The goal names no solution, the design is the simplest one that meets it, and a fresh reviewer checks the result. |
| `audit-doc-drift` | Finds contradictions, stale copies of a rule, broken links and anchors, and pointers to rules that never load. |
| `repo-status` | Reports on every recently active GitHub repo: what shipped, what waits, what is broken. Ends in a ranked action list with a ready-to-paste prompt per item, and can report only what changed since last time. |
| `map-projects` | Maps every project under one or more clone roots and loads the map into each agent's global instructions, so any agent finds a project by name, alias, or remote without a path. |

Scripts need Python 3.11 or later and `git`. `describe-pr`, `write-issue`, `checkpoint-chat`, and `repo-status` use `gh` for GitHub.

## Install

Claude Code plugin, with hooks:

```
/plugin marketplace add lizmstanley/liz-skills
/plugin install liz-skills@liz-skills
```

Other agents, or Claude Code without the plugin:

| Agent | Where skills go |
| --- | --- |
| Claude Code | Install this repo as a plugin, or copy `skills/*` to `~/.claude/skills/` or `.claude/skills/`. Only the plugin install runs the hooks. |
| Codex | `~/.codex/skills/` or `.agents/skills/` in the repo |
| Gemini CLI | `~/.gemini/skills/` or `.gemini/skills/`, or the `.agents/skills/` alias |
| GitHub Copilot (cloud agent, CLI, VS Code agent mode) | `.github/skills/` or `.agents/skills/` in the repo, or `~/.copilot/skills/` or `~/.agents/skills/` |
| GitHub Copilot in JetBrains IDEs (agent mode, preview) | Same folders as Copilot. Turn skills on in Settings > GitHub Copilot > Chat > Agent. |
| Junie (CLI, JetBrains IDEs, JetBrains Air) | `~/.junie/skills/` or `~/.agents/skills/`, or `.junie/skills/` or `.agents/skills/` in the repo |
| JetBrains Air and AI Assistant running Claude or Codex | That agent's own folders above |

Copy each skill folder whole, with its `scripts/`.

One copy in `~/.agents/skills/` reaches Copilot and Junie. Claude Code needs its own folder or the plugin; Codex and Gemini CLI read `.agents/skills/` inside a repo.

## Compatibility

| Skill | Claude Code | Codex, Gemini CLI, Copilot, Junie |
| --- | --- | --- |
| `checkpoint-chat` | Full, plus auto-save before compaction | Save, Resume, and Combine work. No auto-save: the hooks run only in the Claude Code plugin install. |
| `unify-agent-rules` | Full | Full |
| `describe-pr` | Full | Full |
| `write-issue` | Full | Full. Without subagents, the review loop runs inline. |
| `audit-doc-drift` | Full | Everything except `coload.py`, which reads Claude Code transcripts |
| `repo-status` | Full | Full |
| `map-projects` | Full | Full. Links the map into Claude Code, Codex, Gemini CLI, and Copilot (CLI, VS Code, JetBrains). Junie and JetBrains AI Assistant get no link. |
| `audit-skill-cost` | Full | Checklist only. `usage.py` and `compare.py` read Claude Code transcripts and `claude -p` output. |

## Tests

```
python3 -m unittest discover -s tests
claude plugin eval .
```

## License

Skill text: [CC BY-NC 4.0](LICENSE-CC-BY-NC.txt). Scripts: [PolyForm Noncommercial 1.0.0](LICENSE-POLYFORM-NC.md). See [LICENSE.md](LICENSE.md).
