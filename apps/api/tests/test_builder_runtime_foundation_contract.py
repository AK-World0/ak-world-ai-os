from types import SimpleNamespace

from app.services.builder_runtime import (
    BUILDER_GENERATION_MODE,
    _normalized_blueprint,
    builder_artifact_object_key,
    builder_module_key,
)


def test_builder_kind_and_private_artifact_key_contract() -> None:
    assert builder_module_key("website") == "website_builder"
    assert builder_module_key("software") == "software_builder"
    assert BUILDER_GENERATION_MODE == "blueprint_v1"

    key = builder_artifact_object_key(
        tenant_id="tenant-1",
        builder_kind="website",
        project_id="project-1",
        revision_id="revision-1",
        artifact_id="artifact-1",
        filename="blueprint.json",
    )
    assert key.startswith("builder-artifacts/tenants/tenant-1/website/")
    assert key.endswith("/blueprint.json")
    assert ".." not in key


def test_blueprint_normalization_keeps_execution_boundaries_closed() -> None:
    project = SimpleNamespace(
        id="project-1",
        project_key="controlled-site",
        title="Controlled Website",
        brief="Create a governed business website blueprint.",
        builder_kind="website",
        target_platform="web",
        framework="auto",
        data_classification="internal",
    )
    blueprint = _normalized_blueprint(
        project,
        """{
          "specification": {"goal": "business website"},
          "architecture": {"frontend": "Next.js"},
          "file_manifest": [{"path": "app/page.tsx", "purpose": "homepage"}],
          "qa_checklist": ["human review"]
        }""",
    )

    boundary = blueprint["capability_boundary"]
    assert boundary == {
        "source_code_generated": False,
        "repository_write": False,
        "commands_executed": False,
        "preview_runtime_started": False,
        "deployment_performed": False,
        "external_actions": False,
    }
    assert blueprint["file_manifest"][0]["generated"] is False
    assert blueprint["file_manifest"][0]["executable"] is False
