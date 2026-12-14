'''
Pydantic AI ecosystem also offers a built-in web_fetch_tool 
with SSRF protection, which is worth examining later
'''
import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx


MAX_BYTES = 10 * 1024 * 1024
MAX_REDIRECTS = 5

HEADERS = {
    "User-Agent": "ScientificMetadataCurator/0.1",
    "Accept": "*/*",
}


async def validate_url(url: str) -> None:
    parsed = urlsplit(url)

    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only HTTP and HTTPS are allowed")

    if not parsed.hostname:
        raise ValueError("Missing hostname")

    if parsed.username or parsed.password:
        raise ValueError("Credentials in URLs are forbidden")

    if parsed.port not in {None, 80, 443}:
        raise ValueError("Non-standard ports are forbidden")

    loop = asyncio.get_running_loop()

    addresses = await asyncio.wait_for(
        loop.getaddrinfo(
            parsed.hostname,
            parsed.port or (
                443 if parsed.scheme == "https" else 80
            ),
            type=socket.SOCK_STREAM,
        ),
        timeout=5,
    )

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])

        if not ip.is_global:
            raise ValueError(
                "Non-public network addresses are forbidden"
            )


async def _safe_get(
    url: str,
    headers: dict[str, str] | None = None,
) -> tuple[str, int, str, str, bool]:

    current_url = url
    request_headers = {**HEADERS, **(headers or {})}

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(15, connect=5),
        follow_redirects=False,
        trust_env=False,
    ) as client:

        for _ in range(MAX_REDIRECTS + 1):
            await validate_url(current_url)

            async with client.stream(
                "GET",
                current_url,
                headers=request_headers,
            ) as response:

                if response.status_code in {
                    301, 302, 303, 307, 308
                }:
                    location = response.headers.get("location")

                    if not location:
                        raise ValueError(
                            "Redirect without location"
                        )

                    current_url = urljoin(
                        str(response.url), location
                    )

                    # Never forward credentials on redirects.
                    request_headers = HEADERS.copy()
                    continue

                response.raise_for_status()

                content_type = response.headers.get(
                    "content-type", ""
                ).lower()

                if not any(
                    x in content_type
                    for x in (
                        "text/",
                        "json",
                        "xml",
                        "markdown",
                    )
                ):
                    raise ValueError(
                        f"Unsupported content type: {content_type}"
                    )

                

                body = bytearray()
                truncated = False

                async for chunk in response.aiter_bytes(chunk_size=65536):
                    remaining = MAX_BYTES - len(body)

                    if len(chunk) > remaining:
                        # Partial HTML or text can still be useful.
                        # Partial JSON cannot be parsed reliably.
                        if "json" in content_type or "xml" in content_type:
                            raise ValueError("Structured response exceeds size limit")

                        body.extend(chunk[:remaining])
                        truncated = True
                        break

                    body.extend(chunk)

                text = body.decode(
                    response.encoding or "utf-8",
                    errors="replace",
                )

                return (
                    str(response.url),
                    response.status_code,
                    content_type,
                    text,
                    truncated,
                )

        raise ValueError("Too many redirects")


async def safe_get(
    url: str,
    headers: dict[str, str] | None = None,
) -> tuple[str, int, str, str, bool]:

    return await asyncio.wait_for(
        _safe_get(url, headers),
        timeout=45,
    )
