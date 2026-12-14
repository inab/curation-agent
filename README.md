# Software Metadata Curation Agent

A Pydantic AI agent for scientific software identity resolution. Given two metadata records, it determines whether they describe the same software entity, optionally gathering evidence from public web resources. 

## Main components

- **Agent** — [Pydantic AI](https://pydantic.dev/docs/ai/overview/): Agent orchestration, tool calling, structured outputs and validation.
  -  Web retrieval — `fetch_url()`:
       - HTTPX for HTTP requests.
       - [Trafilatura](https://trafilatura.readthedocs.io/en/latest/) and BeautifulSoup for readable content and link extraction.
       - Custom API adapters for GitHub, SourceForge, Galaxy and ToolShed.  
       - [Crawl4AI](https://crawl4ai.com/) as an optional browser-based fallback.
  - Web search — `search_web()`: [Tavily API](https://www.tavily.com/) for discovering additional evidence sources.

- **Model inference** — [Gepeto (BSC)](https://gepeto.bsc.es/): External inference provider accessed through the OpenAI-compatible API of Open WebUI. Currently using `glm5.3-fp8`.
  
- **Persistent cache** — [SQLite](https://docs.python.org/3/library/sqlite3.html): Stores web retrievals and search results, with expiration, versioning and three execution modes (`cached`, `live`, `replay`).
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
TAVILY_API_KEY=
ENABLE_BROWSER_FALLBACK=false

# SQLite cache
CACHE_MODE=cached
CACHE_DB_PATH=cache/retrieval.sqlite
CACHE_TTL_SECONDS=604800
CACHE_FAILURE_TTL_SECONDS=600
CACHE_VERSION=1

# Optional observability
LANGFUSE_ENABLED=false
LANGFUSE_BASE_URL=http://localhost:3000
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
```

Use the exact model ID available through Gepeto. A GitHub token is recommended for batch retrieval; a Tavily key is required for live web search. For optional browser fallback, install browser dependencies with `uv run crawl4ai-setup`.

## Usage

From the repository root:

```bash
uv run python -m tests.test_curation
```

Or use the Python interface:

```python
from pathlib import Path
from src.models import CurationInput
from src.agent import disambiguate
from src.observability import setup_observability

langfuse = setup_observability()
try:
    pair = CurationInput.model_validate_json(
        Path("data/example.json").read_text(encoding="utf-8")
    )
    output = disambiguate(pair, mode="url_only")
    print(output.model_dump_json(indent=2))
finally:
    if langfuse is not None:
        langfuse.flush()
```

Input is a JSON array containing exactly two records, each with `_id` and `data` fields. Additional metadata is preserved by the input schema.

Output fields:

- `decision`: `same`, `different` or `unclear`.
- `confidence`: `high`, `medium` or `low` (self-reported, not calibrated).
- `why`: brief explanation in one or two sentences.
- `evidence`: findings, source references and their relation to the decision.
- `limitations`: missing information or unresolved ambiguities.

### Investigation modes

| Mode | Metadata | URL retrieval | Web search |
| --- | --- | --- | --- |
| `metadata_only` | Yes | No | No |
| `url_only` | Yes | Yes | No |
| `web_search` | Yes | Yes | Yes |

Default limits: 15 model requests and 12 tool calls per run. `url_only` disables search but does not enforce a per-case URL allowlist; it is not strictly equivalent to the human browsing protocol.

## Web retrieval

The agent exposes tools `fetch_url(url)` and `search_web(query)`. Retrieval is independent of the agent framework.

| Resource | Method |
| --- | --- |
| GitHub repositories | REST API and README |
| SourceForge projects | Allura REST API |
| Galaxy tools | Galaxy Tools API |
| Galaxy ToolShed | Repository and revision metadata APIs |
| Other websites | HTTPX, Trafilatura and BeautifulSoup |
| Browser fallback | Crawl4AI (optional) |
| Web search | Tavily | 

The retrieval system follows a hierarchical strategy, prioritising domain-specific API adapters (GitHub, SourceForge, Galaxy and ToolShed) to obtain structured and reliable information. When no suitable adapter is available or API retrieval fails, it falls back to HTTPX, Trafilatura and BeautifulSoup for readable content and link extraction. If static extraction is unsuccessful or insufficient, Crawl4AI can optionally be used for browser-based rendering of dynamic webpages. All retrieval results are cached in SQLite to minimise redundant requests and improve reproducibility.

URL retrieval returns readable content, outgoing links, source URLs, retrieval method, status, errors and truncation information. Default limits are 10 MiB per HTTP response, 25,000 readable characters and 80 links. Oversized text may be returned partially; oversized structured JSON/XML responses are rejected.

## Persistent cache

Both retrieval tools use SQLite (`cache/retrieval.sqlite` by default). No separate database service is required. Historical results and timestamps are retained.

| `CACHE_MODE` | Behaviour |
| --- | --- |
| `cached` | Reuse unexpired results; fetch and store on misses. |
| `live` | Always retrieve and store a new result. |
| `replay` | Use stored results, including expired entries; no new web retrieval. |

Successful results expire after seven days and failures after ten minutes by default. Increment `CACHE_VERSION` when retrieval behaviour changes. Replay selects the latest matching entry rather than a frozen experiment snapshot, and does not disable remote inference.

```bash
CACHE_MODE=cached uv run python -m tests.test_cache
CACHE_MODE=replay uv run python -m tests.test_cache
```

## Langfuse observability

**Langfuse is deployed independently of this repository.** Its installation directory is not assumed to be known or located alongside the agent. The agent connects through its configured URL and project API keys.

To locate an existing local Docker deployment:

```bash
docker compose ls
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
```

For a new deployment, follow the [official Langfuse Docker Compose guide](https://langfuse.com/self-hosting/deployment/docker-compose). Run Compose commands from that deployment's own directory.

Open the dashboard (typically `http://localhost:3000` locally), select or create a project, generate API keys and configure `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_ENABLED=true` in the agent's `.env`.

Call `setup_observability()` before building the agent and flush the client before exit. Pydantic AI uses OpenTelemetry to record model requests and tool calls; cache operations emit custom `retrieval.cache` spans. Set `LANGFUSE_ENABLED=false` to run without tracing.

If the agent runs in Docker, use a reachable Langfuse hostname rather than assuming `localhost` refers to the host.

## Tests

```bash
uv run python -m tests.test_inference
uv run python -m tests.test_retrieval
uv run python -m tests.test_search
uv run python -m tests.test_cache
uv run python -m tests.test_curation
```

These smoke tests cover inference and tool calling, URL retrieval, search, caching and end-to-end curation.

## Repository structure

```text
src/
├── agent.py
├── config.py
├── models.py
├── provider.py
├── observability.py
├── tools.py
└── retrieval/
    ├── models.py
    ├── http.py
    ├── adapters.py
    ├── web.py
    ├── search.py
    └── cache.py
tests/       # Smoke tests
data/        # Input records
results/     # Experimental outputs
cache/       # Persistent SQLite cache
```

For portable deployment, retain `uv.lock` and persist the `data/`, `results/` and `cache/` directories. Use a local filesystem for SQLite and stop writers or use its backup API before transferring the database.

## Security and limitations

- URL validation, redirect checks and response limits are preliminary defences, not complete SSRF protection. Use network-level egress restrictions for unattended execution.
- Keep browser fallback disabled unless appropriately isolated. Treat retrieved content as untrusted data.
- Use minimally scoped credentials and public information in external search queries. Restrict access to Langfuse traces, which may contain full inputs and retrieved evidence.
- Retrieval failures and truncation can affect decisions. The input schema has not been validated against the entire dataset.
