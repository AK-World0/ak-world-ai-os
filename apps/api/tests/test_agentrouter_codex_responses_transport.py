from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.services import ai_gateway
from app.services.ai_provider_adapters import (
    AgentRouterCodexResponsesAdapter,
    ProviderAdapterError,
)


def _adapter(key: str = "agentrouter-test-key") -> AgentRouterCodexResponsesAdapter:
    return AgentRouterCodexResponsesAdapter(
        Settings(app_env="test", ai_gateway_timeout_seconds=30),
        provider_name="AgentRouter",
        api_base_url="https://agentrouter.org",
        api_key=key,
        model="gpt-5.6-sol",
    )


def test_codex_responses_adapter_parses_official_jsonl(monkeypatch) -> None:
    stdout = "\n".join(
        [
            json.dumps({"type": "thread.started", "thread_id": "thread_test"}),
            json.dumps({"type": "turn.started"}),
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": "item_0",
                        "type": "agent_message",
                        "text": "ASTRA_OK",
                    },
                }
            ),
            json.dumps(
                {
                    "type": "turn.completed",
                    "usage": {
                        "input_tokens": 100,
                        "cached_input_tokens": 60,
                        "output_tokens": 5,
                        "reasoning_output_tokens": 0,
                    },
                }
            ),
        ]
    )
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    monkeypatch.setattr(
        "app.services.ai_provider_adapters.subprocess.run",
        fake_run,
    )

    result = _adapter().execute(
        input_text="hello",
        instruction="Be exact",
        max_output_tokens=32,
    )

    assert result.text == "ASTRA_OK"
    assert result.input_tokens == 100
    assert result.output_tokens == 5
    assert result.data["adapter_mode"] == "agentrouter_codex_responses_cli"
    assert result.data["wire_api"] == "responses"
    assert result.data["transport"] == "official_codex_cli"
    assert result.data["provider_response_id"] == "thread_test"
    assert captured["command"][:2] == ["codex", "exec"]
    assert "--json" in captured["command"]
    assert captured["kwargs"]["env"]["AGENTROUTER_API_KEY"] == "agentrouter-test-key"


def test_codex_responses_adapter_rejects_tools_and_images() -> None:
    adapter = _adapter()

    with pytest.raises(ProviderAdapterError):
        adapter.execute(
            input_text="hello",
            instruction=None,
            max_output_tokens=32,
            tool_config={"tool": "x"},
        )

    with pytest.raises(ProviderAdapterError):
        adapter.execute(
            input_text="hello",
            instruction=None,
            max_output_tokens=32,
            image_inputs=[{"media_type": "image/png", "data_base64": "AA=="}],
        )


def test_codex_responses_adapter_redacts_key(monkeypatch) -> None:
    key = "secret-agentrouter-key"

    monkeypatch.setattr(
        "app.services.ai_provider_adapters.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1,
            stdout="",
            stderr=f"upstream rejected {key}",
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


def test_gateway_non_claude_agentrouter_uses_codex_transport(monkeypatch) -> None:
    settings = Settings(
        app_env="test",
        ai_external_providers_enabled=True,
        ai_primary_text_provider="agentrouter",
        agentrouter_enabled=True,
        agentrouter_api_key="agentrouter-test-key",
        agentrouter_api_base_url="https://agentrouter.org",
        agentrouter_model="gpt-5.6-sol",
        agentrouter_input_cost_microusd_per_1k=6000,
        agentrouter_output_cost_microusd_per_1k=36000,
    )

    monkeypatch.setattr(ai_gateway, "runtime_settings", lambda _db: settings)
    adapters = ai_gateway.configured_adapters(object())

    assert isinstance(
        adapters["agentrouter_codex_responses"],
        AgentRouterCodexResponsesAdapter,
    )

    specs = {row[0]: row for row in ai_gateway._provider_specs(settings)}
    assert specs["agentrouter-adapter"][2] == "agentrouter_codex_responses"
    assert specs["agentrouter-adapter"][5]["api_family"] == "codex_responses_cli"
    assert specs["agentrouter-adapter"][5]["transport"] == "official_codex_responses"
