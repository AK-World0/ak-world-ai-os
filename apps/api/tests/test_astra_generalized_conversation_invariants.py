from pathlib import Path
import ast
import json


ROOT = Path(__file__).resolve().parents[3]
RESEARCH = (
    ROOT
    / "apps/api/app/services/research_intelligence.py"
).read_text()


def test_model_answer_is_not_replaced_by_deterministic_phrase_reply() -> None:
    assert "control_reply = deterministic_control_reply" not in RESEARCH
    assert "    deterministic_control_reply,\n" not in RESEARCH



def test_semantic_relation_resolution_does_not_skip_long_turns() -> None:
    tree = ast.parse(RESEARCH)

    resolver = next(
        node
        for node in tree.body
        if (
            isinstance(
                node,
                (
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                ),
            )
            and node.name
            == "_resolve_semantic_turn"
        )
    )

    bounded_current_calls = []

    for node in ast.walk(resolver):
        if not isinstance(
            node,
            ast.Call,
        ):
            continue

        if not isinstance(
            node.func,
            ast.Name,
        ):
            continue

        if node.func.id != "_clip_context":
            continue

        if len(node.args) < 2:
            continue

        first = node.args[0]
        second = node.args[1]

        if (
            isinstance(first, ast.Name)
            and first.id == "current"
            and isinstance(
                second,
                ast.Constant,
            )
            and second.value == 5000
        ):
            bounded_current_calls.append(
                node
            )

    assert len(
        bounded_current_calls
    ) == 1

    # The resolver may compact its private classification copy, but must not
    # reject the turn merely because CURRENT USER REQUEST is long.
    for node in ast.walk(resolver):
        if not isinstance(
            node,
            ast.Compare,
        ):
            continue

        expressions = [
            node.left,
            *node.comparators,
        ]

        contains_len_current = False

        for expression in expressions:
            if not isinstance(
                expression,
                ast.Call,
            ):
                continue

            if not isinstance(
                expression.func,
                ast.Name,
            ):
                continue

            if expression.func.id != "len":
                continue

            if len(expression.args) != 1:
                continue

            argument = expression.args[0]

            if (
                isinstance(
                    argument,
                    ast.Name,
                )
                and argument.id == "current"
            ):
                contains_len_current = True

        assert not contains_len_current



def test_prior_attachment_grounding_is_driven_by_semantic_relation() -> None:
    assert "def _semantic_turn_reuses_prior_attachments" in RESEARCH
    assert '"same_topic_followup"' in RESEARCH
    assert '"clarification"' in RESEARCH
    assert '"correction"' in RESEARCH
    assert '"continuation"' in RESEARCH
    assert "effective_attachment_ids" in RESEARCH


def test_prior_attachment_lookup_uses_structured_message_metadata() -> None:
    assert "def _recent_attachment_candidates" in RESEARCH
    assert "def _select_relevant_prior_attachment_ids" in RESEARCH
    assert "internal_attachment_reference_resolver" in RESEARCH

    tree = ast.parse(RESEARCH)

    structured_keys: set[str] = set()

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        if not isinstance(node.func, ast.Attribute):
            continue

        if node.func.attr != "get":
            continue

        if not node.args:
            continue

        first = node.args[0]

        if (
            isinstance(first, ast.Constant)
            and isinstance(first.value, str)
        ):
            structured_keys.add(first.value)

    assert "attachments" in structured_keys
    assert "id" in structured_keys




def test_reused_attachment_is_not_presented_as_a_new_upload() -> None:
    assert "if attachment_ids:" in RESEARCH
    assert '"astra_reused_attachment_ids": list(' in RESEARCH


def test_missing_prior_binary_fails_closed_against_hallucination() -> None:
    assert "astra_prior_attachment_unavailable" in RESEARCH
    assert "Do not claim to see, inspect, quote" in RESEARCH


def test_semantic_attachment_selection_can_choose_none() -> None:
    assert '"candidate":"attachment_turn_N or none"' in RESEARCH
    assert 'selected == "none"' in RESEARCH
    assert "confidence < 0.55" in RESEARCH


def test_semantic_language_is_authoritative_over_lexical_hinting() -> None:
    from app.services import astra_quality

    original = astra_quality.looks_like_roman_urdu

    try:
        astra_quality.looks_like_roman_urdu = lambda _text: True

        result = astra_quality.preferred_language_for_turn(
            text="opaque-current-turn",
            detected="auto",
            conversation_metadata={},
            semantic_authoritative=True,
        )

        assert result == "auto"
    finally:
        astra_quality.looks_like_roman_urdu = original


def test_explicit_saved_language_preference_remains_sticky() -> None:
    from app.services.astra_quality import preferred_language_for_turn

    result = preferred_language_for_turn(
        text="opaque-current-turn",
        detected="auto",
        conversation_metadata={
            "preferred_language": "roman_ur",
        },
        semantic_authoritative=True,
    )

    assert result == "roman_ur"



def test_semantic_response_style_bypasses_phrase_classifier() -> None:
    from app.services import astra_quality

    original = (
        astra_quality.is_lightweight_conversation_turn
    )

    try:
        astra_quality.is_lightweight_conversation_turn = (
            lambda *_args, **_kwargs: (
                _ for _ in ()
            ).throw(
                AssertionError(
                    "lexical classifier must not run"
                )
            )
        )

        instruction = (
            astra_quality.response_style_instruction(
                text="opaque-current-turn",
                language="auto",
                capability="chat",
                mode="smart",
                semantic_relation=(
                    "same_topic_followup"
                ),
                semantic_intent_summary=(
                    "continue the relevant requested outcome"
                ),
                semantic_authoritative=True,
                task_tier="standard",
            )
        )

        assert isinstance(
            instruction,
            str,
        )

        assert instruction.strip()

    finally:
        astra_quality.is_lightweight_conversation_turn = (
            original
        )




def _named_assignment(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    name: str,
) -> ast.Assign | ast.AnnAssign:
    for node in function.body:
        if isinstance(node, ast.Assign):
            if (
                len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == name
            ):
                return node

        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
        ):
            return node

    raise AssertionError(
        f"assignment not found: {name}"
    )


def _astra_workspace_turn_function(
    tree: ast.Module,
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in tree.body:
        if not isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        ):
            continue

        names = {
            item.id
            for item in ast.walk(node)
            if isinstance(item, ast.Name)
        }

        if {
            "semantic_resolution",
            "heuristic_correction",
            "contextual_restatement",
            "correction",
        }.issubset(names):
            return node

    raise AssertionError(
        "Astra workspace turn function not found"
    )


def _is_semantic_resolution_none(
    node: ast.AST,
) -> bool:
    return (
        isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Name)
        and node.left.id == "semantic_resolution"
        and len(node.ops) == 1
        and isinstance(node.ops[0], ast.Is)
        and len(node.comparators) == 1
        and isinstance(
            node.comparators[0],
            ast.Constant,
        )
        and node.comparators[0].value is None
    )


def _is_semantic_resolution_not_none(
    node: ast.AST,
) -> bool:
    return (
        isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Name)
        and node.left.id == "semantic_resolution"
        and len(node.ops) == 1
        and isinstance(node.ops[0], ast.IsNot)
        and len(node.comparators) == 1
        and isinstance(
            node.comparators[0],
            ast.Constant,
        )
        and node.comparators[0].value is None
    )


def test_semantic_resolution_has_exclusive_correction_authority() -> None:
    tree = ast.parse(RESEARCH)

    function = _astra_workspace_turn_function(
        tree
    )

    heuristic = _named_assignment(
        function,
        "heuristic_correction",
    )

    contextual = _named_assignment(
        function,
        "contextual_restatement",
    )

    correction = _named_assignment(
        function,
        "correction",
    )

    assert isinstance(
        heuristic.value,
        ast.IfExp,
    )

    assert _is_semantic_resolution_none(
        heuristic.value.test
    )

    assert isinstance(
        contextual.value,
        ast.IfExp,
    )

    assert _is_semantic_resolution_none(
        contextual.value.test
    )

    assert isinstance(
        correction.value,
        ast.IfExp,
    )

    assert _is_semantic_resolution_not_none(
        correction.value.test
    )


def test_semantic_history_selection_does_not_use_keyword_overlap() -> None:
    tree = ast.parse(RESEARCH)

    history = next(
        node
        for node in tree.body
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        )
        and node.name == "_conversation_history"
    )

    argument_names = {
        item.arg
        for item in [
            *history.args.args,
            *history.args.kwonlyargs,
        ]
    }

    assert "semantic_relation" in argument_names

    semantic_branch = next(
        (
            node
            for node in history.body
            if (
                isinstance(node, ast.If)
                and isinstance(node.test, ast.Name)
                and node.test.id == "semantic_authoritative"
            )
        ),
        None,
    )

    assert semantic_branch is not None

    def context_keyword_calls(nodes: list[ast.AST]) -> list[ast.Call]:
        calls: list[ast.Call] = []

        for root in nodes:
            for node in ast.walk(root):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "_context_keywords"
                ):
                    calls.append(node)

        return calls

    all_lexical_calls = context_keyword_calls(
        [history]
    )

    semantic_path_calls = context_keyword_calls(
        semantic_branch.body
    )

    fallback_path_calls = context_keyword_calls(
        semantic_branch.orelse
    )

    assert all_lexical_calls
    assert not semantic_path_calls
    assert len(fallback_path_calls) == len(all_lexical_calls)




def test_workspace_history_receives_semantic_relation() -> None:
    tree = ast.parse(RESEARCH)

    calls = [
        node
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.Call)
            and isinstance(
                node.func,
                ast.Name,
            )
            and node.func.id
            == "_conversation_history"
        )
    ]

    assert len(calls) == 1

    keyword_names = {
        keyword.arg
        for keyword in calls[0].keywords
    }

    assert "semantic_relation" in keyword_names



def test_open_world_semantic_response_profile() -> None:
    from app.services.research_intelligence import (
        _parse_semantic_turn_resolution,
    )

    resolution = _parse_semantic_turn_resolution(
        json.dumps(
            {
                "relation": "new_request",
                "correction": False,
                "language": "auto",
                "use_previous_assistant": False,
                "intent_summary": "opaque semantic outcome",
                "confidence": 0.91,
                "response_language": "open-world-language-target",
                "response_script": "open-world-script-target",
                "response_style": "compact warm technical delivery",
                "preserve_code_switching": True,
            }
        )
    )

    assert resolution is not None
    assert (
        resolution.response_language
        == "open-world-language-target"
    )
    assert (
        resolution.response_script
        == "open-world-script-target"
    )
    assert (
        resolution.response_style
        == "compact warm technical delivery"
    )
    assert (
        resolution.preserve_code_switching
        is True
    )


def test_open_world_response_fields_are_not_enum_whitelists() -> None:
    import json

    from app.services.research_intelligence import (
        _parse_semantic_turn_resolution,
    )

    # Arbitrary opaque descriptors verify behavior rather than requiring
    # one exact English sentence inside the internal resolver prompt.
    payload = {
        "relation": "new_request",
        "correction": False,
        "language": "auto",
        "use_previous_assistant": False,
        "intent_summary": "opaque semantic outcome",
        "confidence": 0.93,
        "response_language": "opaque-language-descriptor",
        "response_script": "opaque-script-descriptor",
        "response_style": "opaque-style-descriptor",
        "preserve_code_switching": True,
        "capability": "chat",
        "response_depth": "standard",
        "needs_external_evidence": False,
        "builder_intake": False,
    }

    resolved = _parse_semantic_turn_resolution(
        json.dumps(
            payload
        )
    )

    assert resolved is not None

    assert (
        resolved.response_language
        == "opaque-language-descriptor"
    )

    assert (
        resolved.response_script
        == "opaque-script-descriptor"
    )

    assert (
        resolved.response_style
        == "opaque-style-descriptor"
    )

    assert (
        resolved.preserve_code_switching
        is True
    )

    # Negative structural invariants: customer-facing response language
    # and script are open-world descriptors, not finite enum prompts.
    assert (
        "response_language: one of"
        not in RESEARCH
    )

    assert (
        "response_script: one of"
        not in RESEARCH
    )


def test_semantic_language_path_does_not_call_lexical_detectors() -> None:
    from app.services import astra_quality

    original_explicit = (
        astra_quality.explicit_language_preference
    )

    original_roman = (
        astra_quality.looks_like_roman_urdu
    )

    try:
        astra_quality.explicit_language_preference = (
            lambda _text: (
                _ for _ in ()
            ).throw(
                AssertionError(
                    "lexical language parser must not run"
                )
            )
        )

        astra_quality.looks_like_roman_urdu = (
            lambda _text: (
                _ for _ in ()
            ).throw(
                AssertionError(
                    "word-list detector must not run"
                )
            )
        )

        result = (
            astra_quality.preferred_language_for_turn(
                text="opaque input",
                detected="en",
                conversation_metadata={},
                semantic_authoritative=True,
                semantic_response_language=(
                    "open-world-language-target"
                ),
            )
        )

        assert result == "auto"

    finally:
        astra_quality.explicit_language_preference = (
            original_explicit
        )

        astra_quality.looks_like_roman_urdu = (
            original_roman
        )


def test_semantic_response_style_accepts_open_world_profile() -> None:
    from app.services.astra_quality import (
        response_style_instruction,
    )

    result = response_style_instruction(
        text="opaque input",
        language="auto",
        capability="chat",
        mode="smart",
        semantic_relation="new_request",
        semantic_intent_summary="opaque semantic outcome",
        semantic_authoritative=True,
        task_tier="standard",
        semantic_response_language=(
            "open-world-language-target"
        ),
        semantic_response_script=(
            "open-world-script-target"
        ),
        semantic_response_style=(
            "compact warm technical delivery"
        ),
        preserve_code_switching=True,
    )

    assert (
        "open-world-language-target"
        in result
    )

    assert (
        "open-world-script-target"
        in result
    )

    assert (
        "compact warm technical delivery"
        in result
    )

    assert (
        "code-switching"
        in result
    )


def test_generalized_quality_does_not_hard_reject_legacy_script_hint() -> None:
    from app.services.astra_quality import (
        assess_public_answer,
    )

    assessment = assess_public_answer(
        request="opaque input",
        answer="उत्तर",
        language="roman_ur",
        capability="chat",
        correction=False,
        lightweight=False,
        semantic_authoritative=True,
    )

    assert (
        "roman_urdu_script_mismatch"
        not in assessment.reasons
    )


def test_astra_call_sites_use_generalized_semantic_authority() -> None:
    tree = ast.parse(
        RESEARCH
    )

    names = {
        "preferred_language_for_turn",
        "response_style_instruction",
        "assess_public_answer",
    }

    found = {
        name: []
        for name in names
    }

    for node in ast.walk(
        tree
    ):
        if not isinstance(
            node,
            ast.Call,
        ):
            continue

        if not isinstance(
            node.func,
            ast.Name,
        ):
            continue

        name = node.func.id

        if name not in names:
            continue

        found[name].append(
            node
        )

    for name in names:
        assert found[name]

        for call in found[name]:
            keyword = next(
                (
                    item
                    for item in call.keywords
                    if item.arg
                    == "semantic_authoritative"
                ),
                None,
            )

            assert keyword is not None

            assert isinstance(
                keyword.value,
                ast.Name,
            )

            assert (
                keyword.value.id
                == "is_astra"
            )

    for call in found[
        "response_style_instruction"
    ]:
        keyword_names = {
            item.arg
            for item in call.keywords
        }

        assert {
            "semantic_response_language",
            "semantic_response_script",
            "semantic_response_style",
            "preserve_code_switching",
        }.issubset(
            keyword_names
        )



# GCI5 FINAL semantic-routing invariants

def test_gci5_semantic_task_profile_parser() -> None:
    import json

    from app.services.research_intelligence import (
        _parse_semantic_turn_resolution,
    )

    payload = {
        "relation": "new_request",
        "correction": False,
        "language": "auto",
        "use_previous_assistant": False,
        "intent_summary": "opaque semantic outcome",
        "confidence": 0.94,
        "response_language": "same_as_user",
        "response_script": "same_as_user",
        "response_style": "",
        "preserve_code_switching": False,
        "capability": "research",
        "response_depth": "detailed",
        "needs_external_evidence": False,
        "builder_intake": False,
    }

    result = _parse_semantic_turn_resolution(
        json.dumps(
            payload
        )
    )

    assert result is not None
    assert result.capability == "research"
    assert result.response_depth == "detailed"
    assert result.needs_external_evidence is True

    payload[
        "capability"
    ] = "opaque-runtime-domain"

    fallback = _parse_semantic_turn_resolution(
        json.dumps(
            payload
        )
    )

    assert fallback is not None
    assert fallback.capability == "auto"


def test_gci5_first_turn_has_semantic_routing() -> None:
    import inspect

    from app.services import (
        research_intelligence,
    )

    source = inspect.getsource(
        research_intelligence._resolve_semantic_turn
    )

    assert (
        "(no prior conversational context)"
        in source
    )

    assert (
        "not history or not has_assistant"
        not in source
    )


def test_gci5_smart_preflight_is_not_keyword_capability_gated() -> None:
    import ast
    import inspect

    from app.services import (
        research_intelligence,
    )

    source = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )

    tree = ast.parse(
        source
    )

    assignments = [
        node
        for node in ast.walk(
            tree
        )
        if (
            isinstance(
                node,
                ast.Assign,
            )
            and any(
                isinstance(
                    target,
                    ast.Name,
                )
                and target.id
                == "semantic_resolution"
                for target in node.targets
            )
        )
    ]

    assert len(assignments) == 1

    value = assignments[
        0
    ].value

    assert isinstance(
        value,
        ast.IfExp,
    )

    names = {
        item.id
        for item in ast.walk(
            value.test
        )
        if isinstance(
            item,
            ast.Name,
        )
    }

    values = {
        item.value
        for item in ast.walk(
            value.test
        )
        if (
            isinstance(
                item,
                ast.Constant,
            )
            and isinstance(
                item.value,
                str,
            )
        )
    }

    assert (
        "preliminary_capability"
        not in names
    )

    assert {
        "smart",
        "smart_fast",
        "smart_think",
        "smart_pro",
    }.issubset(
        values
    )


def test_gci5_semantic_depth_is_surface_shape_invariant() -> None:
    from app.services.astra_task_envelope import (
        build_task_envelope,
    )

    common = {
        "capability": "chat",
        "mode": "smart",
        "has_attachments": False,
        "uses_company_brain": False,
        "uses_web_context": False,
        "artifact_requested": False,
        "explicit_long_task": False,
        "correction": False,
        "has_project_context": False,
        "quality_complexity": "low",
    }

    for value in (
        "x",
        "λ" * 90,
        "字" * 500,
    ):
        assert build_task_envelope(
            text=value,
            semantic_depth_hint="concise",
            **common,
        ).tier == "instant"

        assert build_task_envelope(
            text=value,
            semantic_depth_hint="standard",
            **common,
        ).tier == "standard"

        assert build_task_envelope(
            text=value,
            semantic_depth_hint="detailed",
            **common,
        ).tier == "deep"


def test_gci5_semantic_token_budget_is_authoritative() -> None:
    from app.services.astra_task_envelope import (
        bounded_token_budget,
        build_task_envelope,
    )

    common = {
        "text": "opaque",
        "capability": "chat",
        "mode": "smart",
        "has_attachments": False,
        "uses_company_brain": False,
        "uses_web_context": False,
        "artifact_requested": False,
        "explicit_long_task": False,
        "correction": False,
        "has_project_context": False,
        "quality_complexity": "low",
    }

    detailed = build_task_envelope(
        semantic_depth_hint="detailed",
        **common,
    )

    standard = build_task_envelope(
        semantic_depth_hint="standard",
        **common,
    )

    concise = build_task_envelope(
        semantic_depth_hint="concise",
        **common,
    )

    assert bounded_token_budget(
        configured_max=4000,
        envelope=detailed,
        fallback=64,
    ) == 4000

    assert bounded_token_budget(
        configured_max=4000,
        envelope=standard,
        fallback=64,
    ) == 900

    assert bounded_token_budget(
        configured_max=4000,
        envelope=concise,
        fallback=4000,
    ) == 192


def test_gci5_adaptive_smart_think_is_preserved() -> None:
    from app.services.astra_task_envelope import (
        build_task_envelope,
    )

    decision = build_task_envelope(
        text="opaque",
        capability="chat",
        mode="smart_think",
        has_attachments=False,
        uses_company_brain=False,
        uses_web_context=False,
        artifact_requested=False,
        explicit_long_task=False,
        correction=False,
        has_project_context=False,
        quality_complexity="low",
        semantic_depth_hint="auto",
    )

    assert decision.tier == "instant"


def test_gci5_explicit_artifact_beats_semantic_concise() -> None:
    from app.services.astra_task_envelope import (
        build_task_envelope,
    )

    result = build_task_envelope(
        text="opaque",
        capability="website_builder",
        mode="smart",
        has_attachments=False,
        uses_company_brain=False,
        uses_web_context=False,
        artifact_requested=True,
        explicit_long_task=True,
        correction=False,
        has_project_context=False,
        quality_complexity="low",
        semantic_depth_hint="concise",
    )

    assert result.tier == "long_task"


def test_gci5_context_dependency_is_not_downgraded() -> None:
    from app.services.astra_task_envelope import (
        build_task_envelope,
    )

    result = build_task_envelope(
        text="opaque",
        capability="research",
        mode="smart",
        has_attachments=False,
        uses_company_brain=False,
        uses_web_context=True,
        artifact_requested=False,
        explicit_long_task=False,
        correction=False,
        has_project_context=False,
        quality_complexity="low",
        semantic_depth_hint="concise",
    )

    assert result.tier == "standard"


def test_gci5_web_phrase_detector_is_fallback_only() -> None:
    import ast
    import inspect

    from app.services import (
        research_intelligence,
    )

    source = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )

    tree = ast.parse(
        source
    )

    calls = [
        node
        for node in ast.walk(
            tree
        )
        if (
            isinstance(
                node,
                ast.Call,
            )
            and isinstance(
                node.func,
                ast.Name,
            )
            and node.func.id
            == "web_research_requested"
        )
    ]

    assert len(calls) == 1

    assert (
        "web_context_requested"
        in source
    )

    assert (
        "needs_external_evidence"
        in source
    )

    assert (
        "extract_urls"
        in source
    )


def test_gci5_builder_lexical_intake_is_fallback_only() -> None:
    import inspect

    from app.services import (
        research_intelligence,
    )

    source = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )

    assert (
        "semantic_resolution.builder_intake"
        in source
    )

    assert (
        "semantic_resolution is None"
        in source
    )


def test_gci5_multimodal_source_project_write_is_preserved() -> None:
    import ast
    import inspect

    from app.services import (
        research_intelligence,
    )

    source = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )

    tree = ast.parse(
        source
    )

    writes = [
        node
        for node in ast.walk(
            tree
        )
        if (
            isinstance(
                node,
                ast.Assign,
            )
            and any(
                isinstance(
                    target,
                    ast.Name,
                )
                and target.id
                == "source_project_bundle_requested"
                for target in node.targets
            )
        )
    ]

    assert len(writes) == 2

    assert any(
        isinstance(
            node.value,
            ast.Constant,
        )
        and node.value.value is True
        for node in writes
    )
