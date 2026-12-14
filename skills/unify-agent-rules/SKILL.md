---
name: unify-agent-rules
description: Write, rewrite, or audit a repo's AGENTS.md and CLAUDE.md so every coding agent loads one short set of rules. Use to create, trim, or consolidate agent instruction files, or to check existing ones without editing them.
metadata:
  version: "1.1.0"
---

# Unify agent rules

One root `AGENTS.md` holds the repo's rules. Every other instruction file points at it or holds only what one tool needs. These files load in every session, so each line costs tokens on every turn.

Asked to check or review the existing files rather than rewrite them: run audit mode (section 9).

## 1. Files and who reads them

| File | Holds | Read by |
| --- | --- | --- |
| `AGENTS.md` | Every shared rule | Codex, Copilot (cloud agent, code review, CLI, VS Code chat, JetBrains), Junie, Gemini CLI by setting, Claude Code by import |
| `CLAUDE.md` | Line 1 `@AGENTS.md`, then Claude Code extras only | Claude Code; also Copilot (cloud agent, code review, CLI) |
| `.claude/rules/*.md` with `paths:` | Claude-only rules for matching files | Claude Code, when it touches a matching file |
| `.gemini/settings.json` | `{"context": {"fileName": ["AGENTS.md"]}}` | Gemini CLI |
| `.github/copilot-instructions.md` | None by default (section 6) | Every Copilot surface |

All of these live at the repo root. This skill writes no nested `AGENTS.md` or `CLAUDE.md`.

Facts the layout rests on, last checked 2026-12:

- Claude Code loads `AGENTS.md` by itself only when no `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` exists in the working directory or above. A teammate's personal `CLAUDE.local.md` turns it off. So `CLAUDE.md` always exists and imports `AGENTS.md`. ([memory](https://code.claude.com/docs/en/memory))
- `@path` imports resolve from the importing file, are skipped inside code spans and fences, and go 4 hops deep. An import does not cut context cost. Claude Code guidance: under 200 lines per file.
- Codex truncates `AGENTS.md` past 32 KiB (`project_doc_max_bytes`). ([AGENTS.md guide](https://learn.chatgpt.com/docs/agent-configuration/agents-md))
- Some Copilot surfaces never read `AGENTS.md`: GitHub.com chat and code review in VS Code and Visual Studio. They read `.github/copilot-instructions.md`, and code review in JetBrains and Xcode also reads `.github/instructions/`. ([support matrix](https://docs.github.com/en/copilot/reference/custom-instructions-support))
- Gemini CLI reads `GEMINI.md` unless `context.fileName` names other files. ([GEMINI.md](https://geminicli.com/docs/cli/gemini-md/))
- Junie reads the root `AGENTS.md`. ([Junie](https://www.jetbrains.com/help/ai-assistant/2026.3/junie-agent.html)) Copilot in JetBrains reads `AGENTS.md` and `CLAUDE.md`. ([changelog](https://blog.github.com/changelog/2026-03-11-major-agentic-capabilities-improvements-in-github-copilot-for-jetbrains-ides/))

These change often. With a web tool, open each linked page before writing and report any fact that no longer holds. Without one, say the facts were not rechecked.

No symlinks and no copies between these files. Symlinks break on Windows checkouts and archives; copies drift.

## 2. Survey

Read in full every root instruction file: `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md`, `GEMINI.md`, `.gemini/settings.json`, `.github/copilot-instructions.md`, `.github/instructions/**/*.instructions.md`, `.claude/rules/**/*.md`. `CLAUDE.local.md` is personal: never read it into the shared files, edit, or commit it.

Read only what the check needs from the rest:

- Nested `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md`, plus any other name in `context.fileName`: list them (`git ls-files '*/AGENTS.md' '*/CLAUDE.md' '*/GEMINI.md'`). Leave them as they are and name them in the report.
- `README.md`, `CONTRIBUTING.md`, design docs: headings only (`grep -n '^#'`). Read a section only when an instruction file links to it or states a fact it covers.
- `.claude/` skills, agents, and commands: frontmatter only. `settings.json` hooks in full.
- Commands: the repo's build and task files, and CI workflow `run:` steps, which win when they disagree.
- Lint, format, and type config: only the settings an instruction file mentions.

Build the inventory: one line per rule in the existing root instruction files, with its `file:line`. It is the migration checklist for section 7.

## 3. Verify commands

Run each command the file will list that is local and read-only: build, lint, typecheck, format check, tests. Skip a command an aggregate command already runs. Send each command's output to a file, and print only its exit status, plus the last 30 lines when it fails. Repo or user instructions that forbid running tests win: mark those unverified. A command that deploys, publishes, writes outside the repo, or needs network or credentials: read its definition, do not run it, and mark it unverified. A failing command: list the working form, or report it. Do not fix code here.

## 4. Write AGENTS.md

Order by how often an agent needs it:

1. `# <name>` and one or two lines: what the repo is, its shape, and which doc owns what (README for users, a design doc for reasons).
2. **Commands:** a table of command and what it does, with the detail an agent would get wrong (port, scope, what the test run covers, needed env or login).
3. **Layout:** only what the tree does not make obvious: which directory is which app, where tests live, generated or vendored paths not to edit.
4. **Rules and invariants**, grouped by area. One rule per bullet. Add the reason as a clause when it changes how the rule applies. Name the check that enforces a rule rather than restating its config. Rules for one subtree go under a heading that names its path.
5. **CI, release, dependency updates:** last.

Put in only what an agent cannot learn by reading the code: invariants, names that must never change, pairs of files that change together, commands with surprising behavior, what a test misses.

Leave out: what lint, types, or tests already enforce; generic advice ("write clean code", language best practice); copies of README text (link it); file-by-file tours; history; rationale essays; secrets; references to private or personal plugins, skills, or local machine paths outside the repo.

Style: facts and imperatives, code format for names, tables for lookups, no filler.

Size: aim for 150 lines. Cap at 200 lines and 16 KiB. Over the cap: cut what the code enforces, then move long reference material to a linked doc.

## 5. CLAUDE.md

Line 1 is `@AGENTS.md`, bare, not in a code span. Below it, only what applies to Claude Code alone: which `.claude/skills` to use when, subagents, slash commands, hook behavior, MCP servers, Claude permissions. With none, the file is the import line alone. Copilot reads this file too, so start each extra with "In Claude Code," so other agents skip it.

- Claude-only rules for some paths go in `.claude/rules/<topic>.md` with `paths:` globs, not in `CLAUDE.md`. A shared rule found there moves to `AGENTS.md` under a heading that names its `paths:` globs.
- A shared rule never goes here: Codex and Gemini CLI do not read it.
- `.claude/CLAUDE.md` is migrated like any other file and deleted. Claude rules live in the root `CLAUDE.md` only.
- Personal plugins and skills belong in `~/.claude/CLAUDE.md` or `CLAUDE.local.md`, never in a committed file, not even behind a condition.

## 6. Other tools

- **Gemini CLI:** add `"AGENTS.md"` to `context.fileName` in `.gemini/settings.json`, keeping other keys and every name already listed. With no `context.fileName` set, Gemini CLI reads `GEMINI.md`, so list `GEMINI.md` too while any `GEMINI.md`, root or nested, remains. An existing root `GEMINI.md`: move its shared rules to `AGENTS.md`, and delete it when nothing Gemini-only remains.
- **Copilot:** no `.github/copilot-instructions.md` by default. An existing one: move its shared rules to `AGENTS.md`, keep the file only for Copilot-only rules such as review scoping, and report that the surfaces in the support matrix that skip `AGENTS.md` no longer get the shared rules. Keep `.github/instructions/**/*.instructions.md` as they are: those surfaces read them. Report any rule they repeat from `AGENTS.md`.

## 7. Migrate

Every inventory line ends in exactly one place: `AGENTS.md`, `CLAUDE.md`, a tool file, a linked doc, or dropped. A dropped line names why: duplicate of the line it kept, enforced by a named check, or contradicted by the code at `file:line`.

- Two sources disagree: the code decides. The code does not settle it: write neither, and list both in the report as an open question.
- Write only rules the existing files hold, the config enforces, or the code makes true. A convention you noticed but no source states goes in the report as a proposal, not the file.
- Delete an old file only when every one of its lines is placed.

## 8. Check

Run `python3 scripts/check.py <repo root>`, where `scripts/` is the folder next to this file. Add `--private <term>` once for each private plugin, skill, or internal name the user or the survey named. It checks, and prints each failure as `file:line: problem`:

- Line and byte counts of `AGENTS.md` and `CLAUDE.md` against the cap.
- Line 1 of `CLAUDE.md` is `@AGENTS.md`.
- `.gemini/settings.json` parses and lists `AGENTS.md`.
- Every path and file name in backticks in the instruction files exists in the repo.
- No home-directory paths, and none of the `--private` terms.

The path check is a heuristic. A flagged token that is a URL route, a folder the app creates at run time, or a documented default outside the repo is fine: say which in the report. Paths git ignores already pass.

Then check by hand that every inventory line has a destination.

## 9. Audit mode

Edit nothing, not even an obvious fix. Run section 2, section 3, and section 8's script on the existing files, then check them against the rules in sections 4 to 6. In section 3, run only commands that write no tracked file, and mark the rest unverified. Skip the inventory destination check. Report each of these:

- Every failure the script printed.
- `AGENTS.md` sections out of section 4's order.
- A command that fails or no longer exists.
- A rule the lint, type, format, or test config already enforces, restated in full. Name the check.
- A shared rule in `CLAUDE.md` or `.claude/rules/`, or a Claude-only line in `AGENTS.md`.
- A rule copied between instruction files.
- A fact the code contradicts, such as a port, flag, or default. Cite both `file:line`; the code decides (section 7).
- An instruction file that contradicts the README or another doc. Cite both `file:line`.

Each finding: `file:line`, what is wrong, and a one-line fix. A missing file names the path the fix creates.

Audit report:

- Findings, by file and line. None: say so.
- Each command: verified, failed, or unverified and why.
- Nested instruction files found, left as they are.
- Agent surfaces the files do not reach.
- Facts in section 1 rechecked, or not rechecked.

## Report (write mode)

- Files written, kept, and deleted, with line and byte counts.
- Each command: verified, or unverified and why.
- The inventory: `file:line`, then destination or dropped with the reason.
- Nested instruction files found, left as they are.
- Proposals: conventions noticed that no source states.
- Agent surfaces the files do not reach.
- Facts in section 1 that changed since the date above.
- Open questions.
