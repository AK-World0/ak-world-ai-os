from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx

from app.core.config import Settings


class ProviderAdapterError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProviderTextResult:
    text: str
    data: dict[str, Any]
    input_tokens: int
    output_tokens: int
    latency_ms: int
    additional_cost_microusd: int = 0
    safety_classification: str = "external_text_only"


def _json_or_error(response: httpx.Response, provider: str) -> dict[str, Any]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderAdapterError(f"{provider} returned a non-JSON response") from exc
    if response.is_error:
        detail = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(detail, dict):
            message = str(detail.get("message") or detail)
        else:
            message = str(detail or payload)
        raise ProviderAdapterError(f"{provider} request failed with HTTP {response.status_code}: {message[:500]}")
    if not isinstance(payload, dict):
        raise ProviderAdapterError(f"{provider} returned an unexpected response shape")
    return payload


def _openai_text(payload: dict[str, Any]) -> str:
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    chunks: list[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content") or []:
            if not isinstance(content, dict):
                continue
            text = content.get("text")
            if isinstance(text, str) and text.strip():
                chunks.append(text.strip())
    return "\n".join(chunks).strip()


def _openai_web_metadata(payload: dict[str, Any], text: str) -> dict[str, Any]:
    calls = 0
    queries: list[str] = []
    sources: list[dict[str, Any]] = []
    citations: list[dict[str, Any]] = []

    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "web_search_call":
            calls += 1
            action = item.get("action") if isinstance(item.get("action"), dict) else {}
            query = action.get("query")
            if isinstance(query, str) and query.strip():
                queries.append(query.strip())
            action_queries = action.get("queries")
            if isinstance(action_queries, list):
                queries.extend(str(value).strip() for value in action_queries if str(value).strip())
            for source in action.get("sources") or []:
                if not isinstance(source, dict):
                    continue
                url = str(source.get("url") or "").strip()
                title = str(source.get("title") or url or "Web source").strip()
                if url:
                    sources.append({
                        "url": url,
                        "title": title[:300],
                        "type": str(source.get("type") or "web_source"),
                    })
            continue
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if not isinstance(content, dict):
                continue
            for annotation in content.get("annotations") or []:
                if not isinstance(annotation, dict) or annotation.get("type") != "url_citation":
                    continue
                url = str(annotation.get("url") or "").strip()
                if not url:
                    continue
                start = int(annotation.get("start_index") or 0)
                end = int(annotation.get("end_index") or 0)
                excerpt = text[start:end].strip() if 0 <= start < end <= len(text) else ""
                citations.append({
                    "url": url,
                    "title": str(annotation.get("title") or url)[:300],
                    "start_index": start,
                    "end_index": end,
                    "excerpt": excerpt[:1200],
                })

    source_map: dict[str, dict[str, Any]] = {}
    for item in [*sources, *citations]:
        url = str(item.get("url") or "").strip()
        if not url:
            continue
        current = source_map.get(url)
        candidate = {
            "url": url,
            "title": str(item.get("title") or url)[:300],
            "excerpt": str(item.get("excerpt") or "")[:1200],
        }
        if current is None:
            source_map[url] = candidate
            continue
        if not current.get("excerpt") and candidate.get("excerpt"):
            current["excerpt"] = candidate["excerpt"]
        if current.get("title") in {"", url} and candidate.get("title") not in {"", url}:
            current["title"] = candidate["title"]
    deduped_sources = list(source_map.values())

    return {
        "web_search_executed": calls > 0,
        "web_search_call_count": calls,
        "web_search_queries": list(dict.fromkeys(queries)),
        "web_search_sources": deduped_sources,
        "web_search_citations": citations,
    }


class OpenAIResponsesAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def execute(
        self,
        *,
        input_text: str,
        instruction: str | None,
        max_output_tokens: int,
        tool_config: dict[str, Any] | None = None,
        image_inputs: list[dict[str, str]] | None = None,
        stream_callback: Callable[[str], None] | None = None,
    ) -> ProviderTextResult:
        started = time.perf_counter()
        provider_input: Any = input_text
        if image_inputs:
            content: list[dict[str, Any]] = [{"type": "input_text", "text": input_text}]
            for image in image_inputs:
                content.append({
                    "type": "input_image",
                    "image_url": f"data:{image['media_type']};base64,{image['data_base64']}",
                })
            provider_input = [{"role": "user", "content": content}]
        body: dict[str, Any] = {
            "model": self.settings.openai_model,
            "input": provider_input,
            "max_output_tokens": max_output_tokens,
        }
        web_search_requested = bool(tool_config and tool_config.get("type") == "web_search")
        if web_search_requested:
            if not self.settings.openai_web_search_enabled:
                raise ProviderAdapterError("OpenAI web search is disabled by configuration")
            body["tools"] = [{
                "type": "web_search",
                "search_context_size": self.settings.openai_web_search_context_size,
                "external_web_access": True,
            }]
            body["tool_choice"] = "required"
            body["max_tool_calls"] = self.settings.openai_web_search_max_tool_calls
            body["include"] = ["web_search_call.action.sources"]
        if instruction:
            body["instructions"] = instruction
        endpoint = f"{self.settings.openai_api_base_url.rstrip('/')}/responses"
        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        response_request_id: str | None = None
        if stream_callback is None:
            with httpx.Client(timeout=self.settings.ai_gateway_timeout_seconds) as client:
                response = client.post(endpoint, headers=headers, json=body)
            payload = _json_or_error(response, "OpenAI")
            response_request_id = response.headers.get("x-request-id")
            text = _openai_text(payload)
        else:
            body["stream"] = True
            chunks: list[str] = []
            payload: dict[str, Any] = {}
            with httpx.Client(timeout=self.settings.ai_gateway_timeout_seconds) as client:
                with client.stream("POST", endpoint, headers=headers, json=body) as response:
                    response_request_id = response.headers.get("x-request-id")
                    if response.is_error:
                        response.read()
                        _json_or_error(response, "OpenAI")
                    for line in response.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw or raw == "[DONE]":
                            continue
                        try:
                            event = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(event, dict):
                            continue
                        event_type = str(event.get("type") or "")
                        if event_type == "response.output_text.delta":
                            delta = str(event.get("delta") or "")
                            if delta:
                                chunks.append(delta)
                                stream_callback(delta)
                        elif event_type == "response.completed" and isinstance(event.get("response"), dict):
                            payload = dict(event["response"])
                        elif event_type == "error":
                            detail = event.get("error")
                            message = detail.get("message") if isinstance(detail, dict) else detail
                            raise ProviderAdapterError(f"OpenAI streaming request failed: {str(message or 'unknown error')[:500]}")
            text = "".join(chunks).strip()
            if not payload:
                payload = {"status": "completed", "output_text": text, "usage": {}}
            elif not _openai_text(payload) and text:
                payload["output_text"] = text
        if not text:
            raise ProviderAdapterError("OpenAI returned no text output")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        web_metadata = _openai_web_metadata(payload, text) if web_search_requested else {
            "web_search_executed": False,
            "web_search_call_count": 0,
            "web_search_queries": [],
            "web_search_sources": [],
            "web_search_citations": [],
        }
        tool_cost = (
            int(web_metadata["web_search_call_count"])
            * self.settings.openai_web_search_cost_microusd_per_call
        )
        observed_web_search_calls = int(web_metadata["web_search_call_count"] or 0)
        configured_web_search_call_cap = (
            int(self.settings.openai_web_search_max_tool_calls)
            if web_search_requested
            else 0
        )
        web_search_call_overrun = max(
            0,
            observed_web_search_calls - configured_web_search_call_cap,
        )
        return ProviderTextResult(
            text=text,
            data={
                "provider_response_id": payload.get("id"),
                "provider_request_id": response_request_id,
                "adapter_mode": "openai_responses_api",
                "provider_status": payload.get("status"),
                "incomplete_reason": (payload.get("incomplete_details") or {}).get("reason") if isinstance(payload.get("incomplete_details"), dict) else None,
                "truncated": payload.get("status") == "incomplete" or ((payload.get("incomplete_details") or {}).get("reason") == "max_output_tokens" if isinstance(payload.get("incomplete_details"), dict) else False),
                "web_search_configured_max_tool_calls": configured_web_search_call_cap,
                "web_search_tool_call_cap_exceeded": web_search_call_overrun > 0,
                "web_search_tool_call_overrun": web_search_call_overrun,
                **web_metadata,
            },
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
            additional_cost_microusd=tool_cost,
            safety_classification=(
                "external_web_read_only" if web_metadata["web_search_executed"] else "external_text_only"
            ),
        )


class AnthropicMessagesAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def execute(
        self, *, input_text: str, instruction: str | None, max_output_tokens: int, tool_config: dict[str, Any] | None = None, image_inputs: list[dict[str, str]] | None = None, stream_callback: Callable[[str], None] | None = None
    ) -> ProviderTextResult:
        if tool_config:
            raise ProviderAdapterError("Anthropic tool execution is not enabled in this adapter")
        started = time.perf_counter()
        message_content: Any = input_text
        if image_inputs:
            blocks: list[dict[str, Any]] = []
            for image in image_inputs:
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": image["media_type"], "data": image["data_base64"]}})
            blocks.append({"type": "text", "text": input_text})
            message_content = blocks
        body: dict[str, Any] = {
            "model": self.settings.anthropic_model,
            "max_tokens": max_output_tokens,
            "messages": [{"role": "user", "content": message_content}],
        }
        if instruction:
            body["system"] = instruction
        with httpx.Client(timeout=self.settings.ai_gateway_timeout_seconds) as client:
            response = client.post(
                f"{self.settings.anthropic_api_base_url.rstrip('/')}/messages",
                headers={
                    "x-api-key": self.settings.anthropic_api_key,
                    "anthropic-version": self.settings.anthropic_version,
                    "Content-Type": "application/json",
                },
                json=body,
            )
        payload = _json_or_error(response, "Anthropic")
        chunks = [
            str(item.get("text", "")).strip()
            for item in payload.get("content") or []
            if isinstance(item, dict) and item.get("type") == "text" and str(item.get("text", "")).strip()
        ]
        text = "\n".join(chunks).strip()
        if not text:
            raise ProviderAdapterError("Anthropic returned no text output")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return ProviderTextResult(
            text=text,
            data={"provider_response_id": payload.get("id"), "adapter_mode": "anthropic_messages_api", "stop_reason": payload.get("stop_reason"), "truncated": payload.get("stop_reason") == "max_tokens"},
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )


class GoogleGenerateContentAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def execute(
        self, *, input_text: str, instruction: str | None, max_output_tokens: int, tool_config: dict[str, Any] | None = None, image_inputs: list[dict[str, str]] | None = None, stream_callback: Callable[[str], None] | None = None
    ) -> ProviderTextResult:
        if tool_config:
            raise ProviderAdapterError("Google AI tool execution is not enabled in this adapter")
        started = time.perf_counter()
        parts: list[dict[str, Any]] = [{"text": input_text}]
        for image in image_inputs or []:
            parts.append({"inlineData": {"mimeType": image["media_type"], "data": image["data_base64"]}})
        model = self.settings.google_ai_model.strip()
        generation_config: dict[str, Any] = {"maxOutputTokens": max_output_tokens}
        if model.startswith("gemini-3"):
            generation_config["thinkingConfig"] = {
                "thinkingLevel": self.settings.google_ai_thinking_level,
            }
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": generation_config,
        }
        if instruction:
            body["systemInstruction"] = {"parts": [{"text": instruction}]}
        endpoint = f"{self.settings.google_ai_api_base_url.rstrip('/')}/models/{model}:generateContent"
        with httpx.Client(timeout=self.settings.ai_gateway_timeout_seconds) as client:
            response = client.post(
                endpoint,
                params={"key": self.settings.google_ai_api_key},
                headers={"Content-Type": "application/json"},
                json=body,
            )
        payload = _json_or_error(response, "Google AI")
        chunks: list[str] = []
        finish_reasons: list[str] = []
        for candidate in payload.get("candidates") or []:
            if not isinstance(candidate, dict):
                continue
            finish_reasons.append(str(candidate.get("finishReason") or ""))
            content = candidate.get("content") if isinstance(candidate.get("content"), dict) else {}
            for part in content.get("parts") or []:
                if isinstance(part, dict) and isinstance(part.get("text"), str) and part["text"].strip():
                    chunks.append(part["text"].strip())
        text = "\n".join(chunks).strip()
        if not text:
            raise ProviderAdapterError("Google AI returned no text output")
        usage = payload.get("usageMetadata") if isinstance(payload.get("usageMetadata"), dict) else {}
        normalized_finish_reasons = [item.strip().upper() for item in finish_reasons if item.strip()]
        truncated = any(item in {"MAX_TOKENS", "MAX_OUTPUT_TOKENS", "LENGTH"} for item in normalized_finish_reasons)
        visible_output_tokens = int(usage.get("candidatesTokenCount") or 0)
        thought_tokens = int(usage.get("thoughtsTokenCount") or 0)
        return ProviderTextResult(
            text=text,
            data={
                "adapter_mode": "google_generate_content_api",
                "finish_reasons": normalized_finish_reasons,
                "stop_reason": normalized_finish_reasons[0] if normalized_finish_reasons else None,
                "incomplete_reason": "max_output_tokens" if truncated else None,
                "truncated": truncated,
                "visible_output_tokens": visible_output_tokens,
                "thought_tokens": thought_tokens,
                "thinking_level": self.settings.google_ai_thinking_level if model.startswith("gemini-3") else None,
            },
            input_tokens=int(usage.get("promptTokenCount") or 0),
            output_tokens=visible_output_tokens + thought_tokens,
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )


class OpenAICompatibleChatAdapter:
    """Small governed adapter for OpenAI-compatible chat-completions endpoints.

    It is used for providers such as Groq and OpenRouter. Tool calls and image inputs
    remain disabled until each provider/model is explicitly verified for those capabilities.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        provider_name: str,
        api_base_url: str,
        api_key: str,
        model: str,
    ) -> None:
        self.settings = settings
        self.provider_name = provider_name
        self.api_base_url = api_base_url
        self.api_key = api_key
        self.model = model

    def execute(
        self,
        *,
        input_text: str,
        instruction: str | None,
        max_output_tokens: int,
        tool_config: dict[str, Any] | None = None,
        image_inputs: list[dict[str, str]] | None = None,
        stream_callback: Callable[[str], None] | None = None,
    ) -> ProviderTextResult:
        if tool_config:
            raise ProviderAdapterError(f"{self.provider_name} tool execution is not enabled in this adapter")
        if image_inputs:
            raise ProviderAdapterError(f"{self.provider_name} image input is not enabled for this model")
        started = time.perf_counter()
        messages: list[dict[str, str]] = []
        if instruction:
            messages.append({"role": "system", "content": instruction})
        messages.append({"role": "user", "content": input_text})
        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_output_tokens,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.provider_name == "OpenRouter":
            headers["HTTP-Referer"] = self.settings.astra_public_base_url
            headers["X-Title"] = "Astra AI"
        with httpx.Client(timeout=self.settings.ai_gateway_timeout_seconds) as client:
            response = client.post(
                f"{self.api_base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=body,
            )
        payload = _json_or_error(response, self.provider_name)
        choices = payload.get("choices") if isinstance(payload.get("choices"), list) else []
        first = choices[0] if choices and isinstance(choices[0], dict) else {}
        message = first.get("message") if isinstance(first.get("message"), dict) else {}
        content = message.get("content")
        if isinstance(content, list):
            text = "\n".join(
                str(part.get("text") or "").strip()
                for part in content
                if isinstance(part, dict) and str(part.get("text") or "").strip()
            ).strip()
        else:
            text = str(content or "").strip()
        if not text:
            raise ProviderAdapterError(f"{self.provider_name} returned no text output")
        if stream_callback is not None:
            stream_callback(text)
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        finish_reason = str(first.get("finish_reason") or "")
        return ProviderTextResult(
            text=text,
            data={
                "provider_response_id": payload.get("id"),
                "adapter_mode": "openai_compatible_chat_completions",
                "finish_reason": finish_reason,
                "truncated": finish_reason in {"length", "max_tokens"},
                "incomplete_reason": "max_output_tokens" if finish_reason in {"length", "max_tokens"} else None,
            },
            input_tokens=int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or usage.get("output_tokens") or 0),
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )
