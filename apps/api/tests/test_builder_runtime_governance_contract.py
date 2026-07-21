from pathlib import Path

from app.core.config import Settings
def test_builder_runtime_defaults_fail_closed() -> None:
    settings = Settings(app_env="test")
    assert settings.builder_runtime_enabled is False
    assert settings.builder_ai_generation_enabled is False
    assert settings.builder_max_output_tokens <= 1200
    assert settings.builder_max_request_cost_microusd > 0


def test_builder_ai_gate_requires_runtime_and_external_provider() -> None:
    try:
        Settings(
            app_env="test",
            builder_ai_generation_enabled=True,
        )
    except ValueError as exc:
        assert "BUILDER_RUNTIME_ENABLED" in str(exc)
    else:
        raise AssertionError("Builder AI gate must fail closed without runtime")


def test_builder_handler_and_gateway_task_are_registered() -> None:
    runtime_source = Path("app/services/job_runtime.py").read_text(encoding="utf-8")
    assert '"builder.generate_blueprint"' in runtime_source

    gateway = Path("app/services/ai_gateway.py").read_text(encoding="utf-8")
    assert '"text.builder_blueprint"' in gateway

    runtime = Path("app/services/builder_runtime.py").read_text(encoding="utf-8")
    for marker in (
        '"source_code_generated": False',
        '"repository_write": False',
        '"preview_execution": False',
        '"deployment": False',
        '"external_actions": False',
    ):
        assert marker in runtime
