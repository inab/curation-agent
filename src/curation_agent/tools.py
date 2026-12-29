from pydantic_ai import RunContext

from src.curation_agent.retrieval.access import URLAccessPolicy
from src.curation_agent.retrieval.models import FetchResult
from src.curation_agent.retrieval.web import fetch_url as retrieve_url
from src.curation_agent.retrieval.search import search_web


async def fetch_url(
    ctx: RunContext[URLAccessPolicy],
    url: str,
) -> FetchResult:
    """
    Retrieve content and outgoing links from a URL.

    In restricted mode, only URLs provided in the
    metadata or discovered during retrieval are allowed.
    """

    if not ctx.deps.is_allowed(url):
        return FetchResult(
            requested_url=url,
            success=False,
            errors=["URL not permitted in this investigation."],
        )

    result = await retrieve_url(url)

    if result.success:
        ctx.deps.add_discovered_urls([
            link.url for link in result.links
        ])

        if result.final_url:
            ctx.deps.add_discovered_urls([result.final_url])

    return result