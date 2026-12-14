
from pathlib import Path

from curation_agent.models import CurationInput
from curation_agent.agent import disambiguate


PROJECT_ROOT = Path(__file__).resolve().parents[1]

raw_input = (PROJECT_ROOT / "data/example.json").read_text(
    encoding="utf-8"
)

pair = CurationInput.model_validate_json(raw_input)

print("Record A:", pair.record_a.id)
print("Record B:", pair.record_b.id)

output = disambiguate(pair)

print(output.model_dump_json(indent=2))
