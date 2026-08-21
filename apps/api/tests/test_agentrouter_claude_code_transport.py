from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.services import ai_gateway
from app.services.ai_provider_adapters import (
    AgentRouterClaudeCodeAdapter,
    ProviderAdapterError,
)


def _settings() -> Settings:
    return Settings(app_env="test", ai_gateway_timeout_seconds=20)


def _adapter(api_key: str = "super-secret-test-key") -> AgentRouterClaudeCodeAdapter:
    return AgentRouterClaudeCodeAdapter(
        _settings(),
        provider_name="AgentRouter",
        api_base_url="https://agentrouter.org",
        api_key=api_key,
        model="claude-opus-4-8",
        auth_mode="bearer",
    )


def test_agentrouter_claude_code_uses_stdin_and_isolated_official_client(monkeypatch) -> None:
    captured: dict[str, object] = {}
    key = "super-secret-test-key"

    def fake_run(command, **kwargs):
        captured["command"] = list(command)
        captured["input"] = kwargs["input"]
        captured["env"] = dict(kwargs["env"])
        captured["cwd"] = str(kwargs["cwd"])
        system_index = command.index("--system-prompt-file")
        system_path = Path(command[system_index + 1])
        captured["system_prompt"] = system_path.read_text(encoding="utf-8")
        captured["system_mode"] = system_path.stat().st_mode & 0o777
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "result": "AGENT READY",
                "session_id": "session-test",
                "total_cost_usd": 0.01,
                "usage": {"input_tokens": 12, "output_tokens": 3},
            }),
            stderr="",
        )

    monkeypatch.setattr("app.services.ai_provider_adapters.subprocess.run", fake_run)

    result = _adapter(key).execute(
        input_text="Reply exactly: AGENT READY",
        instruction="Return only the requested phrase.",
        max_output_tokens=64,
    )

    command = captured["command"]
    env = captured["env"]
    assert isinstance(command, list)
    assert key not in command
    assert captured["input"] == "Reply exactly: AGENT READY"
    assert command[:3] == ["claude", "--bare", "-p"]
    assert command[command.index("--model") + 1] == "claude-opus-4-8"
    assert command[command.index("--output-format") + 1] == "json"
    assert command[command.index("--max-turns") + 1] == "1"
    assert command[command.index("--tools") + 1] == ""
    assert "--no-session-persistence" in command
    assert captured["system_prompt"] == "Return only the requested phrase."
    assert captured["system_mode"] == 0o600
    assert env["ANTHROPIC_BASE_URL"] == "https://agentrouter.org/"
    assert env["ANTHROPIC_AUTH_TOKEN"] == key
    assert "ANTHROPIC_API_KEY" not in env
    assert env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "1024"
    assert result.data["max_output_tokens_requested"] == 64
    assert result.data["provider_output_token_budget"] == 1024
    assert result.data["provider_reasoning_headroom"] is True
    assert env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] == "1"
    assert env["DISABLE_AUTOUPDATER"] == "1"
    assert result.text == "AGENT READY"
    assert result.input_tokens == 12
    assert result.output_tokens == 3
    assert result.data["adapter_mode"] == "agentrouter_claude_code_cli"
    assert result.data["session_id"] == "session-test"


def test_agentrouter_stream_callback_is_safe_single_chunk_bridge(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.ai_provider_adapters.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "is_error": False,
                "result": "STREAM READY",
                "usage": {"input_tokens": 4, "output_tokens": 2},
            }),
            stderr="",
        ),
    )
    chunks: list[str] = []
    result = _adapter().execute(
        input_text="Reply STREAM READY",
        instruction=None,
        max_output_tokens=32,
        stream_callback=chunks.append,
    )
    assert chunks == ["STREAM READY"]
    assert result.data["streamed"] is True
    assert result.data["stream_bridge"] == "single_chunk"


def test_agentrouter_claude_reasoning_budget_has_safe_provider_headroom(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run(command, **kwargs):
        captured["env"] = dict(kwargs["env"])
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "is_error": False,
                "result": "300",
                "usage": {"input_tokens": 1200, "output_tokens": 128},
            }),
            stderr="",
        )

    monkeypatch.setattr(
        "app.services.ai_provider_adapters.subprocess.run",
        fake_run,
    )

    result = _adapter().execute(
        input_text=(
            "Three servers process 120 jobs in 8 minutes. "
            "How many jobs do five servers process in 12 minutes? "
            "Return only the integer."
        ),
        instruction="Return only the final integer.",
        max_output_tokens=32,
    )

    env = captured["env"]
    assert env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "1024"
    assert result.text == "300"
    assert result.output_tokens == 128
    assert result.data["max_output_tokens_requested"] == 32
    assert result.data["provider_output_token_budget"] == 1024


def test_agentrouter_claude_large_requested_budget_scales_with_headroom(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run(command, **kwargs):
        captured["env"] = dict(kwargs["env"])
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "is_error": False,
                "result": "OK",
                "usage": {"input_tokens": 10, "output_tokens": 2},
            }),
            stderr="",
        )

    monkeypatch.setattr(
        "app.services.ai_provider_adapters.subprocess.run",
        fake_run,
    )

    result = _adapter().execute(
        input_text="Return OK",
        instruction=None,
        max_output_tokens=2000,
    )

    env = captured["env"]
    assert env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "8000"
    assert result.data["provider_output_token_budget"] == 8000



def test_agentrouter_tools_and_images_fail_closed() -> None:
    adapter = _adapter()
    with pytest.raises(ProviderAdapterError, match="tool execution is disabled"):
        adapter.execute(
            input_text="hello",
            instruction=None,
            max_output_tokens=32,
            tool_config={"type": "web_search"},
        )
    with pytest.raises(ProviderAdapterError, match="image input is not enabled"):
        adapter.execute(
            input_text="hello",
            instruction=None,
            max_output_tokens=32,
            image_inputs=[{"media_type": "image/png", "data_base64": "AA=="}],
        )


def test_agentrouter_error_redacts_key(monkeypatch) -> None:
    key = "do-not-leak-this-key"
    monkeypatch.setattr(
        "app.services.ai_provider_adapters.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1,
            stdout="",
            stderr=f"upstream rejected credential {key}",
        ),
    )
    with pytest.raises(ProviderAdapterError) as caught:
        _adapter(key).execute(
            input_text="hello",
            instruction=None,
            max_output_tokens=32,
        )
    assert key not in str(caught.value)
    assert "[REDACTED]" in str(caught.value)


def test_configured_agentrouter_claude_model_uses_cli_transport(monkeypatch) -> None:
    settings = Settings(
        app_env="test",
        ai_external_providers_enabled=True,
        ai_primary_text_provider="agentrouter",
        agentrouter_enabled=True,
        agentrouter_api_key="agentrouter-test-key",
        agentrouter_api_base_url="https://agentrouter.org",
        agentrouter_model="claude-opus-4-8",
        agentrouter_input_cost_microusd_per_1k=6000,
        agentrouter_output_cost_microusd_per_1k=30000,
    )
    monkeypatch.setattr(ai_gateway, "runtime_settings", lambda _db: settings)
    adapters = ai_gateway.configured_adapters(object())
    assert isinstance(
        adapters["agentrouter_anthropic_messages"],
        AgentRouterClaudeCodeAdapter,
    )
