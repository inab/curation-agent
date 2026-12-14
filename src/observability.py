import os

from dotenv import load_dotenv
from pydantic_ai import Agent

load_dotenv()


def setup_observability():

    enabled = (
        os.getenv("LANGFUSE_ENABLED", "false").lower()
        == "true"
    )

    if not enabled:
        return None

    from langfuse import get_client

    langfuse = get_client()

    if not langfuse.auth_check():
        raise RuntimeError(
            "Langfuse authentication failed"
        )

    Agent.instrument_all()

    return langfuse