---
name: map-projects
description: Build and keep one map of every local project under the user's clone roots, and load it into the global instructions of Claude Code, Codex, Gemini CLI, and Copilot (CLI, VS Code, JetBrains), so any agent finds a project by name without a path. Use to set up the map, add or change a clone root, refresh it after cloning, give a project aliases or a better description, or check that it is current.
metadata:
  version: "1.0.0"
---

# Map projects

One generated file, `PROJECTS.md`, lists each project under the configured clone roots: name, path, git remote, stack, a one-line description, aliases, and linked worktrees. Each agent's user-level instructions load it, so "fix the login bug in shop-api" works from any folder.

The script does the mechanical work. The model does the judgment: descriptions that say what a project is, and aliases the user really says.

`scripts/` is the folder next to this file. Run `python3 scripts/project_map.py <command>`. It needs Python 3.11 or later and `git`.

## 1. Config

Path: `$PROJECT_MAP_CONFIG`, else `$XDG_CONFIG_HOME/project-map/config.toml`, else `~/.config/project-map/config.toml`.

```toml
roots = ["~/src", "~/work"]      # one or more clone roots
depth = 2                         # 1: projects sit directly in a root; 3: root/host/owner/repo
exclude = ["archive", "*.old"]    # folder name globs to skip
# targets = ["claude", "codex"]  # default: every agent whose home folder exists
# output = "~/.config/project-map/PROJECTS.md"

[projects."~/src/shop-api"]
description = "Order and payment API for the web shop"
aliases = ["shop backend", "checkout"]

[projects."~/src/scratch"]
hide = true
```

A folder is a project when it holds `.git` or a known manifest, `README.md`, or `AGENTS.md`. The scan does not look inside a project. A linked git worktree is listed under its main repo, with its branch.

No config yet: ask the user for the clone roots (offer the folders under home that hold the most git repos, found with `find ~ -maxdepth 3 -name .git -prune`). Assume no agent or editor. Leave `targets` out so the script links every agent whose home folder exists (the folder each path in the table below sits in, or its env var), and name those agents to the user. Set `targets` only when the user wants fewer.

## 2. Scan and review

Run `scan`. It prints JSON: each project's auto description and where it came from (`manifest`, `AGENTS.md`, `README.md`, `none`, or `config`), plus `missing_roots`.

Review every project whose source is not `config`:

- Description: one line, under 160 characters, that says what the project is and does. Read the README or `AGENTS.md` intro to write it. A good auto description stays as it is; write an override only when it is empty, cut off, a heading or setup note, or a sentence about the author instead of the project.
- Aliases: names the project goes by that differ from the folder name: the product name in the README title, a site domain, a former name, a short name. Never invent one. Ask the user for names they say that no file holds.
- Hide: scratch copies and archived clones the user names.

Write the overrides to the config. Show the user the changes before writing them, and keep every key already there.

A root in `missing_roots`: tell the user. Do not create it.

## 3. Build and link

1. `build` writes the map. Over 8 KiB, it warns: Codex caps all its instruction files together at 32 KiB. Cut long descriptions first.
2. `link --dry-run`, show the user which files change, then `link`.

How each target gets the map:

| Target | File | How |
| --- | --- | --- |
| `claude` | `$CLAUDE_CONFIG_DIR/CLAUDE.md`, default `~/.claude/CLAUDE.md` | `@` import line in a marked block |
| `codex` | `$CODEX_HOME/AGENTS.override.md` when not empty, else `$CODEX_HOME/AGENTS.md`; default home `~/.codex` | map inline in a marked block; Codex has no import syntax |
| `gemini` | `~/.gemini/` plus the first `context.fileName` in `~/.gemini/settings.json`, default `GEMINI.md` | map inline in a marked block; Gemini CLI limits which folders an import may read |
| `copilot` | `$COPILOT_HOME/instructions/project-map.instructions.md`, default home `~/.copilot` | its own file with `applyTo: "**"`; Copilot CLI and VS Code both read it |
| `copilot-jetbrains` | `~/.config/github-copilot/intellij/global-copilot-instructions.md`; Windows `%LOCALAPPDATA%\github-copilot\intellij\` | map inline in a marked block; Copilot Chat in JetBrains IDEs reads it |

The block sits between `<!-- project-map:start -->` and `<!-- project-map:end -->`. `link` replaces only that block, or appends it, and never touches the rest of the file. `unlink` removes the blocks and the Copilot file.

An agent that runs inside an editor (JetBrains Air or AI Assistant through ACP, the Claude Code and Codex extensions) is the same agent with its usual home folder, so its target should cover it. No doc confirms this for ACP. JetBrains AI Assistant has no user-level rule file.

Facts last checked 2026-12. Sources: [Claude Code memory](https://code.claude.com/docs/en/memory), [Gemini CLI configuration](https://geminicli.com/docs/reference/configuration/), [Gemini CLI imports](https://geminicli.com/docs/reference/memport), [Codex AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [Copilot CLI instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions), [VS Code instructions](https://code.visualstudio.com/docs/agents/reference/custom-instructions-reference), [Copilot in JetBrains](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions-in-your-ide/add-repository-instructions-in-your-ide?tool=jetbrains), [JetBrains Air instructions](https://www.jetbrains.com/help/air/project-instructions.html). With a web tool, recheck a page before changing how a target links, and report any fact that no longer holds.

## 4. Keep it current

`check` exits 1 and names each stale file when a project was added, removed, or renamed, or a linked file lost its block. The scan reads only local files and git, so a cron job or shell startup hook can run `build && link` unattended. New projects get auto descriptions until the next review.

Asked to refresh: run `check`, then section 2 for new projects only, then section 3.

## Report

- Roots scanned, missing roots, and project count.
- Projects whose description or aliases changed, and why.
- Each target file: written, unchanged, or skipped.
- Projects still on an auto description the user should look at.
