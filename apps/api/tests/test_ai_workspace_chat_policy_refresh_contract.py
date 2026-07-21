from pathlib import Path


def test_existing_ai_policies_refresh_cost_and_output_limits():
    source = Path("app/services/ai_gateway.py").read_text(encoding="utf-8")

    for marker in (
        "policy.max_input_chars = min(settings.ai_max_input_chars, 12000)",
        "policy.max_output_tokens = 700",
        "policy.max_cost_microusd = 5_000_000",
        "policy.enabled = True",
    ):
        assert marker in source
