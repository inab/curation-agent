# Software Metadata Curation Agent

A Pydantic AI agent for scientific software identity resolution. Given two metadata records, it determines whether they describe the same software entity, optionally gathering evidence from public web resources. 

This repository holds the two experiment runs reported in the paper, `curator_matched_v2` and `curator_matched_v2_criteria`, and their comparison with human labels:

1. [Curator-matched condition](#curator-matched-condition): how the agent was run (`curator_condition/`).
2. [Comparison with human labels](#comparison-with-human-labels): statistics, tables, figures and draft (`analysis/`).

`src/curation_agent/` also contains features these runs did not use; see [Not used in these runs](#not-used-in-these-runs).

## Main components

- **Agent** — [Pydantic AI](https://pydantic.dev/docs/ai/overview/): Agent orchestration, tool calling, structured outputs and validation.
  - One tool, `open_link`: headless Chromium (Playwright) opens links displayed to the curator, with HTTPX for SourceForge pages and the GitHub and SourceForge API adapters as fallback.

- **Model inference** — [Gepeto (BSC)](https://gepeto.bsc.es/): External inference provider accessed through the OpenAI-compatible API of Open WebUI. Currently using `glm5.3-fp8`.
  
- **Observability** — [Langfuse](https://langfuse.com/): Independently deployed Docker service, integrated through OpenTelemetry for monitoring agent executions, model requests, tool calls, token consumption and latency.
- **Data validation** — [Pydantic](https://pydantic.dev/): Structured metadata inputs and curation outputs, including decision, confidence, brief explanation, evidence and limitations.
- **Dependency management** — [uv](https://docs.astral.sh/uv/): Reproducible Python environment and dependency management.


## Setup

Requires [uv](https://docs.astral.sh/uv/), access to BSC Gepeto inference and, for live retrieval, internet access. Docker is optional for self-hosted Langfuse.

```bash
uv sync
cp .example.env .env
```

Configure `.env` (do not commit credentials):

```dotenv
# Remote inference
LLM_BASE_URL=https://gepeto.bsc.es/api
LLM_API_KEY=
LLM_MODEL=glm5.3-fp8

# Web retrieval
GITHUB_TOKEN=

# Optional observability
LANGFUSE_ENABLED=false
LANGFUSE_BASE_URL=http://localhost:3000
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
```

Use the exact model ID available through Gepeto. A GitHub token is recommended for batch retrieval. Install the browser with `uv run playwright install chromium`.

## Curator-matched condition

`curator_condition/run.py` gives the agent the same view as the human curators. It loads each pair's original Label Studio panel (`curator_condition/panels.json`) in headless Chromium. The agent receives only the panel's visible text and links, not the metadata records. Its single tool, `open_link`, opens links displayed in the panel or on pages already opened, and returns the page's visible text and links in 25,000-character chunks. Search, constructed URLs and outside evidence are not permitted.

```bash
# Experiment: every pair in curator_condition/experiment_pair_ids.json
PYTHONPATH=. uv run python curator_condition/run_experiment.py --limit 3     # quick check
PYTHONPATH=. uv run python curator_condition/run_experiment.py [--concurrency N]
PYTHONPATH=. uv run python curator_condition/run_experiment.py --summarize-only
PYTHONPATH=. uv run python curator_condition/run_experiment.py --prompt criteria   # with the curators' criteria

# Pilot: the 16 pairs in curator_condition/pilot_pair_ids.json
PYTHONPATH=. uv run python curator_condition/run.py --limit 3 [--output results/pilot/<name>]
```

The experiment has two prompts. Retrieval, limits and pairs are the same in both:

| `--prompt` | Instructions | Results in `results/experiment/` |
| --- | --- | --- |
| `original` (default) | The agent's own prompt | `curator_matched_v2/` |
| `criteria` | The human annotators' criteria written into the prompt (`criteria.py`). Each verdict also records the `criterion` applied | `curator_matched_v2_criteria/` |

The `criteria` run is the main one in the [comparison with human labels](#comparison-with-human-labels).

The experiment's pair list (`experiment_pair_ids.json`) holds all 1,124 `pair_uid`s in `consolidated/final_labels.csv` of `software-id-resolution`, including the 16 pilot pairs, the unresolved pairs and the 170 pairs of round 3. The 33 pairs in `dropped_pairs.csv` are excluded. Labels are not needed to run; join them at analysis time. Each results folder has one `pair_NNNN.json` per pair numbered by its position in the list, plus:

- `manifest.json`: a fingerprint of the configuration (condition, model, usage limits, prompt, pair list, panels and the code that decides what the agent sees), and the git commit and start time of each run. A run refuses to resume if the fingerprint changed, unless `--force` is given, which records the change.
- `page_failures.csv`: every link the agent opened but could not read as a curator would have, with what it received instead and why.
- `run_summary.json`: verdicts, unfinished pairs, logged model failures and errors, page failures by cause and by host, and token usage.

Pairs that fail with an unexpected error are logged to `pair_errors.jsonl` and retried on the next run.

- Browser traffic goes through a loopback SOCKS5 proxy (`public_proxy.py`) that allows only public addresses on ports 80 and 443. Only GET, HEAD and OPTIONS requests are allowed, and downloads and service workers are blocked.
- SourceForge's Cloudflare blocks the automated browser but serves plain HTTP clients. Every browser request to `sourceforge.net`, `*.sourceforge.net` or `*.sourceforge.io` (pages, stylesheets, scripts) is therefore fetched with the repository's HTTP client and served back to the browser, which renders it as usual. Redirects are followed by the HTTP client, and a `<base href>` keeps relative links and meta refreshes resolving against the final URL. These fetches are logged with `"method": "plain_http"`.
- Sites behind a Cloudflare bot challenge (`cf-mitigated: challenge`), other than SourceForge, stay unreadable: the challenge never clears for the automated browser, although a curator's normal browser passes it. These pages are recorded as `cloudflare_challenge`, so the gap can be measured.
- A page that fails, returns an error status, is empty or looks blocked falls back to the GitHub or SourceForge API summary for repository and project landing pages. Summaries contain prose only, with URLs and hostnames removed, so they cannot reveal links the curator did not see. Pilot results go to `results/pilot/curator_matched_v2/` by default.
- Each result records the verdict, every visit, a `pages` entry for every link opened (`served` is `page`, `summary` or `unavailable`, with the `problems` met on the way: HTTP status, Cloudflare bot challenge, empty or blocked page, browser error, plain HTTP error, no adapter), links the agent asked for that were not displayed (`rejected_links`), token usage and elapsed time. Pairs that run out of budget keep the same logs under `budget_exhausted/`.
- The agent may request several links at once; they are read one at a time in the same tab. After a failed load the tab is replaced, because Chromium's late error page otherwise interrupts the next navigation. Pilot results produced before this fix lost some readable pages this way. Finished cases are skipped, and a run refuses to resume into a folder that belongs to another pair list or condition, so use a new `--output` after changing retrieval behaviour.

### Output fields

- `decision`: `same`, `different` or `unclear`.
- `confidence`: `high`, `medium` or `low` (self-reported, not calibrated).
- `criterion`: the criterion applied (`criteria` prompt only).
- `why`: brief explanation in one or two sentences.
- `evidence`: findings, source references and their relation to the decision.
- `limitations`: missing information or unresolved ambiguities.

## Comparison with human labels

`analysis/` compares both experiment runs with the human labels from `software-id-resolution`, and holds every script behind the paper's statistics, tables and figures. From the repository root:

```bash
uv run --group analysis python analysis/run_all.py    # analysis/input/ -> analysis/output/
```

This needs only the frozen snapshot in `analysis/input/`, not the annotation repository or the raw results. The output is `results.json`, tables (CSV and LaTeX), figures (PDF, SVG and PNG) and a Methods/Results draft, `agent_vs_human.md`. The 16 pilot pairs are excluded because they were used to tune the agent.

The snapshot identifies annotators only by code (A01 to A16), but it does contain their individual labels. See [`analysis/README.md`](analysis/README.md) for the scripts and how to refresh the snapshot, and section 0 of [`curator_condition/ANALYSIS_PLAN.md`](curator_condition/ANALYSIS_PLAN.md) for the decisions made before scoring and the changes made after it.

## Not used in these runs

`src/curation_agent/` is a general agent that the runs share code with. They use its original prompt, output model, model provider, HTTP client, GitHub and SourceForge adapters and tracing. They do not use:

- the investigation modes `metadata_only`, `url_only` and `web_search` (`disambiguate()` in `agent.py`), or their tools `fetch_url` and `search_web`;
- the URL allowlist (`retrieval/access.py`), Tavily search (`retrieval/search.py`) and the SQLite cache (`retrieval/cache.py`);
- the Crawl4AI fallback, and the Galaxy and ToolShed adapters, which are not enabled.

This code stays because the files the runs import depend on it, and `manifest.json` records the hash of several of them.

## Langfuse observability

**Langfuse is deployed independently of this repository.** Its installation directory is not assumed to be known or located alongside the agent. The agent connects through its configured URL and project API keys.

To locate an existing local Docker deployment:

```bash
docker compose ls
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
```

For a new deployment, follow the [official Langfuse Docker Compose guide](https://langfuse.com/self-hosting/deployment/docker-compose). Run Compose commands from that deployment's own directory.

Open the dashboard (typically `http://localhost:3000` locally), select or create a project, generate API keys and configure `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_ENABLED=true` in the agent's `.env`.

Pydantic AI uses OpenTelemetry to record model requests and tool calls. Set `LANGFUSE_ENABLED=false` to run without tracing.

If the agent runs in Docker, use a reachable Langfuse hostname rather than assuming `localhost` refers to the host.

## Tests

Tests for the analysis, on made-up labels (offline):

```bash
uv run --group analysis python -m unittest tests.test_analysis
```

## Repository structure

```text
curator_condition/        # The two runs: panels, pair lists, prompts, browser, proxy; and the analysis plan
analysis/                 # Agent vs. human comparison: scripts, input snapshot, outputs
results/experiment/       # Raw results and logs of the two runs
src/curation_agent/       # Agent code shared with the runs
tests/                    # Tests for the analysis
```

`data/` (not in git) holds input records for the general agent; neither the runs nor the analysis read it.

## Security and limitations

- URL validation, redirect checks and response limits are preliminary defences, not complete SSRF protection. Use network-level egress restrictions for unattended execution.
- Treat retrieved content as untrusted data.
- Use minimally scoped credentials. Restrict access to Langfuse traces, which may contain full inputs and retrieved evidence.
- Retrieval failures and truncation can affect decisions.
