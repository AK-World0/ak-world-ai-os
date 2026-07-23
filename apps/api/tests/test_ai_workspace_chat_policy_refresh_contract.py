from pathlib import Path


def test_existing_ai_policies_refresh_cost_and_output_limits():
    source = Path("app/services/ai_gateway.py").read_text(encoding="utf-8")

    for marker in (
        "policy.max_input_chars = settings.ai_max_input_chars",
        "policy.max_output_tokens = max(",
        "settings.astra_personal_max_output_tokens",
        "settings.astra_code_repair_max_output_tokens",
        "policy.max_cost_microusd = 5_000_000",
        "policy.enabled = True",
    ):
        assert marker in source
