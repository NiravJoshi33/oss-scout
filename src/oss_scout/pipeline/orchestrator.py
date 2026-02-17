"""Full pipeline orchestrator — coordinates all phases."""

import logging
import signal
import time
from datetime import datetime, timezone

import sqlite_utils

from oss_scout.config import ScoutConfig
from oss_scout.display import display_recommendations
from oss_scout.pipeline.discovery import discover_issues
from oss_scout.pipeline.profiles import build_profiles
from oss_scout.pipeline.ranking import rank_and_recommend
from oss_scout.pipeline.scoring import score_issues

logger = logging.getLogger(__name__)

_shutdown_requested = False


def run_full_scout(
    config: ScoutConfig, agent, db: sqlite_utils.Database, model=None
) -> dict:
    """Execute a complete scout run: profiles -> discovery -> scoring -> ranking.

    The agent is used for profile building (tool-call based).
    The model is used directly for scoring/ranking (no tool loop).
    If model is not provided, it's extracted from the agent.

    Returns the final recommendations dict.
    """
    if model is None:
        model = agent.model

    run_id = _start_run(db)

    try:
        # Phase 0: Profiles
        logger.info("=== Phase 0: Building profiles ===")
        profiles = build_profiles(config, agent)

        # Phase 1: Discovery
        logger.info("=== Phase 1: Discovering issues ===")
        enriched = discover_issues(config, db)

        # Filter to available issues only
        available = [
            i for i in enriched if i.get("availability_status") == "available"
        ]
        logger.info(
            "%d available issues out of %d discovered", len(available), len(enriched)
        )

        # Phase 2: Scoring (direct model calls)
        logger.info("=== Phase 2: Scoring issues ===")
        scores = score_issues(config, model, available, profiles)

        # Phase 3: Ranking (direct model calls)
        logger.info("=== Phase 3: Ranking and recommendations ===")
        recommendations = rank_and_recommend(model, scores, profiles)

        _finish_run(db, run_id, len(enriched), len(scores), "completed")
        return recommendations

    except Exception as e:
        logger.error("Scout run failed: %s", e)
        _finish_run(db, run_id, 0, 0, "failed")
        raise


def _start_run(db: sqlite_utils.Database) -> int:
    """Record the start of an agent run."""
    now = datetime.now(timezone.utc).isoformat()
    return db["agent_runs"].insert(
        {
            "started_at": now,
            "finished_at": "",
            "issues_discovered": 0,
            "issues_scored": 0,
            "status": "running",
        },
        pk="id",
    ).last_pk


def run_daemon(
    config: ScoutConfig, agent, db: sqlite_utils.Database
) -> None:
    """Run scout in continuous mode on a configurable interval.

    Handles SIGTERM/SIGINT for clean shutdown. Sleeps in 1-second increments
    to allow prompt interruption.
    """
    global _shutdown_requested
    _shutdown_requested = False

    def _handle_signal(signum, frame):
        global _shutdown_requested
        _shutdown_requested = True
        logger.info("Shutdown signal received, finishing current run...")

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    interval_seconds = config.daemon_interval_hours * 3600
    logger.info("Daemon started, interval: %dh", config.daemon_interval_hours)

    while not _shutdown_requested:
        try:
            logger.info("Starting scheduled scout run...")
            recommendations = run_full_scout(config, agent, db)

            if _has_new_results(recommendations):
                display_recommendations(recommendations)
            else:
                logger.info("No new results since last run")

        except Exception as e:
            logger.error("Daemon run failed: %s", e)

        if _shutdown_requested:
            break

        logger.info("Next run in %dh", config.daemon_interval_hours)
        for _ in range(int(interval_seconds)):
            if _shutdown_requested:
                break
            time.sleep(1)

    logger.info("Daemon stopped cleanly")


def _has_new_results(recommendations: dict) -> bool:
    """Check if recommendations contain any non-empty entries."""
    if not isinstance(recommendations, dict):
        return False
    return any(bool(opps) for opps in recommendations.values())


def _finish_run(
    db: sqlite_utils.Database,
    run_id: int,
    discovered: int,
    scored: int,
    status: str,
) -> None:
    """Record the completion of an agent run."""
    db["agent_runs"].update(
        run_id,
        {
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "issues_discovered": discovered,
            "issues_scored": scored,
            "status": status,
        },
    )
