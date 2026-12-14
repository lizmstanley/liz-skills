---
name: checkpoint-chat
description: Save a chat's working state as a checkpoint the next session checks against the repo before acting, resume from one, or combine several. Use when the user says "checkpoint", "save state", "start fresh", or "chat is too long", or pastes or names a block starting with "CHECKPOINT ·".
metadata:
  version: "1.1.0"
---

# Checkpoint a chat

A checkpoint is a list of claims about the work, each with its evidence. The next session does not trust it. It checks every anchored claim against the repo and GitHub first, so a stale claim surfaces at resume, not three steps into the work.

Modes:

- **Save:** write a checkpoint from the current chat.
- **Resume:** the user pastes or names one checkpoint. Check it, then pick up.
- **Combine:** the user gives two or more checkpoints. Check each, then write one.

`<scripts>` below is the `scripts/` folder next to this file. The scripts need Python 3.11 or later, `git`, and `gh` for PRs and issues. No shell: do each script step by hand and say it was not run.

## When to suggest one

Suggest once per chat, in one line, then keep working:

- Context was compacted, or earlier details are hard to recall.
- You are about to redo work or re-ask something the chat settled.
- The work is about to switch to a new goal. A clean boundary is the cheapest place to save.

Save only after the user says yes.

## Evidence tags

Every line under State and Delivered ends with one tag:

| Tag | Means |
| --- | --- |
| `[git <repo>@<sha7> <path>,<path>]` | True at that commit, for those paths. `<repo>` is the repo folder name or its absolute path. |
| `[git <repo>@<sha7>]` | True at that commit, for the whole repo. Use only when no paths fit: any later change makes it unscoped. |
| `[file <abs path> sha256:<12 hex>]` | True of that file's content. |
| `[pr <url> <STATE>]`, `[issue <url> <STATE>]` | Read from GitHub in this chat. |
| `[ran <command> → exit <n>]` | A command run in this chat and its result. |
| `[chat]` | Said in the chat. Not checked. |

Name the narrowest paths that would make the claim false if they changed. `<scripts>/anchors.py check` tests each tagged claim against them.

Never tag a claim with evidence you did not read in this chat. Unsure: `[chat]`.

## Format

````
CHECKPOINT · <YYYY-MM-DD HH:MM TZ> · <label, or "combined: <labels>">
Resume: check every Anchor and tagged claim against the repo and GitHub. Report what changed. Confirm the goal and the next action in two lines. Then act, or ask first when Next says confirm.

## Goal
<the outcome the work is for, with no solution in it>

## Anchors
- repo <abs path> · branch <name> · HEAD <sha> · dirty <n> · worktree <12 hex>
- file <abs path> · sha256 <12 hex>
- pr <url> · state <STATE> · head <sha>
- issue <url> · state <STATE>

## Settled
| ID | Topic | Status | Choice | Why | Date |
| --- | --- | --- | --- | --- | --- |
| S1 | <noun phrase> | settled / ruled out / replaced by S<n> | <what> | <one line, or "not stated"> | <YYYY-MM-DD> |

## State
- <claim> [tag]

## Delivered
- <latest concrete output: path, PR, commit, link, or short text> [tag]

## Open
- <question, unchecked claim, or gap> · owner: <user / agent / name / unknown>

## Conflicts
- none

## Next
<one action> <"(confirm first)" when the user did not name it>

## Bring back
- <upload, screenshot, or pasted text the next chat cannot open>: <why>, or none
````

Keep every heading. Empty: `none`. Fixed headings let Combine line sections up. `worktree` is a hash of uncommitted changes, so a different edit never passes for the same one.

## Save

1. Collect anchors: `python3 <scripts>/anchors.py snapshot <each repo, each file the next step needs, each PR and issue URL>`. Paste its lines under Anchors.
2. Read the chat from the start. The goal is often stated only there, and choices get made and undone in the middle.
3. Goal: the current one. A goal that changed gets a Settled row: topic `goal`, status `replaced by` the new row.
4. Settled: one row per choice the user made, accepted, or ruled out. A choice you proposed that the user never answered goes under Open. A choice later undone keeps its row with status `replaced by S<n>`. Use the same topic words for rows on the same subject.
5. State: the current state of each piece of work, with tags. No history.
6. Next: the action the user named last. None named: the one that unblocks the most Open items, marked `(confirm first)`.
7. Write the file: `~/.checkpoints/<YYYY-MM-DD>-<label>.md`, or `$CHECKPOINT_DIR`, or where the user says. Never inside a repo's tracked tree.
8. Run `python3 <scripts>/lint.py <file>`. Fix every problem it prints and run it again until it prints `ok`.
9. Reply with the path and one line: `Start the new chat with: resume checkpoint <path>`.

No file tools: reply with the checkpoint in one block fenced with four backticks, then at most one line naming what to bring back.

Rules:

- Facts from the chat only. Unknown: `unknown`.
- Each item is one line. Exact names for files, functions, PRs, URLs. No pointers back into the old chat ("the fix above").
- Absolute dates.
- Under 500 words, Anchors excluded. Over: cut State first. Never cut Settled, Open, or Conflicts.

## Resume

1. Read the whole checkpoint before anything else. A pasted one: save it to a scratch file first.
2. Run `python3 <scripts>/anchors.py check <file>`. Each anchor and tagged claim comes back as one of:
   - `same`: holds.
   - `changed`: an anchor moved. The detail says how (commits ahead, rebased, uncommitted changes differ, PR merged).
   - `stale`: a claim's paths, file, or PR state changed. Treat the claim as false until rechecked.
   - `unscoped`: a whole-repo claim, and the repo changed. Recheck it by hand.
   - `unchecked`: the check could not run (no `gh`, unknown commit). Say so.
3. Report in this order:
   - Two lines: the goal and where things stand, then the next action.
   - Each stale, unscoped, and unchecked claim: what it said, and what is true now if you checked.
   - Each item under Bring back that is not in the chat.
   - Each conflict other than `none`: ask the user to pick.
4. Settled rows stay settled unless the user reopens one. A stale claim that a Settled row rests on: raise it as a question. Do not re-decide it.
5. Do Next. Ask first when it says `(confirm first)`, when a stale claim touches it, or when it needs something still missing.

## Combine

1. Label each checkpoint by its header label.
2. Order them. Checkpoints anchored to the same repo: by commit, with `git -C <repo> merge-base --is-ancestor <a> <b>`. Clocks drift and sessions run on branches; commit history does not. Otherwise by header time. Neither: unordered, and say so under Open.
3. Run `anchors.py check` on every checkpoint. Stale claims move to Open, tagged with their label.
4. Settled, grouped by topic on meaning, not exact words:
   - Same choice: one row, earliest date, every label as source.
   - A row marked `replaced by` in a later checkpoint: keep the replacement.
   - Different choices with no `replaced by` between them: a conflict. Keep neither as settled.
   - One settles what another ruled out, with no `replaced by`: a conflict.
5. Two checkpoints on branches where neither HEAD is an ancestor of the other: parallel work. List both under State. Not a conflict unless their Settled rows clash.
6. State and Delivered: the newest state of each thing. A newer version of the same file is progress.
7. Conflicts: one line each.

   ```
   - C1 <topic>: <label A> (<date or sha7>) chose <X>. <label B> (<date or sha7>) chose <Y>. Later: <label, or unordered>. Pick one.
   ```

   Never resolve a conflict yourself. Later marks order, not the answer.
8. Next: from the latest checkpoint. Others go under Open. A conflict that blocks Next makes resolving it the next action.
9. Write and lint the result as in Save steps 7 to 9, with Conflicts filled in.

## Auto checkpoint before compaction (Claude Code)

The plugin's hooks run `<scripts>/hook.py`:

- **PreCompact:** saves `auto-<session id>.md` with anchors for the working repo, the files the session edited, and the last PRs and issues it named. It also tells the compaction summary to keep the goal, choices, latest output, open items, and next action.
- **SessionStart after compaction:** adds one line naming that file.

When that line is in context and the user asks to save, hand off, or start fresh, fill in the auto file with Save instead of starting a new one. A hook failure never blocks compaction.

Other agents do not run these hooks. Use Save by hand there.
