from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings, get_settings


class WebSearchProviderError(RuntimeError):
    pass


class WebSearchGovernanceError(WebSearchProviderError):
    def __init__(
        self,
        message: str,
        *,
        request_id: str | None,
        credits_used: int = 0,
        cost_microusd: int = 0,
    ) -> None:
        super().__init__(message)
        self.request_id = request_id
        self.credits_used = credits_used
        self.cost_microusd = cost_microusd


@dataclass(frozen=True)
class WebSearchItem:
    title: str
    url: str
    content: str
    score: float | None


@dataclass(frozen=True)
class WebSearchResult:
    provider: str
    query: str
    request_id: str | None
    request_count: int
    credits_used: int
    cost_microusd: int
    response_time_seconds: float | None
    results: list[WebSearchItem]


def _normalized_query(query: str, *, max_characters: int) -> tuple[str, bool]:
    normalized = " ".join(query.split()).strip()
    if not normalized:
        raise WebSearchProviderError("Web search query cannot be empty")
    if len(normalized) <= max_characters:
        return normalized, False
    truncated = normalized[:max_characters].rstrip()
    if " " in truncated:
        truncated = truncated.rsplit(" ", 1)[0].rstrip()
    if not truncated:
        truncated = normalized[:max_characters]
    return truncated, True


def execute_tavily_search(
    *,
    query: str,
    settings: Settings | None = None,
) -> WebSearchResult:
    active_settings = settings or get_settings()
    if not active_settings.tavily_search_enabled:
        raise WebSearchProviderError("Tavily Search is disabled by configuration")
    if not active_settings.tavily_api_key:
        raise WebSearchProviderError("Tavily Search API key is not configured")

    normalized_query, _ = _normalized_query(
        query,
        max_characters=active_settings.tavily_query_max_characters,
    )
    body: dict[str, Any] = {
        "query": normalized_query,
        "search_depth": "basic",
        "max_results": active_settings.tavily_max_results,
        "topic": "general",
        "include_answer": False,
        "include_raw_content": False,
        "include_images": False,
        "auto_parameters": False,
        "include_usage": True,
    }
    headers = {
        "Authorization": f"Bearer {active_settings.tavily_api_key}",
        "Content-Type": "application/json",
    }
    project_id = active_settings.tavily_project_id.strip()
    if project_id:
        headers["X-Project-ID"] = project_id

    endpoint = f"{active_settings.tavily_api_base_url.rstrip('/')}/search"
    with httpx.Client(timeout=active_settings.tavily_request_timeout_seconds) as client:
        response = client.post(endpoint, headers=headers, json=body)

    try:
        payload = response.json()
    except ValueError as exc:
        raise WebSearchProviderError("Tavily returned a non-JSON response") from exc

    if response.is_error:
        detail = payload.get("detail") if isinstance(payload, dict) else payload
        raise WebSearchProviderError(
            f"Tavily Search failed with HTTP {response.status_code}: {str(detail)[:500]}"
        )
    if not isinstance(payload, dict):
        raise WebSearchProviderError("Tavily returned an unexpected response shape")

    request_id = str(payload.get("request_id") or "").strip() or None
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    credits_raw = usage.get("credits")
    if credits_raw is None:
        raise WebSearchGovernanceError(
            "Tavily response did not include governed credit usage",
            request_id=request_id,
            credits_used=0,
        )
    try:
        credits_used = int(credits_raw)
    except (TypeError, ValueError) as exc:
        raise WebSearchGovernanceError(
            "Tavily returned invalid credit usage",
            request_id=request_id,
            credits_used=0,
        ) from exc
    if credits_used < 1:
        raise WebSearchGovernanceError(
            "Tavily returned non-positive governed credit usage",
            request_id=request_id,
            credits_used=credits_used,
        )
    if credits_used > active_settings.tavily_max_credits_per_request:
        raise WebSearchGovernanceError(
            (
                "Tavily Search exceeded governed credit cap: "
                f"observed {credits_used}, allowed {active_settings.tavily_max_credits_per_request}"
            ),
            request_id=request_id,
            credits_used=credits_used,
        )

    items: list[WebSearchItem] = []
    seen_urls: set[str] = set()
    for raw in payload.get("results") or []:
        if not isinstance(raw, dict):
            continue
        url = str(raw.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        title = str(raw.get("title") or url).strip()[:300]
        content = str(raw.get("content") or "").strip()[:5000]
        score_raw = raw.get("score")
        try:
            score = float(score_raw) if score_raw is not None else None
        except (TypeError, ValueError):
            score = None
        items.append(
            WebSearchItem(
                title=title,
                url=url,
                content=content,
                score=score,
            )
        )
        seen_urls.add(url)

    if not items:
        raise WebSearchProviderError("Tavily Search returned no usable source URLs")

    response_time_raw = payload.get("response_time")
    try:
        response_time = float(response_time_raw) if response_time_raw is not None else None
    except (TypeError, ValueError):
        response_time = None

    return WebSearchResult(
        provider="tavily",
        query=normalized_query,
        request_id=request_id,
        request_count=1,
        credits_used=credits_used,
        cost_microusd=0,
        response_time_seconds=response_time,
        results=items,
    )

def execute_linkup_search(
    *,
    query: str,
    settings: Settings | None = None,
) -> WebSearchResult:
    active_settings = settings or get_settings()
    if not active_settings.linkup_search_enabled:
        raise WebSearchProviderError("Linkup Search is disabled by configuration")
    if not active_settings.linkup_api_key:
        raise WebSearchProviderError("Linkup Search API key is not configured")
    if (
        active_settings.linkup_cost_microusd_per_request
        > active_settings.linkup_max_request_cost_microusd
    ):
        raise WebSearchGovernanceError(
            "Linkup Search configured request cost exceeds governed request cost ceiling",
            request_id=None,
            cost_microusd=active_settings.linkup_cost_microusd_per_request,
        )

    normalized_query, _ = _normalized_query(
        query,
        max_characters=active_settings.linkup_query_max_characters,
    )
    body: dict[str, Any] = {
        "q": normalized_query,
        "depth": "standard",
        "outputType": "searchResults",
        "includeImages": False,
        "maxResults": active_settings.linkup_max_results,
    }
    headers = {
        "Authorization": f"Bearer {active_settings.linkup_api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    endpoint = f"{active_settings.linkup_api_base_url.rstrip('/')}/search"
    with httpx.Client(timeout=active_settings.linkup_request_timeout_seconds) as client:
        response = client.post(endpoint, headers=headers, json=body)

    try:
        payload = response.json()
    except ValueError as exc:
        raise WebSearchProviderError("Linkup returned a non-JSON response") from exc

    if response.is_error:
        detail = payload
        if isinstance(payload, dict):
            detail = payload.get("detail") or payload.get("error") or payload.get("message") or payload
        raise WebSearchProviderError(
            f"Linkup Search failed with HTTP {response.status_code}: {str(detail)[:500]}"
        )
    if not isinstance(payload, dict):
        raise WebSearchProviderError("Linkup returned an unexpected response shape")

    request_id = (
        str(response.headers.get("x-request-id") or "").strip()
        or str(payload.get("requestId") or payload.get("request_id") or "").strip()
        or None
    )

    items: list[WebSearchItem] = []
    seen_urls: set[str] = set()
    for raw in payload.get("results") or []:
        if not isinstance(raw, dict):
            continue
        url = str(raw.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        title = str(raw.get("name") or raw.get("title") or url).strip()[:300]
        content = str(raw.get("content") or raw.get("snippet") or "").strip()[:5000]
        items.append(
            WebSearchItem(
                title=title,
                url=url,
                content=content,
                score=None,
            )
        )
        seen_urls.add(url)

    if not items:
        raise WebSearchProviderError("Linkup Search returned no usable source URLs")

    return WebSearchResult(
        provider="linkup",
        query=normalized_query,
        request_id=request_id,
        request_count=1,
        credits_used=0,
        cost_microusd=active_settings.linkup_cost_microusd_per_request,
        response_time_seconds=None,
        results=items,
    )
