"""Tests for scoring and ranking pipelines."""

import json

import pytest

from oss_scout.db import get_db
from oss_scout.pipeline.ranking import rank_and_recommend
from oss_scout.pipeline.scoring import _flatten_score_matrix, score_issues
from oss_scout.tools import db_tools


SAMPLE_PROFILES = {
    "alice-dev": {
        "primary_languages": ["Solidity", "Rust"],
        "domains": ["smart-contracts"],
        "blockchain_experience": "advanced",
    },
    "bob-dev": {
        "primary_languages": ["TypeScript"],
        "domains": ["frontend"],
        "blockchain_experience": "intermediate",
    },
}

SAMPLE_ISSUES = [
    {
        "repo": "foundry-rs/foundry",
        "number": 100,
        "title": "Add custom test reporters",
        "url": "https://github.com/foundry-rs/foundry/issues/100",
        "labels": ["enhancement"],
        "body": "Support custom reporters in forge test",
        "availability_status": "available",
    },
    {
        "repo": "wevm/viem",
        "number": 200,
        "title": "Add chain serializer support",
        "url": "https://github.com/wevm/viem/issues/200",
        "labels": ["feature"],
        "body": "Custom chain serializers needed",
        "availability_status": "available",
    },
]


def test_flatten_score_matrix_with_list():
    matrix = [
        {
            "repo": "foundry-rs/foundry",
            "issue_number": 100,
            "title": "Test",
            "member_scores": {
                "alice-dev": {
                    "overall_score": 92,
                    "skill_match": 95,
                    "repo_reputation": 88,
                    "blockchain_relevance": 85,
                    "visibility": 90,
                    "effort_estimate": "medium",
                    "effort_score": 80,
                    "reasoning": "Great match",
                    "approach_suggestion": "Start here",
                },
                "bob-dev": {
                    "overall_score": 40,
                    "skill_match": 30,
                    "repo_reputation": 88,
                    "blockchain_relevance": 85,
                    "visibility": 90,
                    "effort_estimate": "high",
                    "effort_score": 50,
                    "reasoning": "Wrong language",
                    "approach_suggestion": "Skip",
                },
            },
        }
    ]

    flat = _flatten_score_matrix(matrix)
    assert len(flat) == 2
    alice_score = next(s for s in flat if s["member"] == "alice-dev")
    assert alice_score["overall_score"] == 92.0
    assert alice_score["repo"] == "foundry-rs/foundry"


def test_flatten_score_matrix_with_dict_wrapper():
    matrix = {
        "scores": [
            {
                "repo": "test/repo",
                "issue_number": 1,
                "member_scores": {
                    "alice-dev": {
                        "overall_score": 80,
                        "skill_match": 75,
                        "repo_reputation": 70,
                        "blockchain_relevance": 60,
                        "visibility": 50,
                        "effort_estimate": "low",
                        "effort_score": 90,
                        "reasoning": "OK",
                        "approach_suggestion": "Try it",
                    }
                },
            }
        ]
    }

    flat = _flatten_score_matrix(matrix)
    assert len(flat) == 1


def test_score_issues_batches_correctly(sample_config, mock_model):
    db = get_db(sample_config.db_path)
    db_tools.set_db(db)

    # 7 issues with batch size 5 => 2 batches
    issues = [
        {
            "repo": f"test/repo",
            "number": i,
            "title": f"Issue {i}",
            "url": f"https://github.com/test/repo/issues/{i}",
            "labels": [],
            "body": "Description",
            "availability_status": "available",
        }
        for i in range(7)
    ]

    scores = score_issues(sample_config, mock_model, issues, SAMPLE_PROFILES)
    # mock_model returns scores for each batch call
    assert mock_model.call_count == 2  # 2 batches


def test_score_issues_empty_list(sample_config, mock_model):
    scores = score_issues(sample_config, mock_model, [], SAMPLE_PROFILES)
    assert scores == []
    assert mock_model.call_count == 0


def test_rank_and_recommend(mock_model):
    scores = [
        {
            "repo": "foundry-rs/foundry",
            "issue_number": 100,
            "member": "alice-dev",
            "overall_score": 92.0,
            "skill_match": 95.0,
            "repo_reputation": 88.0,
            "blockchain_relevance": 85.0,
            "visibility": 90.0,
            "effort_estimate": "medium",
            "effort_score": 80.0,
            "reasoning": "Great match",
            "approach_suggestion": "Start here",
        }
    ]

    recommendations = rank_and_recommend(mock_model, scores, SAMPLE_PROFILES)
    assert "alice-dev" in recommendations
    assert len(recommendations["alice-dev"]) == 1
    assert recommendations["alice-dev"][0]["overall_score"] == 92


def test_rank_and_recommend_empty_scores(mock_model):
    result = rank_and_recommend(mock_model, [], SAMPLE_PROFILES)
    assert result == {}
