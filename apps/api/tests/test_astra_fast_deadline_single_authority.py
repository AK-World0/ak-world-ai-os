from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RESEARCH = (REPO / "apps/api/app/services/research_intelligence.py").read_text(encoding="utf-8")
CHAT = (REPO / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")
GATEWAY = (REPO / "apps/api/app/services/ai_gateway.py").read_text(encoding="utf-8")
ROUTER = (REPO / "apps/api/app/services/astra_model_router.py").read_text(encoding="utf-8")


def _fn(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)


def test_fast_turn_uses_one_monotonic_origin_across_internal_resolvers() -> None:
    tree = ast.parse(RESEARCH)
    semantic = _fn(tree, "_resolve_semantic_turn")
    attachment = _fn(tree, "_select_relevant_prior_attachment_ids")
    turn = _fn(tree, "execute_workspace_turn")
    semantic_args={a.arg for a in [*semantic.args.args,*semantic.args.kwonlyargs]}
    attachment_args={a.arg for a in [*attachment.args.args,*attachment.args.kwonlyargs]}
    assert "turn_started_monotonic" in semantic_args
    assert "turn_started_monotonic" in attachment_args
    turn_source=ast.get_source_segment(RESEARCH,turn) or ""
    assert "astra_turn_started_monotonic = (" in turn_source
    assert turn_source.count("turn_started_monotonic=astra_turn_started_monotonic") == 2
    assert RESEARCH.count('"astra_route_profile_override": "fast"') == 2



def test_gateway_consumes_shared_fast_clock_and_budget() -> None:
    # Current interactive authority uses one monotonic clock and a unified
    # maximum wall-clock budget. The retired 10.5/4.5 literals are obsolete.
    assert "interactive_budget_seconds = 30.0" in GATEWAY
    assert "interactive_budget_seconds = 45.0" in GATEWAY
    assert '"astra_interactive_turn_started_monotonic"' in GATEWAY
    assert '"astra_fast_lane_turn_started_monotonic"' in GATEWAY
    assert "deadline_started_raw" in GATEWAY
    assert '"astra_fast_lane_budget_seconds"' in GATEWAY



def test_durable_assistant_is_single_terminal_frontend_authority() -> None:
    assert 'const responseFinalizedRef = useRef(false);' in CHAT
    assert 'activeRunIdRef.current !== runId' in CHAT
    assert CHAT.count('responseFinalizedRef.current = false;') == 1
    assert CHAT.count('responseFinalizedRef.current = true;') >= 4
    poll=CHAT[CHAT.index("function startRunPolling("):CHAT.index("const ensureConversation")]
    assert poll.index("responseFinalizedRef.current") < poll.index("setRunEvents(")
    auth=CHAT[CHAT.index("const sendAuthenticated"):CHAT.index("const sendPrompt")]
    assert auth.index("responseFinalizedRef.current = true;") < auth.index('updateStreamingText("");')
    assert auth.index("stopRunPolling();") < auth.index('updateStreamingText("");')


def test_send_finally_never_reopens_partial_authority() -> None:
    start=CHAT.index("const sendPrompt = useCallback")
    fs=CHAT.index("} finally {",start)
    fe=CHAT.index("}, [account, agentMode",fs)
    block=CHAT[fs:fe]
    assert "setResponseFinalized(false)" not in block
    assert "responseFinalizedRef.current = false" not in block



def test_p0_and_current_provider_regressions_remain_present() -> None:
    creation = RESEARCH.index("user_message = AIWorkspaceMessage(")
    flush = RESEARCH.index("db.flush()", creation)
    commit = RESEARCH.index("db.commit()", flush)
    refresh = RESEARCH.index("db.refresh(user_message)", commit)
    provider = RESEARCH.index(
        "execution, model, provider = execute_safe_text_analysis(",
        refresh,
    )

    assert creation < flush < commit < refresh < provider

    assert '"agentrouter-adapter"' in ROUTER
    assert '"bluesminds-adapter"' in ROUTER

    assert "gpt-5.6-sol" in ROUTER
    assert "claude-opus-4-8" in ROUTER
    assert "claude-opus-5" in ROUTER

    # Retired BM text fallback must not return to the curated text matrix.
    assert "nvidia/llama-3.3-nemotron-super-49b-v1" not in ROUTER
