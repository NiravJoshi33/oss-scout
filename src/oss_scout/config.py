"""Configuration loading from settings.yaml + .env."""

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv


@dataclass
class MemberOverrides:
    extra_languages: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    experience_level: str | None = None  # "junior" | "mid" | "senior"
    notes: str | None = None


@dataclass
class TeamMember:
    github: str
    overrides: MemberOverrides = field(default_factory=MemberOverrides)


@dataclass
class ScoutConfig:
    team: list[TeamMember]
    target_repos: list[str]
    trending_min_stars: int = 50
    issue_max_age_days: int = 90
    profile_stale_days: int = 7
    score_stale_days: int = 7
    enrichment_top_n: int = 50
    scoring_batch_size: int = 5
    daemon_interval_hours: int = 6
    openrouter_model: str = "openai/gpt-4o"
    db_path: str = "oss_scout.db"

    # Populated from .env, not settings.yaml
    github_token: str = ""
    openrouter_api_key: str = ""


def load_config(
    settings_path: str = "settings.yaml",
    env_path: str | None = ".env",
) -> ScoutConfig:
    """Load configuration from YAML file and environment variables."""
    if env_path:
        load_dotenv(env_path)

    with open(settings_path) as f:
        raw = yaml.safe_load(f)

    team = []
    for member_raw in raw.get("team", []):
        overrides_raw = member_raw.get("overrides", {}) or {}
        overrides = MemberOverrides(
            extra_languages=overrides_raw.get("extra_languages", []),
            domains=overrides_raw.get("domains", []),
            experience_level=overrides_raw.get("experience_level"),
            notes=overrides_raw.get("notes"),
        )
        team.append(TeamMember(github=member_raw["github"], overrides=overrides))

    return ScoutConfig(
        team=team,
        target_repos=raw.get("target_repos", []),
        trending_min_stars=raw.get("trending_min_stars", 50),
        issue_max_age_days=raw.get("issue_max_age_days", 90),
        profile_stale_days=raw.get("profile_stale_days", 7),
        score_stale_days=raw.get("score_stale_days", 7),
        enrichment_top_n=raw.get("enrichment_top_n", 50),
        scoring_batch_size=raw.get("scoring_batch_size", 5),
        daemon_interval_hours=raw.get("daemon_interval_hours", 6),
        openrouter_model=raw.get("openrouter_model", "openai/gpt-4o"),
        db_path=raw.get("db_path", "oss_scout.db"),
        github_token=os.getenv("GITHUB_TOKEN", ""),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", ""),
    )
