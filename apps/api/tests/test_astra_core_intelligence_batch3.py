from __future__ import annotations

from types import SimpleNamespace

from app.services.astra_project_memory import (
    PROJECT_MEMORY_METADATA_KEY,
    adaptive_quality_mode,
    free_project_decision,
    project_context_text,
    research_source_instruction,
    semantic_task_type,
    update_project_memory,
)


def _conversation(metadata: dict | None = None):
    return SimpleNamespace(conversation_metadata=metadata or {})


def _project(metadata: dict | None = None):
    return SimpleNamespace(
        id="project-1",
        name="Astra Launch",
        description="Finalize the customer-facing Astra AI workspace.",
        status="active",
        project_metadata=metadata or {},
    )


def test_semantic_task_mapping_uses_governed_gateway_policies() -> None:
    assert semantic_task_type(capability="chat", use_company_brain=False) == "text.safe_analysis"
    assert semantic_task_type(capability="research", use_company_brain=False) == "text.deep_research"
    assert semantic_task_type(capability="software_builder", use_company_brain=False) == "text.builder_blueprint"
    assert semantic_task_type(capability="website_builder", use_company_brain=False) == "text.builder_blueprint"
    assert semantic_task_type(capability="company_ops", use_company_brain=False) == "text.company_operating_plan"
    assert semantic_task_type(capability="research", use_company_brain=True) == "text.company_brain_analysis"


def test_adaptive_quality_mode_reserves_max_for_paid_serious_work() -> None:
    assert adaptive_quality_mode(capability="software_builder", free_plan=False, input_text="Build this") == "max"
    assert adaptive_quality_mode(capability="research", free_plan=False, input_text="Compare evidence") == "max"
    assert adaptive_quality_mode(capability="chat", free_plan=True, input_text="Hi") == "balanced"
    assert adaptive_quality_mode(capability="chat", free_plan=False, input_text="Hi") == "fast"


def test_project_memory_context_is_bounded_and_separate() -> None:
    project = _project({
        PROJECT_MEMORY_METADATA_KEY: {
            "version": 1,
            "summary_blocks": [f"Decision {index}: keep context bounded." for index in range(20)],
            "free_heavy_milestone_completed": False,
        }
    })
    text = project_context_text(project, max_chars=700)
    assert "PROJECT: Astra Launch" in text
    assert len(text) <= 700
    assert "Decision 19" in text


def test_free_project_milestone_persists_across_new_project_chat() -> None:
    project = _project()
    first_chat = _conversation()

    first = free_project_decision(
        conversation=first_chat,
        project=project,
        free_plan=True,
        heavy_request=True,
    )
    assert first.milestone is True
    assert first.persisted is True

    update_project_memory(
        conversation=first_chat,
        project=project,
        user_text="My project is a complete customer-facing AI workspace with durable project continuity.",
        assistant_text="Delivered a coherent first-stage architecture and implementation milestone.",
        quality_passed=True,
        correction=False,
        milestone_completed=True,
        language="en",
    )

    second_chat = _conversation()
    second = free_project_decision(
        conversation=second_chat,
        project=project,
        free_plan=True,
        heavy_request=False,
    )
    assert second.gated is True

    unrelated = free_project_decision(
        conversation=_conversation(),
        project=None,
        free_plan=True,
        heavy_request=False,
    )
    assert unrelated.stage == "normal"


def test_project_memory_does_not_persist_secret_bearing_turn_text() -> None:
    project = _project()
    conversation = _conversation()

    update_project_memory(
        conversation=conversation,
        project=project,
        user_text="My project API key is sk-1234567890abcdefghijklmnop and remember it for deployment.",
        assistant_text="I will use that API key for the project.",
        quality_passed=True,
        correction=False,
        milestone_completed=False,
        language="en",
    )

    memory = project.project_metadata[PROJECT_MEMORY_METADATA_KEY]
    rendered = str(memory)
    assert "sk-1234567890" not in rendered
    assert memory["summary_blocks"] == []


def test_research_citation_instruction_never_invents_sources() -> None:
    empty = research_source_instruction(source_count=0)
    sourced = research_source_instruction(source_count=3)
    assert "Do not invent citations" in empty
    assert "[1]" in sourced and "[2]" in sourced
    assert "Never fabricate" in sourced


def test_conversation_creation_can_bind_real_tenant_project(client, auth_headers) -> None:
    project_response = client.post(
        "/api/v1/workspaces/ak-world/projects",
        headers=auth_headers,
        json={
            "project_key": "astra-batch3-project",
            "name": "Astra Batch 3 Project",
            "description": "Persistent Project Memory contract test.",
            "status": "active",
            "priority": "P2",
            "progress": 25,
            "owner_type": "human",
            "metadata": {"surface": "astra-ai"},
        },
    )
    assert project_response.status_code == 201, project_response.text
    project = project_response.json()

    conversation_response = client.post(
        "/api/v1/workspaces/ak-world/intelligence/workspace/conversations",
        headers=auth_headers,
        json={
            "title": "Project-bound Astra chat",
            "mode": "chat",
            "project_id": project["id"],
            "metadata": {"surface": "astra-ai"},
        },
    )
    assert conversation_response.status_code == 201, conversation_response.text
    conversation = conversation_response.json()
    assert conversation["metadata"]["astra_project_id"] == project["id"]
    assert conversation["metadata"]["astra_project_name"] == project["name"]
    assert conversation["metadata"]["astra_project_memory_version"] == 1


def test_conversation_rejects_unknown_project_binding(client, auth_headers) -> None:
    response = client.post(
        "/api/v1/workspaces/ak-world/intelligence/workspace/conversations",
        headers=auth_headers,
        json={
            "title": "Invalid project binding",
            "mode": "chat",
            "project_id": "00000000-0000-0000-0000-000000000000",
            "metadata": {"surface": "astra-ai"},
        },
    )
    assert response.status_code == 404
