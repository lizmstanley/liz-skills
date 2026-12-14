---
name: describe-pr
description: Write or update a PR title and description where every claim is checked against the diff. Use to draft, fill in, or refresh a PR description, or to fix one that no longer matches the code.
metadata:
  version: "1.0.0"
---

# Describe a PR

A PR description is a set of claims about the diff. Each one is checked before it is written, and a stale one is fixed, not kept.

## 1. Scope

- A URL or number means that PR. "My open PRs" means `gh search prs --author @me --state open`. If they span several repos and the request names none, do the repo the request is about and list the rest as skipped.
- "Draft" or "suggest" means write the title and body to a local file and show it. Post nothing.
- A request to update a description authorizes editing the body and the title. Nothing else: no commit, push, comment, label, or reply.

## 2. Read before writing

- Fetch bodies in one call (`gh pr list --author @me --state open --json number,title,body,baseRefName,headRefName`) into a file and read it.
- Confirm the local branch matches the PR head (`gh pr view <n> --json headRefOid` against `git rev-parse HEAD`) before describing it. They differ: describe from `gh pr diff <n>`, not the local tree.
- Find the repo's PR template: `.github/pull_request_template.md`, `.github/PULL_REQUEST_TEMPLATE/`, `docs/pull_request_template.md`, or the root. Its sections win over section 6's.
- Read each linked issue (`gh issue view <n>`): its goal decides how section 5 links it.
- Every statement you write is a claim. Check it against the diff, the linked issue, or the repo. When the existing body says something the code contradicts, rewrite that statement to match the code and report the old and new text.

## 3. The title

- Conventional Commits: `<type>(<scope>): <description>`. Squash merge makes the title the commit subject on the default branch.
- The repo's rules win: its contributing guide, and its title check (for example the `types`, `scopes`, and `requireScope` inputs of `amannn/action-semantic-pull-request`). With neither, use the Conventional Commits types.
- Type from the diff, not the branch name. Description: lowercase, imperative, no trailing period, says what the PR does.
- `!` after the type or scope only for a breaking change the diff shows.
- A title that already follows the rules and matches the diff stays as is.

## 4. The lead-in

```
- **What:** <what the PR changes, in plain terms>
- **Why:** <the problem it solves>
- **How:** <the mechanism, at the level a reader needs to follow the rest>
```

- A large PR (25 or more files, or 1,000 or more changed lines) gets a fourth bullet with counts from `gh pr view <n> --json changedFiles,additions,deletions,files`, never estimates:

  ```
  - **Size:** <file count, and what forced the change across that many files>. <files by area with counts>
  ```

- Written for someone new to the project. Name a thing before using its jargon. No issue numbers or file paths unless the name is the point.

Placement:

- Directly above the first `## Summary` heading. With no Summary, after any line a stacking tool wrote at the top (for example `Stacked on #N`), otherwise at the top.
- If a lead-in exists, check each bullet against the current diff. All true: leave the PR alone and say so. Any stale: replace the whole lead-in in place.
- Everything else the author wrote stays byte for byte, including stack footers.

## 5. Linked issues

- `Closes #n` only when the diff meets the issue's whole goal. Merging closes the issue, so a partial fix must not.
- Meets part of it: `Part of #n`, and one line on what is left.
- An existing `Closes` the diff does not earn: change it to `Part of` and report it.

## 6. Writing the rest

When asked for a full description, or when a Summary or template section is empty:

- `## Summary`: what changed, grouped by area, with the reason where it is not obvious.
- `## Breaking changes`: only with a `!` title. What breaks, who is affected, and what they must do.
- Fill only empty template sections. Delete sections that do not apply.
- A section that applies but needs data you cannot get keeps its heading and says what is missing.
- `## Not verified`: each claim not checked, and what would settle it.
- `## Open findings`: each review finding left open, with severity and file.
- Describe only what the PR does. No "not in this PR" section.

## 7. Post and verify

- Build each body in a local file. For several PRs, generate them with a script and `diff` one of each placement shape against the original before posting.
- Post with `gh pr edit <n> --body-file <file>`, adding `--title "<title>"` when the title changes.
- Re-fetch and confirm the title, that the lead-in is present, and that only the stale author statements changed.

## 8. Report

PRs updated and skipped with reasons; titles changed, old and new; stale bullets replaced and what they said; issue links changed; size counts used; sections filled and deleted; stale author statements rewritten, old and new text, with the `file:line` that contradicted them.
