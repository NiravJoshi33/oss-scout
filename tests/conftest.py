"""Shared test fixtures."""

import json
import os
from dataclasses import dataclass

import pytest

from oss_scout.config import ScoutConfig, TeamMember, MemberOverrides


class MockAgent:
    """Mock smolagents agent that returns deterministic JSON responses.

    Routes responses based on keyword matching in the prompt.
    """

    def __init__(self, responses: dict[str, str] | None = None):
        self._responses = responses or {}
        self.call_count = 0
        self.last_prompt = ""

    def run(self, prompt: str) -> str:
        self.call_count += 1
        self.last_prompt = prompt
        for key, response in self._responses.items():
            if key.lower() in prompt.lower():
                return response
        return "{}"


@dataclass
class MockChatMessage:
    """Minimal mock of smolagents ChatMessage."""
    content: str
    role: str = "assistant"


class MockModel:
    """Mock smolagents model that returns deterministic responses via generate().

    Routes responses based on keyword matching in the message content.
    """

    def __init__(self, responses: dict[str, str] | None = None):
        self._responses = responses or {}
        self.call_count = 0

    def generate(self, messages, **kwargs) -> MockChatMessage:
        self.call_count += 1
        # Extract text from all messages
        full_text = ""
        for msg in messages:
            content = getattr(msg, "content", "") or ""
            if isinstance(content, str):
                full_text += content + " "

        for key, response in self._responses.items():
            if key.lower() in full_text.lower():
                return MockChatMessage(content=response)
        return MockChatMessage(content="{}")


@pytest.fixture
def mock_model():
    """Create a MockModel for scoring/ranking tests."""
    return MockModel(
        {
            "scores open-source issues": json.dumps(
                [
                    {
                        "repo": "foundry-rs/foundry",
                        "issue_number": 100,
                        "title": "Test issue",
                        "member_scores": {
                            "alice-dev": {
                                "overall_score": 92,
                                "skill_match": 95,
                                "repo_reputation": 88,
                                "blockchain_relevance": 85,
                                "visibility": 90,
                                "effort_estimate": "medium",
                                "effort_score": 80,
                                "reasoning": "Perfect Rust match",
                                "approach_suggestion": "Start from closed PR",
                            }
                        },
                    }
                ]
            ),
            "ranks open-source contribution": json.dumps(
                {
                    "alice-dev": [
                        {
                            "repo": "foundry-rs/foundry",
                            "issue_number": 100,
                            "title": "Test issue",
                            "url": "https://github.com/foundry-rs/foundry/issues/100",
                            "overall_score": 92,
                            "skill_match": 95,
                            "repo_reputation": 88,
                            "blockchain_relevance": 85,
                            "visibility": 90,
                            "effort_estimate": "medium",
                            "effort_score": 80,
                            "reasoning": "Perfect Rust match",
                            "approach_suggestion": "Start from closed PR",
                            "availability_status": "available",
                        }
                    ]
                }
            ),
        }
    )


@pytest.fixture
def mock_agent():
    """Create a MockAgent with default profile analysis response."""
    return MockAgent(
        {
            "analyze_profiles": json.dumps(
                {
                    "alice-dev": {
                        "primary_languages": ["Solidity", "Python"],
                        "secondary_languages": ["Vyper", "JavaScript"],
                        "domains": ["smart-contracts", "DeFi", "auditing"],
                        "blockchain_experience": "advanced",
                        "contribution_types": ["bug-fix", "feature"],
                        "complexity_level": "advanced",
                        "notable_keywords": ["EVM", "Uniswap", "auditing"],
                    },
                    "bob-dev": {
                        "primary_languages": ["TypeScript", "Cairo"],
                        "secondary_languages": ["JavaScript", "React"],
                        "domains": ["frontend", "starknet"],
                        "blockchain_experience": "intermediate",
                        "contribution_types": ["feature", "docs"],
                        "complexity_level": "intermediate",
                        "notable_keywords": ["StarkNet", "React"],
                    },
                    "carol-dev": {
                        "primary_languages": ["Go", "Python"],
                        "secondary_languages": ["Rust"],
                        "domains": ["backend", "infrastructure"],
                        "blockchain_experience": "beginner",
                        "contribution_types": ["bug-fix"],
                        "complexity_level": "intermediate",
                        "notable_keywords": ["Go", "microservices"],
                    },
                }
            ),
            "score_issues_batch": json.dumps(
                [
                    {
                        "repo": "foundry-rs/foundry",
                        "issue_number": 100,
                        "title": "Test issue",
                        "member_scores": {
                            "alice-dev": {
                                "overall_score": 92,
                                "skill_match": 95,
                                "repo_reputation": 88,
                                "blockchain_relevance": 85,
                                "visibility": 90,
                                "effort_estimate": "medium",
                                "effort_score": 80,
                                "reasoning": "Perfect Rust match",
                                "approach_suggestion": "Start from closed PR",
                            }
                        },
                    }
                ]
            ),
            "rank_and_recommend": json.dumps(
                {
                    "alice-dev": [
                        {
                            "repo": "foundry-rs/foundry",
                            "issue_number": 100,
                            "title": "Test issue",
                            "url": "https://github.com/foundry-rs/foundry/issues/100",
                            "overall_score": 92,
                            "skill_match": 95,
                            "repo_reputation": 88,
                            "blockchain_relevance": 85,
                            "visibility": 90,
                            "effort_estimate": "medium",
                            "effort_score": 80,
                            "reasoning": "Perfect Rust match",
                            "approach_suggestion": "Start from closed PR",
                            "availability_status": "available",
                        }
                    ]
                }
            ),
        }
    )


@pytest.fixture
def tmp_db_path(tmp_path):
    """Temporary database file path."""
    return str(tmp_path / "test.db")


@pytest.fixture
def sample_settings_path():
    """Path to sample settings.yaml fixture."""
    return os.path.join(os.path.dirname(__file__), "fixtures", "sample_settings.yaml")


@pytest.fixture
def sample_env_path(tmp_path):
    """Temporary .env file with test credentials."""
    env_file = tmp_path / ".env"
    env_file.write_text("GITHUB_TOKEN=ghp_test123\nOPENROUTER_API_KEY=sk-or-test456\n")
    return str(env_file)


@pytest.fixture
def sample_config(sample_settings_path, sample_env_path, tmp_db_path):
    """Load a ScoutConfig from test fixtures with a temporary DB."""
    from oss_scout.config import load_config

    config = load_config(sample_settings_path, sample_env_path)
    config.db_path = tmp_db_path
    return config
