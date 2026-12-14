---
name: audit-skill-cost
description: Find what drives token cost in a skill, agent, or scheduled claude -p job, what to cut, and whether a cut held up. Reports only.
metadata:
  version: "1.0.0"
---

# Audit skill cost

This skill finds where tokens go, ranks cuts by saving per period, and proves a cut with a before-and-after run. It reports; it does not edit.

`<scripts>` below is the `scripts/` folder next to this file.

`usage.py` reads Claude Code transcripts, and `compare.py` reads `claude -p` JSON output. In another agent, the section 3 checklist still applies: measure with that agent's own usage output, and say the scripts were not used.

## 1. The set

The target is a skill name or a path. Start with `python3 <scripts>/usage.py <name>`. It prints the skill's file, its newest run record with subagents, total cost, token totals, calls by active skill, the calls with the most context, and the largest tool results. When the skill ran inside a longer session, judge it by its own calls in "calls by active skill". Pass a `.jsonl` path in place of the name to summarize that transcript. Do not read a transcript in full; read only the turns the summary points to.

Then run `python3 <scripts>/usage.py <name> --sessions 20`. It totals tool calls by kind (`gh pr view`, `git diff`, `Read`) across the newest 20 sessions that used the skill, counted from where it loaded: turns, calls, average context per turn, result size, and estimated cache-read tokens per session. It finds a step that costs a little in every session, which one run does not show.

Read:

- The skill's `SKILL.md`, every skill and file it tells the model to read, and its `scripts/`.
- Every skill the target loads. Run both `usage.py` commands on each one too. A skill loaded inside the target also runs on its own, and its own sessions may do work the target's runs never show.
- What launches it: the `claude -p` command or the script that builds it (flags, `--tools`, `--model`, budgets), and the schedule.
- Its run record: the transcript `usage.py` found, a headless `--output-format json` result, or job logs. Without one, say every saving is an estimate.

## 2. What to measure

- **Measured:** a headless result's `total_cost_usd`, `num_turns`, and `usage`; per-message `usage` in a transcript (`input_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, `output_tokens`).
- **Estimated:** about 4 characters per token for text the model reads. Say it is an estimate.
- **Per period:** tokens per run times runs per period. A small saving on a job that runs every 10 minutes beats a large one on a skill run once a month. Rank by this. Run frequency unknown: rank by saving per run and say so.
- **Weight by price:** a cache read costs a fraction of fresh input, and output costs more than input. Compare cuts in the same unit: dollars from the current price list, or tokens by type. Never add cache reads to fresh input as if they cost the same.

## 3. What counts

1. **Context the task does not use:** files, skills, or docs read in full where a grep or one section would do; `@` imports and linked skills the task never needs; rationale and history in the skill text. All of it is paid on every turn.
2. **Skill text that loads every time:** every installed skill's `description` loads in every session, used or not. Run `python3 <scripts>/descriptions.py <skill dirs>` to rank them and see the total. Rules copied between a skill and the skill it layers on are paid twice.
3. **Model work a script can do:** fetching (diffs, comments, logs, API calls), filtering, counting, parsing, formatting, and gates such as "is today a run day." Code decides; the model judges. Fetch before the session starts and hand over only what the task reads.
4. **Model calls for mechanical steps:** a model call that splits, routes, or classifies what code can, or a large model sending a fixed message.
5. **One session for many items:** a loop over PRs, files, or tickets inside one session carries every earlier item into every later turn. One session per item.
6. **Repeated content in later rounds:** a later run that rereads what it already handled (the full diff instead of the diff since the last reviewed commit, the same comment bodies).
7. **Transcript handoffs:** a step that passes a transcript or full output to the next step where its final message or a structured result would do.
8. **Tool surface:** a headless run with no `--tools` or allow list loads every built-in tool and every MCP server's tool schemas.
9. **Cache breakers:** per-run values (a date, an ID, a count) near the top of a prompt, ahead of the stable instructions, so the prompt cache misses. Stable text first, per-run data last.
10. **Unbounded work:** retry, poll, or fix loops with no maximum; no `--max-budget-usd` or turn limit on a run nobody watches.
11. **Output nobody reads:** restating the input, long prose where a status line works, a report the next step or the person never reads.
12. **The wrong model for the step:** a step that only fetches, sorts, or formats running on the largest model. Name the smaller model and the check that shows it holds up.

A fix that drops a check the skill needs is not a saving. Name what the skill must still do after the fix.

## 4. Procedure

Read the set. For each item in section 3, find the instance, then measure or estimate it. With a run record, find the turns that cost most and trace each to its cause.

Falsify each finding before raising it. Name the check that would prove it wrong, and run it: the model actually reads the context, the loop actually runs in one session, the tool actually loads. If no such check exists, it is a question. If a finding fails its check, drop it. Never pad the report.

## 5. Prove a cut

A saving counts once a before-and-after run shows it. Give the user these steps; run them only when asked, since each run costs money:

1. Pick one fixed input. Run the skill on it three times before the fix and three times after: `claude -p "<prompt>" --output-format json > <before|after>-<n>.json`.
2. `python3 <scripts>/compare.py --before before-*.json --after after-*.json`. It prints the median of cost, turns, and each token type for both sides, the change, and whether the change is larger than the spread between runs on the same side.
3. A change inside the spread is noise. Say so and do not claim the saving. Add runs, or measure a step closer to the cut.
4. Check the output still does what the skill must do. A cheaper run that skips a check is a regression.

## 6. Output

One-line verdict: `N findings, about X tokens per run, Y per <period>` (say which are estimates), or `Nothing to cut`. Then, largest saving per period first:

- `file:line`, what costs tokens and why, the saving per run and per period and how it was measured or estimated, the smallest fix, and what the skill must still do after it.

Close with what was not measured, and the section 5 steps for the top finding.
