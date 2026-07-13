# Frontend → Backend Contract Map (Draft v0.1)

This document defines service boundaries for the next phase. It is a planning contract, not an implemented API specification.

## Global rules

Every authenticated request should resolve these concerns before business logic:

1. authenticated user
2. active tenant/workspace
3. role and permission scope
4. plan entitlement
5. usage/cost limit where applicable
6. audit context for important actions

Recommended response envelope:

```ts
type ApiResult<T> =
  | { ok: true; data: T; requestId: string }
  | { ok: false; error: { code: string; message: string; details?: unknown }; requestId: string };
```

## Shared cross-module domains

### Identity & tenancy
- session
- users
- roles
- workspaces/tenants
- workspace switcher
- invitations

### Governance
- permissions
- approval policies
- approval requests
- audit events
- secrets references
- usage limits

### Autonomous runtime
- jobs
- schedules
- retries
- workflow runs
- agent runs
- evidence/artifacts

### Notifications
- in-app notifications
- escalation events
- future WhatsApp/email/call routing

## Module boundaries

| Module | Primary backend domain |
|---|---|
| 01 Command Center | Aggregated workspace health/read model |
| 02 AI CEO | Executive briefs, goals, recommendations, decisions |
| 03 AI Workspace | Conversations, model router, tools, research sessions |
| 04 AI Employees | Agent registry, capabilities, permissions, cost, performance |
| 05 Departments | Department membership, goals, queues, KPIs |
| 06 Workflow Builder | Workflow definitions, versions, runs, approvals, retries |
| 07 Company Brain | Knowledge sources, documents, memory, retrieval permissions |
| 08 Revenue Intelligence | Research signals, ICPs, opportunities, recommendations |
| 09 Lead Generation | Leads, research evidence, enrichment, qualification, dedupe |
| 10 CRM & Sales | Accounts, contacts, opportunities, activities, proposals |
| 11 Customer Experience | Customer identity, cases, intent, SLA, handoffs |
| 12 Unified Inbox | Conversations, messages, channels, assignments |
| 13 Marketing | Strategies, campaigns, experiments, performance |
| 14 Social Media | Content calendar, approvals, publishing jobs, analytics |
| 15 Creative Studio | Briefs, creative jobs, assets, versions, QA |
| 16 Video Studio | Scripts, storyboards, scenes, media jobs, versions |
| 17 Website Builder | Projects, requirements, files, previews, QA, deployments |
| 18 Software Builder | Product specs, engineering tasks, code artifacts, builds, releases |
| 19 Projects & Tasks | Projects, tasks, dependencies, assignees, workload |
| 20 Calendar & Meetings | Events, briefs, attendees, notes, follow-ups |
| 21 Human Workforce | Employees, roles, availability, assignments, handoffs |
| 22 Finance & Health | Revenue, expenses, invoices, subscriptions, cost, profitability |
| 23 Integrations | Connectors, OAuth states, scopes, webhooks, sync health |
| 24 Security/Usage/Billing | RBAC, autonomy, audit, metering, entitlements, invoices |

## First backend slice recommendation

Do not connect all 24 modules at once. Build the foundation in this order:

1. Auth + Tenant 001 workspace context
2. PostgreSQL schema and migration baseline
3. Users, roles and workspace membership
4. Permission/approval primitives
5. Audit event model
6. Task/job model
7. Read-only Command Center API using seeded database data
8. AI Employee registry API
9. Projects & Tasks API
10. Company Brain source metadata foundation

This sequence proves the shared platform primitives before expensive AI and external integrations are added.
