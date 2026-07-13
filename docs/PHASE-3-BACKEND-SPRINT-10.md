# Phase 3 — Backend Sprint 10

## Customer Experience and Unified Inbox persistence

Sprint 10 converts Modules 11 and 12 from frontend-only workspaces into tenant-scoped, permissioned operating records. It deliberately stops before any real Gmail, WhatsApp, social, voice or external ticketing connection.

## Persistent domains

### Customer identities

- Workspace-scoped customer identity and customer health.
- Optional link to a Revenue OS account.
- Email/phone/name normalization and duplicate control.
- Intent, sentiment, commercial importance and assignment context.
- Durable customer activity/history timeline.

### Communication channels

- Provider/channel registry for email, WhatsApp, web chat, social and future adapters.
- Connection state, inbound/outbound capability and health metadata.
- Outbound activation is blocked until a future approved connector sprint.

### Conversations and messages

- Unified conversation records across channels.
- Intent, sentiment, priority, SLA, AI/human routing and unread state.
- Persistent inbound and internal outbound-draft message history.
- `external_action` must remain false; this sprint never transmits a message.

### Support cases

- P1–P4 priority, SLA target, status, ownership and resolution metadata.
- Customer and optional conversation linkage.
- SLA health calculated server-side.

### Governed AI reply drafts

- Persistent reply drafts with model/provider metadata placeholders.
- P1/P2 or otherwise high-risk drafts enter the Approval Center and remain held.
- Approval review changes internal draft state only; it does not deliver content.

### Escalations

- Persistent escalation lifecycle with priority, reason, destination, due time and notes.
- External notification/call trigger remains false.
- Full customer activity and platform audit trail.

## API surface

All routes are under:

```text
/api/v1/workspaces/{workspace}/customer-experience
```

Implemented route groups:

```text
GET               /overview
GET/POST          /customers
PATCH             /customers/{customer_id}
GET               /customers/{customer_id}/history

GET/POST          /channels
PATCH             /channels/{channel_id}

GET/POST          /conversations
PATCH             /conversations/{conversation_id}
GET/POST          /conversations/{conversation_id}/messages

GET/POST          /cases
PATCH             /cases/{case_id}

GET/POST          /reply-drafts
POST              /reply-drafts/{draft_id}/review

GET/POST          /escalations
POST              /escalations/{escalation_id}/transition
```

## Permissions

```text
cx.view
cx.manage
inbox.view
inbox.manage
```

Owner/admin retain full access. Manager/member receive governed view/manage access. Viewer remains read-only.

## Frontend integration

### Module 11 — Customer Experience

- Live overview KPIs.
- Persistent support case queue.
- Customer 360 and timeline.
- Internal escalation creation and lifecycle transitions.
- Explicit notice that no external call/message/action is triggered.

### Module 12 — Unified Inbox

- Live customer/channel/conversation/message data.
- Human assignment and internal resolution state.
- Internal outbound-draft record creation.
- Governed AI reply-draft preparation/review.
- Channel status and explicit outbound-disabled boundary.

## Command Center

The live Command Center now includes:

- Open customer conversations.
- Unread customer messages.
- Critical support cases.
- Open customer escalations.

## Safety boundary

Sprint 10 does **not**:

- Send email or WhatsApp messages.
- Publish social messages.
- Place calls or SMS.
- Connect provider credentials.
- Receive webhooks from external providers.
- Run an external AI model.
- Update an external CRM or ticketing system.

All message, channel and escalation actions are internal governed state only.
