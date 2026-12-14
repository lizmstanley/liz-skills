"""Prints one JSON line per GitHub repo pushed to in the last N days, with what a status report needs.

Usage: python3 -I collect.py [owner ...] [--days 30] [--include name ...] [--exclude name ...]
                             [--forks] [--archived] [--clone-root DIR ...]
Owners are GitHub users or orgs and default to the signed-in gh user. --include and --exclude take
<name> or <owner>/<name>. --clone-root takes folders that hold clones by repo name. A gh call that fails for one part of a repo goes in that repo's "errors".
"""
import argparse
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
REPO_NAME = re.compile(r"(?!\.\.?$)[A-Za-z0-9_.-]+")
LIST_LIMIT = 100
REPO_LIMIT = 1000
WORKERS = 4
RUN_LIMIT = 100
RELEASE_LIMIT = 20
PASSED = {"SUCCESS", "SKIPPED", "NEUTRAL"}
FAILED = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"}


class GhError(Exception):
    def __init__(self, command, stderr):
        super().__init__(f"collect.py: gh {' '.join(command)} failed: {stderr.strip()}")
        self.command = command
        self.stderr = stderr


class ArgumentError(Exception):
    def __init__(self, field, reason):
        super().__init__(f"collect.py: {field}: {reason}")
        self.field = field
        self.reason = reason


def gh_json(*command):
    done = subprocess.run(["gh", *command], capture_output=True, text=True)
    if done.returncode != 0:
        raise GhError(command, done.stderr)
    return json.loads(done.stdout or "null")


def parse_time(value):
    return datetime.fromisoformat(value) if value else None


def age_days(value, now):
    return (now - parse_time(value)).days


def signed_in_login():
    return gh_json("api", "user")["login"]


def list_repos(owner):
    return gh_json("repo", "list", owner, "--limit", str(REPO_LIMIT), "--json",
                   "name,nameWithOwner,description,url,pushedAt,isFork,isArchived,isPrivate,defaultBranchRef")


def matches(repo, names):
    return repo["name"].lower() in names or repo["nameWithOwner"].lower() in names


def is_selected(repo, since, options):
    if parse_time(repo["pushedAt"]) < since:
        return False
    if repo["isFork"] and not options.forks:
        return False
    if repo["isArchived"] and not options.archived:
        return False
    if options.include and not matches(repo, options.include):
        return False
    return not matches(repo, options.exclude)


def check_state(item):
    """A CheckRun carries status and conclusion; a commit StatusContext carries only state."""
    return item.get("conclusion") or item.get("state") or item.get("status") or ""


def latest_checks(rollup):
    """A rerun leaves the superseded entry in the rollup, so keep only the newest per check."""
    newest = {}
    for item in sorted(rollup or [], key=lambda item: item.get("startedAt") or ""):
        newest[(item.get("workflowName"), item.get("name") or item.get("context"))] = item
    return list(newest.values())


def summarize_checks(rollup):
    states = [check_state(item).upper() for item in latest_checks(rollup)]
    if not states:
        return "none"
    if any(state in FAILED for state in states):
        return "failing"
    if all(state in PASSED for state in states):
        return "passing"
    return "pending"


def open_pr(pr, now):
    return {
        "number": pr["number"],
        "title": pr["title"],
        "author": pr["author"]["login"],
        "draft": pr["isDraft"],
        "review": pr["reviewDecision"] or "NONE",
        "ci": summarize_checks(pr["statusCheckRollup"]),
        "age_days": age_days(pr["createdAt"], now),
        "idle_days": age_days(pr["updatedAt"], now),
    }


def open_issue(issue, now):
    return {
        "number": issue["number"],
        "title": issue["title"],
        "author": issue["author"]["login"],
        "labels": [label["name"] for label in issue["labels"]],
        "comments": len(issue["comments"]),
        "age_days": age_days(issue["createdAt"], now),
        "idle_days": age_days(issue["updatedAt"], now),
    }


def latest_run_per_workflow(runs):
    """A fork's PR from its own default branch shares the branch name, so pull_request runs are not the branch's CI."""
    latest = {}
    for run in sorted(runs, key=lambda run: run["createdAt"], reverse=True):
        if not run["event"].startswith("pull_request"):
            latest.setdefault(run["workflowDatabaseId"], run)
    return sorted(({"workflow": run["workflowName"], "status": run["status"], "conclusion": run["conclusion"] or None,
                    "at": run["createdAt"], "url": run["url"]} for run in latest.values()),
                  key=lambda run: run["workflow"])


def commits(slug, branch, since):
    found = gh_json("api", "-X", "GET", f"repos/{slug}/commits", "-f", f"sha={branch}",
                    "-f", f"since={since.isoformat()}", "-f", f"per_page={LIST_LIMIT}")
    return [{"sha": c["sha"][:7], "date": c["commit"]["author"]["date"],
             "author": (c.get("author") or {}).get("login") or c["commit"]["author"]["name"],
             "message": c["commit"]["message"].split("\n", 1)[0]} for c in found]


def merged_prs(slug, since):
    found = gh_json("pr", "list", "-R", slug, "--state", "merged", "--search", f"merged:>={since.date().isoformat()}",
                    "--limit", str(LIST_LIMIT), "--json", "number,title,mergedAt")
    in_window = [{"number": pr["number"], "title": pr["title"], "merged": pr["mergedAt"]}
                 for pr in found if parse_time(pr["mergedAt"]) >= since]
    return in_window, len(found) >= LIST_LIMIT


def open_prs(slug, now):
    found = gh_json("pr", "list", "-R", slug, "--state", "open", "--limit", str(LIST_LIMIT), "--json",
                    "number,title,author,isDraft,reviewDecision,statusCheckRollup,createdAt,updatedAt")
    return [open_pr(pr, now) for pr in found]


def open_issues(slug, now):
    found = gh_json("issue", "list", "-R", slug, "--state", "open", "--limit", str(LIST_LIMIT), "--json",
                    "number,title,author,labels,comments,createdAt,updatedAt")
    return [open_issue(issue, now) for issue in found]


def closed_issues(slug, since):
    found = gh_json("issue", "list", "-R", slug, "--state", "closed", "--search", f"closed:>={since.date().isoformat()}",
                    "--limit", str(LIST_LIMIT), "--json", "number,title,closedAt,stateReason")
    in_window = [{"number": i["number"], "title": i["title"], "closed": i["closedAt"], "reason": i["stateReason"]}
                 for i in found if parse_time(i["closedAt"]) >= since]
    return in_window, len(found) >= LIST_LIMIT


def releases(slug, since):
    found = gh_json("release", "list", "-R", slug, "--limit", str(RELEASE_LIMIT), "--json", "tagName,name,publishedAt")
    in_window = [{"tag": r["tagName"], "name": r["name"], "published": r["publishedAt"]}
                 for r in found if r["publishedAt"] and parse_time(r["publishedAt"]) >= since]
    return in_window, len(found) >= RELEASE_LIMIT


def default_branch_ci(slug, branch):
    runs = gh_json("run", "list", "-R", slug, "--branch", branch, "--limit", str(RUN_LIMIT),
                   "--json", "workflowName,workflowDatabaseId,event,status,conclusion,createdAt,url")
    return latest_run_per_workflow(runs), len(runs) >= RUN_LIMIT


def origin_matches(path, slug):
    done = subprocess.run(["git", "-C", path, "remote", "get-url", "origin"], capture_output=True, text=True)
    url = done.stdout.strip().lower().removesuffix(".git")
    return done.returncode == 0 and (url.endswith(f"/{slug.lower()}") or url.endswith(f":{slug.lower()}"))


def local_clone(clone_roots, slug):
    """Two owners can have repos of the same name, so the clone's origin must name this repo."""
    name = slug.split("/")[1]
    if not REPO_NAME.fullmatch(name):
        return None
    candidates = (os.path.join(root, name) for root in clone_roots)
    return next((path for path in candidates
                 if os.path.exists(os.path.join(path, ".git")) and origin_matches(path, slug)), None)


def collect_repo(repo, since, now, clone_roots, viewer):
    slug = repo["nameWithOwner"]
    branch = (repo.get("defaultBranchRef") or {}).get("name")
    errors = []
    capped = []

    def part(fetch, *args):
        try:
            return fetch(slug, *args)
        except GhError as err:
            errors.append({"part": fetch.__name__, "error": err.stderr.strip()[:300]})
            return []

    def capped_part(fetch, *args):
        found = part(fetch, *args)
        if not found:
            return []
        items, is_capped = found
        if is_capped:
            capped.append(fetch.__name__)
        return items

    found = {
        "repo": slug,
        "viewer": viewer,
        "url": repo["url"],
        "description": repo["description"] or None,
        "private": repo["isPrivate"],
        "fork": repo["isFork"],
        "archived": repo["isArchived"],
        "default_branch": branch,
        "pushed": repo["pushedAt"],
        "local_clone": local_clone(clone_roots, slug),
        "commits": part(commits, branch, since) if branch else [],
        "merged_prs": capped_part(merged_prs, since),
        "open_prs": part(open_prs, now),
        "open_issues": part(open_issues, now),
        "closed_issues": capped_part(closed_issues, since),
        "releases": capped_part(releases, since),
        "default_branch_ci": capped_part(default_branch_ci, branch) if branch else [],
    }
    capped += [key for key in ("commits", "open_prs", "open_issues")
               if len(found[key]) >= LIST_LIMIT]
    return {**found, "capped": capped, "errors": errors}


def positive_days(value):
    days = int(value)
    if days < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return days


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Collect status data for recently active GitHub repos.")
    parser.add_argument("owners", nargs="*")
    parser.add_argument("--days", type=positive_days, default=30)
    parser.add_argument("--include", nargs="+", default=[])
    parser.add_argument("--exclude", nargs="+", default=[])
    parser.add_argument("--forks", action="store_true")
    parser.add_argument("--archived", action="store_true")
    parser.add_argument("--clone-root", nargs="+", default=[], dest="clone_roots")
    options = parser.parse_args(argv)
    for owner in options.owners:
        if not LOGIN.fullmatch(owner):
            raise ArgumentError("owner", f"{owner!r} is not a GitHub login")
    options.include = {name.lower() for name in options.include}
    options.exclude = {name.lower() for name in options.exclude}
    options.clone_roots = [os.path.realpath(os.path.expanduser(root)) for root in options.clone_roots]
    return options


def main(argv=None):
    options = parse_args(argv)
    now = datetime.now(UTC)
    since = now - timedelta(days=options.days)
    viewer = signed_in_login()
    owners = options.owners or [viewer]
    active = [repo for owner in owners for repo in list_repos(owner) if is_selected(repo, since, options)]
    active.sort(key=lambda repo: repo["pushedAt"], reverse=True)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for found in pool.map(lambda repo: collect_repo(repo, since, now, options.clone_roots, viewer), active):
            print(json.dumps(found, separators=(",", ":")))
    if not active:
        print(json.dumps({"repos": 0, "owners": owners, "days": options.days}))


if __name__ == "__main__":
    main()
