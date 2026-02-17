"""Tests for GitHub API client."""

import pytest
import respx
from httpx import Response

from oss_scout.github_client import GitHubClient

RATE_LIMIT_HEADERS = {
    "X-RateLimit-Remaining": "4999",
    "X-RateLimit-Reset": "0",
}


@pytest.mark.asyncio
async def test_fetch_repo_issues_filters_prs():
    with respx.mock:
        respx.get("https://api.github.com/repos/foundry-rs/foundry/issues").mock(
            return_value=Response(
                200,
                json=[
                    {"number": 1, "title": "Bug report"},
                    {"number": 2, "title": "A PR", "pull_request": {"url": "..."}},
                    {"number": 3, "title": "Another issue"},
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        async with GitHubClient(token="test") as client:
            issues = await client.fetch_repo_issues("foundry-rs/foundry")
            assert len(issues) == 2
            assert issues[0]["number"] == 1
            assert issues[1]["number"] == 3


@pytest.mark.asyncio
async def test_fetch_repo_issues_with_since():
    with respx.mock:
        route = respx.get("https://api.github.com/repos/test/repo/issues").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )

        async with GitHubClient(token="test") as client:
            await client.fetch_repo_issues("test/repo", since="2026-01-01T00:00:00Z")
            assert route.called
            request = route.calls.last.request
            assert "since=2026-01-01T00" in str(request.url)


@pytest.mark.asyncio
async def test_rate_limit_tracking():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo").mock(
            return_value=Response(
                200,
                json={"full_name": "test/repo"},
                headers={"X-RateLimit-Remaining": "42", "X-RateLimit-Reset": "9999999999"},
            )
        )

        async with GitHubClient(token="test") as client:
            await client.fetch_repo_info("test/repo")
            assert client._rate_limit_remaining == 42


@pytest.mark.asyncio
async def test_fetch_repo_info_returns_none_on_404():
    with respx.mock:
        respx.get("https://api.github.com/repos/nonexistent/repo").mock(
            return_value=Response(404, json={"message": "Not Found"}, headers=RATE_LIMIT_HEADERS)
        )

        async with GitHubClient(token="test") as client:
            result = await client.fetch_repo_info("nonexistent/repo")
            assert result is None


@pytest.mark.asyncio
async def test_pagination_collects_all_pages():
    with respx.mock:
        # Page 1: full page
        respx.get("https://api.github.com/repos/test/repo/issues").mock(
            side_effect=[
                Response(
                    200,
                    json=[{"number": i} for i in range(1, 101)],
                    headers=RATE_LIMIT_HEADERS,
                ),
                Response(
                    200,
                    json=[{"number": i} for i in range(101, 115)],
                    headers=RATE_LIMIT_HEADERS,
                ),
            ]
        )

        async with GitHubClient(token="test") as client:
            items = await client.get_paginated("/repos/test/repo/issues")
            assert len(items) == 114


@pytest.mark.asyncio
async def test_pagination_stops_on_empty_page():
    with respx.mock:
        respx.get("https://api.github.com/test/endpoint").mock(
            side_effect=[
                Response(200, json=[{"id": 1}], headers=RATE_LIMIT_HEADERS),
                Response(200, json=[], headers=RATE_LIMIT_HEADERS),
            ]
        )

        async with GitHubClient(token="test") as client:
            items = await client.get_paginated("/test/endpoint")
            assert len(items) == 1


@pytest.mark.asyncio
async def test_fetch_user_repos():
    with respx.mock:
        respx.get("https://api.github.com/users/alice/repos").mock(
            return_value=Response(
                200,
                json=[{"full_name": "alice/project", "language": "Python"}],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        async with GitHubClient(token="test") as client:
            repos = await client.fetch_user_repos("alice")
            assert len(repos) == 1
            assert repos[0]["full_name"] == "alice/project"


@pytest.mark.asyncio
async def test_fetch_user_prs():
    with respx.mock:
        respx.get("https://api.github.com/search/issues").mock(
            return_value=Response(
                200,
                json={"items": [{"title": "Fix bug", "state": "closed"}]},
                headers=RATE_LIMIT_HEADERS,
            )
        )

        async with GitHubClient(token="test") as client:
            prs = await client.fetch_user_prs("alice")
            assert len(prs) == 1
            assert prs[0]["title"] == "Fix bug"


@pytest.mark.asyncio
async def test_fetch_issue_comments():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/42/comments").mock(
            return_value=Response(
                200,
                json=[{"body": "I can help", "user": {"login": "helper"}}],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        async with GitHubClient(token="test") as client:
            comments = await client.fetch_issue_comments("test/repo", 42)
            assert len(comments) == 1
            assert comments[0]["body"] == "I can help"


@pytest.mark.asyncio
async def test_fetch_linked_prs():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/42/timeline").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "event": "cross-referenced",
                        "source": {"issue": {"pull_request": {"url": "..."}, "number": 50}},
                    },
                    {"event": "labeled"},
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        async with GitHubClient(token="test") as client:
            prs = await client.fetch_linked_prs("test/repo", 42)
            assert len(prs) == 1


@pytest.mark.asyncio
async def test_search_trending_repos():
    with respx.mock:
        respx.get("https://api.github.com/search/repositories").mock(
            return_value=Response(
                200,
                json={
                    "items": [
                        {"full_name": "cool/blockchain-project", "stargazers_count": 500}
                    ]
                },
                headers=RATE_LIMIT_HEADERS,
            )
        )

        async with GitHubClient(token="test") as client:
            repos = await client.search_trending_repos(["Rust", "Solidity"])
            assert len(repos) == 1
            assert repos[0]["full_name"] == "cool/blockchain-project"
