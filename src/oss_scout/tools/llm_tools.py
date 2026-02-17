"""LLM-powered tools for profile analysis, scoring, and ranking.

These tools define the interface contract between the deterministic pipeline
and the LLM agent. The docstrings guide the LLM's reasoning, and the function
bodies validate input format. The actual analysis/scoring/ranking happens in
the LLM's reasoning step when the agent calls these tools.
"""

import json

from smolagents import tool


@tool
def analyze_profiles(raw_profiles_json: str) -> str:
    """Analyze raw GitHub data and YAML overrides for team members to produce
    structured developer profiles.

    For each member, produce a JSON object with:
    - primary_languages: top 3 languages by usage
    - secondary_languages: additional known languages
    - domains: areas of expertise (e.g. "smart-contracts", "testing", "frontend")
    - blockchain_experience: "none" | "beginner" | "intermediate" | "advanced"
    - contribution_types: preferred types (e.g. "bug-fix", "feature", "docs")
    - complexity_level: "beginner" | "intermediate" | "advanced"
    - notable_keywords: relevant skills and technologies

    Return a JSON object mapping each username to their analyzed profile.

    Args:
        raw_profiles_json: JSON string containing a list of member objects,
            each with 'username', 'github_data' (repos, PRs, languages),
            and 'overrides' (extra_languages, domains, experience_level, notes).
    """
    profiles = json.loads(raw_profiles_json)
    return json.dumps(
        {
            "status": "ready_for_analysis",
            "member_count": len(profiles),
            "members": profiles,
        }
    )


@tool
def score_issues_batch(batch_json: str) -> str:
    """Score a batch of enriched issues against all team member profiles.
    Return a score matrix: for each issue, a score per member with reasoning.

    Scoring dimensions:
    - Skill Match (30%): How well the issue's requirements match the member's
      languages, domains, and experience level.
    - Repo Reputation (20%): Stars, ecosystem importance, maintainer quality.
    - Blockchain Relevance (20%): Core chain repos=90+, tooling=70-90,
      non-blockchain=10-30.
    - Visibility (15%): How much credibility a contribution earns.
    - Effort (15%): Favors medium-effort (80-100), low=60-80, high=40-70.

    Return a JSON array where each entry has:
    - repo, issue_number, title
    - member_scores: {username: {overall_score, skill_match, repo_reputation,
      blockchain_relevance, visibility, effort_estimate, effort_score,
      reasoning, approach_suggestion}}

    Args:
        batch_json: JSON string with 'issues' (list of enriched issues) and
            'profiles' (list of analyzed member profiles).
    """
    data = json.loads(batch_json)
    return json.dumps(
        {
            "status": "ready_for_scoring",
            "issue_count": len(data.get("issues", [])),
            "member_count": len(data.get("profiles", [])),
            "data": data,
        }
    )


@tool
def rank_and_recommend(scores_json: str) -> str:
    """Given the complete score matrix for all issues and members, produce
    per-member ranked recommendation lists with approach suggestions.

    Consider cross-issue patterns during ranking:
    - Related issues where tackling one makes another easier
    - Repos with responsive maintainers (faster merge = more value)
    - Strategic sequencing for building credibility
    - Diversity of contribution types for a well-rounded profile

    Return a JSON object mapping each username to an array of ranked
    opportunities, each with: repo, issue_number, title, url, overall_score,
    skill_match, repo_reputation, blockchain_relevance, visibility,
    effort_estimate, effort_score, reasoning, approach_suggestion.

    Args:
        scores_json: JSON string with the full score matrix from scoring phase
            and member profiles.
    """
    data = json.loads(scores_json)
    return json.dumps(
        {
            "status": "ready_for_ranking",
            "data": data,
        }
    )
