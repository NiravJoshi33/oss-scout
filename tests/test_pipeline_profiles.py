"""Tests for profile construction pipeline."""

import json

import pytest
import respx
from httpx import Response

from oss_scout.db import get_db
from oss_scout.github_client import GitHubClient
from oss_scout.pipeline.profiles import build_profiles, build_single_profile
from oss_scout.tools import db_tools, github_tools

RATE_LIMIT_HEADERS = {
    "X-RateLimit-Remaining": "4999",
    "X-RateLimit-Reset": "0",
}

MOCK_USER_REPOS = [
    {
        "full_name": "alice-dev/project",
        "language": "Python",
        "stargazers_count": 10,
        "topics": ["blockchain"],
        "description": "A project",
    }
]

MOCK_USER_PRS = {
    "items": [
        {
            "title": "Fix bug",
            "repository_url": "https://api.github.com/repos/some/repo",
            "state": "closed",
        }
    ]
}


def _mock_github_for_users(usernames: list[str]):
    """Set up respx mocks for fetching user data."""
    for username in usernames:
        respx.get(f"https://api.github.com/users/{username}/repos").mock(
            return_value=Response(200, json=MOCK_USER_REPOS, headers=RATE_LIMIT_HEADERS)
        )
    respx.get("https://api.github.com/search/issues").mock(
        return_value=Response(200, json=MOCK_USER_PRS, headers=RATE_LIMIT_HEADERS)
    )


@pytest.mark.asyncio
async def test_build_profiles_all_members(sample_config, mock_agent):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        _mock_github_for_users(["alice-dev", "bob-dev", "carol-dev"])

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            profiles = build_profiles(sample_config, mock_agent)

    assert len(profiles) == 3
    assert "alice-dev" in profiles
    assert "bob-dev" in profiles
    assert "carol-dev" in profiles
    assert mock_agent.call_count == 1  # 1 batched LLM call


@pytest.mark.asyncio
async def test_build_profiles_skips_fresh_profiles(sample_config, mock_agent):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    # Pre-populate a fresh profile for alice-dev
    db_tools.save_team_profile(
        "alice-dev",
        json.dumps({"repos": []}),
        json.dumps({"primary_languages": ["Python"]}),
    )

    with respx.mock:
        # Only bob and carol should be fetched
        _mock_github_for_users(["bob-dev", "carol-dev"])

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            profiles = build_profiles(sample_config, mock_agent)

    assert len(profiles) == 3
    # alice's profile should be the cached one, not from mock agent
    assert profiles["alice-dev"] == {"primary_languages": ["Python"]}


@pytest.mark.asyncio
async def test_build_single_profile(sample_config, mock_agent):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        _mock_github_for_users(["alice-dev"])

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            profile = build_single_profile(sample_config, mock_agent, "alice-dev")

    assert "primary_languages" in profile
    assert mock_agent.call_count == 1


@pytest.mark.asyncio
async def test_build_single_profile_unknown_user(sample_config, mock_agent):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with pytest.raises(ValueError, match="not found in team config"):
        build_single_profile(sample_config, mock_agent, "unknown-user")


@pytest.mark.asyncio
async def test_build_profiles_saves_to_db(sample_config, mock_agent):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    with respx.mock:
        _mock_github_for_users(["alice-dev", "bob-dev", "carol-dev"])

        async with GitHubClient(token="test") as gh:
            github_tools.set_github_client(gh)
            build_profiles(sample_config, mock_agent)

    # Check DB has all profiles
    rows = list(db["member_profiles"].rows)
    assert len(rows) == 3
    usernames = {r["github_user"] for r in rows}
    assert usernames == {"alice-dev", "bob-dev", "carol-dev"}
