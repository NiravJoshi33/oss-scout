"""Phase 1: Issue discovery, filtering, and enrichment pipeline."""

import json
import logging
from datetime import datetime, timezone

import sqlite_utils

from oss_scout.config import ScoutConfig
from oss_scout.tools.github_tools import (
    check_issue_availability,
    check_linked_prs,
    fetch_issue_comments,
    fetch_repo_issues,
    search_trending_repos,
)

logger = logging.getLogger(__name__)


def discover_issues(config: ScoutConfig, db: sqlite_utils.Database) -> list[dict]:
    """Run the full discovery pipeline.

    Steps:
    1. Crawl target repos for open issues
    2. Discover trending repos and crawl their issues
    3. Pre-filter and deduplicate candidates
    4. Enrich top N candidates with comments, PRs, availability
    5. Save to discovered_issues table

    Returns list of enriched candidate issues.
    """
    candidates = []

    # Step 1: Crawl target repos
    for repo in config.target_repos:
        logger.info("Crawling issues for %s", repo)
        try:
            issues = json.loads(fetch_repo_issues(repo, config.issue_max_age_days))
            for issue in issues:
                issue["source"] = "target"
            candidates.extend(issues)
            logger.info("  Found %d candidates in %s", len(issues), repo)
        except Exception as e:
            logger.warning("Failed to crawl %s: %s", repo, e)

    # Step 2: Trending repos
    team_languages = _collect_team_languages(config, db)
    if team_languages:
        logger.info("Searching trending repos for languages: %s", team_languages)
        try:
            trending = json.loads(
                search_trending_repos(",".join(team_languages), config.trending_min_stars)
            )
        except Exception as e:
            logger.warning("Failed to search trending repos: %s", e)
            trending = []
        target_names = {r.lower() for r in config.target_repos}
        for repo_info in trending:
            repo_name = repo_info["full_name"]
            if repo_name.lower() in target_names:
                continue
            logger.info("Crawling trending repo: %s", repo_name)
            try:
                issues = json.loads(
                    fetch_repo_issues(repo_name, config.issue_max_age_days)
                )
                for issue in issues:
                    issue["source"] = "trending"
                candidates.extend(issues)
            except Exception as e:
                logger.warning("Failed to crawl trending repo %s: %s", repo_name, e)

    # Step 3: Deduplicate
    seen = set()
    unique = []
    for c in candidates:
        key = (c["repo"], c["number"])
        if key not in seen:
            seen.add(key)
            unique.append(c)
    candidates = unique
    logger.info("Total unique candidates after dedup: %d", len(candidates))

    # Step 4: Sort by recency and enrich top N
    candidates.sort(key=lambda c: c.get("updated_at", ""), reverse=True)
    top_n = candidates[: config.enrichment_top_n]

    enriched = []
    for issue in top_n:
        repo = issue["repo"]
        number = issue["number"]
        logger.info("Enriching %s#%d", repo, number)

        try:
            comments = json.loads(fetch_issue_comments(repo, number))
            prs = json.loads(check_linked_prs(repo, number))
            availability = json.loads(check_issue_availability(repo, number))

            issue["comments_data"] = comments
            issue["linked_prs"] = prs
            issue["availability_status"] = availability["status"]
            enriched.append(issue)
        except Exception as e:
            logger.warning("Failed to enrich %s#%d: %s", repo, number, e)

    # Step 5: Save to DB
    now = datetime.now(timezone.utc).isoformat()
    for issue in enriched:
        db["discovered_issues"].upsert(
            {
                "repo": issue["repo"],
                "issue_number": issue["number"],
                "title": issue["title"],
                "url": issue["url"],
                "labels": json.dumps(issue.get("labels", [])),
                "body": issue.get("body", ""),
                "state": "open",
                "assignee": "",
                "comments_data": json.dumps(issue.get("comments_data", [])),
                "linked_prs": json.dumps(issue.get("linked_prs", {})),
                "availability_status": issue.get("availability_status", "unknown"),
                "created_at": issue.get("created_at", ""),
                "updated_at": issue.get("updated_at", ""),
                "discovered_at": now,
            },
            pk=("repo", "issue_number"),
        )

    logger.info("Saved %d enriched issues to DB", len(enriched))
    return enriched


def check_status_changes(db: sqlite_utils.Database) -> int:
    """Re-check previously discovered 'available' issues for status changes.

    Returns count of issues whose status changed.
    """
    changed = 0
    rows = list(
        db["discovered_issues"].rows_where("availability_status = 'available'")
    )
    for row in rows:
        current = json.loads(
            check_issue_availability(row["repo"], row["issue_number"])
        )
        if current["status"] != "available":
            db["discovered_issues"].update(
                (row["repo"], row["issue_number"]),
                {"availability_status": current["status"]},
            )
            logger.info(
                "%s#%d is now %s", row["repo"], row["issue_number"], current["status"]
            )
            changed += 1
    return changed


def _collect_team_languages(
    config: ScoutConfig, db: sqlite_utils.Database
) -> list[str]:
    """Collect all known languages from team profiles for trending search."""
    languages = set()
    for member in config.team:
        languages.update(member.overrides.extra_languages)
        try:
            row = db["member_profiles"].get(member.github)
            if row and row.get("analyzed_profile"):
                profile = json.loads(row["analyzed_profile"])
                languages.update(profile.get("primary_languages", []))
                languages.update(profile.get("secondary_languages", []))
        except Exception:
            pass
    return list(languages)[:10]
