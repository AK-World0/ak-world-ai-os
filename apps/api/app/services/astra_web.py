from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from html.parser import HTMLParser
from io import BytesIO
from urllib.parse import urljoin, urlparse

import httpx
from pypdf import PdfReader

from app.core.config import Settings, get_settings
from app.services.astra_final_core import is_deep_research_mode, mode_family, research_query_plan
from app.services.web_search_provider import WebSearchProviderError, execute_linkup_search, execute_tavily_search

_URL_RE = re.compile(r"https?://[^\s<>()\[\]{}\"']+", re.IGNORECASE)
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain"}


class AstraWebError(RuntimeError):
    pass


@dataclass(frozen=True)
class AstraWebSource:
    title: str
    url: str
    excerpt: str
    source_type: str


@dataclass(frozen=True)
class AstraWebContext:
    text: str
    sources: list[AstraWebSource]
    provider: str | None
    searched: bool
    crawled_pages: int
    query_count: int = 0


class _ReadableHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._blocked_depth = 0
        self._title_depth = 0
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.lower()
        attributes = dict(attrs)
        if lowered in {"script", "style", "noscript", "svg", "template"}:
            self._blocked_depth += 1
            return
        if lowered == "title":
            self._title_depth += 1
        if lowered == "a" and self._blocked_depth == 0:
            href = attributes.get("href")
            if href:
                self.links.append(href)
        if lowered == "link" and "stylesheet" in str(attributes.get("rel") or "").lower():
            href = attributes.get("href")
            if href:
                self.text_parts.append(f"\n[STYLESHEET: {href}]\n")
        if lowered == "img":
            alt = " ".join(str(attributes.get("alt") or "").split())
            self.text_parts.append(f"\n[IMAGE{': ' + alt if alt else ''}]\n")
        if lowered in {"form", "nav", "button", "input", "video"}:
            label = lowered.upper()
            input_type = str(attributes.get("type") or "").strip()
            self.text_parts.append(f"\n[{label}{': ' + input_type if input_type else ''}]\n")
        inline_style = " ".join(str(attributes.get("style") or "").split())
        if inline_style:
            self.text_parts.append(f"\n[INLINE STYLE: {inline_style[:500]}]\n")
        if lowered in {"p", "div", "section", "article", "main", "header", "footer", "li", "br", "h1", "h2", "h3", "h4", "td", "th"}:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in {"script", "style", "noscript", "svg", "template"} and self._blocked_depth:
            self._blocked_depth -= 1
            return
        if lowered == "title" and self._title_depth:
            self._title_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._blocked_depth:
            return
        cleaned = " ".join(data.split())
        if not cleaned:
            return
        if self._title_depth:
            self.title_parts.append(cleaned)
        self.text_parts.append(cleaned)


def extract_urls(text: str) -> list[str]:
    urls: list[str] = []
    for raw in _URL_RE.findall(text or ""):
        value = raw.rstrip(".,;:!?)]}")
        if value and value not in urls:
            urls.append(value)
    return urls


def _validate_public_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise AstraWebError("Only public HTTP or HTTPS website links are supported")
    if parsed.username is not None or parsed.password is not None:
        raise AstraWebError("Website links containing embedded credentials are not supported")
    if parsed.port not in {None, 80, 443, 8080, 8443}:
        raise AstraWebError("Website link uses a network port that is not allowed")
    host = parsed.hostname.rstrip(".").lower()
    if host in _BLOCKED_HOSTS or host.endswith((".local", ".internal")):
        raise AstraWebError("Private or local network addresses cannot be opened")
    try:
        addresses = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise AstraWebError(f"Website hostname could not be resolved: {host}") from exc
    for entry in addresses:
        address = ipaddress.ip_address(entry[4][0])
        if not address.is_global:
            raise AstraWebError("Private, loopback, reserved, or link-local network addresses cannot be opened")
    return parsed.geturl()


def _decode_response(response: httpx.Response, max_chars: int) -> tuple[str, str, list[str]]:
    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    data = response.content
    if content_type == "application/pdf" or response.url.path.lower().endswith(".pdf"):
        try:
            reader = PdfReader(BytesIO(data))
            parts = [(page.extract_text() or "").strip() for page in reader.pages[:200]]
        except Exception as exc:
            raise AstraWebError("The linked PDF could not be read safely") from exc
        return response.url.path.rsplit("/", 1)[-1] or "Linked PDF", "\n\n".join(part for part in parts if part)[:max_chars], []
    if content_type in {"application/json", "text/plain", "text/markdown", "text/csv", "application/xml", "text/xml"}:
        text = data.decode(response.encoding or "utf-8", errors="replace")
        return response.url.host or "Web document", text[:max_chars], []
    if content_type not in {"text/html", "application/xhtml+xml", ""}:
        raise AstraWebError(f"Unsupported website content type: {content_type or 'unknown'}")
    parser = _ReadableHTML()
    parser.feed(data.decode(response.encoding or "utf-8", errors="replace"))
    title = " ".join(parser.title_parts).strip() or response.url.host or "Web page"
    text = re.sub(r"[ \t]+", " ", " ".join(parser.text_parts))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return title[:300], text[:max_chars], parser.links


def _buffer_decoded_response(response: httpx.Response, content: bytes) -> httpx.Response:
    # response.iter_bytes() has already decoded compressed transfer content.
    # Remove upstream encoding/length headers before rebuilding the response,
    # otherwise HTTPX attempts a second decompression.
    decoded_headers = httpx.Headers(
        (name, value)
        for name, value in response.headers.multi_items()
        if name.lower() not in {"content-encoding", "content-length", "transfer-encoding"}
    )
    return httpx.Response(
        status_code=response.status_code,
        headers=decoded_headers,
        content=content,
        request=response.request,
    )


def _fetch_one(url: str, *, settings: Settings) -> tuple[AstraWebSource, list[str]]:
    current = _validate_public_url(url)
    headers = {
        "User-Agent": "AstraAI-ResearchBot/1.0 (+https://astraai.pro)",
        "Accept": "text/html,application/xhtml+xml,application/pdf,text/plain,application/json;q=0.9,*/*;q=0.5",
    }
    with httpx.Client(timeout=settings.astra_web_request_timeout_seconds, follow_redirects=False, headers=headers) as client:
        for _ in range(5):
            with client.stream("GET", current) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise AstraWebError("Website redirect did not include a destination")
                    current = _validate_public_url(urljoin(current, location))
                    continue
                if response.is_error:
                    raise AstraWebError(f"Website returned HTTP {response.status_code}")
                length = response.headers.get("content-length")
                try:
                    declared_length = int(length) if length else 0
                except ValueError:
                    declared_length = 0
                if declared_length > settings.astra_web_max_download_bytes:
                    raise AstraWebError("Website response is too large to inspect safely")
                chunks: list[bytes] = []
                received = 0
                for chunk in response.iter_bytes():
                    received += len(chunk)
                    if received > settings.astra_web_max_download_bytes:
                        raise AstraWebError("Website response is too large to inspect safely")
                    chunks.append(chunk)
                buffered = _buffer_decoded_response(response, b"".join(chunks))
            title, text, links = _decode_response(buffered, settings.astra_web_page_max_chars)
            if not text:
                raise AstraWebError("Website did not expose readable text content")
            return AstraWebSource(title=title, url=str(buffered.url), excerpt=text, source_type="web_page"), links
    raise AstraWebError("Website redirected too many times")


def crawl_public_website(url: str, *, settings: Settings | None = None) -> list[AstraWebSource]:
    active = settings or get_settings()
    first, links = _fetch_one(url, settings=active)
    sources = [first]
    root = urlparse(first.url)
    candidates: list[str] = []
    for href in links:
        absolute = urljoin(first.url, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != root.netloc.lower():
            continue
        normalized = parsed._replace(fragment="").geturl()
        path = parsed.path.lower()
        if any(path.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".mp4", ".mp3", ".zip", ".css", ".js")):
            continue
        if normalized not in candidates and normalized != first.url:
            candidates.append(normalized)
    preferred_terms = ("about", "service", "product", "contact", "pricing", "team", "solution", "work", "portfolio")
    candidates.sort(key=lambda item: (0 if any(term in urlparse(item).path.lower() for term in preferred_terms) else 1, len(item)))
    for candidate in candidates:
        if len(sources) >= active.astra_web_max_pages:
            break
        try:
            page, _ = _fetch_one(candidate, settings=active)
        except AstraWebError:
            continue
        if page.url not in {item.url for item in sources}:
            sources.append(page)
    return sources


def _search_sources(query: str, *, settings: Settings) -> tuple[list[AstraWebSource], str | None]:
    result = None
    if settings.linkup_search_enabled:
        result = execute_linkup_search(query=query, settings=settings)
    elif settings.tavily_search_enabled:
        result = execute_tavily_search(query=query, settings=settings)
    if result is None:
        return [], None
    return [
        AstraWebSource(title=item.title, url=item.url, excerpt=item.content, source_type="web_search")
        for item in result.results
    ], result.provider


def web_research_requested(prompt: str, *, mode: str) -> bool:
    if extract_urls(prompt):
        return True
    if mode_family(mode) == "research":
        return True
    return bool(re.search(
        r"\b(search|find|research|latest|current|companies|leads|competitors|links?|sources?|visit|browse|crawl|audit|inspect|lookup|open|dhoondo|dhundo|talash|nikalo|check karo|visit karo|website ko dekho|website check karo)\b",
        prompt,
        re.IGNORECASE,
    ))


def build_astra_web_context(prompt: str, *, mode: str, settings: Settings | None = None) -> AstraWebContext:
    active = settings or get_settings()
    direct_urls = extract_urls(prompt)[: active.astra_web_max_direct_urls]
    sources: list[AstraWebSource] = []
    for url in direct_urls:
        try:
            sources.extend(crawl_public_website(url, settings=active))
        except AstraWebError as exc:
            sources.append(AstraWebSource(title="Website access note", url=url, excerpt=str(exc), source_type="web_error"))

    searched = False
    provider: str | None = None
    query_count = 0
    research_language = web_research_requested(prompt, mode=mode)
    research_mode = mode_family(mode) == "research"
    if research_mode or (not direct_urls and research_language):
        queries = research_query_plan(
            prompt,
            mode=mode,
            max_queries=3 if is_deep_research_mode(mode) else 1,
        ) or [prompt]
        aggregate_search_sources: list[AstraWebSource] = []
        search_seen: set[str] = set()
        errors: list[str] = []
        for query in queries:
            try:
                query_sources, query_provider = _search_sources(query, settings=active)
            except WebSearchProviderError as exc:
                errors.append(str(exc))
                continue
            query_count += 1
            if query_provider and provider is None:
                provider = query_provider
            for source in query_sources:
                key = source.url or f"{source.title}:{source.excerpt[:120]}"
                if key in search_seen:
                    continue
                search_seen.add(key)
                aggregate_search_sources.append(source)

        verified_sources: list[AstraWebSource] = []
        verified_count = 0
        verification_cap = min(active.astra_web_max_pages, 5 if is_deep_research_mode(mode) else 3)
        for source in aggregate_search_sources:
            if verified_count < verification_cap and source.url:
                try:
                    page, _ = _fetch_one(source.url, settings=active)
                except AstraWebError:
                    verified_sources.append(source)
                else:
                    verified_sources.append(page)
                    verified_count += 1
            else:
                verified_sources.append(source)
        sources.extend(verified_sources)
        searched = bool(aggregate_search_sources)
        if not aggregate_search_sources and errors:
            sources.append(AstraWebSource(title="Web search note", url="", excerpt=errors[-1][:600], source_type="web_error"))

    deduped: list[AstraWebSource] = []
    seen: set[str] = set()
    for source in sources:
        key = source.url or f"{source.title}:{source.excerpt[:120]}"
        if key in seen:
            continue
        seen.add(key)
        deduped.append(source)

    blocks: list[str] = []
    for index, source in enumerate(deduped, start=1):
        location = source.url or "No URL"
        blocks.append(f"WEB SOURCE [{index}]\nTITLE: {source.title}\nURL: {location}\nCONTENT:\n{source.excerpt}")
    text = "\n\n".join(blocks)
    return AstraWebContext(
        text=text[: active.astra_web_context_max_chars],
        sources=deduped,
        provider=provider,
        searched=searched,
        crawled_pages=sum(1 for item in deduped if item.source_type == "web_page"),
        query_count=query_count,
    )
