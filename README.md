# OSS Scout

An AI-powered agent that discovers open-source contribution opportunities tailored to your team's skills, experience, and interests.

OSS Scout analyzes GitHub profiles, crawls repositories for open issues, scores them against team member strengths using an LLM, and delivers ranked recommendations with actionable approach suggestions.

## How It Works

```
Build Profiles ──> Discover Issues ──> Score Matches ──> Rank & Recommend
     │                   │                   │                   │
  GitHub API +      Target repos +       LLM scores         LLM ranks
  LLM analysis      Trending repos       each issue vs      by strategic
  of skills         + enrichment         each member        fit & impact
```

**Phase 0 - Build Profiles:** Fetches each team member's GitHub repos, PRs, and languages. An LLM analyzes these alongside any manual overrides to produce a structured skill profile.

**Phase 1 - Discover Issues:** Crawls your target repositories and trending repos for open issues. Top candidates are enriched with comment threads, linked PR status, and availability checks.

**Phase 2 - Score Issues:** Each enriched issue is scored against every team member across five dimensions (skill match, repo reputation, blockchain relevance, visibility, effort) using direct LLM calls.

**Phase 3 - Rank & Recommend:** The LLM ranks scored issues per member, considering strategic sequencing, maintainer responsiveness, and contribution diversity. Outputs actionable recommendations with approach suggestions.

## Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- A [GitHub personal access token](https://github.com/settings/tokens) with `repo` (read) and `read:user` scopes
- An [OpenRouter API key](https://openrouter.ai/keys)

## Installation

```bash
# Clone the repository
git clone https://github.com/niravjoshi33/oss-scout.git
cd oss-scout

# Install with uv (recommended)
uv sync

# Or install with pip
pip install -e ".[dev]"
```

## Configuration

OSS Scout requires two configuration files: `.env` for secrets and `settings.yaml` for everything else.

### 1. Environment Variables

```bash
cp .env.example .env
```

Edit `.env` with your tokens:

```env
# GitHub personal access token (required)
# Create at: https://github.com/settings/tokens
# Needs: repo (read), read:user scopes
GITHUB_TOKEN=ghp_your_token_here

# OpenRouter API key (required)
# Create at: https://openrouter.ai/keys
OPENROUTER_API_KEY=sk-or-your_key_here
```

### 2. Settings File

```bash
cp settings.example.yaml settings.yaml
```

Edit `settings.yaml` to configure your team and target repos:

```yaml
# Team members to find opportunities for
team:
  - github: "alice-dev"
    overrides:
      extra_languages: ["Solidity", "Vyper"]
      domains: ["smart-contracts", "DeFi", "auditing"]
      experience_level: "senior"
      notes: "Led audit of Uniswap v3 fork, deep EVM knowledge"

  - github: "bob-dev"
    overrides:
      extra_languages: ["Cairo"]
      domains: ["frontend", "starknet"]

  - github: "carol-dev"
    # No overrides: agent infers everything from GitHub activity

# Repositories to crawl for issues
target_repos:
  - "ethereum/go-ethereum"
  - "foundry-rs/foundry"
  - "tokio-rs/tokio"
```

### Team Member Overrides

All overrides are optional. When omitted, OSS Scout infers skills entirely from GitHub activity.

| Field              | Type            | Description                                              |
| ------------------ | --------------- | -------------------------------------------------------- |
| `extra_languages`  | list of strings | Languages not well-represented in GitHub profile         |
| `domains`          | list of strings | Areas of expertise (e.g., "smart-contracts", "frontend") |
| `experience_level` | string          | `"junior"`, `"mid"`, or `"senior"`                       |
| `notes`            | string          | Free-form context for the LLM to consider                |

### Tuning Parameters

All optional. Add to the root of `settings.yaml` to override defaults.

| Parameter               | Default           | Description                                                |
| ----------------------- | ----------------- | ---------------------------------------------------------- |
| `trending_min_stars`    | `50`              | Minimum stars for trending repo discovery                  |
| `issue_max_age_days`    | `90`              | Maximum issue age (days) to consider                       |
| `profile_stale_days`    | `7`               | Days before profiles are refreshed                         |
| `score_stale_days`      | `7`               | Days before scores are considered stale                    |
| `enrichment_top_n`      | `50`              | Number of top candidate issues to enrich with comments/PRs |
| `scoring_batch_size`    | `5`               | Issues per LLM scoring batch (lower = fewer token errors)  |
| `daemon_interval_hours` | `6`               | Hours between daemon runs                                  |
| `openrouter_model`      | `"openai/gpt-4o"` | LLM model ID on [OpenRouter](https://openrouter.ai/models) |
| `db_path`               | `"oss_scout.db"`  | Path to the SQLite database file                           |

## Usage

### Build Team Profiles

Build skill profiles for all team members from GitHub data + LLM analysis:

```bash
oss-scout build-profile
```

Build for a single member:

```bash
oss-scout build-profile --user alice-dev
```

Profiles are cached in the database and only rebuilt when stale (older than `profile_stale_days`).

### Run a Full Scout Cycle

Runs all four phases end-to-end: profiles, discovery, scoring, and ranking:

```bash
oss-scout scout
```

With issue availability verification (checks for claimed issues via comment scanning):

```bash
oss-scout scout --verify
```

### View Results

View cached recommendations from the database:

```bash
# All results
oss-scout results

# Filter by member
oss-scout results --member alice-dev

# Filter by minimum score
oss-scout results --min-score 70

# Limit results per member
oss-scout results --limit 5
```

Output is a formatted table with columns: Member, Score, Issue, Effort, and Reasoning.

### Run as a Daemon

Continuously run scout cycles at a configurable interval:

```bash
# Run every 6 hours (default)
oss-scout daemon

# Run every 12 hours
oss-scout daemon --interval 12
```

Press `Ctrl+C` for graceful shutdown (completes the current cycle before stopping).

### Global Options

```bash
# Use a different settings file
oss-scout --config /path/to/settings.yaml scout

# Enable debug logging
oss-scout --verbose scout
```

## Scoring Dimensions

Each issue is scored 0-100 against each team member on five weighted dimensions:

| Dimension            | Weight | What It Measures                                          |
| -------------------- | ------ | --------------------------------------------------------- |
| Skill Match          | 30%    | Language, domain, and complexity alignment                |
| Repo Reputation      | 20%    | Stars, ecosystem importance, maintainer activity          |
| Blockchain Relevance | 20%    | Chain-core (90+), tooling (70-90), non-blockchain (10-30) |
| Visibility           | 15%    | Career value from having the contribution merged          |
| Effort               | 15%    | Medium effort favored (80-100), low (60-80), high (40-70) |

**Overall Score** = weighted sum of all five dimensions.

## Architecture

```
src/oss_scout/
├── cli.py                    # Click CLI commands
├── config.py                 # YAML + env config loading
├── agent.py                  # smolagents agent & model setup
├── db.py                     # SQLite schema & initialization
├── display.py                # Rich terminal output
├── github_client.py          # Async httpx client with rate limiting
├── pipeline/
│   ├── orchestrator.py       # Full scout cycle & daemon loop
│   ├── profiles.py           # Profile building (agent + LLM)
│   ├── discovery.py          # Issue crawling & enrichment
│   ├── scoring.py            # LLM scoring (direct model calls)
│   └── ranking.py            # LLM ranking (direct model calls)
└── tools/
    ├── github_tools.py       # 7 GitHub API tools
    ├── db_tools.py           # 4 database persistence tools
    └── llm_tools.py          # LLM-powered analysis tools
```

### Key Design Decisions

- **Hybrid agent architecture:** Profile building uses a smolagents `ToolCallingAgent` for flexible multi-step reasoning. Scoring and ranking use direct `model.generate()` calls for predictable, batched JSON output.
- **OpenRouter backend:** Uses `OpenAIServerModel` pointed at OpenRouter, giving access to any model on the platform.
- **Async GitHub client:** All GitHub API calls go through an async httpx client with automatic rate limiting, exponential backoff, pagination, and redirect handling.
- **SQLite persistence:** All profiles, discovered issues, scores, and run history are stored locally. Smart staleness checks avoid redundant API calls.
- **Tools return JSON strings:** All smolagents tools return serialized JSON for maximum compatibility with the tool-calling protocol.

## Database

OSS Scout stores all data in a local SQLite database (`oss_scout.db` by default). Four tables are created automatically:

| Table                  | Primary Key                    | Purpose                                                |
| ---------------------- | ------------------------------ | ------------------------------------------------------ |
| `member_profiles`      | `github_user`                  | Cached skill profiles (raw GitHub data + LLM analysis) |
| `discovered_issues`    | `(repo, issue_number)`         | Crawled and enriched issues                            |
| `scored_opportunities` | `(repo, issue_number, member)` | Per-member scores for each issue                       |
| `agent_runs`           | `id`                           | Run history with timestamps and counts                 |

The database is fully managed by the tool and requires no manual setup.

## Development

### Setup

```bash
# Install with dev dependencies
uv sync --extra dev
```

### Running Tests

```bash
# Run all tests
uv run pytest

# Verbose output
uv run pytest -v

# Run a specific test file
uv run pytest tests/test_pipeline_scoring.py

# Run tests matching a keyword
uv run pytest -k "test_score"
```

Tests use mocked GitHub API responses (via `respx`) and mock LLM agents/models, so no API keys are needed to run them.

### Test Structure

```
tests/
├── conftest.py                  # Shared fixtures (MockAgent, MockModel, sample configs)
├── fixtures/
│   └── sample_settings.yaml     # Test settings file
├── test_config.py               # Config loading & parsing
├── test_db.py                   # Database initialization
├── test_cli.py                  # CLI commands
├── test_github_client.py        # GitHub API client (respx mocks)
├── test_tools_github.py         # GitHub tools
├── test_tools_db.py             # Database tools
├── test_pipeline_profiles.py    # Profile building pipeline
├── test_pipeline_discovery.py   # Issue discovery pipeline
├── test_pipeline_scoring.py     # Scoring pipeline
└── test_integration_full_run.py # Full end-to-end cycle
```

### Linting

```bash
uv run ruff check src/ tests/
uv run ruff format src/ tests/
```

## Choosing a Model

OSS Scout works with any model available on [OpenRouter](https://openrouter.ai/models). Set the `openrouter_model` field in `settings.yaml`:

```yaml
# High quality (recommended for production)
openrouter_model: "openai/gpt-4o"

# Budget-friendly (may produce occasional JSON parse errors)
openrouter_model: "openai/gpt-oss-20b"

# Anthropic
openrouter_model: "anthropic/claude-sonnet-4"
```

Larger models produce more reliable JSON output for scoring and ranking. If you see JSON parse errors in the output, try a larger model or reduce `scoring_batch_size`.

## Tips

- **Start small:** Begin with 3-5 target repos and 1-2 team members to validate your setup before scaling up.
- **Tune batch size:** If scoring fails with context length errors, lower `scoring_batch_size` (e.g., to 3).
- **Lower enrichment for faster runs:** Set `enrichment_top_n: 10` for quicker test cycles.
- **Profile overrides matter:** The LLM can only see what's public on GitHub. Use `extra_languages`, `domains`, and `notes` to fill in gaps.
- **Check availability:** Use `--verify` with `scout` to filter out issues that are already claimed or have open PRs.
- **Database is portable:** The `.db` file can be copied, backed up, or inspected with any SQLite tool.

## License

MIT
