"""Database persistence tools decorated with smolagents @tool."""

import json
from datetime import datetime, timezone

import sqlite_utils
from smolagents import tool

_db: sqlite_utils.Database | None = None


def set_db(db: sqlite_utils.Database) -> None:
    global _db
    _db = db


@tool
def save_team_profile(username: str, raw_data: str, analyzed_profile: str) -> str:
    """Save or update a team member's profile in the database.
    Returns confirmation message.

    Args:
        username: GitHub username (primary key).
        raw_data: JSON string of raw GitHub data + YAML overrides.
        analyzed_profile: JSON string of LLM-analyzed structured profile.
    """
    _db["member_profiles"].upsert(
        {
            "github_user": username,
            "raw_data": raw_data,
            "analyzed_profile": analyzed_profile,
            "built_at": datetime.now(timezone.utc).isoformat(),
        },
        pk="github_user",
    )
    return json.dumps({"status": "saved", "username": username})


@tool
def get_team_profile(username: str) -> str:
    """Retrieve a cached team member profile from the database.
    Returns the profile JSON or null if not found.

    Args:
        username: GitHub username to look up.
    """
    try:
        row = _db["member_profiles"].get(username)
        return json.dumps(dict(row))
    except Exception:
        return json.dumps(None)


@tool
def save_scored_opportunity(
    repo: str,
    issue_number: int,
    member: str,
    overall_score: float,
    skill_match: float,
    repo_reputation: float,
    blockchain_relevance: float,
    visibility: float,
    effort_estimate: str,
    effort_score: float,
    reasoning: str,
    approach_suggestion: str,
) -> str:
    """Save a scored opportunity (one issue-member pair) to the database.
    Returns confirmation message.

    Args:
        repo: Repository in 'owner/name' format.
        issue_number: The issue number.
        member: GitHub username of the team member.
        overall_score: Weighted composite score (0-100).
        skill_match: Skill match dimension score.
        repo_reputation: Repo reputation dimension score.
        blockchain_relevance: Blockchain relevance dimension score.
        visibility: Visibility dimension score.
        effort_estimate: Effort level: 'low', 'medium', or 'high'.
        effort_score: Effort dimension score.
        reasoning: LLM explanation of the score.
        approach_suggestion: Suggested approach for the member.
    """
    _db["scored_opportunities"].upsert(
        {
            "repo": repo,
            "issue_number": issue_number,
            "member": member,
            "overall_score": overall_score,
            "skill_match": skill_match,
            "repo_reputation": repo_reputation,
            "blockchain_relevance": blockchain_relevance,
            "visibility": visibility,
            "effort_estimate": effort_estimate,
            "effort_score": effort_score,
            "reasoning": reasoning,
            "approach_suggestion": approach_suggestion,
            "scored_at": datetime.now(timezone.utc).isoformat(),
        },
        pk=("repo", "issue_number", "member"),
    )
    return json.dumps(
        {"status": "saved", "repo": repo, "issue": issue_number, "member": member}
    )


@tool
def get_scored_opportunities(
    member: str = "", limit: int = 10, min_score: float = 0
) -> str:
    """Retrieve scored opportunities from the database, optionally filtered
    by member and minimum score, ordered by overall_score descending.

    Args:
        member: GitHub username to filter by (empty string for all).
        limit: Maximum number of results.
        min_score: Minimum overall_score threshold.
    """
    where_clauses = ["overall_score >= ?"]
    params = [min_score]
    if member:
        where_clauses.append("member = ?")
        params.append(member)

    where = " AND ".join(where_clauses)
    rows = list(
        _db["scored_opportunities"].rows_where(
            where, params, order_by="-overall_score", limit=limit
        )
    )
    return json.dumps(rows)
