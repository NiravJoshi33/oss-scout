"""Phase 2: Batched LLM scoring pipeline."""

import json
import logging
import re

from smolagents import ChatMessage, MessageRole

from oss_scout.config import ScoutConfig
from oss_scout.tools.db_tools import save_scored_opportunity

logger = logging.getLogger(__name__)

SCORING_SYSTEM_PROMPT = """\
You are a technical recruiter AI that scores open-source issues for developer fit.

For each issue, score it against each team member on these dimensions (0-100):
- Skill Match (30%): How well issue requirements match member's languages, domains, experience.
- Repo Reputation (20%): Stars, ecosystem importance, maintainer quality.
- Blockchain Relevance (20%): Core chain repos=90+, tooling=70-90, non-blockchain=10-30.
- Visibility (15%): How much credibility a contribution earns.
- Effort (15%): Favors medium-effort (80-100), low=60-80, high=40-70.

Compute overall_score as: skill_match*0.30 + repo_reputation*0.20 + blockchain_relevance*0.20 + visibility*0.15 + effort_score*0.15

Return ONLY valid JSON (no markdown fences) as an array where each entry has:
{"repo": "...", "issue_number": N, "title": "...", "member_scores": {"username": {"overall_score": N, "skill_match": N, "repo_reputation": N, "blockchain_relevance": N, "visibility": N, "effort_estimate": "low|medium|high", "effort_score": N, "reasoning": "...", "approach_suggestion": "..."}}}"""


def _condense_issue(issue: dict) -> dict:
    """Strip an enriched issue to only the fields the LLM needs for scoring."""
    comment_count = len(issue.get("comments_data", []))
    return {
        "repo": issue.get("repo", ""),
        "number": issue.get("number", 0),
        "title": issue.get("title", ""),
        "url": issue.get("url", ""),
        "labels": issue.get("labels", []),
        "body": issue.get("body", "")[:500],
        "source": issue.get("source", ""),
        "availability_status": issue.get("availability_status", "unknown"),
        "linked_prs": issue.get("linked_prs", {}),
        "comment_count": comment_count,
    }


def _extract_json(text: str) -> str:
    """Extract JSON from LLM response, handling markdown fences."""
    # Try to extract from markdown code blocks
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        return match.group(1).strip()
    return text.strip()


def score_issues(
    config: ScoutConfig,
    model,
    enriched_issues: list[dict],
    member_profiles: dict,
) -> list[dict]:
    """Score all enriched issues against all members in batches.

    Uses direct model calls instead of agent tool-call loop for reliability.
    Issues are batched in groups of config.scoring_batch_size (default 3).

    Returns list of score matrix entries.
    """
    if not enriched_issues:
        logger.info("No issues to score")
        return []

    batch_size = config.scoring_batch_size
    all_scores = []
    profiles_list = [
        {"username": username, "profile": profile}
        for username, profile in member_profiles.items()
    ]

    for i in range(0, len(enriched_issues), batch_size):
        batch = enriched_issues[i : i + batch_size]
        batch_num = (i // batch_size) + 1
        total_batches = (len(enriched_issues) + batch_size - 1) // batch_size
        logger.info(
            "Scoring batch %d/%d (%d issues)", batch_num, total_batches, len(batch)
        )

        batch_data = json.dumps(
            {
                "issues": [_condense_issue(issue) for issue in batch],
                "profiles": profiles_list,
            }
        )

        messages = [
            ChatMessage(role=MessageRole.SYSTEM, content=SCORING_SYSTEM_PROMPT),
            ChatMessage(
                role=MessageRole.USER,
                content=f"Score these {len(batch)} issues against {len(profiles_list)} team members.\n\n{batch_data}",
            ),
        ]

        try:
            response = model.generate(messages)
            raw_text = response.content if isinstance(response.content, str) else str(response.content)
            cleaned = _extract_json(raw_text)
            batch_scores = json.loads(cleaned)
        except (json.JSONDecodeError, Exception) as e:
            logger.error("Failed to parse scoring result for batch %d: %s", batch_num, e)
            continue

        # Save each score to DB
        for score_entry in _flatten_score_matrix(batch_scores):
            save_scored_opportunity(**score_entry)
            all_scores.append(score_entry)

    logger.info("Scored %d issue-member pairs total", len(all_scores))
    return all_scores


def _flatten_score_matrix(score_matrix) -> list[dict]:
    """Convert LLM score matrix output into flat list of DB-ready dicts."""
    flat = []
    issues = (
        score_matrix
        if isinstance(score_matrix, list)
        else score_matrix.get("scores", score_matrix.get("data", []))
    )

    if not isinstance(issues, list):
        return flat

    for entry in issues:
        repo = entry.get("repo", "")
        issue_number = entry.get("issue_number", entry.get("number", 0))
        for member, scores in entry.get("member_scores", {}).items():
            flat.append(
                {
                    "repo": repo,
                    "issue_number": issue_number,
                    "member": member,
                    "overall_score": float(scores.get("overall_score", 0)),
                    "skill_match": float(scores.get("skill_match", 0)),
                    "repo_reputation": float(scores.get("repo_reputation", 0)),
                    "blockchain_relevance": float(
                        scores.get("blockchain_relevance", 0)
                    ),
                    "visibility": float(scores.get("visibility", 0)),
                    "effort_estimate": scores.get("effort_estimate", "medium"),
                    "effort_score": float(scores.get("effort_score", 0)),
                    "reasoning": scores.get("reasoning", ""),
                    "approach_suggestion": scores.get("approach_suggestion", ""),
                }
            )
    return flat
