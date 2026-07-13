# Phase 3 — Backend Integration Sprint 3

## Scope completed

This sprint turns three previously mock frontend modules into real Tenant 001 data-backed workspaces.

### 1. AI Employee Registry

Persistent `ai_employees` records now include:

- Tenant-scoped agent key and identity
- Name, role and department
- Working / review / idle / paused status
- Current work
- Skills
- Completed-task count and success rate
- Monthly tracked cost
- Autonomy level 1–4
- Permission-code metadata
- Company Brain access metadata
- KPI metadata
- Active/inactive state

The API supports list, create and update operations. Every mutation produces an audit event. Creating or changing a registry record does **not** start a model or execute an external action.

### 2. Projects & Tasks Persistence

New persistent models:

- `projects`
- `work_tasks`

Projects include status, priority, progress, owner, due date and metadata. Tasks include project relationship, status, priority, progress, human/AI assignment, labels, dependencies and metadata.

The API supports:

- List/create/update projects
- List/filter/create/update tasks
- Tenant validation for project/task relationships
- Automatic 100% progress when a task reaches `done`
- Audit events for project and task mutations

### 3. Company Brain Source Metadata

New `knowledge_sources` records support:

- Source name/type/domain
- Health and ingestion status
- Access scope
- Sensitivity classification
- Source URI/external identifier/checksum
- Metadata and last-sync time

Governed actions:

```text
sync
mark_review_due
archive
restore
```

This is a metadata and governance foundation only. File upload, parsing, object storage, embeddings, semantic retrieval and citations remain intentionally disabled.

## New permission codes

```text
agents.view
agents.manage
projects.view
projects.manage
brain.view
brain.manage
```

All tenant endpoints resolve membership and permissions on every request.

## New API surface

```text
GET   /api/v1/workspaces/{workspace}/agents
POST  /api/v1/workspaces/{workspace}/agents
PATCH /api/v1/workspaces/{workspace}/agents/{agent_id}

GET   /api/v1/workspaces/{workspace}/projects
POST  /api/v1/workspaces/{workspace}/projects
PATCH /api/v1/workspaces/{workspace}/projects/{project_id}

GET   /api/v1/workspaces/{workspace}/tasks
POST  /api/v1/workspaces/{workspace}/tasks
PATCH /api/v1/workspaces/{workspace}/tasks/{task_id}

GET   /api/v1/workspaces/{workspace}/brain/sources
POST  /api/v1/workspaces/{workspace}/brain/sources
PATCH /api/v1/workspaces/{workspace}/brain/sources/{source_id}
POST  /api/v1/workspaces/{workspace}/brain/sources/{source_id}/action
```

## Frontend integration

The following modules now use the live same-origin BFF/API path:

- Module 04 — AI Employees
- Module 07 — Company Brain
- Module 19 — Projects & Tasks
- Module 01 — Command Center (new active-agent, open-task and Brain-source metrics)

## Important boundaries

- No AI model is running.
- No agent tool call or external action is executed.
- No file content is uploaded or indexed.
- No vector database or embedding model is connected.
- No Redis worker or schedule engine is connected.
- Cost values are registry/accounting metadata, not provider invoices.
