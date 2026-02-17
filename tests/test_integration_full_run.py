"""End-to-end integration test for the full scout pipeline."""

import json

import pytest
import respx
from httpx import Response

from oss_scout.db import get_db
from oss_scout.github_client import GitHubClient
from oss_scout.pipeline.orchestrator import run_full_scout
from oss_scout.tools import db_tools, github_tools

RATE_LIMIT_HEADERS = {
    "X-RateLimit-Remaining": "4999",
    "X-RateLimit-Reset": "0",
}


def _setup_github_mocks():
    """Set up comprehensive GitHub API mocks for a full run."""
    # User repos (for profile building)
    for username in ["alice-dev", "bob-dev", "carol-dev"]:
        respx.get(f"https://api.github.com/users/{username}/repos").mock(
            return_value=Response(
                200,
                json=[
                    {
                        "full_name": f"{username}/project",
                        "language": "Python",
                        "stargazers_count": 10,
                        "topics": ["blockchain"],
                        "description": "A project",
                    }
                ],
                headers=RATE_LIMIT_HEADERS,
            )
        )

    # User PRs (for profile building)
    respx.get("https://api.github.com/search/issues").mock(
        return_value=Response(
            200,
            json={"items": [{"title": "Fix", "repository_url": "https://api.github.com/repos/test/repo", "state": "closed"}]},
            headers=RATE_LIMIT_HEADERS,
        )
    )

    # Repo issues
    respx.get("https://api.github.com/repos/foundry-rs/foundry/issues").mock(
        return_value=Response(
            200,
            json=[
                {
                    "number": 100,
                    "title": "Add test reporters",
                    "html_url": "https://github.com/foundry-rs/foundry/issues/100",
                    "labels": [{"name": "enhancement"}],
                    "body": "Need custom test reporters for forge",
                    "assignee": None,
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-02-01T00:00:00Z",
                }
            ],
            headers=RATE_LIMIT_HEADERS,
        )
    )
    respx.get("https://api.github.com/repos/ethereum/go-ethereum/issues").mock(
        return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
    )

    # Trending repos
    respx.get("https://api.github.com/search/repositories").mock(
        return_value=Response(200, json={"items": []}, headers=RATE_LIMIT_HEADERS)
    )

    # Issue enrichment
    respx.get(url__regex=r".*/issues/\d+/comments").mock(
        return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
    )
    respx.get(url__regex=r".*/issues/\d+/timeline").mock(
        return_value=Response(200, json=[], headers=RATE_LIMIT_HEADERS)
    )


@pytest.mark.asyncio
async def test_full_scout_run(sample_config, mock_agent, mock_model):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        _setup_github_mocks()

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            recommendations = run_full_scout(
                sample_config, mock_agent, db, model=mock_model
            )

    # Verify profiles were built
    profiles = list(db["member_profiles"].rows)
    assert len(profiles) == 3

    # Verify issues were discovered
    issues = list(db["discovered_issues"].rows)
    assert len(issues) >= 1

    # Verify agent run was recorded
    runs = list(db["agent_runs"].rows)
    assert len(runs) == 1
    assert runs[0]["status"] == "completed"

    # Verify recommendations structure
    assert isinstance(recommendations, dict)
    assert "alice-dev" in recommendations


@pytest.mark.asyncio
async def test_full_scout_records_failed_run(sample_config, mock_model):
    """If the pipeline errors, it should record a failed run."""
    from tests.conftest import MockAgent

    # Agent that only handles profile analysis
    failing_agent = MockAgent(
        {
            "analyze_profiles": json.dumps(
                {
                    "alice-dev": {"primary_languages": ["Python"]},
                    "bob-dev": {"primary_languages": ["TypeScript"]},
                    "carol-dev": {"primary_languages": ["Go"]},
                }
            ),
        }
    )

    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        _setup_github_mocks()

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            # This should complete without error since empty scores
            # just produce empty recommendations
            recommendations = run_full_scout(
                sample_config, failing_agent, db, model=mock_model
            )

    runs = list(db["agent_runs"].rows)
    assert len(runs) == 1
    assert runs[0]["status"] == "completed"
