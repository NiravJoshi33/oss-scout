"""CLI entry point using Click."""

import click
from rich.console import Console

console = Console()


@click.group()
@click.option("--config", default="settings.yaml", help="Path to settings.yaml")
@click.option("--verbose", is_flag=True, help="Enable debug logging")
@click.pass_context
def cli(ctx, config, verbose):
    """OSS Scout - AI-powered open-source contribution discovery."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config

    if verbose:
        import logging

        logging.getLogger("oss_scout").setLevel(logging.DEBUG)


@cli.command("build-profile")
@click.option("--user", default=None, help="Build profile for a single user")
@click.pass_context
def build_profile(ctx, user):
    """Build or rebuild team member profiles."""
    from oss_scout.agent import create_agent
    from oss_scout.config import load_config
    from oss_scout.db import get_db
    from oss_scout.github_client import GitHubClient
    from oss_scout.pipeline.profiles import build_profiles, build_single_profile
    from oss_scout.tools.db_tools import set_db
    from oss_scout.tools.github_tools import set_github_client
    from oss_scout.tools.llm_tools import analyze_profiles

    config = load_config(ctx.obj["config_path"])
    db = get_db(config.db_path)
    set_db(db)
    set_github_client(GitHubClient(config.github_token))
    agent = create_agent(config, [analyze_profiles])

    if user:
        console.print(f"[bold]Building profile for {user}...[/bold]")
        build_single_profile(config, agent, user)
        console.print(f"[green]Profile built for {user}[/green]")
    else:
        console.print("[bold]Building profiles for all team members...[/bold]")
        profiles = build_profiles(config, agent)
        console.print(
            f"[green]Built profiles for {len(profiles)} members[/green]"
        )


@cli.command()
@click.option("--verify", is_flag=True, help="Verify issue availability")
@click.pass_context
def scout(ctx, verify):
    """Run a full scout cycle."""
    from oss_scout.agent import create_agent
    from oss_scout.config import load_config
    from oss_scout.db import get_db
    from oss_scout.github_client import GitHubClient
    from oss_scout.pipeline.orchestrator import run_full_scout
    from oss_scout.tools.db_tools import set_db
    from oss_scout.tools.github_tools import set_github_client
    from oss_scout.tools.llm_tools import analyze_profiles

    config = load_config(ctx.obj["config_path"])
    db = get_db(config.db_path)
    set_db(db)
    set_github_client(GitHubClient(config.github_token))
    agent = create_agent(config, [analyze_profiles])

    console.print("[bold]Running full scout cycle...[/bold]")
    recommendations = run_full_scout(config, agent, db)

    from oss_scout.display import display_recommendations

    display_recommendations(recommendations)
    console.print("[green]Scout cycle complete.[/green]")


@cli.command()
@click.option("--interval", default=6, type=int, help="Hours between runs")
@click.pass_context
def daemon(ctx, interval):
    """Run scout continuously."""
    from oss_scout.agent import create_agent
    from oss_scout.config import load_config
    from oss_scout.db import get_db
    from oss_scout.github_client import GitHubClient
    from oss_scout.pipeline.orchestrator import run_daemon
    from oss_scout.tools.db_tools import set_db
    from oss_scout.tools.github_tools import set_github_client
    from oss_scout.tools.llm_tools import analyze_profiles

    config = load_config(ctx.obj["config_path"])
    config.daemon_interval_hours = interval
    db = get_db(config.db_path)
    set_db(db)
    set_github_client(GitHubClient(config.github_token))
    agent = create_agent(config, [analyze_profiles])

    console.print(
        f"[bold]Starting daemon mode (every {interval}h). "
        f"Press Ctrl+C to stop.[/bold]"
    )
    run_daemon(config, agent, db)


@cli.command()
@click.option("--member", default=None, help="Filter by member")
@click.option("--min-score", default=0, type=float, help="Minimum score threshold")
@click.option("--limit", default=10, type=int, help="Max results per member")
@click.pass_context
def results(ctx, member, min_score, limit):
    """View cached recommendation results."""
    import json

    from oss_scout.config import load_config
    from oss_scout.db import get_db
    from oss_scout.display import display_results_table
    from oss_scout.tools.db_tools import get_scored_opportunities, set_db

    config = load_config(ctx.obj["config_path"])
    db = get_db(config.db_path)
    set_db(db)

    results_json = get_scored_opportunities(
        member=member or "", limit=limit, min_score=min_score
    )
    results_data = json.loads(results_json)
    display_results_table(results_data)
