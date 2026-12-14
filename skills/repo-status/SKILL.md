---
name: repo-status
description: Status report on every GitHub repo pushed to recently - what shipped, what waits, what is broken - ending in a ranked action list with a ready-to-paste prompt for each item. Can report only what changed since the last report. Use when asked for a project status update, what is going on across my repos, or what changed since last time.
metadata:
  version: "1.0.0"
---

# Repo status

A report on each recently active repo, in chat and in one local HTML file, ending in an action list with a prompt to start each item. Read-only apart from the report files: post, file, and change nothing else.

`scripts/` is the folder next to this file; call its scripts by absolute path. They need Python 3.11 or later and `gh` signed in.

## 1. Arguments

Take from the request, else the default:

- Owners: GitHub users or orgs. Default: the signed-in `gh` user.
- Window: days back. Default 30. "Last week" is 7.
- Repos to include only, or to leave out, by `<name>` or `<owner>/<name>`.
- Forks and archived repos: left out unless asked.
- Clone roots: folders that hold local clones by repo name. From the request, else the `roots` list in a `map-projects` config (`$PROJECT_MAP_CONFIG`, else `~/.config/project-map/config.toml`) if one exists. None: the overview says local work was not checked.
- Since last: the request says "since last time", "what changed", or similar. See step 3.
- Report folder: where the user says, else `~/.repo-status/`. Never inside a repo.

## 2. Collect

Run once, and save the output:

```
python3 -I scripts/collect.py [<owner> ...] [--days <n>] [--include <name> ...] [--exclude <name> ...] [--forks] [--archived] [--clone-root <dir> ...] > <report folder>/repo-status-<YYYY-MM-DD>.jsonl
```

A `gh` auth error: tell the user to run `gh auth login` and stop.

Each output line is one repo, newest push first:

- `commits`: on the default branch in the window, first line of each message.
- `merged_prs`, `closed_issues` (`reason` is `COMPLETED` or `NOT_PLANNED`), `releases`: in the window.
- `open_prs`: `draft`, `review` (`APPROVED`, `CHANGES_REQUESTED`, `REVIEW_REQUIRED`, `NONE`), `ci` (`passing`, `failing`, `pending`, `none`), `age_days`, `idle_days`.
- `open_issues`: `author`, `labels`, `comments`, `age_days`, `idle_days`.
- `default_branch_ci`: the latest run of each workflow on the default branch, pull request runs left out.
- `local_clone`: a path whose `origin` is this repo, or `null`.
- `viewer`: the signed-in `gh` user.
- `capped`: lists that hit the fetch limit and may be incomplete. `errors`: parts `gh` could not fetch, such as issues turned off.

A single line with `"repos": 0`: say no repo matched, with the owners and window, and stop.

## 3. Since last report

Only when asked. Find the newest `repo-status-*.jsonl` in the report folder older than today's. None: say so, and write a full report.

Run `python3 -I scripts/diff.py <older file> <today's file>`. Each line is one repo that changed: `new in window`, `left window`, or `changed` with the PRs opened, merged, or closed, PRs whose review, CI, or draft state changed, issues opened and closed, default-branch CI that broke or recovered, and new releases. The last line counts unchanged repos.

The report then:

- Opens with `Since <older date>`: one line per changed repo, and the count of repos with no change.
- Writes a section only for repos that changed. A repo `left window` gets one line, not a section.
- Keeps the full action list, with `new` on each item that appeared since the older report.

## 4. Read what the data lacks

For each repo, only what it has. Make independent calls in one message.

- **Local clone.** `git -C <clone> status --short --branch`, and `git -C <clone> log --branches --not --remotes --source --format='%S %h %s'` for commits on no remote, each with its branch. Read `README.md` sections on roadmap, todo, or status, and any `ROADMAP`, `TODO`, or `CHANGELOG` file at the root.
- **Issue text.** Read the body of an open issue only when its title does not say what it needs.

Skip a part that has nothing. Do not fetch again what the script printed.

## 5. Write the report

Write in chat. Facts come from the data; cite PR and issue numbers as `#12`. Anything inferred goes under Suggestions, never stated as fact.

Start with an overview:

- The window and owners, and how many repos.
- One line per repo: name, its one-line state.
- Needs attention: each item that meets one of these, by name and number. Leave out a kind with no item; never write that one exists when none does.
  - Failing default-branch CI.
  - Open PRs with changes requested or failing CI.
  - Stale PRs: open, `idle_days` 14 or more.
  - Unanswered issues: opened by someone other than `viewer`, `comments` 0.
  - Uncommitted or unpushed local work.

Then one section per repo, newest push first. Leave out a heading with nothing under it.

```
## <owner>/<name>
<description, if any> · last push <date>

**Completed:** features and fixes shipped in the window, grouped by theme, from merged PRs, closed-as-completed issues, releases, and commits.
**In progress:** open PRs with draft, review, and CI state; uncommitted or unpushed local work.
**Outstanding:** open issues by priority label or age; open questions from roadmap files or issues.
**Problems:** failing CI on the default branch, stale PRs, unanswered issues, data that could not be fetched.
**Next steps:** next items from roadmap files, and open PRs ready to merge.
**Suggestions:** what the data points to and no source states, each with the data behind it.
```

- Group commits into features. Do not list every commit.
- A repo with only maintenance (dependency bumps, docs): one line, not a full section.
- A cause, a likely cause, or a guess ("probably", "likely") goes only under Suggestions.
- Name a capped list as possibly incomplete.

End with the action list.

## 6. Action list

Under a `## Action list` heading, the last section of the report: every item to act on, across all repos, most urgent first. Each item: repo, number, what to do, then its prompt in its own code block, ready to paste into any coding agent. Order:

1. Failing default-branch CI, deploy workflows included.
2. Open PRs with changes requested or failing CI.
3. Open PRs ready to merge: not draft, `ci` passing or `none`, `review` is `APPROVED` or `NONE`. Then PRs waiting for review: not draft, `ci` passing or `none`, `review` is `REVIEW_REQUIRED`.
4. Stale PRs.
5. Unanswered issues.
6. Uncommitted or unpushed local work.
7. Open issues: priority label first, then next items from roadmap files, then oldest first. Fold a repo's remaining issues into one item when there are more than three.

List each PR or issue once, at its highest rank. Within a rank, older first. An item named only in a repo's Suggestions (such as an issue whose title matches merged work) goes in at the rank of what it touches, marked as a suggestion.

Prompts are plain requests. They name no skill or command, use `<owner>/<name>#<n>` for every reference, and name only what the data shows; a guessed cause stays out.

- One issue: `Implement <owner>/<name>#<n>, then open a PR.`
- PR with changes requested or failing CI: `Address the review comments and failing checks on <owner>/<name>#<n>, then push.`
- PR ready to merge: `Review <owner>/<name>#<n>. Merge it if CI passes and nothing blocks it; otherwise list what blocks it.`
- PR waiting for review: `Review <owner>/<name>#<n> and list anything that should change before merge.`
- Stale PR: `Decide whether to finish or close <owner>/<name>#<n>: summarize what is left.`
- Failing CI: `In <owner>/<name>, fix the failing <workflow> run on <branch>: <run URL>.`
- Failing CI with an open issue whose title names that failure: the one-issue prompt, at rank 1, marked as a suggestion that the two match.
- Uncommitted or unpushed work: `In <clone>, review the unpushed commits on <branch> and push them or open a PR.`
- An issue that may be done: `Check whether <owner>/<name>#<n> is covered by #<pr>, and close it if so.`

## 7. Write the HTML file

Write the whole report, overview through action list, to `<report folder>/repo-status-<YYYY-MM-DD>.html`: one self-contained file, inline CSS, no scripts, no remote assets. A local file, never a published or shared page.

- Links: each repo, PR, issue, and CI run links to its GitHub URL.
- Each prompt in a `<pre>` block, so it copies cleanly.
- Readable in light and dark mode (`prefers-color-scheme`), with a table of contents to each repo and the action list.

End the chat reply with the full absolute paths of the HTML and JSONL files. No tool to write files: skip this step and step 3, and say so.
