"""Phase 0: Team profile construction pipeline."""

import json
import logging
from datetime import datetime, timedelta, timezone

from oss_scout.config import ScoutConfig
from oss_scout.tools.db_tools import get_team_profile, save_team_profile
from oss_scout.tools.github_tools import fetch_user_contributions

logger = logging.getLogger(__name__)


def build_profiles(config: ScoutConfig, agent) -> dict:
    """Build or refresh profiles for all team members.

    Steps:
    1. For each member, check if profile is fresh (< stale_days).
    2. If stale, fetch GitHub data + merge YAML overrides.
    3. Batch all raw profiles and send to agent for LLM analysis.
    4. Save analyzed profiles to DB.

    Returns dict of {username: analyzed_profile}.
    """
    stale_cutoff = (
        datetime.now(timezone.utc) - timedelta(days=config.profile_stale_days)
    ).isoformat()

    members_needing_refresh = []
    cached_profiles = {}

    for member in config.team:
        cached = json.loads(get_team_profile(member.github))
        if cached and cached.get("built_at", "") > stale_cutoff:
            logger.info("Profile for %s is fresh, skipping", member.github)
            cached_profiles[member.github] = json.loads(
                cached["analyzed_profile"]
            )
            continue
        members_needing_refresh.append(member)

    if not members_needing_refresh:
        logger.info("All profiles are fresh")
        return cached_profiles

    # Fetch GitHub data for stale members
    raw_profiles = []
    for member in members_needing_refresh:
        logger.info("Fetching GitHub data for %s", member.github)
        github_data = json.loads(fetch_user_contributions(member.github))
        raw_profiles.append(
            {
                "username": member.github,
                "github_data": github_data,
                "overrides": {
                    "extra_languages": member.overrides.extra_languages,
                    "domains": member.overrides.domains,
                    "experience_level": member.overrides.experience_level,
                    "notes": member.overrides.notes,
                },
            }
        )

    # LLM analysis (batched, 1 call for all members)
    logger.info("Analyzing profiles for %d members via LLM", len(raw_profiles))
    analysis_result = agent.run(
        f"Analyze the following team member profiles and produce structured "
        f"developer profiles for each member. Use the analyze_profiles tool "
        f"with this data, then return a JSON object mapping each username to "
        f"their analyzed profile.\n\n"
        f"Raw profile data: {json.dumps(raw_profiles)}"
    )

    # Parse result
    if isinstance(analysis_result, str):
        try:
            analyzed = json.loads(analysis_result)
        except json.JSONDecodeError:
            logger.error("Failed to parse LLM analysis result")
            analyzed = {}
    else:
        analyzed = analysis_result

    # Save each profile
    for member in members_needing_refresh:
        username = member.github
        profile_data = analyzed.get(username, {})
        raw = next(r for r in raw_profiles if r["username"] == username)
        save_team_profile(username, json.dumps(raw), json.dumps(profile_data))
        cached_profiles[username] = profile_data
        logger.info("Saved profile for %s", username)

    return cached_profiles


def build_single_profile(config: ScoutConfig, agent, username: str) -> dict:
    """Build profile for a single user (--user flag)."""
    member = next((m for m in config.team if m.github == username), None)
    if not member:
        raise ValueError(f"User {username} not found in team config")

    logger.info("Fetching GitHub data for %s", username)
    github_data = json.loads(fetch_user_contributions(username))
    raw_profile = {
        "username": username,
        "github_data": github_data,
        "overrides": {
            "extra_languages": member.overrides.extra_languages,
            "domains": member.overrides.domains,
            "experience_level": member.overrides.experience_level,
            "notes": member.overrides.notes,
        },
    }

    logger.info("Analyzing profile for %s via LLM", username)
    analysis_result = agent.run(
        f"Analyze this developer profile and produce a structured profile. "
        f"Use the analyze_profiles tool with this data, then return a JSON "
        f"object mapping the username to their analyzed profile.\n\n"
        f"Raw profile data: {json.dumps([raw_profile])}"
    )

    if isinstance(analysis_result, str):
        try:
            analyzed = json.loads(analysis_result)
        except json.JSONDecodeError:
            logger.error("Failed to parse LLM analysis result")
            analyzed = {}
    else:
        analyzed = analysis_result

    profile_data = analyzed.get(username, analyzed)
    save_team_profile(username, json.dumps(raw_profile), json.dumps(profile_data))
    logger.info("Saved profile for %s", username)
    return profile_data
