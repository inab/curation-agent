
from typing import Literal

from pydantic import BaseModel, Field


class WebLink(BaseModel):
    url: str
    text: str = ""


class FetchResult(BaseModel):
    requested_url: str
    final_url: str | None = None

    success: bool = False

    method: Literal[
        "http",
        "github_api",
        "sourceforge_api",
        "galaxy_api",
        "toolshed_api",
        "crawl4ai",
    ] = "http"

    title: str | None = None
    content: str = ""

    links: list[WebLink] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)

    status_code: int | None = None
    truncated: bool = False

    errors: list[str] = Field(default_factory=list)


class SearchHit(BaseModel):
    title: str
    url: str
    snippet: str = ""


class SearchResult(BaseModel):
    query: str
    success: bool = False
    results: list[SearchHit] = Field(default_factory=list)
    error: str | None = None


