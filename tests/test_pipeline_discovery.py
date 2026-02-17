"""Tests for issue discovery pipeline."""

import json

import pytest
import respx
from httpx import Response

from oss_scout.db import get_db
from oss_scout.github_client import GitHubClient
from oss_scout.pipeline.discovery import discover_issues
from oss_scout.tools import db_tools, github_tools

RATE_LIMIT_HEADERS = {
    "X-RateLimit-Remaining": "4999",
    "X-RateLimit-Reset": "0",
}


def _make_issue(number, repo="foundry-rs/foundry", title="Test issue", body="Description", labels=None, assignee=None, updated_at="2026-02-01T00:00:00Z"):
    """Helper to create a mock issue."""
    return {
        "number": number,
        "title": title,
        "html_url": f"https://github.com/{repo}/issues/{number}",
        "labels": [{"name": l} for l in (labels or [])],
        "body": body,
        "assignee": {"login": assignee} if assignee else None,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": updated_at,
    }


def _mock_issue_enrichment():
    """Mock the enrichment endpoints (comments, timeline) with empty responses."""
    respx.get(url__regex=r".*/issues/\d+/comments").mock(
        return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
    )
    respx.get(url__regex=r".*/issues/\d+/timeline").mock(
        return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
    )


@pytest.mark.asyncio
async def test_discover_filters_assigned_and_blocked(sample_config):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        respx.get("https://api.github.com/repos/foundry-rs/foundry/issues").mock(
            return_value=Response(
                200,
                json=[
                    _make_issue(1, body="Good issue"),
                    _make_issue(2, assignee="someone"),  # Filtered: assigned
                    _make_issue(3, labels=["wontfix"]),  # Filtered: wontfix
                    _make_issue(4, body=""),  # Filtered: empty body
                    _make_issue(5, body="Another good one"),
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )
        respx.get("https://api.github.com/repos/ethereum/go-ethereum/issues").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )
        # No trending search since no profiles exist
        respx.get("https://api.github.com/search/repositories").mock(
            return_value=Response(200, json={"items": []}, headers=RATE_LIMIT_HEADERS)
        )
        _mock_issue_enrichment()

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            enriched = discover_issues(sample_config, db)

    # Only issues 1 and 5 should survive filtering
    assert len(enriched) == 2
    numbers = {i["number"] for i in enriched}
    assert numbers == {1, 5}


@pytest.mark.asyncio
async def test_discover_deduplicates(sample_config):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    # Same issue appears in both repos (simulated)
    issue = _make_issue(1, repo="foundry-rs/foundry")

    with respx.mock:
        respx.get("https://api.github.com/repos/foundry-rs/foundry/issues").mock(
            return_value=Response(200, json=[issue], headers=RATE_LIMIT_HEADERS)
        )
        respx.get("https://api.github.com/repos/ethereum/go-ethereum/issues").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )
        respx.get("https://api.github.com/search/repositories").mock(
            return_value=Response(200, json={"items": []}, headers=RATE_LIMIT_HEADERS)
        )
        _mock_issue_enrichment()

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            enriched = discover_issues(sample_config, db)

    assert len(enriched) == 1


@pytest.mark.asyncio
async def test_discover_marks_availability(sample_config):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        respx.get("https://api.github.com/repos/foundry-rs/foundry/issues").mock(
            return_value=Response(
                200,
                json=[_make_issue(1, body="Good issue")],
                headers=RATE_LIMIT_HEADERS,
            )
        )
        respx.get("https://api.github.com/repos/ethereum/go-ethereum/issues").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )
        respx.get("https://api.github.com/search/repositories").mock(
            return_value=Response(200, json={"items": []}, headers=RATE_LIMIT_HEADERS)
        )
        # Comments with claim signal
        respx.get(url__regex=r".*/issues/\d+/comments").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "user": {"login": "claimer"},
                        "body": "I'm working on this",
                        "created_at": "2026-01-15T00:00:00Z",
                    }
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )
        respx.get(url__regex=r".*/issues/\d+/timeline").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            enriched = discover_issues(sample_config, db)

    assert len(enriched) == 1
    assert enriched[0]["availability_status"] == "claimed"


@pytest.mark.asyncio
async def test_discover_saves_to_db(sample_config):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        respx.get("https://api.github.com/repos/foundry-rs/foundry/issues").mock(
            return_value=Response(
                200,
                json=[
                    _make_issue(10, body="Issue body here"),
                    _make_issue(20, body="Another issue"),
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )
        respx.get("https://api.github.com/repos/ethereum/go-ethereum/issues").mock(
            return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
        )
        respx.get("https://api.github.com/search/repositories").mock(
            return_value=Response(200, json={"items": []}, headers=RATE_LIMIT_HEADERS)
        )
        _mock_issue_enrichment()

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            discover_issues(sample_config, db)

    rows = list(db["discovered_issues"].rows)
    assert len(rows) == 2
    repos = {r["repo"] for r in rows}
    assert "foundry-rs/foundry" in repos
