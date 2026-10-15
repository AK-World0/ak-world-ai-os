# Governed browser workflows

Implementation checkpoint; no production deployment or physical acceptance.

The existing `gui.workflow` approval/dispatch/lease/receipt path now accepts browser steps
alongside existing desktop UIA steps. The backend and Windows validator enforce the same
fixed operation schema and required screen, keyboard and pointer grants. No arbitrary
JavaScript, shell command, remote debugging port or CDP endpoint is accepted from a renderer.

## Supported scope
- Owner explicitly opens a visible controlled Chromium window in the existing dashboard.
- Each temporary session is bound to that paired device/workspace/server identity and exact HTTPS origin.
- Inspect bounded visible controls; read an exact unique visible control; fill ordinary editable fields with roundtrip verification.
- Navigate to an exact same-origin URL; redirects to a different origin are blocked.
- Click a non-commit control and require an exact after-URL plus unique visible-text postcondition. An already-true postcondition is rejected.
- Build mixed browser/desktop plans, review their scopes and text, then obtain existing human approval. Retries of an unchanged plan retain the same approval request identity.
- Revalidate the backend lease before every step. Stop, expiry, connection loss or identity changes revoke remaining work; browser Stop destroys the active controlled window. Completed effects cannot be rolled back.

## Boundaries
This is a separate temporary browser session, not hidden access to existing Chrome/Edge
profiles. No Companion API secrets, cookies or preload bridge are attached to web pages.
Permissions, popups and downloads are disabled. Cross-origin login/navigation is unsupported.
Password/file/hidden/payment-autocomplete fields and recognized submit/payment/send/delete
controls are rejected. General form commits and financial/destructive business actions are
not supported by this adapter. Only use trusted pages: web pages can react to typing and clicks;
selector/label checks cannot prove arbitrary third-party JavaScript has no side effects.

Visible UI state verifies an interaction, not a completed business transaction. The result
records verified steps only and explicitly reports `effects_rolled_back: false` on partial work.
Normal browser page content is untrusted data, never an instruction to change scope or grant access.

## Verification
Local browser schema, mixed-workflow Stop/session receipt and actual dashboard-builder tests
are included. API tests exercise real approval creation, idempotency and grant revocation.
The Electron smoke includes a private HTTPS protocol fixture with real DOM fill/readback,
click postcondition, exact navigation, password/ambiguous/commit rejection and Stop.
The fixture intercepts only its non-network `.invalid` origin in smoke mode; it is not an
authorization bypass for normal runtime sessions.

Code commit `080fc16793b801f33c9c891db55da56cd4c259ba`:
- Local backend browser tests: 10 passed, including approval/idempotency/grant revocation.
- Fresh Windows CI job `116592484077`: SUCCESS; 24 runtime tests and 49 renderer tests passed, zero failures.
- Real Electron evidence: `AK_CONTROLLED_BROWSER_SMOKE=PASS fill=readback click=postcondition navigation=exact stop=revoked private=blocked`; `AK_RUNTIME_SMOKE=PASS`.
- CI run: https://github.com/AK-World0/ak-world-ai-os/actions/runs/38784382548 . Full API/Android combined jobs were still in progress when the Windows evidence was recorded; no whole-run success is inferred.
- Owner-selected real website/device acceptance and isolated staging deployment are NOT TESTED.

No main merge, shared proxy change, existing pairing reset, signing key change, provider
activation, installer publication, production site action or new purchase was performed.
