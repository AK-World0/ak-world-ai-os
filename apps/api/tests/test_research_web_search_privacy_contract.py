from __future__ import annotations

from pathlib import Path


def test_mixed_research_keeps_private_evidence_out_of_web_search_phase():
    source = Path("app/services/research_intelligence.py").read_text(encoding="utf-8")
    assert 'research_phase": "public_web_search"' in source
    assert '"company_brain_shared_with_web_search": False' in source
    assert 'tool_config={"type": "web_search"}' in source
    assert 'RESEARCH QUESTION:' in source
    assert 'GOVERNED SOURCE PACKET:' in source
    web_call = source.index('tool_config={"type": "web_search"}')
    packet = source.index('GOVERNED SOURCE PACKET:')
    assert web_call < packet
