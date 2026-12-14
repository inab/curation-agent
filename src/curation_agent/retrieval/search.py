import os

import httpx
from dotenv import load_dotenv

from src.curation_agent.retrieval.models import (
    SearchHit,
    SearchResult,
)

from src.curation_agent.retrieval.cache import cache, CacheMissError

load_dotenv()


async def _search_web_uncached(query: str) -> SearchResult:
    """
    Search the public web for information about
    scientific software.

    Use this tool to discover official websites,
    repositories, publications and documentation.

    Search results are discovery hints, not verified
    evidence. Inspect relevant URLs using fetch_url.

    Args:
        query: A specific search query using public
            software names or identifying information.
    """

    api_key = os.getenv("TAVILY_API_KEY")

    if not api_key:
        return SearchResult(
            query=query,
            error="Web search is not configured",
        )

    if not query.strip() or len(query) > 500:
        return SearchResult(
            query=query,
            error="Invalid search query",
        )

    payload = {
        "query": query,
        "search_depth": "basic",
        "max_results": 5,
        "include_answer": False,
        "include_raw_content": False,
    }

    try:
        async with httpx.AsyncClient(
            timeout=30,
            follow_redirects=False,
        ) as client:

            response = await client.post(
                "https://api.tavily.com/search",
                headers={
                    "Authorization": f"Bearer {api_key}"
                },
                json=payload,
            )

            response.raise_for_status()
            data = response.json()

        hits = [
            SearchHit(
                title=item.get("title") or "",
                url=item["url"],
                snippet=(item.get("content") or "")[:1500],
            )
            for item in data.get("results", [])
            if item.get("url")
        ]

        return SearchResult(
            query=query,
            success=True,
            results=hits,
        )

    except Exception as exc:
        return SearchResult(
            query=query,
            error=f"Search failed: {type(exc).__name__}",
        )


async def search_web(query: str) -> SearchResult:
    """
    Search the public web for information about
    scientific software.

    Discover official websites, repositories,
    publications and documentation.

    Search results may be retrieved from a
    persistent cache.

    Search results are discovery hints, not verified
    evidence. Inspect relevant URLs using fetch_url.

    Args:
        query: A specific search query using public
            software names or identifying information.
    """

    query = query.strip()

    if not query or len(query) > 500:
        return SearchResult(
            query=query,
            error="Invalid search query",
        )

    try:
        return await cache.get_or_fetch(
            namespace="search_web",
            request={
                "query": query,
                "provider": "tavily",
                "search_depth": "basic",
                "max_results": 5,
                "include_answer": False,
                "include_raw_content": False,
            },
            model=SearchResult,
            fetcher=lambda: _search_web_uncached(query),
        )

    except CacheMissError as exc:

        return SearchResult(
            query=query,
            success=False,
            error=str(exc),
        )