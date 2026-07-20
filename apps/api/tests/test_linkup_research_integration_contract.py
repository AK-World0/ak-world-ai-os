from pathlib import Path


def test_linkup_is_primary_live_retrieval_path():
    source = Path("app/services/research_intelligence.py").read_text(encoding="utf-8")
    linkup = source.index("if settings.linkup_search_enabled:")
    tavily = source.index("elif settings.tavily_search_enabled:")
    openai = source.index("elif settings.openai_web_search_enabled:")
    assert linkup < tavily < openai


def test_linkup_privacy_and_cost_metadata_contract():
    source = Path("app/services/research_intelligence.py").read_text(encoding="utf-8")
    for marker in (
        '"web_search_provider_key": "linkup"',
        '"company_brain_shared_with_web_search": False',
        '"external_actions": False',
        '"web_search_cost_microusd"',
        '"research_phase": "governed_synthesis"',
    ):
        assert marker in source
