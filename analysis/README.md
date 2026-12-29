# Agent vs. human curation

Compares the agent's verdicts with the human labels from `software-id-resolution`. What was fixed before scoring is in section 0 of `curator_condition/ANALYSIS_PLAN.md`.

Run from the repository root:

```bash
uv run --group analysis python analysis/run_all.py                     # input/ -> output/
uv run --group analysis python -m unittest tests.test_analysis         # made-up labels
uv run --group analysis python analysis/build_inputs.py --labels-repo ../labelstudio/software-id-resolution
```

Only `build_inputs.py` needs the annotation repository and `results/experiment/`. Run it again only to refresh the snapshot; `input/provenance.json` records the hash of every source file.

| File | What it does |
|---|---|
| `build_inputs.py` | Freezes `input/`: labels, annotator codes (A01 to A16, as in the annotation paper), verdicts, pair features, URL baseline |
| `stats.py` | Agreement, bootstrap and classification measures |
| `analyze.py` | `output/results.json` and `output/tables/` (CSV and LaTeX) |
| `make_figures.py` | `output/figures/` (PDF, SVG, PNG) |
| `write_draft.py` | `output/agent_vs_human.md`; edit the wording in the script, not in the output |

`analyze.py` stops if the human-only figures do not reproduce the annotation paper. The snapshot contains no names or notes, but it does contain individual labels by annotator code.
