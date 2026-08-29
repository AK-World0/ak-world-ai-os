from pathlib import Path

from app.services.astra_model_router import astra_route_profile
from app.services.astra_output_contract import infer_explicit_output_contract
from app.services.research_intelligence import (
    _javascript_syntax_issue,
    _sanitize_code_only_response,
    _should_run_numeric_verification,
)


def _research_source() -> str:
    return (
        Path(__file__).resolve().parents[1]
        / "app/services/research_intelligence.py"
    ).read_text(encoding="utf-8")


def test_fast_mode_cannot_be_reclassified_as_research():
    assert astra_route_profile(
        task_type="text.deep_research",
        request_metadata={
            "agent_mode": "smart_fast",
            "astra_capability": "research",
            "astra_route_profile_override": "research",
        },
        has_images=False,
    ) == "fast"


def test_quality_retry_owns_recovery_over_root_override():
    assert astra_route_profile(
        task_type="text.builder_blueprint",
        request_metadata={
            "agent_mode": "coding",
            "astra_route_profile_override": "coding",
            "internal_quality_retry": True,
        },
        has_images=False,
    ) == "recovery"


def test_numeric_verification_owns_recovery():
    assert astra_route_profile(
        task_type="text.deep_research",
        request_metadata={
            "agent_mode": "smart",
            "astra_route_profile_override": "smart",
            "internal_numeric_verification": True,
        },
        has_images=False,
    ) == "recovery"


def test_build_specialist_lock_is_preserved():
    assert astra_route_profile(
        task_type="text.builder_blueprint",
        request_metadata={
            "agent_mode": "coding_build",
            "astra_route_profile_override": "builder",
        },
        has_images=False,
    ) == "builder"


def test_research_mode_owns_research_over_stale_smart_override():
    assert astra_route_profile(
        task_type="text.deep_research",
        request_metadata={
            "agent_mode": "research",
            "astra_route_profile_override": "smart",
        },
        has_images=False,
    ) == "research"


def test_exact_four_numbered_roman_urdu_lines():
    contract = infer_explicit_output_contract(
        "Jawab exactly 4 numbered Roman Urdu lines mein do."
    )
    assert contract.exact_line_count == 4
    assert contract.exact_bullet_count == 4
    assert contract.numbered_list_required is True


def test_exact_five_numbered_lines():
    contract = infer_explicit_output_contract(
        "Jawab exactly 5 numbered lines mein do."
    )
    assert contract.exact_line_count == 5
    assert contract.exact_bullet_count == 5
    assert contract.numbered_list_required is True


def test_exact_roman_urdu_one_line():
    contract = infer_explicit_output_contract(
        "Jawab exactly ek line mein do."
    )
    assert contract.exact_line_count == 1


def test_javascript_const_reassignment_is_detected():
    issue = _javascript_syntax_issue(
        "const now = new Date();\nnow = new Date();\nconsole.log(now);"
    )
    assert issue
    assert "const variable" in issue


def test_javascript_const_comparison_is_not_reassignment():
    assert _javascript_syntax_issue(
        "const value = 2;\nif (value === 2) console.log(value);"
    ) is None


def test_single_complete_html_artifact_wins_over_prose_and_extra_block():
    answer = """
Here is the file:

```html
<!doctype html>
<html><head><title>Status</title></head><body><button>Refresh</button></body></html>
```

Explanation that must not survive.

```css
body { display: flex; }
```
"""
    cleaned = _sanitize_code_only_response(
        answer,
        "Return only a single complete HTML file and no explanation.",
    )
    assert cleaned.startswith("```html")
    assert cleaned.count("```html") == 1
    assert "Explanation" not in cleaned
    assert "```css" not in cleaned


def test_numeric_verification_trigger_is_generic():
    assert _should_run_numeric_verification(
        "A worker packs 12 units per hour for 6 hours and 5 are damaged. Calculate total and remaining units.",
        "Total 17. Remaining 12.",
    )
    assert not _should_run_numeric_verification(
        "Give me three branding ideas.",
        "1. Minimal 2. Classic 3. Modern",
    )


def test_free_repair_authority_is_one_per_turn():
    source = _research_source()
    assert 'plan_code == "astra_free"' in source
    assert 'turn_metadata.get("astra_free_code_repair_used")' in source
    assert 'turn_metadata["astra_free_code_repair_used"] = True' in source


def test_text_topup_blocks_vision_only_route():
    source = (
        Path(__file__).resolve().parents[1]
        / "app/services/ai_gateway.py"
    ).read_text(encoding="utf-8")
    assert 'model_profiles <= {"vision"}' in source
    assert "not image_inputs" in source


def test_css_validator_does_not_treat_flex_as_unit():
    source = _research_source()
    assert "invalid CSS dimension token" in source
    assert "(?P<unit>[A-Za-z%]+)" in source
