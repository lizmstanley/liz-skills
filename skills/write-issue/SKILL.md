---
name: write-issue
description: Write and file one GitHub issue whose goal names no solution, whose facts are checked against the code, and whose design is the simplest that meets the goal. Use to draft, write, or file an issue or bug report.
metadata:
  version: "1.0.0"
---

# Write an issue

An issue sets the goal. Its design is a starting idea that whoever builds it checks against the goal. A goal that names a mechanism locks in a design before anyone has read the code.

## GitHub commands

- **Read.** `gh issue view <n> --repo <owner/repo> --comments`. Follow linked issues and documents.
- **Search.** `gh issue list --repo <owner/repo> --state all --search "<terms>" --limit 20`.
- **Create.** `gh issue create --repo <owner/repo> --title "<t>" --body-file <file>`.
- **Update.** `gh issue edit <n> --repo <owner/repo> --body-file <file>`.
- **Order.** A blocked issue starts after its blockers ship. Use sub-issues and "blocked by" links.
- Never set assignees, labels, milestones, or project fields unless the user asks.

## 1. Gather

- Input is free text, a finding, a review comment, or a source issue this one follows from. Read a source issue in full.
- Read the code the issue touches. Every fact in the issue is checked against it: names, current behavior, callers, versions.
- Search for duplicates with two or three different key terms. A match: show it, and ask whether to comment there instead. Do not file a duplicate.
- Find the repo's issue templates in `.github/ISSUE_TEMPLATE/`. A Markdown template: use its headings. A form (`.yml`): fill every field marked `required`. Section 4's parts go under the template's closest headings.
- Grep before asking. Ask only what the code cannot settle: priority, scope, risk appetite, anything outward-facing. Ask all of it in one round.

## 2. Goal and Outcome

**Goal:** one or two sentences. What must be true when this is done, and why it matters.

- Name no file, setting, library, or mechanism. A different design must be able to meet the goal unchanged.
- Plain everyday words. Name a thing before you use its project term.

**Outcome:** one paragraph that describes the end state.

- Prose, not a checklist. No `- [ ]` items.
- Observable: someone can look and tell whether it is true.
- Leave open decisions open.

Both: one idea per sentence, active voice, one word for one thing.

## 3. Check the design

Do this before writing any design into the issue.

1. State the goal in one sentence.
2. List the options. Include the one the request names, the smallest change that could work, and each of these that applies:
   - a mechanism the repo already has;
   - a built-in feature of the language, framework, database, or platform at the version in use;
   - a service the system already runs.
3. Check versions before naming a feature. Read the manifest, lockfile, or engine version. Confirm the feature exists there and is not deprecated, in that version's docs.
4. Pick the option with the fewest new parts: settings, code paths, services, and steps someone must remember. Prefer the current supported built-in to a hand-rolled helper or a deprecated API.
5. Give each piece of scope a reason the goal supplies. Drop pieces with no reason. "The request asked for it" is not a reason; raise it as an open question.
6. One issue, one shippable change. A schema change and the code that uses it are two issues. Propose the split.

If no option is clearly simplest, leave the design open and say what decides it.

## 4. Write

Title: the end state, or the defect as a sentence.

```
## Goal
## Outcome
## Context        (files, symbols, evidence: a log, a measurement, a link)
## Design idea    (chosen option and why; each rejected option, one line with the reason)
## Constraints    (only what the user stated or the code enforces)
## Open questions (each with who answers it and what each answer changes)
## Depends on
```

A bug adds, after Outcome:

```
## Reproduce      (numbered steps from a clean start; the version or commit)
## Expected       (what should happen, and the source that says so)
## Actual         (what happens; the error text, trimmed to the lines that matter)
```

Steps you could not run yourself: say so under Reproduce.

- Omit empty sections, except Goal and Outcome.
- Files and symbols, never line numbers.
- No invented requirements. A rule the user did not state and the code does not enforce goes under Open questions.
- No history narration. State the current state and the target state.
- No rationale essay. Context gives the facts that matter.
- Projects and teams by plain name, not internal IDs.

## 5. Deliver

- Asked to write or draft: write a local markdown file and show it. Create nothing.
- Asked to create or file: create it, one call per issue.
- A follow-up to a source issue: same repo as the source. Link the source.

## 6. Review loop

After step 5, review the issue in a fresh subagent. Up to 3 rounds.

1. Pass only the issue URL or file path, the repo path, and the original input. Not your reasoning or the design check. A reviewer handed your reasoning tends to agree with it.
2. The subagent reads the issue and the code it touches, then answers: is this the simplest issue that meets the goal? It runs sections 2 to 4 again against the issue as written, and checks each fact against the code.
3. The subagent fixes obvious gaps in place: a wrong fact, a missing caller, scope with no reason in the goal, a simpler option the design check missed, a rule section 4 forbids.
4. It returns the fixes it made and the decisions only the user can make, each with the options and what each changes.
5. Ask the user every decision in one round. Apply the answers.
6. Run another round when the last one changed the issue. Stop when a round changes nothing.

No subagent tool: run the review inline from the issue text and the code only, and say so.

## Output

- Issue URL, or the local file path.
- The goal in one sentence.
- Duplicates found, and what the user chose.
- Design check: the chosen option; each rejected option with the reason.
- Dropped scope, with the reason.
- Open questions.
- Review loop, per round: fixes made, decisions asked and the answers.
- Not verified: each fact in the issue not checked against code or docs.
