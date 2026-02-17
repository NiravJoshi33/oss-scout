# OSS Scout — Product Requirements Document

**Version:** 1.0
**Date:** February 6, 2026
**Status:** Draft
**Classification:** Internal

---

## 1. Executive Summary

OSS Scout is an AI-powered agent that autonomously discovers, evaluates, and recommends open-source contribution opportunities tailored to individual team members. Its primary goal is to help the team build credibility in the blockchain and web3 ecosystem through strategic, high-visibility open-source contributions.

The agent operates on a hybrid architecture: deterministic Python pipelines handle data collection, filtering, and state management, while an LLM-powered agent (via smolagents + OpenRouter) handles the reasoning-intensive tasks of profile analysis, issue-to-skill matching, and generating actionable recommendations.

> **Core Value Proposition:** Most teams want to contribute to open source but never do because discovery is manual and tedious. OSS Scout removes that friction by continuously surfacing personalized, high-signal opportunities for each team member, complete with strategic context and suggested approaches.

---

## 2. Problem Statement

Contributing to open source, particularly in the blockchain ecosystem, is one of the most effective ways to build technical credibility. Contributions are public, verifiable, and demonstrate real competence. However, teams face several barriers:

- **Discovery is manual and time-consuming** — finding the right issues across dozens of repos requires hours of browsing.
- **Matching is imprecise** — not every open issue is a good fit for every developer. Skills, experience level, and strategic value all matter.
- **Context is hidden** — an issue's title and labels rarely tell the full story. Discussion threads, prior PR attempts, and maintainer preferences are critical.
- **Availability is uncertain** — issues may appear open but are already claimed, stale, or blocked.
- **Opportunities expire** — high-value issues get picked up quickly. Delayed discovery means missed opportunities.

OSS Scout solves all of these by automating the entire discovery-to-recommendation pipeline, running continuously, and delivering personalized recommendations to each team member.

---

## 3. Goals and Non-Goals

### 3.1 Goals

- Provide each team member with a personalized, ranked list of contribution opportunities matching their individual skills and experience.
- Prioritize blockchain/web3 repositories while also surfacing high-visibility general open-source opportunities.
- Minimize LLM costs by using a hybrid architecture: hardcoded pipelines for mechanical tasks, LLM reasoning only where it adds genuine value.
- Run autonomously on a configurable schedule with minimal human intervention.
- Support manual skill overrides to account for knowledge not reflected in GitHub profiles.
- Provide actionable output including suggested approaches and strategic context, not just scores.

### 3.2 Non-Goals

- The agent will **NOT** automatically create pull requests or write code. Humans make all contributions. AI-generated PRs are actively filtered by many maintainers and would hurt credibility.
- The agent will **NOT** post comments on GitHub issues on behalf of team members.
- The agent will **NOT** replace human judgment on whether to pursue a contribution. It recommends; humans decide.
- Real-time notifications are out of scope for v1. Notifications will be added in a future iteration (Slack, Discord).

---

## 4. Target Users

The primary users are software development teams (2–15 members) seeking to build credibility in the blockchain/web3 ecosystem through open-source contributions. Each team member has a distinct skill profile, and the agent must account for individual strengths and experience levels.

### 4.1 User Personas

**Team Lead / Engineering Manager**
- Wants a high-level view of contribution opportunities across the team.
- Cares about strategic value: which repos and contributions will build the most credibility.
- Configures target repos, team members, and scoring weights.

**Individual Developer**
- Wants to see opportunities that match their specific skills and interests.
- Needs enough context to evaluate an issue quickly (under 2 minutes per recommendation).
- Values suggested approaches and first steps to reduce the barrier to starting.

---

## 5. System Architecture

### 5.1 Hybrid Design Principle

The system follows a strict separation: deterministic operations (API calls, filtering, state management) are handled by hardcoded Python functions, while reasoning-intensive tasks (profile analysis, scoring, recommendations) are delegated to the LLM agent via smolagents. This minimizes LLM costs while maximizing the quality of recommendations.

| Layer | Implementation | Rationale |
|---|---|---|
| Data Collection | Hardcoded Python (GitHub API via httpx) | Deterministic, no reasoning needed |
| Filtering & Dedup | Hardcoded Python (rules + heuristics) | Pattern matching, no LLM value-add |
| Availability Check | Hardcoded Python (comment scanning, PR detection) | Regex/heuristics are sufficient |
| Profile Analysis | LLM via smolagents | Requires interpretation of skills and patterns |
| Issue Scoring | LLM via smolagents (batched) | Core value: matching + contextual reasoning |
| Ranking & Recs | LLM via smolagents | Cross-issue patterns, strategic advice |
| State / Persistence | SQLite | Zero-setup, embedded, sufficient scale |
| Output / Rendering | Rich CLI (future: Slack/Discord) | Immediate feedback, no infra needed |

### 5.2 Tech Stack

- **Runtime:** Python 3.11+
- **Agent Framework:** smolagents (HuggingFace) — lightweight, code-agent paradigm, native OpenRouter support
- **LLM Provider:** OpenRouter (model: openai/oss-120b or equivalent)
- **GitHub Integration:** GitHub REST API via httpx (authenticated, 5,000 requests/hour)
- **Persistence:** SQLite (via sqlite-utils)
- **CLI:** Click (commands) + Rich (formatted output)
- **Config:** YAML (settings) + .env (secrets)

### 5.3 Flow Diagram

```
┌─────────────── HARDCODED (Python) ───────────────┐
│                                                   │
│  1. Load config + member profiles from DB/cache   │
│     If stale (>7 days), re-fetch from GitHub      │
│     Merge with YAML overrides                     │
│                                                   │
│  2. Crawl target repos                            │
│     For each repo:                                │
│       - fetch open issues (GitHub API)            │
│       - filter: unassigned, <90 days old          │
│       - skip already-scored (unless >7 days old)  │
│                                                   │
│  3. Pre-filter candidates                         │
│     - Remove issues with 0 body text              │
│     - Remove issues labeled "wontfix", "blocked"  │
│     - Deduplicate                                 │
│     → Produces ~30-50 candidate issues            │
│                                                   │
│  4. Enrich candidates (top N only)                │
│     - Fetch comment threads                       │
│     - Check for linked/closed PRs                 │
│     - Availability heuristics (pattern matching)  │
│     → Annotate each issue with context            │
│                                                   │
└───────────────────────┬───────────────────────────┘
                        │
                        ▼
┌─────────────── AGENT (smolagents) ───────────────┐
│                                                   │
│  Input:                                           │
│    - Member profiles (analyzed + overrides)        │
│    - Enriched candidate issues                    │
│                                                   │
│  Tool: analyze_profiles                           │
│    1 LLM call, batched for all members            │
│                                                   │
│  Tool: score_issues_batch                         │
│    5-6 issues × all members per call              │
│    ~6-8 LLM calls for 30 issues                  │
│                                                   │
│  Tool: rank_and_recommend                         │
│    Per-member ranked list, 1 LLM call             │
│                                                   │
│  Total: ~8-10 LLM calls per full run              │
│                                                   │
└───────────────────────┬───────────────────────────┘
                        │
                        ▼
┌─────────────── HARDCODED (Python) ───────────────┐
│                                                   │
│  5. Save scores to SQLite                         │
│  6. Render per-member CLI output                  │
│  7. (Future) Send to Slack/Discord                │
│                                                   │
└───────────────────────────────────────────────────┘
```

---

## 6. Execution Flow

Each agent run follows a structured pipeline with clear handoffs between the hardcoded and LLM layers.

### Phase 0: Team Profile Construction

**Trigger:** First run, or when profiles are older than 7 days, or on explicit `build-profile` command.

**Hardcoded Steps:**
- For each team member, fetch from GitHub API: repositories owned/contributed to, recent PRs (merged and open), language usage across repos, and inferred domains from repo topics and descriptions.
- Merge with YAML overrides (extra_languages, domains, experience_level, notes).

**LLM Step (1 call, all members batched):**
- Agent receives raw GitHub data + overrides for all members.
- Produces a structured profile per member: primary/secondary languages, domains, blockchain experience level, contribution types, complexity level, and notable keywords.
- Profiles are saved to SQLite for reuse across runs.

### Phase 1: Discovery (Hardcoded)

**Target Repo Crawl:**
- Iterate through all repos in config. For each, fetch open issues updated within the last 90 days (configurable).
- Filter out: issues with assignees, issues labeled "wontfix" / "blocked" / "duplicate", issues with empty bodies, pull requests returned by the issues endpoint.

**Trending Repo Discovery:**
- Search GitHub for recently active blockchain/web3 repos not in the target list, filtered by the team's known languages.
- For repos exceeding a minimum star threshold (configurable, default 50), fetch their issues and add to the candidate pool.

**Enrichment (Top N Candidates Only):**
- For the top 30–50 candidates (by recency and label relevance), fetch: full comment threads, linked/closed PRs, and repo metadata (stars, topics, contributor count).
- Run availability heuristics: scan recent comments for claim signals ("I'm working on this", "I'll submit a PR", etc.), check for open PRs linked to the issue.
- Annotate each issue with enrichment data before passing to the agent.

### Phase 2: Scoring (LLM, Batched)

**Input:** All member profiles + 30–50 enriched candidate issues.

**Method:** Issues are batched in groups of 5–6. Each batch is scored against ALL team members in a single LLM call.

**Score Matrix Output:**

For each issue, the agent produces a score per team member:

```json
{
  "issue": "foundry-rs/foundry#7823",
  "scores": {
    "alice": { "score": 92, "reasoning": "Perfect Rust match, worked on similar testing infra" },
    "bob":   { "score": 25, "reasoning": "Wrong language entirely, no Rust experience" },
    "carol": { "score": 61, "reasoning": "Knows Rust basics but this needs deep macro knowledge" }
  },
  "effort": "medium",
  "blockchain_relevance": 85,
  "strategic_value": "high"
}
```

Issues can appear in multiple members' recommendation lists. The same issue may be an excellent fit for more than one person, and artificially excluding overlap would reduce the quality of recommendations.

**Scoring Dimensions:**

| Dimension | Weight | Description |
|---|---|---|
| Skill Match | 30% | How well the issue's requirements match the member's languages, domains, and experience level. |
| Repo Reputation | 20% | Stars, ecosystem importance, maintainer quality. A fix to go-ethereum weighs more than a fix to a 50-star utility. |
| Blockchain Relevance | 20% | Core chain repos score 90+, developer tooling 70–90, non-blockchain 10–30. |
| Visibility | 15% | How much credibility a contribution earns. High-traffic repos with active communities score higher. |
| Effort | 15% | Favors medium-effort issues (80–100). Low-effort scores 60–80, high-effort 40–70. |

### Phase 3: Ranking and Recommendations (LLM, 1 Call)

**Input:** Complete score matrix for all issues and members.

**Output:** Per-member ranked list with scores and brief approach suggestions.

The agent considers cross-issue patterns during ranking. For example, it may notice that tackling issue A first makes issue B easier, or that a particular repo's maintainer is especially responsive, making contributions there more likely to be merged quickly.

### Phase 4: Continuous Monitoring (Daemon Mode)

- Runs on a configurable interval (default: every 6 hours).
- Checks previously scored issues for status changes: closed, assigned, new comments claiming the issue.
- Discovers new issues since the last run (using the GitHub API's `since` parameter).
- Re-ranks only when new information changes the picture. Does not re-output unchanged results.
- Detects stale profiles (>7 days) and triggers a rebuild.

---

## 7. Team Member Configuration

Team members are configured in `settings.yaml`. Each member requires a GitHub username. Optional overrides allow specifying skills, domains, and context not reflected in their public GitHub profile.

### Configuration Schema

```yaml
team:
  - github: "alice-dev"
    overrides:                         # All fields optional
      extra_languages: ["Solidity", "Vyper"]
      domains: ["smart-contracts", "DeFi", "auditing"]
      experience_level: "senior"        # junior | mid | senior
      notes: "Led audit of Uniswap v3 fork, deep EVM knowledge"

  - github: "bob-dev"
    overrides:
      extra_languages: ["Cairo"]
      domains: ["frontend", "starknet"]

  - github: "carol-dev"
    # No overrides: agent infers everything from GitHub activity
```

### Override Behavior

- **extra_languages:** Added to the languages detected from GitHub. Does not replace them.
- **domains:** Merged with inferred domains. If provided, these are given higher confidence than inferred ones.
- **experience_level:** Overrides the LLM's assessment. Useful when GitHub activity doesn't reflect actual seniority.
- **notes:** Free-text context injected into the LLM's profile analysis prompt. Use for knowledge that can't be captured structurally.

---

## 8. Tool Specifications

The following tools form the agent's toolkit. Each is implemented as a Python function decorated with smolagents' `@tool` decorator.

### 8.1 Hardcoded Tools (No LLM)

| Tool | Input | Output |
|---|---|---|
| `fetch_user_contributions` | GitHub username | Repos, PRs, languages, inferred domains |
| `fetch_repo_issues` | Repo name, filters (age, labels) | List of open issues with metadata |
| `fetch_issue_comments` | Repo, issue number | Comment thread with authors and dates |
| `check_linked_prs` | Repo, issue number | Open/closed PRs linked to the issue |
| `fetch_repo_info` | Repo name | Stars, language, topics, health indicators |
| `search_trending_repos` | Language, topic filters | List of repos not in target config |
| `check_issue_availability` | Repo, issue number | Available / claimed / has_open_pr status |
| `save_team_profile` | Username, profile data | Persisted to SQLite |
| `get_team_profile` | Username | Cached profile or null if stale |
| `save_scored_opportunity` | Score matrix entry | Persisted to SQLite |
| `get_scored_opportunities` | Member (optional), limit, min score | Ranked list of scored issues |

### 8.2 LLM-Powered Tools (via smolagents)

| Tool | Input | Output |
|---|---|---|
| `analyze_profiles` | Raw GitHub data + YAML overrides for all members | Structured profile per member: languages, domains, blockchain experience, complexity level, keywords |
| `score_issues_batch` | 5–6 enriched issues + all member profiles | Score matrix: { issue → { member → score + reasoning } } |
| `rank_and_recommend` | All scores for all members | Per-member ranked list with approach suggestions |

---

## 9. Cost Model

The hybrid architecture keeps LLM costs minimal.

### Per-Run Budget

| LLM Call | Count | Est. Output Tokens | Notes |
|---|---|---|---|
| Profile Analysis | 1 | ~800 | All members batched in 1 call |
| Issue Scoring (batched) | 6–8 | ~1,000 each | 5–6 issues per batch, all members |
| Ranking & Recommendations | 1 | ~1,200 | Per-member ranked output |
| **TOTAL PER RUN** | **8–10** | **~9,000** | |

> **Monthly Cost Estimate:** At 4 runs per day with a 120B model on OpenRouter, estimated cost is approximately **$3–4 per month**. This scales linearly with team size and number of target repos.

---

## 10. Data Model (SQLite)

### 10.1 member_profiles

| Column | Type | Description |
|---|---|---|
| `github_user` | TEXT PK | GitHub username (unique) |
| `raw_data` | JSON | Raw GitHub API data + YAML overrides |
| `analyzed_profile` | JSON | LLM-analyzed structured profile |
| `built_at` | DATETIME | Timestamp for staleness detection |

### 10.2 discovered_issues

| Column | Type | Description |
|---|---|---|
| `repo` + `issue_number` | TEXT + INT (PK) | Composite key |
| `title`, `url`, `labels`, `body` | TEXT / JSON | Issue metadata and content |
| `state`, `assignee` | TEXT | Current issue state and assignee |
| `comments_data` | JSON | Enriched comment thread (fetched for top candidates) |
| `linked_prs` | JSON | Open/closed PRs associated with this issue |
| `availability_status` | TEXT | available / claimed / has_open_pr |

### 10.3 scored_opportunities

| Column | Type | Description |
|---|---|---|
| `repo` + `issue_number` + `member` | COMPOSITE PK | One row per issue per member |
| `overall_score` | REAL | Weighted composite score (0–100) |
| `skill_match` | REAL | Per-dimension score |
| `repo_reputation` | REAL | Per-dimension score |
| `blockchain_relevance` | REAL | Per-dimension score |
| `visibility` | REAL | Per-dimension score |
| `effort_estimate` | TEXT | low / medium / high |
| `effort_score` | REAL | Per-dimension score |
| `reasoning` | TEXT | LLM's explanation of why this score |
| `approach_suggestion` | TEXT | Brief suggested approach for the member |
| `scored_at` | DATETIME | For staleness detection |

### 10.4 agent_runs

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-increment |
| `started_at` | DATETIME | Run start time |
| `finished_at` | DATETIME | Run end time |
| `issues_discovered` | INTEGER | Count of new issues found |
| `issues_scored` | INTEGER | Count of issues scored this run |
| `status` | TEXT | running / completed / failed |

---

## 11. CLI Interface

```bash
# Build/rebuild team profiles
oss-scout build-profile
oss-scout build-profile --user alice-dev    # Single member

# Run a full scout cycle
oss-scout scout
oss-scout scout --verify                    # Also verify availability

# Run continuously
oss-scout daemon --interval 6

# View cached results
oss-scout results
oss-scout results --member alice-dev         # Single member
oss-scout results --min-score 70             # Score threshold
oss-scout results --limit 5                  # Top N per member
```

---

## 12. Output Format

The CLI renders a per-member view with Rich formatting. Each opportunity shows the score, key dimensions, and a brief approach suggestion.

```
╔══════════════════════════════════════════════════════════════╗
║  Opportunities for alice-dev (Rust, Solidity)               ║
╠══════════════════════════════════════════════════════════════╣
║  #1 [92/100] foundry-rs/foundry#7823                        ║
║  "Add support for custom invariant test reporters"          ║
║  Skill: 95 | Repo: 88 | Blockchain: 85 | Vis: 90           ║
║  Effort: medium | Available: yes                            ║
║  → Start from closed PR #7801, fix edge cases               ║
║    mentioned in review. Comment first to claim.             ║
║  https://github.com/foundry-rs/foundry/issues/7823          ║
╠══════════════════════════════════════════════════════════════╣
║  Opportunities for bob-dev (TypeScript, React)              ║
╠══════════════════════════════════════════════════════════════╣
║  #1 [91/100] wevm/viem#1205                                 ║
║  "Add support for custom chain serializers"                 ║
║  Skill: 93 | Repo: 82 | Blockchain: 78 | Vis: 85           ║
║  Effort: medium | Available: yes                            ║
║  → Straightforward feature add. Check existing serializer   ║
║    patterns in src/chains/ for reference.                   ║
║  https://github.com/wevm/viem/issues/1205                   ║
╠══════════════════════════════════════════════════════════════╣
║  Opportunities for carol-dev (Go, Python)                   ║
╠══════════════════════════════════════════════════════════════╣
║  #1 [88/100] ethereum/go-ethereum#29451                     ║
║  "Fix memory leak in trie pruning during snap sync"         ║
║  Skill: 90 | Repo: 95 | Blockchain: 92 | Vis: 88           ║
║  Effort: medium | Available: yes                            ║
║  → Deep systems work. Review the trie package tests first.  ║
║    High credibility contribution if done well.              ║
║  https://github.com/ethereum/go-ethereum/issues/29451       ║
╚══════════════════════════════════════════════════════════════╝
```

---

## 13. Default Target Repositories

The agent ships with a curated list of high-value blockchain/web3 repositories. Users can add, remove, or override these in `settings.yaml`.

| Category | Repositories |
|---|---|
| **L1/L2 Chains** | ethereum/go-ethereum, ethereum/solidity, solana-labs/solana, paritytech/polkadot-sdk, cosmos/cosmos-sdk, aptos-labs/aptos-core, MystenLabs/sui, starkware-libs/cairo, matter-labs/zksync-era, ethereum-optimism/optimism |
| **DeFi Protocols** | Uniswap/v4-core, aave/aave-v3-core, compound-finance/compound-protocol |
| **Developer Tooling** | foundry-rs/foundry, NomicFoundation/hardhat, crytic/slither, Consensys/mythril, coral-xyz/anchor, alloy-rs/alloy, paradigmxyz/reth |
| **Infrastructure** | ipfs/kubo, libp2p/rust-libp2p, ChainSafe/web3.js, ethers-io/ethers.js, wagmi-dev/wagmi, wevm/viem |
| **General OSS** | rust-lang/rust, python/cpython, nodejs/node, tokio-rs/tokio |

---

## 14. Future Roadmap

### v1.1 — Notifications
- Slack integration: post per-member recommendations to individual DMs or a shared channel.
- Discord webhook support.
- Configurable notification filters (only notify above a score threshold).

### v1.2 — Contribution Tracking
- Track which recommendations were acted on (member comments on issue, opens a PR).
- Feed outcomes back into scoring: if contributions to repo X consistently get merged, boost that repo's score.
- Team contribution dashboard showing cumulative impact.

### v1.3 — Advanced Discovery
- Monitor GitHub Discussions for contribution needs not captured in issues.
- Parse CONTRIBUTING.md and roadmap files to understand what repos actively need.
- Track maintainer responsiveness: repos where PRs get reviewed quickly should score higher.

### v1.4 — Web Dashboard
- Replace CLI output with a web-based dashboard for the team.
- Allow members to dismiss, bookmark, or flag opportunities.
- Show contribution history and credibility metrics over time.

---

*End of Document*
