"""smolagents agent configuration and initialization."""

from smolagents import OpenAIServerModel, ToolCallingAgent

from oss_scout.config import ScoutConfig


def create_model(config: ScoutConfig) -> OpenAIServerModel:
    """Create the OpenRouter-backed LLM model."""
    return OpenAIServerModel(
        model_id=config.openrouter_model,
        api_base="https://openrouter.ai/api/v1",
        api_key=config.openrouter_api_key,
    )


def create_agent(config: ScoutConfig, tools: list) -> ToolCallingAgent:
    """Create the agent for scoring and recommendation tasks.

    Uses ToolCallingAgent (not CodeAgent) because our LLM tasks are
    structured tool calls with well-defined inputs/outputs.
    """
    model = create_model(config)
    return ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=15,
    )
