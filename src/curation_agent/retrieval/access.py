import re

from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

from src.curation_agent.models import CurationInput


InvestigationMode = Literal[
    "metadata_only",
    "url_only",
    "web_search",
]


def normalise_url(url: str) -> str | None:
    """
    Normalise URLs conservatively for access control.

    Preserve paths and query parameters.
    Remove fragments and normalise scheme and hostname.
    """

    try:
        parsed = urlsplit(url.strip())

        scheme = parsed.scheme.lower()

        if scheme not in {"http", "https"}:
            return None

        if not parsed.hostname:
            return None

        if parsed.username or parsed.password:
            return None

        hostname = parsed.hostname.lower()

        if ":" in hostname:
            hostname = f"[{hostname}]"

        port = parsed.port

        if port is not None:
            default_port = (
                443 if scheme == "https" else 80
            )

            if port != default_port:
                hostname = f"{hostname}:{port}"

        return urlunsplit(
            (
                scheme,
                hostname,
                parsed.path or "/",
                parsed.query,
                "",
            )
        )

    except ValueError:
        return None


def extract_urls(value: Any) -> set[str]:
    """
    Recursively extract public-web URL candidates
    from nested metadata structures.
    """

    urls = set()

    if isinstance(value, str):

        matches = re.findall(
            r"""https?://[^\s<>"'`\\]+""",
            value,
            flags=re.IGNORECASE,
        )

        for match in matches:

            url = normalise_url(
                match.rstrip(".,;:)]}")
            )

            if url:
                urls.add(url)

    elif isinstance(value, dict):

        for item in value.values():
            urls.update(extract_urls(item))

    elif isinstance(value, (list, tuple)):

        for item in value:
            urls.update(extract_urls(item))

    return urls


@dataclass
class URLAccessPolicy:

    mode: InvestigationMode

    initial_urls: set[str] = field(
        default_factory=set
    )

    discovered_urls: set[str] = field(
        default_factory=set
    )

    visited_urls: set[str] = field(
        default_factory=set
    )

    denied_urls: list[str] = field(
        default_factory=list
    )

    @classmethod
    def from_pair(
        cls,
        pair: CurationInput,
        mode: InvestigationMode,
    ) -> "URLAccessPolicy":

        urls = set()

        for record in pair.root:

            metadata = record.data.model_dump(
                mode="json"
            )

            urls.update(extract_urls(metadata))

        return cls(
            mode=mode,
            initial_urls=urls,
        )

    @property
    def allowed_urls(self) -> set[str]:

        return (
            self.initial_urls
            | self.discovered_urls
        )

    def is_allowed(self, url: str) -> bool:

        normalised = normalise_url(url)

        if not normalised:
            return False

        if self.mode == "metadata_only":
            return False

        if self.mode == "web_search":
            return True

        return normalised in self.allowed_urls

    def add_discovered_urls(
        self,
        urls: list[str],
    ) -> None:

        for url in urls:

            normalised = normalise_url(url)

            if normalised:
                self.discovered_urls.add(
                    normalised
                )

    def register_visit(self, url: str) -> None:

        normalised = normalise_url(url)

        if normalised:
            self.visited_urls.add(normalised)

    def register_denial(self, url: str) -> None:

        self.denied_urls.append(url)

    def summary(self) -> dict:

        return {
            "mode": self.mode,
            "initial_urls": sorted(self.initial_urls),
            "discovered_urls": sorted(
                self.discovered_urls
            ),
            "visited_urls": sorted(self.visited_urls),
            "denied_urls": self.denied_urls.copy(),
        }