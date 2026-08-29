from __future__ import annotations

import json
import time
import tempfile
import subprocess
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from contextlib import contextmanager
from contextvars import ContextVar

import httpx

from app.core.config import Settings


_PROVIDER_TIMEOUT_OVERRIDE_SECONDS: ContextVar[float | None] = ContextVar(
    "astra_provider_timeout_override_seconds",
    default=None,
)

_PROVIDER_DEADLINE_MONOTONIC: ContextVar[float | None] = ContextVar(
    "astra_provider_deadline_monotonic",
    default=None,
)


@contextmanager
def provider_timeout_scope(seconds: float | None):
    """
    Apply a request-local provider deadline.

    Deep, research, coding and background work keep the normal configured
    gateway timeout whenever no override is active.
    """
    normalized = (
        None
        if seconds is None
        else max(0.25, float(seconds))
    )

    token = _PROVIDER_TIMEOUT_OVERRIDE_SECONDS.set(
        normalized
    )
    deadline_token = _PROVIDER_DEADLINE_MONOTONIC.set(
        None
        if normalized is None
        else time.monotonic() + normalized
    )

    try:
        yield
    finally:
        _PROVIDER_DEADLINE_MONOTONIC.reset(
            deadline_token
        )
        _PROVIDER_TIMEOUT_OVERRIDE_SECONDS.reset(
            token
        )


def _provider_deadline_expired() -> bool:
    deadline = _PROVIDER_DEADLINE_MONOTONIC.get()
    return bool(
        deadline is not None
        and time.monotonic() >= deadline
    )


def _raise_if_provider_deadline_expired(
    provider_name: str,
) -> None:
    if _provider_deadline_expired():
        raise ProviderAdapterError(
            f"{provider_name} request timed out"
        )


def _effective_provider_timeout_seconds(settings) -> float:
    configured = max(
        0.25,
        float(settings.ai_gateway_timeout_seconds),
    )

    override = _PROVIDER_TIMEOUT_OVERRIDE_SECONDS.get()
    deadline = _PROVIDER_DEADLINE_MONOTONIC.get()

    if override is None:
        return configured

    remaining = float(override)

    if deadline is not None:
        remaining = min(
            remaining,
            max(
                0.0,
                deadline - time.monotonic(),
            ),
        )

    return max(
        0.25,
        min(
            configured,
            remaining,
        ),
    )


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


def _sse_json(line: str) -> dict[str, Any] | None:
    value = line.strip()
    if not value or not value.startswith("data:"):
        return None
    raw = value[5:].strip()
    if not raw or raw == "[DONE]":
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _chat_content_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        return ""
    return "".join(
        str(item.get("text") or "")
        for item in value
        if isinstance(item, dict) and isinstance(item.get("text"), str)
    )


def _cloudflare_openai_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Unwrap Cloudflare's optional API envelope without exposing reasoning fields."""
    result = payload.get("result")
    if isinstance(result, dict):
        return result
    return payload


def _estimated_tokens(text: str) -> int:
    cleaned = (text or "").strip()
    return max(1, (len(cleaned) + 3) // 4) if cleaned else 0


def _google_visible_text(payload: dict[str, Any]) -> tuple[str, list[str]]:
    chunks: list[str] = []
    finish_reasons: list[str] = []
    for candidate in payload.get("candidates") or []:
        if not isinstance(candidate, dict):
            continue
        reason = str(candidate.get("finishReason") or "").strip().upper()
        if reason:
            finish_reasons.append(reason)
        content = candidate.get("content") if isinstance(candidate.get("content"), dict) else {}
        for part in content.get("parts") or []:
            if not isinstance(part, dict) or part.get("thought") is True:
                continue
            text = part.get("text")
            if isinstance(text, str) and text:
                chunks.append(text)
    return "".join(chunks), finish_reasons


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
    def __init__(self, settings: Settings, *, model: str | None = None, provider_name: str = "OpenAI") -> None:
        self.settings = settings
        self.model = (model or settings.openai_model).strip()
        self.provider_name = provider_name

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
            "model": self.model,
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
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                response = client.post(endpoint, headers=headers, json=body)
            payload = _json_or_error(response, self.provider_name)
            response_request_id = response.headers.get("x-request-id")
            text = _openai_text(payload)
        else:
            body["stream"] = True
            chunks: list[str] = []
            payload: dict[str, Any] = {}
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                with client.stream("POST", endpoint, headers=headers, json=body) as response:
                    response_request_id = response.headers.get("x-request-id")
                    if response.is_error:
                        response.read()
                        _json_or_error(response, self.provider_name)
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
                            raise ProviderAdapterError(f"{self.provider_name} streaming request failed: {str(message or 'unknown error')[:500]}")
            text = "".join(chunks).strip()
            if not payload:
                payload = {"status": "completed", "output_text": text, "usage": {}}
            elif not _openai_text(payload) and text:
                payload["output_text"] = text
        if not text:
            raise ProviderAdapterError(f"{self.provider_name} returned no text output")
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
        with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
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


class AgentRouterClaudeCodeAdapter:
    """AgentRouter Claude transport executed through the official Claude Code client."""

    def __init__(
        self,
        settings: Settings,
        *,
        provider_name: str,
        api_base_url: str,
        api_key: str,
        model: str,
        auth_mode: str = "bearer",
    ) -> None:
        if auth_mode != "bearer":
            raise ProviderAdapterError(
                "AgentRouter Claude Code transport requires bearer-token authentication"
            )
        self.settings = settings
        self.provider_name = provider_name
        self.api_base_url = api_base_url
        self.api_key = api_key
        self.model = model

    def _redact(self, value: str) -> str:
        cleaned = value or ""
        if self.api_key:
            cleaned = cleaned.replace(self.api_key, "[REDACTED]")
        return cleaned[:1000]

    @staticmethod
    def _payload(stdout: str) -> dict[str, Any]:
        cleaned = stdout.strip()
        if not cleaned:
            raise ProviderAdapterError("AgentRouter Claude Code returned empty stdout")
        candidates = [cleaned, *reversed([line for line in cleaned.splitlines() if line.strip()])]
        for candidate in candidates:
            try:
                payload = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                return payload
        raise ProviderAdapterError("AgentRouter Claude Code returned invalid JSON output")


    def _failure_detail(
        self,
        *,
        stdout: str,
        stderr: str,
        exit_code: int,
    ) -> str:
        structured = ""

        try:
            payload = self._payload(stdout or "")
            structured = str(
                payload.get("result")
                or payload.get("error")
                or ""
            ).strip()
        except ProviderAdapterError:
            structured = ""

        return self._redact(
            structured
            or (stderr or "").strip()
            or (stdout or "").strip()
            or f"exit code {exit_code}"
        )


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
            raise ProviderAdapterError(
                "AgentRouter Claude Code tool execution is disabled in this governed adapter"
            )
        if image_inputs:
            raise ProviderAdapterError(
                "AgentRouter Claude Code image input is not enabled in this adapter"
            )
        if not input_text.strip():
            raise ProviderAdapterError("AgentRouter Claude Code requires non-empty input")

        started = time.perf_counter()
        base_url = self.api_base_url.rstrip("/") + "/"

        # Claude Code's provider-level output budget also covers internal model
        # reasoning. Mapping Astra's visible-answer budget directly to this hard
        # provider cap causes valid short-answer reasoning calls to fail before
        # the final answer is emitted. Keep Astra's requested answer budget as
        # the semantic target, but give the provider enough reasoning headroom.
        requested_output_tokens = max(1, int(max_output_tokens))
        provider_output_token_budget = min(
            64000,
            max(1024, requested_output_tokens * 4),
        )

        with tempfile.TemporaryDirectory(prefix="astra-agentrouter-claude-") as temp_name:
            temp_root = Path(temp_name)
            home = temp_root / "home"
            config_dir = temp_root / "claude"
            work_dir = temp_root / "work"
            home.mkdir(mode=0o700)
            config_dir.mkdir(mode=0o700)
            work_dir.mkdir(mode=0o700)

            command = [
                "claude",
                "--bare",
                "-p",
                "--model",
                self.model,
                "--output-format",
                "json",
                "--max-turns",
                "1",
                "--no-session-persistence",
                "--tools",
                "",
            ]

            system_prompt = temp_root / "system-prompt.txt"
            system_prompt.write_text(
                instruction.strip()
                if instruction and instruction.strip()
                else (
                    "Answer the user's request directly, accurately, and concisely. "
                    "Do not use tools or make external changes."
                ),
                encoding="utf-8",
            )
            system_prompt.chmod(0o600)
            command.extend(["--system-prompt-file", str(system_prompt)])

            env = os.environ.copy()
            # Force the gateway's verified Bearer-token path. Do not inherit an
            # unrelated direct-Anthropic key from the API container.
            env.pop("ANTHROPIC_API_KEY", None)
            env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
            env.update({
                "HOME": str(home),
                "CLAUDE_CONFIG_DIR": str(config_dir),
                "ANTHROPIC_BASE_URL": base_url,
                "ANTHROPIC_AUTH_TOKEN": self.api_key,
                "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(provider_output_token_budget),
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1",
                "DISABLE_AUTOUPDATER": "1",
                "DISABLE_TELEMETRY": "1",
                "DISABLE_ERROR_REPORTING": "1",
            })

            try:
                completed = subprocess.run(
                    command,
                    input=input_text,
                    text=True,
                    capture_output=True,
                    cwd=work_dir,
                    env=env,
                    timeout=_effective_provider_timeout_seconds(self.settings),
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ProviderAdapterError(
                    f"{self.provider_name} Claude Code request timed out"
                ) from exc
            except OSError as exc:
                raise ProviderAdapterError(
                    f"{self.provider_name} Claude Code client could not start: "
                    f"{self._redact(str(exc))}"
                ) from exc

        if completed.returncode != 0:
            detail = self._failure_detail(
                stdout=completed.stdout or "",
                stderr=completed.stderr or "",
                exit_code=completed.returncode,
            )
            raise ProviderAdapterError(
                f"{self.provider_name} Claude Code request failed: {detail}"
            )

        try:
            payload = self._payload(completed.stdout or "")
        except ProviderAdapterError as exc:
            raise ProviderAdapterError(self._redact(str(exc))) from exc

        if bool(payload.get("is_error")):
            detail = self._redact(str(payload.get("result") or payload.get("error") or "unknown error"))
            raise ProviderAdapterError(
                f"{self.provider_name} Claude Code returned an error: {detail}"
            )

        text = str(payload.get("result") or "").strip()
        if not text:
            raise ProviderAdapterError(
                f"{self.provider_name} Claude Code returned no text output"
            )

        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        input_tokens = int(usage.get("input_tokens") or usage.get("inputTokens") or 0)
        output_tokens = int(usage.get("output_tokens") or usage.get("outputTokens") or 0)
        if input_tokens <= 0:
            input_tokens = _estimated_tokens(input_text + (instruction or ""))
        if output_tokens <= 0:
            output_tokens = _estimated_tokens(text)

        if stream_callback is not None:
            stream_callback(text)

        return ProviderTextResult(
            text=text,
            data={
                "provider_response_id": payload.get("session_id"),
                "session_id": payload.get("session_id"),
                "adapter_mode": "agentrouter_claude_code_cli",
                "streamed": stream_callback is not None,
                "stream_bridge": "single_chunk" if stream_callback is not None else None,
                "stop_reason": "completed",
                "truncated": False,
                "claude_code_total_cost_usd": payload.get("total_cost_usd"),
                "max_output_tokens_requested": requested_output_tokens,
                "provider_output_token_budget": provider_output_token_budget,
                "provider_reasoning_headroom": True,
            },
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )



class AgentRouterCodexResponsesAdapter:
    # AgentRouter GPT transport through the supported official OpenAI Codex client.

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

    def _redact(self, value: str) -> str:
        cleaned = value or ""
        if self.api_key:
            cleaned = cleaned.replace(self.api_key, "[REDACTED]")
        return cleaned[:2000]

    def _responses_base_url(self) -> str:
        base = self.api_base_url.rstrip("/")
        return base if base.endswith("/v1") else f"{base}/v1"

    @staticmethod
    def _toml_string(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    @staticmethod
    def _parse_jsonl(stdout: str) -> tuple[str, dict[str, Any]]:
        messages: list[str] = []
        usage: dict[str, Any] = {}
        thread_id = ""
        errors: list[str] = []

        for raw_line in (stdout or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue

            event_type = str(event.get("type") or "")

            if event_type == "thread.started":
                thread_id = str(event.get("thread_id") or thread_id)
            elif event_type == "item.completed":
                item = event.get("item")
                if (
                    isinstance(item, dict)
                    and item.get("type") == "agent_message"
                    and isinstance(item.get("text"), str)
                    and item["text"].strip()
                ):
                    messages.append(item["text"].strip())
            elif event_type == "turn.completed":
                raw_usage = event.get("usage")
                if isinstance(raw_usage, dict):
                    usage = dict(raw_usage)
            elif event_type == "turn.failed":
                error = event.get("error")
                if isinstance(error, dict):
                    errors.append(str(error.get("message") or error))
                elif error:
                    errors.append(str(error))
            elif event_type == "error":
                message = event.get("message")
                if message:
                    errors.append(str(message))

        return "\n".join(messages).strip(), {
            "thread_id": thread_id,
            "usage": usage,
            "errors": errors,
        }


    def _failure_detail(
        self,
        *,
        stdout: str,
        stderr: str,
        exit_code: int,
    ) -> str:
        _text, metadata = self._parse_jsonl(
            stdout or ""
        )

        structured = "; ".join(
            str(value).strip()
            for value in (
                metadata.get("errors")
                or []
            )
            if str(value).strip()
        )

        return self._redact(
            structured
            or (stderr or "").strip()
            or (stdout or "").strip()
            or f"exit code {exit_code}"
        )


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
            raise ProviderAdapterError(
                "AgentRouter Codex text transport does not expose tool execution"
            )
        if image_inputs:
            raise ProviderAdapterError(
                "AgentRouter Codex text transport does not expose image input"
            )
        if not input_text.strip():
            raise ProviderAdapterError(
                "AgentRouter Codex transport requires non-empty input"
            )

        started = time.perf_counter()
        instruction_text = (instruction or "").strip()
        requested_limit = max(1, int(max_output_tokens))

        prompt_parts = [
            "You are the governed text-generation transport for Astra AI.",
            "Do not use tools, shell commands, files, web search, subagents, or external actions.",
            "Return only the assistant answer to the supplied user input.",
            f"Keep the response within approximately {requested_limit} output tokens.",
        ]
        if instruction_text:
            prompt_parts.extend(["", "ASTRA INSTRUCTION:", instruction_text])
        prompt_parts.extend(["", "USER INPUT:", input_text.strip()])
        prompt = "\n".join(prompt_parts)

        provider_timeout_override = (
            _PROVIDER_TIMEOUT_OVERRIDE_SECONDS.get()
        )

        timeout_seconds = (
            max(
                15.0,
                float(
                    self.settings.ai_gateway_timeout_seconds
                ),
            )
            if provider_timeout_override is None
            else _effective_provider_timeout_seconds(
                self.settings
            )
        )

        with tempfile.TemporaryDirectory(
            prefix="astra-agentrouter-codex-"
        ) as temp_name:
            temp_root = Path(temp_name)
            codex_home = temp_root / "codex-home"
            work_dir = temp_root / "work"
            codex_home.mkdir(mode=0o700)
            work_dir.mkdir(mode=0o700)

            config_path = codex_home / "config.toml"
            config_path.write_text(
                "\n".join(
                    [
                        f"model = {self._toml_string(self.model)}",
                        'model_provider = "agentrouter"',
                        'approval_policy = "never"',
                        'sandbox_mode = "read-only"',
                        'web_search = "disabled"',
                        "",
                        "[features]",
                        "shell_tool = false",
                        "unified_exec = false",
                        "multi_agent = false",
                        "",
                        "[model_providers.agentrouter]",
                        'name = "AgentRouter"',
                        f"base_url = {self._toml_string(self._responses_base_url())}",
                        'wire_api = "responses"',
                        'env_key = "AGENTROUTER_API_KEY"',
                        "requires_openai_auth = false",
                        "supports_websockets = false",
                        "request_max_retries = 0",
                        "stream_max_retries = 0",
                        "stream_idle_timeout_ms = 45000",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            config_path.chmod(0o600)

            env = os.environ.copy()
            env.update(
                {
                    "HOME": str(codex_home),
                    "CODEX_HOME": str(codex_home),
                    "AGENTROUTER_API_KEY": self.api_key,
                    "NO_COLOR": "1",
                    "OTEL_SDK_DISABLED": "true",
                }
            )

            ca_bundle = Path("/etc/ssl/certs/ca-certificates.crt")
            if ca_bundle.is_file():
                env["SSL_CERT_FILE"] = str(ca_bundle)
                env["SSL_CERT_DIR"] = "/etc/ssl/certs"

            command = [
                "codex",
                "exec",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--json",
                prompt,
            ]

            try:
                completed = subprocess.run(
                    command,
                    cwd=work_dir,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ProviderAdapterError(
                    f"{self.provider_name} Codex Responses request timed out"
                ) from exc
            except OSError as exc:
                raise ProviderAdapterError(
                    f"{self.provider_name} Codex client could not start: "
                    f"{self._redact(str(exc))}"
                ) from exc

        if completed.returncode != 0:
            detail = self._failure_detail(
                stdout=completed.stdout or "",
                stderr=completed.stderr or "",
                exit_code=completed.returncode,
            )
            raise ProviderAdapterError(
                f"{self.provider_name} Codex Responses request failed: {detail}"
            )

        text, metadata = self._parse_jsonl(completed.stdout or "")
        if not text:
            error_detail = "; ".join(metadata.get("errors") or [])
            detail = self._redact(
                error_detail
                or (completed.stderr or "").strip()
                or "no agent message was returned"
            )
            raise ProviderAdapterError(
                f"{self.provider_name} Codex Responses returned no text: {detail}"
            )

        usage = metadata.get("usage")
        usage = usage if isinstance(usage, dict) else {}

        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        if input_tokens <= 0:
            input_tokens = _estimated_tokens(input_text + instruction_text)
        if output_tokens <= 0:
            output_tokens = _estimated_tokens(text)

        if stream_callback is not None:
            stream_callback(text)

        return ProviderTextResult(
            text=text,
            data={
                "provider_response_id": metadata.get("thread_id"),
                "session_id": metadata.get("thread_id"),
                "adapter_mode": "agentrouter_codex_responses_cli",
                "wire_api": "responses",
                "transport": "official_codex_cli",
                "streamed": stream_callback is not None,
                "stream_bridge": (
                    "single_chunk"
                    if stream_callback is not None
                    else None
                ),
                "cached_input_tokens": int(
                    usage.get("cached_input_tokens") or 0
                ),
                "reasoning_output_tokens": int(
                    usage.get("reasoning_output_tokens") or 0
                ),
                "max_output_tokens_requested": requested_limit,
                "truncated": False,
            },
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=max(
                1,
                int((time.perf_counter() - started) * 1000),
            ),
        )



class AnthropicCompatibleMessagesAdapter:
    """Anthropic Messages-compatible gateway adapter with configurable URL/auth.

    This is separate from the direct Anthropic adapter because third-party routers
    commonly use a Bearer token and may accept either a root URL or a /v1 URL.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        provider_name: str,
        api_base_url: str,
        api_key: str,
        model: str,
        auth_mode: str = "bearer",
    ) -> None:
        self.settings = settings
        self.provider_name = provider_name
        self.api_base_url = api_base_url
        self.api_key = api_key
        self.model = model
        self.auth_mode = auth_mode

    def _endpoint(self) -> str:
        base = self.api_base_url.rstrip("/")
        if base.endswith("/v1"):
            return f"{base}/messages"
        return f"{base}/v1/messages"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": self.settings.anthropic_version,
        }
        if self.auth_mode == "x-api-key":
            headers["x-api-key"] = self.api_key
        else:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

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
        started = time.perf_counter()
        message_content: Any = input_text
        if image_inputs:
            blocks: list[dict[str, Any]] = []
            for image in image_inputs:
                blocks.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": image["media_type"],
                        "data": image["data_base64"],
                    },
                })
            blocks.append({"type": "text", "text": input_text})
            message_content = blocks

        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_output_tokens,
            "messages": [{"role": "user", "content": message_content}],
            "stream": stream_callback is not None,
        }
        if instruction:
            body["system"] = instruction

        endpoint = self._endpoint()
        headers = self._headers()
        response_id: str | None = None
        stop_reason = ""
        usage: dict[str, Any] = {}
        chunks: list[str] = []

        if stream_callback is None:
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                response = client.post(endpoint, headers=headers, json=body)
            payload = _json_or_error(response, self.provider_name)
            response_id = str(payload.get("id") or "") or None
            stop_reason = str(payload.get("stop_reason") or "")
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            text_parts = [
                str(item.get("text") or "")
                for item in payload.get("content") or []
                if isinstance(item, dict) and item.get("type") == "text"
            ]
            text = "".join(text_parts).strip()
        else:
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                with client.stream("POST", endpoint, headers=headers, json=body) as response:
                    if response.is_error:
                        response.read()
                        _json_or_error(response, self.provider_name)
                    for line in response.iter_lines():
                        event = _sse_json(line)
                        if event is None:
                            continue
                        event_type = str(event.get("type") or "")
                        if event_type == "error" or isinstance(event.get("error"), dict):
                            detail = event.get("error")
                            if isinstance(detail, dict):
                                message = str(detail.get("message") or detail)
                            else:
                                message = str(detail or event)
                            raise ProviderAdapterError(
                                f"{self.provider_name} streaming request failed: {message[:500]}"
                            )
                        if event_type == "message_start":
                            message = event.get("message") if isinstance(event.get("message"), dict) else {}
                            response_id = str(message.get("id") or response_id or "") or None
                            event_usage = message.get("usage")
                            if isinstance(event_usage, dict):
                                usage.update(event_usage)
                        elif event_type == "content_block_delta":
                            delta = event.get("delta") if isinstance(event.get("delta"), dict) else {}
                            delta_text = str(delta.get("text") or "") if delta.get("type") == "text_delta" else ""
                            if delta_text:
                                chunks.append(delta_text)
                                stream_callback(delta_text)
                        elif event_type == "message_delta":
                            delta = event.get("delta") if isinstance(event.get("delta"), dict) else {}
                            reason = str(delta.get("stop_reason") or "")
                            if reason:
                                stop_reason = reason
                            event_usage = event.get("usage")
                            if isinstance(event_usage, dict):
                                usage.update(event_usage)
            text = "".join(chunks).strip()

        if not text:
            raise ProviderAdapterError(f"{self.provider_name} returned no text output")
        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        if input_tokens <= 0:
            input_tokens = _estimated_tokens(input_text + (instruction or ""))
        if output_tokens <= 0:
            output_tokens = _estimated_tokens(text)
        truncated = stop_reason.strip().lower() in {"max_tokens", "length", "max_output_tokens"}
        return ProviderTextResult(
            text=text,
            data={
                "provider_response_id": response_id,
                "adapter_mode": (
                    "anthropic_compatible_messages_stream"
                    if stream_callback is not None
                    else "anthropic_compatible_messages"
                ),
                "streamed": stream_callback is not None,
                "stop_reason": stop_reason,
                "truncated": truncated,
                "incomplete_reason": "max_output_tokens" if truncated else None,
                "usage_estimated": not bool(usage),
            },
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )


class GoogleGenerateContentAdapter:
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

        headers = {
            "x-goog-api-key": self.settings.google_ai_api_key,
            "Content-Type": "application/json",
        }
        base_url = self.settings.google_ai_api_base_url.rstrip("/")
        visible_chunks: list[str] = []
        finish_reasons: list[str] = []
        usage: dict[str, Any] = {}

        if stream_callback is None:
            endpoint = f"{base_url}/models/{model}:generateContent"
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                response = client.post(endpoint, headers=headers, json=body)
            payload = _json_or_error(response, "Google AI")
            text, finish_reasons = _google_visible_text(payload)
            usage = payload.get("usageMetadata") if isinstance(payload.get("usageMetadata"), dict) else {}
        else:
            endpoint = f"{base_url}/models/{model}:streamGenerateContent"
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                with client.stream(
                    "POST",
                    endpoint,
                    params={"alt": "sse"},
                    headers=headers,
                    json=body,
                ) as response:
                    if response.is_error:
                        response.read()
                        _json_or_error(response, "Google AI")
                    for line in response.iter_lines():
                        event = _sse_json(line)
                        if event is None:
                            continue
                        if self.provider_name == "Cloudflare Workers AI":
                            event = _cloudflare_openai_payload(event)
                        if isinstance(event.get("error"), dict):
                            message = str(event["error"].get("message") or event["error"])
                            raise ProviderAdapterError(f"Google AI streaming request failed: {message[:500]}")
                        delta_text, reasons = _google_visible_text(event)
                        if delta_text:
                            visible_chunks.append(delta_text)
                            stream_callback(delta_text)
                        finish_reasons.extend(reasons)
                        event_usage = event.get("usageMetadata")
                        if isinstance(event_usage, dict):
                            usage = event_usage
            text = "".join(visible_chunks)

        text = text.strip()
        if not text:
            raise ProviderAdapterError("Google AI returned no text output")
        normalized_finish_reasons = [item.strip().upper() for item in finish_reasons if item.strip()]
        truncated = any(item in {"MAX_TOKENS", "MAX_OUTPUT_TOKENS", "LENGTH"} for item in normalized_finish_reasons)
        visible_output_tokens = int(usage.get("candidatesTokenCount") or 0)
        thought_tokens = int(usage.get("thoughtsTokenCount") or 0)
        input_tokens = int(usage.get("promptTokenCount") or 0) or _estimated_tokens(input_text + (instruction or ""))
        output_tokens = visible_output_tokens + thought_tokens
        if output_tokens <= 0:
            output_tokens = _estimated_tokens(text)
        return ProviderTextResult(
            text=text,
            data={
                "adapter_mode": "google_stream_generate_content_api" if stream_callback is not None else "google_generate_content_api",
                "streamed": stream_callback is not None,
                "finish_reasons": normalized_finish_reasons,
                "stop_reason": normalized_finish_reasons[-1] if normalized_finish_reasons else None,
                "incomplete_reason": "max_output_tokens" if truncated else None,
                "truncated": truncated,
                "visible_output_tokens": visible_output_tokens,
                "thought_tokens": thought_tokens,
                "thinking_level": self.settings.google_ai_thinking_level if model.startswith("gemini-3") else None,
            },
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )


class OpenAICompatibleChatAdapter:
    def __init__(
        self,
        settings: Settings,
        *,
        provider_name: str,
        api_base_url: str,
        api_key: str,
        model: str,
        request_overrides: dict[str, Any] | None = None,
    ) -> None:
        self.settings = settings
        self.provider_name = provider_name
        self.api_base_url = api_base_url
        self.api_key = api_key
        self.model = model
        self.request_overrides = dict(request_overrides or {})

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
        started = time.perf_counter()
        messages: list[dict[str, Any]] = []
        if instruction:
            messages.append({"role": "system", "content": instruction})
        if image_inputs:
            content: list[dict[str, Any]] = [{"type": "text", "text": input_text}]
            for image in image_inputs:
                content.append({
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{image['media_type']};base64,{image['data_base64']}",
                    },
                })
            messages.append({"role": "user", "content": content})
        else:
            messages.append({"role": "user", "content": input_text})
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_output_tokens,
            "stream": stream_callback is not None,
            **self.request_overrides,
        }
        if stream_callback is not None and self.provider_name == "OpenRouter":
            body["stream_options"] = {"include_usage": True}
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.provider_name == "OpenRouter":
            headers["HTTP-Referer"] = self.settings.astra_public_base_url
            headers["X-Title"] = "Astra AI"

        endpoint = f"{self.api_base_url.rstrip('/')}/chat/completions"
        response_id: str | None = None
        finish_reason = ""
        usage: dict[str, Any] = {}
        chunks: list[str] = []

        if stream_callback is None:
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                response = client.post(endpoint, headers=headers, json=body)
            payload = _json_or_error(response, self.provider_name)
            if self.provider_name == "Cloudflare Workers AI":
                payload = _cloudflare_openai_payload(payload)
            response_id = str(payload.get("id") or "") or None
            choices = payload.get("choices") if isinstance(payload.get("choices"), list) else []
            first = choices[0] if choices and isinstance(choices[0], dict) else {}
            message = first.get("message") if isinstance(first.get("message"), dict) else {}
            text = _chat_content_text(message.get("content")).strip()
            if not text and self.provider_name == "Cloudflare Workers AI":
                text = _chat_content_text(payload.get("response")).strip()
            finish_reason = str(first.get("finish_reason") or payload.get("finish_reason") or "")
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        else:
            with httpx.Client(timeout=_effective_provider_timeout_seconds(self.settings)) as client:
                with client.stream("POST", endpoint, headers=headers, json=body) as response:
                    if response.is_error:
                        response.read()
                        _json_or_error(response, self.provider_name)
                    for line in response.iter_lines():
                        _raise_if_provider_deadline_expired(
                            self.provider_name
                        )
                        event = _sse_json(line)
                        if event is None:
                            continue
                        if isinstance(event.get("error"), dict):
                            message = str(event["error"].get("message") or event["error"])
                            raise ProviderAdapterError(
                                f"{self.provider_name} streaming request failed: {message[:500]}"
                            )
                        response_id = str(event.get("id") or response_id or "") or None
                        event_usage = event.get("usage")
                        if isinstance(event_usage, dict):
                            usage = event_usage
                        groq_usage = event.get("x_groq")
                        if isinstance(groq_usage, dict) and isinstance(groq_usage.get("usage"), dict):
                            usage = groq_usage["usage"]
                        choices = event.get("choices") if isinstance(event.get("choices"), list) else []
                        for choice in choices:
                            if not isinstance(choice, dict):
                                continue
                            reason = str(choice.get("finish_reason") or "")
                            if reason:
                                finish_reason = reason
                            delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}
                            delta_text = _chat_content_text(delta.get("content"))
                            if delta_text:
                                chunks.append(delta_text)
                                stream_callback(delta_text)
                        if not choices and self.provider_name == "Cloudflare Workers AI":
                            delta_text = _chat_content_text(event.get("response"))
                            if delta_text:
                                chunks.append(delta_text)
                                stream_callback(delta_text)
            _raise_if_provider_deadline_expired(
                self.provider_name
            )
            text = "".join(chunks).strip()

        if not text:
            raise ProviderAdapterError(f"{self.provider_name} returned no text output")
        input_tokens = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
        if input_tokens <= 0:
            input_tokens = _estimated_tokens(input_text + (instruction or ""))
        if output_tokens <= 0:
            output_tokens = _estimated_tokens(text)
        normalized_finish_reason = finish_reason.strip().lower()
        truncated = normalized_finish_reason in {"length", "max_tokens", "max_output_tokens"}
        return ProviderTextResult(
            text=text,
            data={
                "provider_response_id": response_id,
                "adapter_mode": "openai_compatible_chat_completions_stream" if stream_callback is not None else "openai_compatible_chat_completions",
                "streamed": stream_callback is not None,
                "finish_reason": finish_reason,
                "truncated": truncated,
                "incomplete_reason": "max_output_tokens" if truncated else None,
                "usage_estimated": not bool(usage),
                "provider_request_policy": self.request_overrides.get("provider"),
            },
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )
