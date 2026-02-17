"""Async GitHub REST API client with rate limiting and pagination."""

import asyncio
import logging
import time

import httpx

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"


class RateLimitExhausted(Exception):
    """Raised when GitHub rate limit is hit and retries are exhausted."""


class GitHubClient:
    """Async GitHub REST API client with automatic rate limiting.

    Creates a fresh httpx.AsyncClient per call context to avoid event-loop
    cross-contamination (smolagents tools run on separate thread event loops).

    Rate limiting strategy:
    - Reads X-RateLimit-Remaining and X-RateLimit-Reset headers
    - When remaining < 100, sleeps until reset time
    - Retries on 403 rate limit responses with exponential backoff
    """

    def __init__(self, token: str, max_retries: int = 3):
        self.token = token
        self.max_retries = max_retries
        self._rate_limit_remaining: int = 5000
        self._rate_limit_reset: float = 0
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _make_client(self) -> httpx.AsyncClient:
        """Create a fresh httpx client bound to the current event loop."""
        return httpx.AsyncClient(
            base_url=GITHUB_API_BASE,
            headers=self._headers,
            timeout=30.0,
            follow_redirects=True,
        )

    # Keep context manager for tests (respx needs it)
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        """Make a rate-limit-aware request with retries."""
        if self._rate_limit_remaining < 100:
            wait_time = self._rate_limit_reset - time.time()
            if wait_time > 0:
                logger.info(
                    "Rate limit low (%d), waiting %.0fs",
                    self._rate_limit_remaining,
                    wait_time,
                )
                await asyncio.sleep(min(wait_time, 60))

        async with self._make_client() as client:
            for attempt in range(self.max_retries):
                response = await client.request(method, path, **kwargs)

                self._rate_limit_remaining = int(
                    response.headers.get("X-RateLimit-Remaining", 5000)
                )
                self._rate_limit_reset = float(
                    response.headers.get("X-RateLimit-Reset", 0)
                )

                if response.status_code == 200:
                    return response
                if response.status_code == 403 and "rate limit" in response.text.lower():
                    wait = 2**attempt
                    logger.warning(
                        "Rate limited, retrying in %ds (attempt %d)", wait, attempt + 1
                    )
                    await asyncio.sleep(wait)
                    continue
                if response.status_code == 404:
                    return response
                response.raise_for_status()

        raise RateLimitExhausted(f"Exhausted retries for {path}")

    async def get(self, path: str, **kwargs) -> httpx.Response:
        """Make a GET request."""
        return await self._request("GET", path, **kwargs)

    async def get_paginated(
        self, path: str, params: dict | None = None, max_pages: int = 10
    ) -> list[dict]:
        """Fetch all pages of a paginated GitHub endpoint."""
        params = dict(params) if params else {}
        params.setdefault("per_page", 100)
        all_items = []

        for page in range(1, max_pages + 1):
            params["page"] = page
            response = await self.get(path, params=params)
            if response.status_code == 404:
                return []
            items = response.json()
            if not items:
                break
            all_items.extend(items)
            if len(items) < params["per_page"]:
                break

        return all_items

    # --- Domain-specific methods ---

    async def fetch_user_repos(self, username: str) -> list[dict]:
        """Fetch repos a user owns."""
        return await self.get_paginated(
            f"/users/{username}/repos",
            params={"type": "all", "sort": "updated"},
        )

    async def fetch_user_prs(self, username: str, state: str = "all") -> list[dict]:
        """Fetch PRs authored by a user across GitHub (via search)."""
        response = await self.get(
            "/search/issues",
            params={"q": f"author:{username} type:pr state:{state}", "per_page": 100},
        )
        if response.status_code == 200:
            return response.json().get("items", [])
        return []

    async def fetch_repo_issues(
        self,
        repo: str,
        state: str = "open",
        labels: str | None = None,
        since: str | None = None,
    ) -> list[dict]:
        """Fetch issues for a repo, filtering out PRs."""
        params = {"state": state, "sort": "updated", "direction": "desc"}
        if labels:
            params["labels"] = labels
        if since:
            params["since"] = since
        items = await self.get_paginated(f"/repos/{repo}/issues", params=params)
        return [i for i in items if "pull_request" not in i]

    async def fetch_issue_comments(self, repo: str, issue_number: int) -> list[dict]:
        """Fetch all comments on an issue."""
        return await self.get_paginated(
            f"/repos/{repo}/issues/{issue_number}/comments"
        )

    async def fetch_linked_prs(self, repo: str, issue_number: int) -> list[dict]:
        """Find PRs that reference this issue via timeline events."""
        events = await self.get_paginated(
            f"/repos/{repo}/issues/{issue_number}/timeline",
            max_pages=3,
        )
        return [
            e
            for e in events
            if e.get("event") in ("cross-referenced", "referenced")
            and e.get("source", {}).get("issue", {}).get("pull_request")
        ]

    async def fetch_repo_info(self, repo: str) -> dict | None:
        """Fetch repo metadata (stars, language, topics, etc.)."""
        response = await self.get(f"/repos/{repo}")
        if response.status_code == 200:
            return response.json()
        return None

    async def search_trending_repos(
        self,
        languages: list[str],
        topic: str = "blockchain",
        min_stars: int = 50,
    ) -> list[dict]:
        """Search for recently active repos matching language and topic filters."""
        lang_query = " ".join(f"language:{lang}" for lang in languages[:3])
        query = f"topic:{topic} {lang_query} stars:>={min_stars}"
        response = await self.get(
            "/search/repositories",
            params={"q": query, "sort": "updated", "per_page": 30},
        )
        if response.status_code == 200:
            return response.json().get("items", [])
        return []
