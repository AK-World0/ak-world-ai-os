# Phase 3 — Backend Foundation Sprint 4

## Scope

Departments, human workforce, human/AI organization structure and governed task handoffs are now persistent tenant-scoped backend domains.

## Added domains

- Department command centers with goals, focus, manager, performance, budget and autonomy limits.
- Human employee registry with department, availability, workload, skills and optional membership link.
- AI employee optional `department_id` link while preserving the existing human-readable department label.
- Persistent organization relations for department membership, reporting and collaboration.
- Governed work handoffs linking AI, humans, departments and optional work tasks.
- Handoff lifecycle: pending, accepted, in progress, completed, rejected, cancelled and reopen.
- Audit events for all workforce mutations.
- Command Center metrics for active departments, available humans and open handoffs.

## Safety boundaries

- A handoff record does not send WhatsApp/email or trigger a call.
- Registering a human does not create a login automatically.
- Registering or assigning an AI employee does not start a model or worker.
- Cross-tenant department, human, agent and task references are rejected.
- Role permissions control view/manage operations.

## Frontend integration

Module 05 Departments and Module 21 Human Workforce now load live backend data, create persistent records and operate governed handoff transitions.
