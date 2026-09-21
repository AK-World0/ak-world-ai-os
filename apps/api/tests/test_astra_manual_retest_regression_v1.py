from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import ast

from app.services import ai_gateway
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    route_preferences,
)
from app.services.astra_output_contract import (
    infer_explicit_output_contract,
    validate_explicit_output_contract,
)
from app.services.astra_universal_intelligence_policy import (
    should_suppress_web_context,
    user_explicitly_forbids_web,
    user_explicitly_requests_web,
)
from app.services.research_intelligence import (
    _answer_completion_issues,
    _block_issue,
    _sanitize_public_orchestration_leak,
)


ROOT = Path(__file__).resolve().parents[3]

RESEARCH_SOURCE = (
    ROOT
    / "apps/api/app/services/research_intelligence.py"
)

WEB_SOURCE = (
    ROOT
    / "apps/web/components/astra/astra-chat.tsx"
)


def test_manual_retest_compound_roman_urdu_no_web_is_absolute() -> None:
    samples = (
        "Web search, Web Sources aur extra explanation mat do.",
        "Web search aur Web Sources bilkul use mat karo.",
        "Internet search nahi karna.",
    )

    for request in samples:
        assert user_explicitly_forbids_web(request)
        assert not user_explicitly_requests_web(request)
        assert should_suppress_web_context(request)

    positive = "Search the web for today's current exchange rate."

    assert user_explicitly_requests_web(positive)
    assert not should_suppress_web_context(positive)


def test_manual_retest_per_line_limit_is_not_global_limit() -> None:
    request = (
        "Exactly 4 numbered lines. "
        "Har line maximum 12 words ki ho."
    )

    contract = infer_explicit_output_contract(request)

    assert contract.global_max_words is None
    assert contract.per_line_max_words == 12

    answer = (
        "1. Pehli line seedhi aur mukammal hai.\n"
        "2. Doosri line required limit mein hai.\n"
        "3. Teesri line relevant jawab deti hai.\n"
        "4. Chauthi line response mukammal karti hai."
    )

    assert (
        validate_explicit_output_contract(
            answer,
            contract,
        )
        == ()
    )


def test_manual_retest_embedded_html_css_and_javascript_are_validated() -> None:
    bad_html = r"""```html
<!doctype html>
<html>
<head>
<style>
.card { width: 20rem; }
@media (max-width: twentyrem) {
  .card { width: 100%; }
}
</style>
</head>
<body><div class="card">Test</div></body>
</html>
```"""

    issues = _answer_completion_issues(
        "Return one complete single-file HTML page with valid CSS.",
        bad_html,
    )

    assert any(
        "twentyrem"
        in str(item.get("reason") or "")
        for item in issues
    )

    bad_js = """
function broken() {
  const value = ;
}
"""

    js_issue = _block_issue(
        "javascript",
        bad_js,
        True,
    )

    assert js_issue is not None
    assert "JavaScript syntax error" in js_issue


def test_manual_retest_free_requested_code_repair_is_not_paid_only() -> None:
    source = RESEARCH_SOURCE.read_text(
        encoding="utf-8"
    )

    assert (
        'plan_code != "astra_free" and requested_code'
        not in source
    )

    assert (
        "if requested_code and _answer_completion_issues"
        in source
    )


def test_manual_retest_roman_urdu_finalizer_is_sanitized() -> None:
    answer = (
        "Useful corrected code.\n"
        "37. Continuation ki zarurat nahi; "
        "corrected function complete hai."
    )

    cleaned = _sanitize_public_orchestration_leak(
        answer,
        "Return corrected code only.",
    )

    assert "Continuation ki zarurat nahi" not in cleaned
    assert "Useful corrected code." in cleaned


def test_manual_retest_free_research_is_real_preview_with_exact_plan() -> None:
    source = RESEARCH_SOURCE.read_text(
        encoding="utf-8"
    )

    tree = ast.parse(source)

    compiled_strings = "\n".join(
        node.value
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        )
    )

    assert "free_research_preview = bool(" in source
    assert 'and mode == "research"' in source
    assert "and not free_research_preview" in source

    assert (
        "This is a real bounded Free research preview"
        in compiled_strings
    )

    assert (
        "Do not merely promise that a preview is available."
        in compiled_strings
    )

    assert (
        "Deep Research requires Astra Pro or higher"
        in compiled_strings
    )


def test_manual_retest_analyze_files_fails_closed_and_opens_picker() -> None:
    research = RESEARCH_SOURCE.read_text(
        encoding="utf-8"
    )

    frontend = WEB_SOURCE.read_text(
        encoding="utf-8"
    )

    assert 'mode == "files_analyze"' in research
    assert "not effective_attachment_ids" in research
    assert (
        "Analyze Files needs at least one uploaded file."
        in research
    )

    assert (
        'specialistMode === "files_analyze"'
        in frontend
    )

    assert (
        'option.key === "files_analyze"'
        in frontend
    )

    assert "attachments.length === 0" in frontend
    assert "fileInputRef.current?.click()" in frontend

    assert (
        "Analyze Files needs an uploaded file."
        in frontend
    )

    assert (
        "Paid · verified multi-source research · Astra Pro+"
        in frontend
    )


class _EmptyRows:
    def all(self):
        return []


class _BuilderFakeDB:
    def __init__(
        self,
        *,
        failure_kind: str,
        circuit_open: bool = True,
    ) -> None:
        self.calls = 0

        self.policy = SimpleNamespace(
            id="policy-test",
        )

        self.provider = SimpleNamespace(
            id="provider-test",
            provider_key="agentrouter-adapter",
            status="active",
            provider_metadata={},
        )

        runtime_circuit = (
            {
                "last_failure_kind": failure_kind,
                "cooldown_until":
                    "2099-01-01T00:00:00+00:00",
                "consecutive_failures": 2,
            }
            if circuit_open
            else {}
        )

        self.model = SimpleNamespace(
            id="model-test",
            provider_id="provider-test",
            model_key="claude-opus-4-8",
            status="active",
            model_metadata={
                "runtime_circuit": runtime_circuit,
                "astra_routing_eligible": True,
                "astra_supports_vision": False,
            },
        )

    def scalar(self, _statement):
        self.calls += 1

        if self.calls == 1:
            return self.policy

        return (
            self.provider
            if self.calls % 2 == 0
            else self.model
        )

    def scalars(self, _statement):
        return _EmptyRows()

    def get(self, *_args, **_kwargs):
        raise AssertionError(
            "Generic top-up unexpectedly used db.get"
        )


def _select_with_fake_db(
    db,
    *,
    task_type: str,
    capability: str,
):
    return ai_gateway.select_astra_route_candidates(
        db,
        tenant_id="tenant-test",
        task_type=task_type,
        request_metadata={
            "surface": "astra-ai",
            "agent_mode": "smart",
            "astra_capability": capability,
            "astra_execution_tier": "deep",
        },
        image_inputs=None,
    )


def test_manual_retest_builder_half_open_is_transient_only(
    monkeypatch,
) -> None:
    preference = SimpleNamespace(
        provider_key="agentrouter-adapter",
        model_key="claude-opus-4-8",
    )

    monkeypatch.setattr(
        ai_gateway,
        "route_preferences",
        lambda _profile: [preference],
    )

    monkeypatch.setattr(
        ai_gateway,
        "configured_adapter_for_route",
        lambda *_args, **_kwargs: object(),
    )

    monkeypatch.setattr(
        ai_gateway,
        "astra_route_profile",
        lambda **_kwargs: "builder",
    )

    transient_db = _BuilderFakeDB(
        failure_kind="timeout",
    )

    profile, candidates = _select_with_fake_db(
        transient_db,
        task_type="text.builder_blueprint",
        capability="website_builder",
    )

    assert profile == "builder"
    assert len(candidates) == 1
    assert candidates[0][1].model_key == "claude-opus-4-8"

    for blocked_kind in (
        "authentication",
        "quota",
        "model_retired",
    ):
        blocked_db = _BuilderFakeDB(
            failure_kind=blocked_kind,
        )

        profile, candidates = _select_with_fake_db(
            blocked_db,
            task_type="text.builder_blueprint",
            capability="website_builder",
        )

        assert profile == "builder"
        assert candidates == []


def test_manual_retest_builder_fix_does_not_broaden_smart(
    monkeypatch,
) -> None:
    preference = SimpleNamespace(
        provider_key="agentrouter-adapter",
        model_key="claude-opus-4-8",
    )

    monkeypatch.setattr(
        ai_gateway,
        "route_preferences",
        lambda _profile: [preference],
    )

    monkeypatch.setattr(
        ai_gateway,
        "configured_adapter_for_route",
        lambda *_args, **_kwargs: object(),
    )

    monkeypatch.setattr(
        ai_gateway,
        "astra_route_profile",
        lambda **_kwargs: "smart",
    )

    db = _BuilderFakeDB(
        failure_kind="timeout",
    )

    profile, candidates = _select_with_fake_db(
        db,
        task_type="text.safe_analysis",
        capability="chat",
    )

    assert profile == "smart"
    assert candidates == []


def test_manual_retest_provider_matrix_remains_exact() -> None:
    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }

    assert [
        item.model_key
        for item in route_preferences("builder")
    ][:3] == [
        "claude-opus-4-8",
        "gpt-5.6-sol",
        "claude-opus-5",
    ]

    assert [
        item.model_key
        for item in route_preferences("smart")
    ][:3] == [
        "gpt-5.6-sol",
        "claude-opus-4-8",
        "claude-opus-5",
    ]
