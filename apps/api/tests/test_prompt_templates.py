from __future__ import annotations


def test_prompt_templates_persist_and_protect_builtins(client, auth_headers):
    listed = client.get("/api/v1/workspaces/ak-world/prompt-templates", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    builtins = listed.json()
    assert len(builtins) == 6
    assert all(item["is_builtin"] is True for item in builtins)

    created = client.post(
        "/api/v1/workspaces/ak-world/prompt-templates",
        headers=auth_headers,
        json={
            "template_key": "custom-client-brief",
            "title": "Client Brief",
            "description": "Prepare an internal client brief from verified notes.",
            "category": "Text",
            "industry": "Service",
            "difficulty": "Beginner",
            "variables": ["client_name", "notes"],
            "prompt": "Prepare a brief for {{client_name}} using only {{notes}}.",
            "access_tier": "Plan 1+",
            "metadata": {"source": "test"},
        },
    )
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["is_builtin"] is False

    updated = client.patch(
        f"/api/v1/workspaces/ak-world/prompt-templates/{item['id']}",
        headers=auth_headers,
        json={"title": "Client Brief Updated"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "Client Brief Updated"

    blocked = client.delete(
        f"/api/v1/workspaces/ak-world/prompt-templates/{builtins[0]['id']}",
        headers=auth_headers,
    )
    assert blocked.status_code == 409

    deleted = client.delete(
        f"/api/v1/workspaces/ak-world/prompt-templates/{item['id']}",
        headers=auth_headers,
    )
    assert deleted.status_code == 204

    relisted = client.get("/api/v1/workspaces/ak-world/prompt-templates", headers=auth_headers)
    assert relisted.status_code == 200
    assert all(record["id"] != item["id"] for record in relisted.json())
