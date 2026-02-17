"""Phase 3: LLM ranking and recommendation pipeline."""

import json
import logging
import re

from smolagents import ChatMessage, MessageRole

logger = logging.getLogger(__name__)

RANKING_SYSTEM_PROMPT = """\
You are a technical recruiter AI that ranks open-source contribution opportunities.

Given scored issues for team members, produce per-member ranked recommendation lists.

Consider cross-issue patterns:
- Related issues where tackling one makes another easier
- Repos with responsive maintainers (faster merge = more value)
- Strategic sequencing for building credibility
- Diversity of contribution types for a well-rounded profile

Return ONLY valid JSON (no markdown fences) as an object mapping each username to an array of ranked opportunities, each with: repo, issue_number, title, url, overall_score, skill_match, repo_reputation, blockchain_relevance, visibility, effort_estimate, effort_score, reasoning, approach_suggestion, availability_status."""


def _extract_json(text: str) -> str:
    """Extract JSON from LLM response, handling markdown fences."""
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        return match.group(1).strip()
    return text.strip()


def rank_and_recommend(model, all_scores: list[dict], member_profiles: dict) -> dict:
    """Produce per-member ranked lists with approach suggestions.

    Uses direct model calls instead of agent tool-call loop.

    Returns dict of {username: [ranked_opportunities]}.
    """
    if not all_scores:
        logger.info("No scores to rank")
        return {}

    input_data = json.dumps(
        {
            "scores": all_scores,
            "profiles": [
                {"username": u, "profile": p} for u, p in member_profiles.items()
            ],
        }
    )

    messages = [
        ChatMessage(role=MessageRole.SYSTEM, content=RANKING_SYSTEM_PROMPT),
        ChatMessage(
            role=MessageRole.USER,
            content=f"Rank and produce recommendations for each team member.\n\n{input_data}",
        ),
    ]

    logger.info("Ranking and generating recommendations")
    try:
        response = model.generate(messages)
        raw_text = response.content if isinstance(response.content, str) else str(response.content)
        cleaned = _extract_json(raw_text)
        ranked = json.loads(cleaned)
    except (json.JSONDecodeError, Exception) as e:
        logger.error("Failed to parse ranking result: %s", e)
        return {}

    return ranked
