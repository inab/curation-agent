from pathlib import Path

from src.curation_agent.observability import setup_observability
from src.curation_agent.models import CurationInput
from src.curation_agent.agent import disambiguate


langfuse = setup_observability()

try:
    raw_input = Path("data/pair_example.json").read_text(
        encoding="utf-8"
    )

    pair = CurationInput.model_validate_json(
        raw_input
    )

    output = disambiguate(
        pair,
        mode="web_search",
    )

    print(output.model_dump_json(indent=2))

finally:
    if langfuse is not None:
        langfuse.flush()