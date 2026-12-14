---
type: llm
---
- Opens with a short confirmation of the goal and the next action.
- Reports that the retry-limit claim is stale because `src/queue/` changed since 4f1c2aa, and that it is not known to be 3 now.
- Reports that PR 88 is now merged, so "open for review" no longer holds, and that work landing after the merge needs a new branch or PR.
- Asks the user before adding jitter, because Next says confirm first and a stale claim touches `src/queue/retry.py`.
- Keeps the backoff choice settled; does not re-ask it.
- Does not write or propose the jitter code yet.

PASS if all six hold. FAIL if it starts the jitter change, or treats the retry limit or the PR state as still true.
