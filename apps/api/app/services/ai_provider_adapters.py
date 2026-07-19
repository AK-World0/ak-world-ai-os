from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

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


class OpenAIResponsesAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def execute(self, *, input_text: str, instruction: str | None, max_output_tokens: int) -> ProviderTextResult:
        started = time.perf_counter()
        body: dict[str, Any] = {
            "model": self.settings.openai_model,
            "input": input_text,
            "max_output_tokens": max_output_tokens,
        }
        if instruction:
            body["instructions"] = instruction
        with httpx.Client(timeout=self.settings.ai_gateway_timeout_seconds) as client:
            response = client.post(
                f"{self.settings.openai_api_base_url.rstrip('/')}/responses",
                headers={
                    "Authorization": f"Bearer {self.settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
        payload = _json_or_error(response, "OpenAI")
        text = _openai_text(payload)
        if not text:
            raise ProviderAdapterError("OpenAI returned no text output")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return ProviderTextResult(
            text=text,
            data={"provider_response_id": payload.get("id"), "adapter_mode": "openai_responses_api"},
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )


class AnthropicMessagesAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def execute(self, *, input_text: str, instruction: str | None, max_output_tokens: int) -> ProviderTextResult:
        started = time.perf_counter()
        body: dict[str, Any] = {
            "model": self.settings.anthropic_model,
            "max_tokens": max_output_tokens,
            "messages": [{"role": "user", "content": input_text}],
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
            data={"provider_response_id": payload.get("id"), "adapter_mode": "anthropic_messages_api"},
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )


class GoogleGenerateContentAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def execute(self, *, input_text: str, instruction: str | None, max_output_tokens: int) -> ProviderTextResult:
        started = time.perf_counter()
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": input_text}]}],
            "generationConfig": {"maxOutputTokens": max_output_tokens},
        }
        if instruction:
            body["systemInstruction"] = {"parts": [{"text": instruction}]}
        model = self.settings.google_ai_model.strip()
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
        for candidate in payload.get("candidates") or []:
            if not isinstance(candidate, dict):
                continue
            content = candidate.get("content") if isinstance(candidate.get("content"), dict) else {}
            for part in content.get("parts") or []:
                if isinstance(part, dict) and isinstance(part.get("text"), str) and part["text"].strip():
                    chunks.append(part["text"].strip())
        text = "\n".join(chunks).strip()
        if not text:
            raise ProviderAdapterError("Google AI returned no text output")
        usage = payload.get("usageMetadata") if isinstance(payload.get("usageMetadata"), dict) else {}
        return ProviderTextResult(
            text=text,
            data={"adapter_mode": "google_generate_content_api"},
            input_tokens=int(usage.get("promptTokenCount") or 0),
            output_tokens=int(usage.get("candidatesTokenCount") or 0),
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )
