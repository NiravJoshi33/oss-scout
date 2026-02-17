"""Tests for hardcoded GitHub API tools."""

import json

import pytest
import respx
from httpx import Response

from oss_scout.github_client import GitHubClient
from oss_scout.tools import github_tools

RATE_LIMIT_HEADERS = {
    "X-RateLimit-Remaining": "4999",
    "X-RateLimit-Reset": "0",
}


@pytest.fixture(autouse=True)
async def setup_client():
    """Inject a GitHubClient into the tools module for each test."""
    async with GitHubClient(token="test") as client:
        github_tools.set_github_client(client)
        yield


@pytest.mark.asyncio
async def test_fetch_user_contributions():
    with respx.mock:
        respx.get("https://api.github.com/users/alice/repos").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "full_name": "alice/project",
                        "language": "Python",
                        "stargazers_count": 10,
                        "topics": ["blockchain"],
                        "description": "A project",
                    }
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )
        respx.get("https://api.github.com/search/issues").mock(
            return_value=Response(
                200,
                json={
                    "items": [
                        {
                            "title": "Fix bug",
                            "repository_url": "https://api.github.com/repos/alice/project",
                            "state": "closed",
                        }
                    ]
                },
                headers=RATE_LIMIT_HEADERS,
            )
        )

        result = json.loads(github_tools.fetch_user_contributions("alice"))
        assert result["username"] == "alice"
        assert len(result["repos"]) == 1
        assert result["languages"]["Python"] == 1
        assert "blockchain" in result["domains"]


@pytest.mark.asyncio
async def test_fetch_repo_issues_filters_correctly():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "number": 1,
                        "title": "Good issue",
                        "html_url": "https://github.com/test/repo/issues/1",
                        "labels": [{"name": "bug"}],
                        "body": "Issue description",
                        "assignee": None,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-02-01T00:00:00Z",
                    },
                    {
                        "number": 2,
                        "title": "Assigned issue",
                        "html_url": "https://github.com/test/repo/issues/2",
                        "labels": [],
                        "body": "Has assignee",
                        "assignee": {"login": "someone"},
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-02-01T00:00:00Z",
                    },
                    {
                        "number": 3,
                        "title": "Blocked issue",
                        "html_url": "https://github.com/test/repo/issues/3",
                        "labels": [{"name": "wontfix"}],
                        "body": "Won't fix",
                        "assignee": None,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-02-01T00:00:00Z",
                    },
                    {
                        "number": 4,
                        "title": "Empty body",
                        "html_url": "https://github.com/test/repo/issues/4",
                        "labels": [],
                        "body": "",
                        "assignee": None,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-02-01T00:00:00Z",
                    },
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        result = json.loads(github_tools.fetch_repo_issues("test/repo"))
        assert len(result) == 1
        assert result[0]["number"] == 1
        assert result[0]["repo"] == "test/repo"


@pytest.mark.asyncio
async def test_fetch_issue_comments():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/1/comments").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "user": {"login": "helper"},
                        "body": "I can help with this",
                        "created_at": "2026-01-15T00:00:00Z",
                    }
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        result = json.loads(github_tools.fetch_issue_comments("test/repo", 1))
        assert len(result) == 1
        assert result[0]["author"] == "helper"


@pytest.mark.asyncio
async def test_check_linked_prs_with_open_pr():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/1/timeline").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "event": "cross-referenced",
                        "source": {
                            "issue": {
                                "pull_request": {"url": "..."},
                                "state": "open",
                                "number": 10,
                            }
                        },
                    }
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        result = json.loads(github_tools.check_linked_prs("test/repo", 1))
        assert result["has_open_pr"] is True
        assert result["linked_prs"] == 1


@pytest.mark.asyncio
async def test_check_linked_prs_no_prs():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/1/timeline").mock(
            return_value=Response(
                200, json=[{"event": "labeled"}], headers=RATE_LIMIT_HEADERS
            )
        )

        result = json.loads(github_tools.check_linked_prs("test/repo", 1))
        assert result["has_open_pr"] is False
        assert result["linked_prs"] == 0


@pytest.mark.asyncio
async def test_fetch_repo_info():
    with respx.mock:
        respx.get("https://api.github.com/repos/foundry-rs/foundry").mock(
            return_value=Response(
                200,
                json={
                    "full_name": "foundry-rs/foundry",
                    "stargazers_count": 8000,
                    "language": "Rust",
                    "topics": ["ethereum", "testing"],
                    "description": "Ethereum dev toolkit",
                    "open_issues_count": 200,
                    "forks_count": 1500,
                },
                headers=RATE_LIMIT_HEADERS,
            )
        )

        result = json.loads(github_tools.fetch_repo_info("foundry-rs/foundry"))
        assert result["stars"] == 8000
        assert result["language"] == "Rust"
        assert "ethereum" in result["topics"]


@pytest.mark.asyncio
async def test_fetch_repo_info_not_found():
    with respx.mock:
        respx.get("https://api.github.com/repos/nonexistent/repo").mock(
            return_value=Response(404, json={}, headers=RATE_LIMIT_HEADERS)
        )

        result = json.loads(github_tools.fetch_repo_info("nonexistent/repo"))
        assert "error" in result


@pytest.mark.asyncio
async def test_search_trending_repos():
    with respx.mock:
        respx.get("https://api.github.com/search/repositories").mock(
            return_value=Response(
                200,
                json={
                    "items": [
                        {
                            "full_name": "cool/defi-project",
                            "stargazers_count": 200,
                            "language": "Solidity",
                            "topics": ["defi"],
                            "description": "A DeFi protocol",
                        }
                    ]
                },
                headers=RATE_LIMIT_HEADERS,
            )
        )

        result = json.loads(github_tools.search_trending_repos("Rust,Solidity"))
        assert len(result) == 1
        assert result[0]["full_name"] == "cool/defi-project"


@pytest.mark.asyncio
async def test_check_issue_availability_available():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/1/comments").mock(
            return_value=Response(
                200,
                json=[
                    {"user": {"login": "user1"}, "body": "This looks useful", "created_at": "2026-01-01T00:00:00Z"}
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )
        respx.get("https://api.github.com/repos/test/repo/issues/1/timeline").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )

        result = json.loads(github_tools.check_issue_availability("test/repo", 1))
        assert result["status"] == "available"


@pytest.mark.asyncio
async def test_check_issue_availability_claimed():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/1/comments").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "user": {"login": "claimer"},
                        "body": "I'm working on this",
                        "created_at": "2026-01-01T00:00:00Z",
                    }
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )
        respx.get("https://api.github.com/repos/test/repo/issues/1/timeline").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )

        result = json.loads(github_tools.check_issue_availability("test/repo", 1))
        assert result["status"] == "claimed"
        assert result["by"] == "claimer"


@pytest.mark.asyncio
async def test_check_issue_availability_has_open_pr():
    with respx.mock:
        respx.get("https://api.github.com/repos/test/repo/issues/1/comments").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )
        respx.get("https://api.github.com/repos/test/repo/issues/1/timeline").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "event": "cross-referenced",
                        "source": {
                            "issue": {
                                "pull_request": {"url": "..."},
                                "state": "open",
                            }
                        },
                    }
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )

        result = json.loads(github_tools.check_issue_availability("test/repo", 1))
        assert result["status"] == "has_open_pr"
