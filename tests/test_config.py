"""Tests for configuration loading."""

from oss_scout.config import load_config


def test_load_config_parses_team_members(sample_settings_path, sample_env_path):
    config = load_config(sample_settings_path, sample_env_path)

    assert len(config.team) == 3
    assert config.team[0].github == "alice-dev"
    assert config.team[1].github == "bob-dev"
    assert config.team[2].github == "carol-dev"


def test_load_config_parses_overrides(sample_settings_path, sample_env_path):
    config = load_config(sample_settings_path, sample_env_path)

    alice = config.team[0]
    assert "Solidity" in alice.overrides.extra_languages
    assert "Vyper" in alice.overrides.extra_languages
    assert "smart-contracts" in alice.overrides.domains
    assert alice.overrides.experience_level == "senior"
    assert alice.overrides.notes == "Deep EVM knowledge"


def test_load_config_handles_no_overrides(sample_settings_path, sample_env_path):
    config = load_config(sample_settings_path, sample_env_path)

    carol = config.team[2]
    assert carol.overrides.extra_languages == []
    assert carol.overrides.domains == []
    assert carol.overrides.experience_level is None
    assert carol.overrides.notes is None


def test_load_config_reads_env_secrets(sample_settings_path, sample_env_path):
    config = load_config(sample_settings_path, sample_env_path)

    assert config.github_token == "ghp_test123"
    assert config.openrouter_api_key == "sk-or-test456"


def test_load_config_reads_target_repos(sample_settings_path, sample_env_path):
    config = load_config(sample_settings_path, sample_env_path)

    assert "foundry-rs/foundry" in config.target_repos
    assert "ethereum/go-ethereum" in config.target_repos
    assert len(config.target_repos) == 2


def test_load_config_reads_custom_values(sample_settings_path, sample_env_path):
    config = load_config(sample_settings_path, sample_env_path)

    assert config.trending_min_stars == 100
    assert config.issue_max_age_days == 60


def test_load_config_applies_defaults(sample_settings_path, sample_env_path):
    config = load_config(sample_settings_path, sample_env_path)

    assert config.profile_stale_days == 7
    assert config.score_stale_days == 7
    assert config.enrichment_top_n == 50
    assert config.scoring_batch_size == 5
    assert config.daemon_interval_hours == 6
    assert config.openrouter_model == "openai/gpt-4o"
    assert config.db_path == "oss_scout.db"
