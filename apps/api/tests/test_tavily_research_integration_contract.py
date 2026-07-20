from pathlib import Path


def test_tavily_research_privacy_and_provider_contract():
    source = Path("app/services/research_intelligence.py").read_text(encoding="utf-8")

    required = [
        '"provider": "tavily"',
        '"company_brain_shared_with_web_search": False',
        '"research_phase": "governed_synthesis"',
        '"external_actions": False',
        'execute_tavily_search(',
    ]
    for marker in required:
        assert marker in source


def test_openai_builtin_web_search_remains_fallback_only():
    source = Path("app/services/research_intelligence.py").read_text(encoding="utf-8")
    assert "if settings.tavily_search_enabled:" in source
    assert "elif settings.openai_web_search_enabled:" in source
