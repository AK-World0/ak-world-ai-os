# Owner-requested specialist activation

Owner VPS output confirms annual runtime df885a1 is active, all five scoped specialists
are disabled, AI_AGENT_PROVIDER_EXECUTION_ENABLED is false, external providers are on,
and the existing enabled operational-review route points to an active BluesMinds adapter.
Google/OpenAI credentials are present; existence is not live execution evidence.
No provider is switched or purchased by this source change.

The provider owner gate previously required a recurring schedule even for a confirmed
companion plan. A companion plan now reuses its existing per-run owner/device/membership/
permission/session-expiry/Stop authorization independently of recurring schedule state.
The job must match the exact tenant, specialist owner and operational-review handler.
Legacy scheduled reviews retain their prior active-agent plus enabled-schedule gate.
This avoids enabling background schedules solely to support explicit owner requests.
The global provider flag, routing, quality and spend governor remain mandatory.

Targeted regression covers a schedule-disabled explicit owner plan, missing/mismatched
jobs, Stop, inactive agent and expired lease. Provider tests use intercepted gateways;
no live provider/agent activation or paid call is performed by source tests.

Next isolated activation must preflight actual configured adapters/routes and positive
existing spend limits, qualify the existing route with a bounded non-sensitive call,
preserve disabled recurring schedules and quarantine/history fences, and explicitly
activate only the five known tenant specialists. Scope changes must be audited and backed
up for rollback. Main, source DB, Astra, CINEON, pairing and signing remain unchanged.
Full CI, owner VPS execution and physical acceptance remain separate gates.
