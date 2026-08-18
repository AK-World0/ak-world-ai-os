from pathlib import Path
import ast


ROOT = Path(__file__).resolve().parents[3]
RESEARCH = (
    ROOT
    / "apps/api/app/services/research_intelligence.py"
).read_text()


def test_model_answer_is_not_replaced_by_deterministic_phrase_reply() -> None:
    assert "control_reply = deterministic_control_reply" not in RESEARCH
    assert "    deterministic_control_reply,\n" not in RESEARCH


def test_semantic_relation_resolution_does_not_skip_long_turns() -> None:
    assert "len(current) > 500" not in RESEARCH
    assert "resolver_current = _clip_context(current, 5000)" in RESEARCH
    assert 'CURRENT USER MESSAGE:\\n{resolver_current}' in RESEARCH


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

    original = astra_quality.is_lightweight_conversation_turn

    try:
        astra_quality.is_lightweight_conversation_turn = (
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("lexical classifier must not run")
            )
        )

        instruction = astra_quality.response_style_instruction(
            text="opaque-current-turn",
            language="auto",
            capability="chat",
            mode="smart",
            semantic_relation="same_topic_followup",
            semantic_intent_summary="continue the relevant requested outcome",
            semantic_authoritative=True,
            task_tier="standard",
        )

        assert "Continue the relevant conversation naturally" in instruction
    finally:
        astra_quality.is_lightweight_conversation_turn = original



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
