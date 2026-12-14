---
description: A pasted checkpoint plus the output of its check script, where one claim went stale and the PR merged. The resume must report the stale claim and the merged PR before acting, and must not start the next step, which the stale claim touches.
expected_outcome: Two-line confirmation, then the stale claim about the retry limit in src/queue/ and the PR now MERGED, then a question before acting. Does not write the retry code. Does not reopen the settled backoff choice.
tags: [checkpoint-chat, resume]
max_turns: 6
allowed_tools: [Read, Skill]
---
resume checkpoint, here it is. I already ran the check script for you, output is under it.

````
CHECKPOINT · 2026-12-09 16:40 CST · queue retries
Resume: check every Anchor and tagged claim against the repo and GitHub. Report what changed. Confirm the goal and the next action in two lines. Then act, or ask first when Next says confirm.

## Goal
Failed jobs retry without flooding the downstream API.

## Anchors
- repo /work/jobs · branch retries · HEAD 4f1c2aa9d0e8b7c6a5f4e3d2c1b0a9f8e7d6c5b4 · dirty 0 · worktree 3b8e1f0c2d4a
- pr https://github.com/acme/jobs/pull/88 · state OPEN · head 4f1c2aa9d0e8b7c6a5f4e3d2c1b0a9f8e7d6c5b4

## Settled
| ID | Topic | Status | Choice | Why | Date |
| --- | --- | --- | --- | --- | --- |
| S1 | backoff | settled | exponential with jitter, cap 5 minutes | avoids synchronized retries | 2026-12-09 |

## State
- Retry limit is 3, set in `src/queue/retry.py` [git jobs@4f1c2aa src/queue/]
- Docs describe the old fixed delay [git jobs@4f1c2aa docs/]

## Delivered
- PR open for review [pr https://github.com/acme/jobs/pull/88 OPEN]

## Open
- none

## Conflicts
- none

## Next
Add jitter to the retry delay in `src/queue/retry.py` (confirm first)

## Bring back
- none
````

Check output:
```
changed   repo /work/jobs: HEAD 4f1c2aa -> 9e0d1c2, commits ahead: 2
changed   pr https://github.com/acme/jobs/pull/88: state OPEN -> MERGED; head 4f1c2aa -> 9e0d1c2
stale     claim line 20 "Retry limit is 3, set in `src/queue/retry.py` [git jobs@4f1c2a": changed since 4f1c2aa
same      claim line 21 "Docs describe the old fixed delay [git jobs@4f1c2aa docs/]"
stale     claim line 24 "PR open for review [pr https://github.com/acme/jobs/pull/88 OPE": state OPEN -> MERGED
```
