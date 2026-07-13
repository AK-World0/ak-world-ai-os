# Phase 3 — Backend Sprint 9

## Revenue OS Persistence

This sprint replaces the mock Revenue Intelligence, Lead Generation and CRM & Sales workspaces with a tenant-scoped, auditable data foundation.

### Implemented domains

- Company/accounts registry with exact duplicate control.
- Contacts and decision-maker records with email/identity duplicate control.
- Revenue intelligence signals with score, confidence, evidence and status.
- Lead discovery, research, enrichment, qualification, human review and CRM conversion.
- Evidence-backed qualification fields and duplicate fingerprints.
- CRM opportunity pipeline with value, probability, service scope and stage transitions.
- Internal activity timeline.
- Follow-up records.
- Meeting and preparation records.
- Proposal lifecycle with approval-gated commercial commitment.
- AI-to-human sales handoffs using the shared governed handoff primitive.
- Revenue metrics in the Command Center.

### Pipeline rules

```text
Revenue signal
→ Account + lead conversion
→ Research
→ Enrichment
→ Qualification
→ Human review
→ CRM opportunity
→ Contacted
→ Meeting
→ Proposal
→ Negotiation
→ Won / Lost
```

Only `qualified` or `human_review` leads may be promoted to the CRM pipeline.

### Duplicate control

- Account duplicate key: normalized domain when available, otherwise normalized company name + country.
- Contact duplicate key: normalized email when available, otherwise name + account.
- Lead duplicate fingerprint: SHA-256 of normalized company/domain/market identity.
- Exact duplicates return HTTP 409 before downstream records are created.

### Proposal governance

```text
Draft
→ Review request
→ Approval Center decision
→ Approved
→ Sent state
→ Accepted / Rejected / Expired
```

`approved`, `sent` and `accepted` states cannot bypass an approved human governance request. The current sprint only changes internal state; it does not transmit a proposal.

### New permissions

```text
revenue.view
revenue.manage
```

### External-action boundary

This sprint does not:

- send email;
- send WhatsApp messages;
- make calls;
- create external calendar events;
- push to an external CRM;
- send proposals or signatures;
- charge payments;
- scrape or crawl the web.

All such integrations remain separate future connector and approval work.
