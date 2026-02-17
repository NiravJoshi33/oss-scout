"""Tests for CLI entry point."""

from click.testing import CliRunner

from oss_scout.cli import cli


def test_cli_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "OSS Scout" in result.output


def test_cli_shows_all_commands():
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])

    assert "build-profile" in result.output
    assert "scout" in result.output
    assert "daemon" in result.output
    assert "results" in result.output
