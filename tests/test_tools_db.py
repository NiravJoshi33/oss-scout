"""Tests for database persistence tools."""

import json

import pytest

from oss_scout.db import get_db
from oss_scout.tools import db_tools


@pytest.fixture(autouse=True)
def setup_db(tmp_db_path):
    """Inject a temporary database into the tools module."""
    db = get_db(tmp_db_path)
    db_tools.set_db(db)
    return db


def test_save_and_get_team_profile():
    raw = json.dumps({"repos": [{"name": "alice/project"}]})
    analyzed = json.dumps({"primary_languages": ["Python", "Rust"]})

    result = json.loads(db_tools.save_team_profile("alice-dev", raw, analyzed))
    assert result["status"] == "saved"
    assert result["username"] == "alice-dev"

    profile = json.loads(db_tools.get_team_profile("alice-dev"))
    assert profile is not None
    assert profile["github_user"] == "alice-dev"
    assert json.loads(profile["analyzed_profile"])["primary_languages"] == ["Python", "Rust"]


def test_get_team_profile_returns_null_for_missing():
    result = json.loads(db_tools.get_team_profile("nonexistent"))
    assert result is None


def test_save_team_profile_upserts():
    db_tools.save_team_profile("alice-dev", "{}", '{"v": 1}')
    db_tools.save_team_profile("alice-dev", "{}", '{"v": 2}')

    profile = json.loads(db_tools.get_team_profile("alice-dev"))
    assert json.loads(profile["analyzed_profile"])["v"] == 2


def test_save_and_get_scored_opportunity():
    result = json.loads(
        db_tools.save_scored_opportunity(
            repo="foundry-rs/foundry",
            issue_number=123,
            member="alice-dev",
            overall_score=92.0,
            skill_match=95.0,
            repo_reputation=88.0,
            blockchain_relevance=85.0,
            visibility=90.0,
            effort_estimate="medium",
            effort_score=80.0,
            reasoning="Perfect Rust match",
            approach_suggestion="Start from closed PR",
        )
    )
    assert result["status"] == "saved"

    opportunities = json.loads(
        db_tools.get_scored_opportunities(member="alice-dev", min_score=70)
    )
    assert len(opportunities) == 1
    assert opportunities[0]["overall_score"] == 92.0
    assert opportunities[0]["reasoning"] == "Perfect Rust match"


def test_get_scored_opportunities_filters_by_min_score():
    db_tools.save_scored_opportunity(
        "repo/a", 1, "alice", 90.0, 90.0, 85.0, 80.0, 75.0, "medium", 70.0, "Good", "Approach"
    )
    db_tools.save_scored_opportunity(
        "repo/b", 2, "alice", 40.0, 30.0, 50.0, 40.0, 35.0, "high", 30.0, "Low match", "N/A"
    )

    high = json.loads(db_tools.get_scored_opportunities(member="alice", min_score=70))
    assert len(high) == 1
    assert high[0]["overall_score"] == 90.0

    all_results = json.loads(db_tools.get_scored_opportunities(member="alice", min_score=0))
    assert len(all_results) == 2


def test_get_scored_opportunities_filters_by_member():
    db_tools.save_scored_opportunity(
        "repo/a", 1, "alice", 90.0, 90.0, 85.0, 80.0, 75.0, "medium", 70.0, "Good", "Approach"
    )
    db_tools.save_scored_opportunity(
        "repo/a", 1, "bob", 60.0, 55.0, 65.0, 50.0, 55.0, "low", 60.0, "Decent", "Try it"
    )

    alice_results = json.loads(db_tools.get_scored_opportunities(member="alice"))
    assert len(alice_results) == 1
    assert alice_results[0]["member"] == "alice"

    all_results = json.loads(db_tools.get_scored_opportunities(member=""))
    assert len(all_results) == 2


def test_get_scored_opportunities_respects_limit():
    for i in range(5):
        db_tools.save_scored_opportunity(
            "repo/a", i, "alice", 80.0 + i, 80.0, 80.0, 80.0, 80.0, "medium", 80.0, f"R{i}", f"A{i}"
        )

    results = json.loads(db_tools.get_scored_opportunities(member="alice", limit=3))
    assert len(results) == 3
    # Should be ordered by score desc
    assert results[0]["overall_score"] >= results[1]["overall_score"]
