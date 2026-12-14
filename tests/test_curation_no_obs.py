
from pathlib import Path

from curation_agent.models import CurationInput
from curation_agent.agent import disambiguate


PROJECT_ROOT = Path(__file__).resolve().parents[1]

raw_input = (PROJECT_ROOT / "data/pair_example.json").read_text(
    encoding="utf-8"
)

pair = CurationInput.model_validate_json(raw_input)

for mode in [
    "metadata_only",
    "url_only",
    "web_search",
]:
    print(f"\n--- {mode} ---\n")

    output = disambiguate(pair, mode=mode)

    print(output.model_dump_json(indent=2))