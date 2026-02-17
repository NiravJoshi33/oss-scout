"""SQLite database initialization and helpers using sqlite-utils."""

import sqlite_utils


def get_db(db_path: str = "oss_scout.db") -> sqlite_utils.Database:
    """Open or create the database, ensuring all tables exist."""
    db = sqlite_utils.Database(db_path)
    init_tables(db)
    return db


def init_tables(db: sqlite_utils.Database) -> None:
    """Create tables if they don't exist. Idempotent."""
    if "member_profiles" not in db.table_names():
        db["member_profiles"].create(
            {
                "github_user": str,
                "raw_data": str,  # JSON
                "analyzed_profile": str,  # JSON
                "built_at": str,  # ISO datetime
            },
            pk="github_user",
        )

    if "discovered_issues" not in db.table_names():
        db["discovered_issues"].create(
            {
                "repo": str,
                "issue_number": int,
                "title": str,
                "url": str,
                "labels": str,  # JSON
                "body": str,
                "state": str,
                "assignee": str,
                "comments_data": str,  # JSON
                "linked_prs": str,  # JSON
                "availability_status": str,
                "created_at": str,  # ISO datetime
                "updated_at": str,  # ISO datetime
                "discovered_at": str,  # ISO datetime
            },
            pk=("repo", "issue_number"),
        )

    if "scored_opportunities" not in db.table_names():
        db["scored_opportunities"].create(
            {
                "repo": str,
                "issue_number": int,
                "member": str,
                "overall_score": float,
                "skill_match": float,
                "repo_reputation": float,
                "blockchain_relevance": float,
                "visibility": float,
                "effort_estimate": str,
                "effort_score": float,
                "reasoning": str,
                "approach_suggestion": str,
                "scored_at": str,  # ISO datetime
            },
            pk=("repo", "issue_number", "member"),
        )

    if "agent_runs" not in db.table_names():
        db["agent_runs"].create(
            {
                "id": int,
                "started_at": str,  # ISO datetime
                "finished_at": str,  # ISO datetime
                "issues_discovered": int,
                "issues_scored": int,
                "status": str,
            },
            pk="id",
        )
