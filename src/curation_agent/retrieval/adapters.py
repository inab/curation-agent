
import json
import os
import re
import unicodedata
from urllib.parse import (
    parse_qs,
    quote,
    urlencode,
    urlsplit,
)

from dotenv import load_dotenv

from src.curation_agent.retrieval.http import safe_get
from src.curation_agent.retrieval.models import FetchResult

load_dotenv()


GALAXY_HOSTS = {
    "usegalaxy.org",
    "usegalaxy.eu",
    "usegalaxy.org.au",
    "usegalaxy.fr",
}

TOOLSHED_HOSTS = {
    "toolshed.g2.bx.psu.edu",
    "testtoolshed.g2.bx.psu.edu",
    "toolshed.galaxyproject.org",
}


def plain_summary(*fields) -> str:
    """Pass only ordinary prose from the public landing-page summary fields."""
    lines = []
    for field in fields:
        if not isinstance(field, str):
            continue
        for line in field.splitlines():
            line = unicodedata.normalize("NFKC", line).strip()
            # Omit an entire line if it contains markup, address syntax, or
            # even a bare dotted hostname. Prefer omission to leaking a URL.
            if (line and all(c.isalnum() or c in " ,.-'()!?:;" for c in line)
                    and not re.search(r"\.(?=\S)|[A-Za-z][A-Za-z0-9+.-]*:(?=\S)", line)):
                lines.append(line)
    return "\n".join(dict.fromkeys(lines))


async def github_adapter(
    url: str, *, public_summary: bool = False,
) -> FetchResult | None:

    parsed = urlsplit(url)

    if parsed.hostname not in {"github.com", "www.github.com"}:
        return None

    parts = parsed.path.strip("/").split("/")

    # Repository roots only.
    # Files, issues and releases use generic retrieval.
    if len(parts) != 2:
        return None

    owner, repo = parts
    repo = repo.removesuffix(".git")

    if not all(
        re.fullmatch(r"[A-Za-z0-9_.-]+", part)
        and part not in {".", ".."}
        for part in (owner, repo)
    ):
        return None

    api_url = (
        f"https://api.github.com/repos/{owner}/{repo}"
    )

    headers = {
        "Accept": "application/vnd.github+json",
    }

    token = os.getenv("GITHUB_TOKEN")

    if token and not public_summary:
        headers["Authorization"] = f"Bearer {token}"

    final_url, status, _, text, _ = await safe_get(
        api_url, headers=headers
    )

    data = json.loads(text)

    if public_summary:
        return FetchResult(requested_url=url, final_url=url, success=True, method="github_api",
                           source_urls=[final_url], content=plain_summary(data.get("description")))

    # Keep useful identity-related metadata.
    fields = [
        "name",
        "full_name",
        "html_url",
        "description",
        "homepage",
        "language",
        "topics",
        "license",
        "fork",
        "archived",
        "default_branch",
        "created_at",
        "updated_at",
    ]

    metadata = {k: data.get(k) for k in fields}

    metadata["owner"] = data.get("owner", {}).get("login")

    for key in ("parent", "source"):
        if isinstance(data.get(key), dict):
            metadata[key] = {
                "full_name": data[key].get("full_name"),
                "html_url": data[key].get("html_url"),
                "description": data[key].get("description"),
            }

    content = (
        "## GitHub repository metadata\n\n"
        + json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        )
    )

    sources = [final_url]
    errors = []

    # Fetch the README separately.
    try:
        readme_url, _, _, readme, readme_truncated = await safe_get(
            api_url + "/readme",
            headers={
                **headers,
                "Accept": "application/vnd.github.raw+json",
            },
        )

        content += "\n\n## Repository README\n\n" + readme
        sources.append(readme_url)

    except Exception as exc:
        # A missing README does not invalidate the repository.
        errors.append(
            f"README unavailable: {type(exc).__name__}"
        )

    return FetchResult(
        requested_url=url,
        final_url=data.get("html_url") or url,
        success=True,
        method="github_api",
        title=data.get("full_name"),
        content=content,
        source_urls=sources,
        status_code=status,
        errors=errors,
    )


async def sourceforge_adapter(
    url: str, *, public_summary: bool = False,
) -> FetchResult | None:

    parsed = urlsplit(url)

    if parsed.hostname not in {
        "sourceforge.net",
        "www.sourceforge.net",
    }:
        return None

    parts = parsed.path.strip("/").split("/")

    if len(parts) < 2:
        return None

    if parts[0] not in {"projects", "p"}:
        return None

    project = parts[1]

    if not re.fullmatch(r"[A-Za-z0-9_-]+", project):
        return None

    # Only use project summaries for project landing pages.
    # Specific wiki, code and file pages need generic retrieval.
    if len(parts) > 2:
        return None

    api_url = f"https://sourceforge.net/rest/p/{project}"

    final_url, status, _, text, _ = await safe_get(api_url)

    data = json.loads(text)

    if public_summary:
        return FetchResult(requested_url=url, final_url=url, success=True, method="sourceforge_api",
                           source_urls=[final_url], content=plain_summary(data.get("summary"), data.get("short_description")))

    return FetchResult(
        requested_url=url,
        final_url=url,
        success=True,
        method="sourceforge_api",
        title=data.get("name") or project,
        content=json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        source_urls=[final_url],
        status_code=status,
    )


async def galaxy_adapter(
    url: str,
) -> FetchResult | None:

    parsed = urlsplit(url)

    if parsed.hostname not in GALAXY_HOSTS:
        return None

    query = parse_qs(parsed.query)

    tool_id = query.get("tool_id", [None])[0]

    if not tool_id:
        return None

    encoded_id = quote(tool_id, safe="")

    params = urlencode({
        "io_details": "true",
        "link_details": "true",
    })

    api_url = (
        f"https://{parsed.hostname}/api/tools/"
        f"{encoded_id}?{params}"
    )

    final_url, status, _, text, _ = await safe_get(api_url)

    data = json.loads(text)

    return FetchResult(
        requested_url=url,
        final_url=url,
        success=True,
        method="galaxy_api",
        title=data.get("name"),
        content=json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        source_urls=[final_url],
        status_code=status,
    )


async def toolshed_adapter(
    url: str,
) -> FetchResult | None:

    parsed = urlsplit(url)

    if parsed.hostname not in TOOLSHED_HOSTS:
        return None

    parts = parsed.path.strip("/").split("/")

    # Handle /repos/OWNER/REPOSITORY
    if len(parts) < 3 or parts[0] != "repos":
        return None

    owner, name = parts[1:3]

    base = f"https://{parsed.hostname}/api"

    # Find the repository's internal encoded identifier.
    params = urlencode({
        "owner": owner,
        "name": name,
    })

    lookup_url = f"{base}/repositories?{params}"

    final_url, status, _, text, _ = await safe_get(
        lookup_url
    )

    repositories = json.loads(text)

    if not isinstance(repositories, list):
        return None

    repository = next(
        (
            item for item in repositories
            if item.get("name") == name
            and item.get("owner") == owner
        ),
        None,
    )

    if not repository:
        return None

    content = json.dumps(
        repository,
        ensure_ascii=False,
        indent=2,
    )

    sources = [final_url]
    errors = []

    repository_id = repository.get("id")

    if repository_id:
        encoded = quote(str(repository_id), safe="")

        try:
            metadata_url, _, _, metadata, _ = await safe_get(
                f"{base}/repositories/{encoded}/metadata"
            )

            content += "\n\n## Repository metadata\n\n"
            content += metadata
            sources.append(metadata_url)

        except Exception as exc:
            errors.append(
                f"Revision metadata unavailable: "
                f"{type(exc).__name__}"
            )

    return FetchResult(
        requested_url=url,
        final_url=url,
        success=True,
        method="toolshed_api",
        title=name,
        content=content,
        source_urls=sources,
        status_code=status,
        errors=errors,
    )


ADAPTERS = (
    github_adapter,
    sourceforge_adapter,
)
