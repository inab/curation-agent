import json
import logging
from pathlib import Path

from openai import APIConnectionError
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_random_exponential,
)

from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from curation_agent.config import (
    LLM_BASE_URL,
    LLM_API_KEY,
    LLM_MODEL,
)


logger = logging.getLogger(__name__)


def is_transient(error):
    if isinstance(error, ModelHTTPError):
        # Gepeto intermittently answers 400 "Model not found" for a model it does serve.
        if error.status_code == 400 and "model not found" in str(error.body).lower():
            return True
        return error.status_code in {408, 429, 500, 502, 503, 504}
    return isinstance(error, ModelAPIError) and isinstance(error.__cause__, APIConnectionError)


class RetryingChatModel(OpenAIChatModel):
    @retry(
        retry=retry_if_exception(is_transient),
        stop=stop_after_attempt(4),
        wait=wait_random_exponential(multiplier=2, min=2, max=30),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def request(self, messages, model_settings, model_request_parameters):
        # Gepeto caches replies to identical requests, which would make repeated runs copies of the first.
        settings = dict(model_settings or {})
        settings["extra_body"] = {**(settings.get("extra_body") or {}), "cache": {"no-cache": True}}
        return await super().request(messages, settings, model_request_parameters)


def record_model_failure(output_dir: Path, pair_id: str, error: ModelAPIError):
    if not is_transient(error):
        raise error
    status = getattr(error, "status_code", None)
    entry = {"pair_id": pair_id, "model": error.model_name,
             "error": type(error).__name__, "status_code": status}
    with (output_dir / "model_failures.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry) + "\n")
    logger.warning("Skipping %s after model retries (%s)", pair_id, status or "connection error")


def get_model(
    model_name: str | None = None,
) -> OpenAIChatModel:

    provider = OpenAIProvider(
        base_url=LLM_BASE_URL,
        api_key=LLM_API_KEY,
    )

    # Tenacity owns the retry budget. Keep the provider's HTTP configuration.
    provider = OpenAIProvider(openai_client=provider.client.with_options(max_retries=0))
    return RetryingChatModel(
        model_name=model_name or LLM_MODEL,
        provider=provider,
    )
