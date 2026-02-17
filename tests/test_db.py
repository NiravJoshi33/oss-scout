"""Tests for database initialization."""

import json
from datetime import datetime, timezone

from oss_scout.db import get_db


def test_init_creates_all_tables(tmp_db_path):
    db = get_db(tmp_db_path)

    assert "member_profiles" in db.table_names()
    assert "discovered_issues" in db.table_names()
    assert "scored_opportunities" in db.table_names()
    assert "agent_runs" in db.table_names()


def test_init_is_idempotent(tmp_db_path):
    db1 = get_db(tmp_db_path)
    db2 = get_db(tmp_db_path)

    assert set(db1.table_names()) == set(db2.table_names())
    assert len(db2.table_names()) == 4


def test_member_profiles_table_accepts_data(tmp_db_path):
    db = get_db(tmp_db_path)

    db["member_profiles"].insert(
        {
            "github_user": "alice-dev",
            "raw_data": json.dumps({"repos": []}),
            "analyzed_profile": json.dumps({"languages": ["Python"]}),
            "built_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    row = db["member_profiles"].get("alice-dev")
    assert row["github_user"] == "alice-dev"
    assert json.loads(row["analyzed_profile"])["languages"] == ["Python"]


def test_discovered_issues_composite_pk(tmp_db_path):
    db = get_db(tmp_db_path)

    db["discovered_issues"].insert(
        {
            "repo": "foundry-rs/foundry",
            "issue_number": 123,
            "title": "Test issue",
            "url": "https://github.com/foundry-rs/foundry/issues/123",
            "labels": json.dumps(["bug"]),
            "body": "Issue body",
            "state": "open",
            "assignee": "",
            "comments_data": json.dumps([]),
            "linked_prs": json.dumps([]),
            "availability_status": "available",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-15T00:00:00Z",
            "discovered_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    rows = list(db["discovered_issues"].rows)
    assert len(rows) == 1
    assert rows[0]["repo"] == "foundry-rs/foundry"
    assert rows[0]["issue_number"] == 123


def test_scored_opportunities_composite_pk(tmp_db_path):
    db = get_db(tmp_db_path)

    db["scored_opportunities"].insert(
        {
            "repo": "foundry-rs/foundry",
            "issue_number": 123,
            "member": "alice-dev",
            "overall_score": 92.0,
            "skill_match": 95.0,
            "repo_reputation": 88.0,
            "blockchain_relevance": 85.0,
            "visibility": 90.0,
            "effort_estimate": "medium",
            "effort_score": 80.0,
            "reasoning": "Perfect Rust match",
            "approach_suggestion": "Start from closed PR",
            "scored_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    rows = list(db["scored_opportunities"].rows)
    assert len(rows) == 1
    assert rows[0]["overall_score"] == 92.0
    assert rows[0]["member"] == "alice-dev"


def test_agent_runs_table_accepts_data(tmp_db_path):
    db = get_db(tmp_db_path)

    db["agent_runs"].insert(
        {
            "id": 1,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": "",
            "issues_discovered": 0,
            "issues_scored": 0,
            "status": "running",
        }
    )

    row = db["agent_runs"].get(1)
    assert row["status"] == "running"
