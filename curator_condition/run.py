"""Run the original Label Studio panel with visible-link browser retrieval."""
import argparse
import asyncio
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, Error as BrowserError
from pydantic_ai import Agent
from pydantic_ai.usage import UsageLimits

from public_proxy import public_proxy
from pydantic_ai.exceptions import ModelAPIError, UsageLimitExceeded
from src.curation_agent.provider import record_model_failure
from src.curation_agent.agent import INSTRUCTIONS
from src.curation_agent.models import CurationOutput
from src.curation_agent.retrieval.adapters import ADAPTERS
from src.curation_agent.retrieval.http import safe_get
from src.curation_agent.retrieval.web import looks_blocked
from src.curation_agent.observability import setup_observability
from src.curation_agent.provider import get_model


SNAPSHOT = """() => {
  const links = Array.from(document.querySelectorAll('a[href]'))
    .filter(a => a.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})
      && a.getClientRects().length > 0 && /^https?:$/.test(a.protocol))
    .map(a => ({url:a.href, text:(a.innerText || a.getAttribute('aria-label') ||
      a.querySelector('img')?.alt || '').trim()}));
  return {text:document.body.innerText, links};
}"""


# SourceForge's Cloudflare blocks the automated browser but serves plain HTTP clients.
# SourceForge requests are fetched with the plain HTTP client and rendered in the
# browser, so the agent sees the real page.
PLAIN_HTTP_RESOURCES = {"document", "stylesheet", "script"}


def is_sourceforge(url):
    host = urlsplit(url).hostname or ""
    return host == "sourceforge.net" or host.endswith((".sourceforge.net", ".sourceforge.io"))


async def handle_request(route):
    req = route.request
    if req.method not in ('GET', 'HEAD', 'OPTIONS') or urlsplit(req.url).scheme not in ('http', 'https'):
        await route.abort()
    else:
        await route.continue_()


async def investigate(browser, panel, agent_model, log):
    """Run the agent on one panel. Fills log["visits"], log["pages"] and log["rejected_links"]
    as it goes, so the caller keeps them even if the run stops early."""
    visits, pages, rejected = log["visits"], log["pages"], log["rejected_links"]
    context = await browser.new_context(accept_downloads=False, service_workers="block")
    await context.route("**/*", handle_request)
    try:
        page = await context.new_page()
        await page.set_content(panel)
        initial = await page.evaluate(SNAPSHOT)
        allowed = {link["url"] for link in initial["links"]}
        adapter_results = {}
        current = None  # The pages record of the link being loaded.

        async def plain_http(route):
            req = route.request
            if req.method != "GET" or req.resource_type not in PLAIN_HTTP_RESOURCES:
                return await route.fallback()
            try:
                final, status, content_type, body, _ = await safe_get(req.url)
            except Exception as exc:
                if req.resource_type == "document":
                    visits.append({"requested": req.url, "method": "plain_http", "error": type(exc).__name__})
                    if current is not None and req.frame == page.main_frame:
                        current["problems"].append(f"plain_http_error:{type(exc).__name__}")
                return await route.fallback()
            if req.resource_type == "document":
                visits.append({"requested": req.url, "method": "plain_http", "final": final, "status": status})
                if current is not None and req.frame == page.main_frame:
                    current["plain_http"] = True
            if (final.split("#")[0] != req.url.split("#")[0] and "html" in content_type
                    and not re.search(r"<base\b", body, re.IGNORECASE)):
                # Playwright does not route redirected requests, so serve the final page here
                # and keep relative links and meta refreshes resolving against its URL.
                tag = f'<base href="{html.escape(final)}">'
                body, found = re.subn(r"<head\b[^>]*>", lambda m: m.group(0) + tag, body,
                                      count=1, flags=re.IGNORECASE)
                if not found:
                    body = tag + body
            # safe_get returns decoded text, which fulfill sends as UTF-8.
            await route.fulfill(status=status, body=body,
                                content_type=content_type.split(";")[0] + "; charset=utf-8")

        await context.route(is_sourceforge, plain_http)
        browser_url = None
        browser_status = None
        browser_challenge = False

        async def fallback_summary(url, offset, record):
            if url not in adapter_results:
                adapter_results[url] = ("", None)
                for adapter in ADAPTERS:
                    try:
                        result = await adapter(url, public_summary=True)
                    except Exception as exc:
                        visits.append({"requested": url, "method": adapter.__name__,
                                       "error": type(exc).__name__})
                        adapter_results[url] = ("", f"adapter_error:{type(exc).__name__}")
                        break
                    if result is not None:
                        adapter_results[url] = (result.content, None if result.content else "empty_summary")
                        visits.append({"requested": url, "method": result.method,
                                       "summary_available": bool(result.content)})
                        break
                else:
                    visits.append({"requested": url, "method": "adapter", "error": "No adapter for this page"})
                    adapter_results[url] = ("", "no_adapter")
            summary, problem = adapter_results[url]
            if problem and problem not in record["problems"]:
                record["problems"].append(problem)
            if not summary:
                record["served"] = "unavailable"
                return {"url": url, "error": "Page content unavailable."}
            record["served"] = "summary"
            end = offset + 25000
            return {"url": url, "text": summary[offset:end],
                    "next_offset": end if end < len(summary) else None}

        # The agent may request several links at once, but they share one browser tab.
        tab_lock = asyncio.Lock()

        async def open_link(url: str, offset: int = 0) -> dict:
            """Read a displayed link. Use offset to read more of a long page."""
            async with tab_lock:
                return await read_link(url, offset)

        async def reset_tab():
            # After a failed load, Chromium's error page arrives late and interrupts the next
            # navigation in the same tab, so continue in a fresh tab.
            nonlocal page, browser_url
            browser_url = None
            await page.close()
            page = await context.new_page()

        async def read_link(url, offset):
            nonlocal browser_url, browser_status, browser_challenge, current
            if url not in allowed or offset < 0:
                rejected.append({"url": url, "offset": offset})
                return {"error": "Select a displayed link and a nonnegative offset."}
            if browser_url != url:
                browser_url = None
                current = {"url": url, "final": None, "status": None, "served": None,
                           "plain_http": False, "problems": []}
                pages.append(current)
                visit = {"requested": url}
                visits.append(visit)
                try:
                    response = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    try:
                        await page.wait_for_load_state("networkidle", timeout=2500)
                    except BrowserError:
                        pass
                except BrowserError as exc:
                    reason = str(exc).splitlines()[0][:200]
                    visit.update(loaded=False, error=reason)
                    current["problems"].append(f"browser_error:{reason}")
                    await reset_tab()
                    return await fallback_summary(url, offset, current)
                browser_status = response.status if response else None
                # Cloudflare marks bot challenges with this header; they never clear for the
                # automated browser, though a curator's normal browser passes them.
                browser_challenge = bool(response) and response.headers.get("cf-mitigated") == "challenge"
                visit.update(loaded=True, final=page.url, status=browser_status)
                current.update(final=page.url, status=browser_status)
                browser_url = url
            record = current
            try:
                visible = await page.evaluate(SNAPSHOT)
            except BrowserError as exc:
                record["problems"].append(f"browser_error:{str(exc).splitlines()[0][:200]}")
                await reset_tab()
                return await fallback_summary(url, offset, record)
            problem = None
            if browser_challenge:
                problem = "cloudflare_challenge"
            elif (browser_status or 0) >= 400:
                problem = f"http_{browser_status}"
            elif not visible["text"].strip():
                problem = "empty_page"
            elif looks_blocked(visible["text"]):
                problem = "blocked_page"
            if problem:
                if problem not in record["problems"]:
                    record["problems"].append(problem)
                return await fallback_summary(url, offset, record)
            record["served"] = "page"
            # Paginate text and anchors together so every displayed link remains accessible.
            rendered = visible["text"] + "\n\nLinks\n" + "\n".join(
                f"{a['text']}  {a['url']}" for a in visible["links"])
            chunk = rendered[offset:offset + 25000]
            allowed.update(a["url"] for a in visible["links"] if a["url"] in chunk)
            return {"url": page.url, "text": chunk,
                    "next_offset": offset + len(chunk) if offset + len(chunk) < len(rendered) else None}

        agent = Agent(model=agent_model, tools=[open_link], output_type=CurationOutput,
                      instructions=agent_instructions())
        result = await agent.run(json.dumps(initial, ensure_ascii=False),
                                 usage_limits=UsageLimits(request_limit=REQUEST_LIMIT,
                                                          tool_calls_limit=TOOL_CALLS_LIMIT))
        usage = result.usage  # A property in pydantic-ai 2.x.
        log["usage"] = {k: getattr(usage, k, None)
                        for k in ("requests", "tool_calls", "input_tokens", "output_tokens")}
        return result.output
    finally:
        await context.close()


REQUEST_LIMIT = 15
TOOL_CALLS_LIMIT = 12
# Browser with SourceForge over plain HTTP and adapter summaries as fallback.
# Earlier conditions (curator_matched, curator_matched_public_summaries) had SourceForge blocked.
CONDITION = "curator_matched_v2"


def agent_instructions():
    return (INSTRUCTIONS + "\nAssess the A and B records displayed in the panel. "
            "You can open displayed links and follow links from those pages. "
            "Do not search, construct URLs, or use outside evidence.")


def page_failures(pages):
    """Links the agent opened but could not read as the curator would have seen them."""
    return [p for p in pages if p["served"] != "page"]


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def check_saved(path, uid, condition):
    saved = json.loads(path.read_text())
    if saved.get("condition", "curator_matched") != condition:
        raise ValueError(f"{path} belongs to another retrieval condition")
    if saved["pair_id"] != uid:
        raise ValueError(f"{path} belongs to another pair list")


async def launch(pw, proxy):
    return await pw.chromium.launch(proxy={"server": proxy, "bypass": "<-loopback>"},
                                    args=["--disable-quic", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])


async def run_pairs(ids, panels, output, condition=CONDITION, concurrency=1, limit=None):
    """Run the first limit pairs in ids (all by default), skipping finished ones.
    Files are pair_<n>.json, numbered by position in the full ids list."""
    output.mkdir(parents=True, exist_ok=True)
    width = max(2, len(str(len(ids))))
    queue = asyncio.Queue()
    for i, uid in enumerate(ids[:limit], 1):
        dest = output / f"pair_{i:0{width}}.json"
        budget_file = output / "budget_exhausted" / dest.name
        if dest.exists():
            check_saved(dest, uid, condition)
        elif budget_file.exists():
            check_saved(budget_file, uid, condition)
        else:
            queue.put_nowait((uid, dest, budget_file))
    print(f"{queue.qsize()} of {len(ids[:limit])} pairs to run", flush=True)
    tracing = setup_observability()
    try:
        async with public_proxy() as proxy, async_playwright() as pw:
            state = {"browser": await launch(pw, proxy)}
            relaunching = asyncio.Lock()
            model = get_model()

            async def worker():
                while not queue.empty():
                    uid, dest, budget_file = queue.get_nowait()
                    log = {"visits": [], "pages": [], "rejected_links": [], "usage": None}
                    started = time.monotonic()
                    base = dict(pair_id=uid, condition=condition)
                    try:
                        verdict = await investigate(state["browser"], panels[uid], model, log)
                    except UsageLimitExceeded as error:
                        write_json(budget_file, dict(base, status="budget_exhausted", reason=str(error),
                                                     seconds=round(time.monotonic() - started, 1),
                                                     page_failures=len(page_failures(log["pages"])), **log))
                        print(f"{uid}: budget exhausted", flush=True)
                        continue
                    except ModelAPIError as error:
                        record_model_failure(output, uid, error)
                        continue
                    except Exception as error:
                        # Not saved as a result, so the pair is retried on the next run.
                        with (output / "pair_errors.jsonl").open("a", encoding="utf-8") as errors:
                            errors.write(json.dumps({"pair_id": uid, "error": type(error).__name__,
                                                     "message": str(error)[:500]}) + "\n")
                        print(f"{uid}: error {type(error).__name__}", flush=True)
                        async with relaunching:
                            if not state["browser"].is_connected():
                                state["browser"] = await launch(pw, proxy)
                        continue
                    write_json(dest, dict(base, **verdict.model_dump(),
                                          seconds=round(time.monotonic() - started, 1),
                                          page_failures=len(page_failures(log["pages"])), **log))
                    print(f"{uid}: {verdict.decision}", flush=True)

            await asyncio.gather(*(worker() for _ in range(concurrency)))
            await state["browser"].close()
    finally:
        if tracing is not None:
            tracing.flush()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panels", type=Path, default=Path(__file__).with_name("panels.json"))
    parser.add_argument("--ids", type=Path, default=Path(__file__).with_name("pilot_pair_ids.json"),
                        help="JSON array of pair IDs in requested order")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output", type=Path, default=Path("results/pilot") / CONDITION)
    args = parser.parse_args()
    panels = json.loads(args.panels.read_text())
    ids = json.loads(args.ids.read_text())[:args.limit]
    if not ids or any(uid not in panels for uid in ids):
        parser.error("Select existing panel IDs")
    await run_pairs(ids, panels, args.output)


if __name__ == "__main__":
    asyncio.run(main())
