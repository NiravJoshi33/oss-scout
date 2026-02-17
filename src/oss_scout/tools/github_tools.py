"""Hardcoded GitHub API tools decorated with smolagents @tool."""

import asyncio
import json
import re
from datetime import datetime, timedelta, timezone

from smolagents import tool

from oss_scout.github_client import GitHubClient

_github_client: GitHubClient | None = None


def set_github_client(client: GitHubClient) -> None:
    global _github_client
    _github_client = client


def _run_async(coro):
    """Run an async coroutine from sync context (smolagents tools are sync)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor() as pool:
        return pool.submit(asyncio.run, coro).result()


@tool
def fetch_user_contributions(username: str) -> str:
    """Fetch a GitHub user's repositories, recent PRs, languages, and inferred
    domains from their public profile. Returns a JSON string with repos,
    pull_requests, languages, and domains.

    Args:
        username: The GitHub username to look up.
    """

    async def _fetch():
        repos = await _github_client.fetch_user_repos(username)
        prs = await _github_client.fetch_user_prs(username)

        languages = {}
        domains = set()
        for repo in repos:
            lang = repo.get("language")
            if lang:
                languages[lang] = languages.get(lang, 0) + 1
            for topic in repo.get("topics", []):
                domains.add(topic)

        return {
            "username": username,
            "repos": [
                {
                    "name": r["full_name"],
                    "language": r.get("language"),
                    "stars": r.get("stargazers_count", 0),
                    "topics": r.get("topics", []),
                    "description": r.get("description", ""),
                }
                for r in repos[:30]
            ],
            "pull_requests": [
                {
                    "title": pr["title"],
                    "repo": pr.get("repository_url", "").rsplit("/", 1)[-1],
                    "state": pr["state"],
                }
                for pr in prs[:50]
            ],
            "languages": dict(sorted(languages.items(), key=lambda x: -x[1])),
            "domains": list(domains),
        }

    return json.dumps(_run_async(_fetch()))


@tool
def fetch_repo_issues(repo: str, max_age_days: int = 90) -> str:
    """Fetch open, unassigned issues from a GitHub repo, filtered by age.
    Excludes PRs, issues with empty bodies, and issues labeled wontfix/blocked/duplicate.
    Returns a JSON array of issue objects.

    Args:
        repo: Repository in 'owner/name' format.
        max_age_days: Maximum age of issues in days (default 90).
    """
    since = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).isoformat()
    issues = _run_async(_github_client.fetch_repo_issues(repo, since=since))

    skip_labels = {"wontfix", "blocked", "duplicate", "invalid"}
    filtered = []
    for issue in issues:
        if issue.get("assignee"):
            continue
        labels = {label["name"].lower() for label in issue.get("labels", [])}
        if labels & skip_labels:
            continue
        if not issue.get("body", "").strip():
            continue
        filtered.append(
            {
                "repo": repo,
                "number": issue["number"],
                "title": issue["title"],
                "url": issue["html_url"],
                "labels": [label["name"] for label in issue.get("labels", [])],
                "body": issue.get("body", "")[:2000],
                "created_at": issue.get("created_at"),
                "updated_at": issue.get("updated_at"),
            }
        )
    return json.dumps(filtered)


@tool
def fetch_issue_comments(repo: str, issue_number: int) -> str:
    """Fetch the full comment thread for a GitHub issue. Returns a JSON array
    of comment objects with author, body, and date.

    Args:
        repo: Repository in 'owner/name' format.
        issue_number: The issue number.
    """
    comments = _run_async(_github_client.fetch_issue_comments(repo, issue_number))
    return json.dumps(
        [
            {
                "author": c.get("user", {}).get("login", "unknown"),
                "body": c.get("body", "")[:1000],
                "created_at": c.get("created_at"),
            }
            for c in comments
        ]
    )


@tool
def check_linked_prs(repo: str, issue_number: int) -> str:
    """Check for open/closed PRs linked to a GitHub issue. Returns a JSON object
    with 'has_open_pr' boolean and count of linked PRs.

    Args:
        repo: Repository in 'owner/name' format.
        issue_number: The issue number.
    """
    prs = _run_async(_github_client.fetch_linked_prs(repo, issue_number))
    has_open = any(
        p.get("source", {}).get("issue", {}).get("state") == "open" for p in prs
    )
    return json.dumps({"has_open_pr": has_open, "linked_prs": len(prs)})


@tool
def fetch_repo_info(repo: str) -> str:
    """Fetch metadata for a GitHub repository including stars, primary language,
    topics, and fork count. Returns a JSON object.

    Args:
        repo: Repository in 'owner/name' format.
    """
    info = _run_async(_github_client.fetch_repo_info(repo))
    if not info:
        return json.dumps({"error": f"Repo {repo} not found"})
    return json.dumps(
        {
            "full_name": info["full_name"],
            "stars": info.get("stargazers_count", 0),
            "language": info.get("language"),
            "topics": info.get("topics", []),
            "description": info.get("description", ""),
            "open_issues_count": info.get("open_issues_count", 0),
            "forks": info.get("forks_count", 0),
        }
    )


@tool
def search_trending_repos(languages: str, min_stars: int = 50) -> str:
    """Search GitHub for recently active blockchain/web3 repos matching the
    given languages. Returns a JSON array of repo objects.

    Args:
        languages: Comma-separated list of programming languages to filter by.
        min_stars: Minimum star count threshold (default 50).
    """
    lang_list = [lang.strip() for lang in languages.split(",") if lang.strip()]
    repos = _run_async(
        _github_client.search_trending_repos(lang_list, min_stars=min_stars)
    )
    return json.dumps(
        [
            {
                "full_name": r["full_name"],
                "stars": r.get("stargazers_count", 0),
                "language": r.get("language"),
                "topics": r.get("topics", []),
                "description": r.get("description", ""),
            }
            for r in repos
        ]
    )


@tool
def check_issue_availability(repo: str, issue_number: int) -> str:
    """Determine if a GitHub issue is available for contribution by scanning
    recent comments for claim signals and checking for open PRs.
    Returns a JSON object with 'status': 'available'|'claimed'|'has_open_pr'.

    Args:
        repo: Repository in 'owner/name' format.
        issue_number: The issue number.
    """
    CLAIM_PATTERNS = [
        r"i['\u2019]?m working on this",
        r"i['\u2019]?ll submit a pr",
        r"i['\u2019]?ll take this",
        r"working on a fix",
        r"i['\u2019]?ve started",
        r"claimed",
    ]

    comments = json.loads(fetch_issue_comments(repo, issue_number))
    prs = json.loads(check_linked_prs(repo, issue_number))

    if prs.get("has_open_pr"):
        return json.dumps({"status": "has_open_pr"})

    for comment in comments[-10:]:
        body_lower = comment.get("body", "").lower()
        for pattern in CLAIM_PATTERNS:
            if re.search(pattern, body_lower):
                return json.dumps({"status": "claimed", "by": comment["author"]})

    return json.dumps({"status": "available"})
