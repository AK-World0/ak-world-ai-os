# Phase 3 — Backend Sprint 6: Provider-Neutral AI Gateway

## Delivered

- Global provider registry with adapter type, status and external-execution boundary.
- Global AI model catalog with capability class, context/output limits and estimated input/output pricing.
- Tenant-scoped route policy for `text.safe_analysis`.
- Provider-neutral model router and adapter registry.
- Governed AI execution gateway with per-request input, output and cost ceilings.
- Tenant-scoped execution history, SHA-256 input hash and short input preview instead of full prompt persistence.
- Token estimation and micro-USD cost metering.
- One immutable usage-ledger record per completed execution.
- AI execution audit events.
- Live AI Workspace connection to gateway status, route, execution, history and 30-day usage APIs.
- Deterministic internal safe-text adapter for architecture validation.

## Enabled task

```text
text.safe_analysis
```

The enabled adapter can summarize supplied text, extract key points and flag attention/governance terms. It does not use the web, Company Brain, files, tools, browser automation, messages, publishing, payments or any other business action.

## Provider state

- `ak-internal-mock`: active, internal, no network call.
- OpenAI adapter: registered but disabled.
- Anthropic adapter: registered but disabled.
- Google AI adapter: registered but disabled.

No API key is accepted or stored by this sprint. Real provider adapters require a later approved implementation with secret vaulting, network controls, provider-specific usage reconciliation, timeouts, fallbacks and staging evaluation.

## API surface

```text
GET  /api/v1/workspaces/{workspace}/ai/status
GET  /api/v1/workspaces/{workspace}/ai/providers
GET  /api/v1/workspaces/{workspace}/ai/models
GET  /api/v1/workspaces/{workspace}/ai/routes
POST /api/v1/workspaces/{workspace}/ai/execute
GET  /api/v1/workspaces/{workspace}/ai/executions
GET  /api/v1/workspaces/{workspace}/ai/executions/{execution_id}
GET  /api/v1/workspaces/{workspace}/ai/usage
```

## Safety rules

1. Only allowlisted task types can execute.
2. Only active models and active adapters can be routed.
3. External providers are explicitly rejected in this sprint.
4. No tools or external actions are available to the adapter.
5. Input and output limits are enforced before execution.
6. Estimated maximum and actual metered cost must remain below route policy ceilings.
7. Idempotency is tenant-scoped.
8. Every completed execution creates usage and audit evidence.
9. Full input text is not stored in the execution record; only a hash and short preview are retained.
