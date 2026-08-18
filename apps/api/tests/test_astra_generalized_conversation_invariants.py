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
    assert (
        "response_language: an open-world short description"
        in RESEARCH
    )

    assert (
        "response_script: an open-world short description"
        in RESEARCH
    )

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
