
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from curation_agent.config import (
    LLM_BASE_URL,
    LLM_API_KEY,
    LLM_MODEL,
)


def get_model(
    model_name: str | None = None,
) -> OpenAIChatModel:

    provider = OpenAIProvider(
        base_url=LLM_BASE_URL,
        api_key=LLM_API_KEY,
    )

    return OpenAIChatModel(
        model_name=model_name or LLM_MODEL,
        provider=provider,
    )
