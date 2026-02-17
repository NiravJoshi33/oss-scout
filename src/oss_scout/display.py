"""Rich terminal output formatting."""

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()


def display_recommendations(recommendations: dict) -> None:
    """Render per-member recommendation panels matching PRD output format."""
    if not recommendations:
        console.print("[yellow]No recommendations generated.[/yellow]")
        return

    for username, opps in recommendations.items():
        if not opps:
            continue

        lines = []
        for i, opp in enumerate(opps, 1):
            score = opp.get("overall_score", 0)
            repo = opp.get("repo", "")
            number = opp.get("issue_number", "")
            title = opp.get("title", "")
            url = opp.get("url", "")
            approach = opp.get("approach_suggestion", "")
            availability = opp.get("availability_status", "unknown")

            score_color = (
                "green" if score >= 80 else "yellow" if score >= 60 else "red"
            )

            entry = Text()
            entry.append(f"  #{i} ", style="bold")
            entry.append(f"[{score}/100] ", style=f"bold {score_color}")
            entry.append(f"{repo}#{number}\n", style="bold cyan")
            entry.append(f'  "{title}"\n', style="italic")
            entry.append(
                f"  Skill: {opp.get('skill_match', 0):.0f} | "
                f"Repo: {opp.get('repo_reputation', 0):.0f} | "
                f"Blockchain: {opp.get('blockchain_relevance', 0):.0f} | "
                f"Vis: {opp.get('visibility', 0):.0f}\n"
            )
            entry.append(
                f"  Effort: {opp.get('effort_estimate', '?')} | "
                f"Available: {'yes' if availability == 'available' else 'no'}\n"
            )
            if approach:
                entry.append(f"  -> {approach}\n", style="dim")
            if url:
                entry.append(f"  {url}", style="underline blue")
            lines.append(entry)

        separator = Text("\n\n")
        body = separator.join(lines) if lines else Text("No opportunities found")

        console.print(
            Panel(
                body,
                title=f"Opportunities for {username}",
                box=box.DOUBLE,
                expand=True,
            )
        )
        console.print()


def display_results_table(results: list[dict]) -> None:
    """Render scored opportunities as a Rich table (for `results` command)."""
    if not results:
        console.print("[yellow]No results found. Run 'oss-scout scout' first.[/yellow]")
        return

    table = Table(
        title="Scored Opportunities",
        box=box.ROUNDED,
        show_lines=True,
    )
    table.add_column("Member", style="cyan")
    table.add_column("Score", justify="right", style="bold")
    table.add_column("Issue", style="blue")
    table.add_column("Effort")
    table.add_column("Reasoning", max_width=50)

    for r in results:
        score = r.get("overall_score", 0)
        score_style = (
            "green" if score >= 80 else "yellow" if score >= 60 else "red"
        )
        table.add_row(
            r.get("member", ""),
            f"[{score_style}]{score:.0f}[/{score_style}]",
            f"{r.get('repo', '')}#{r.get('issue_number', '')}",
            r.get("effort_estimate", ""),
            r.get("reasoning", "")[:100],
        )

    console.print(table)
