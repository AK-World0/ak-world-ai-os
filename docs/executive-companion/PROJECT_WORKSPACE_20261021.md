# Governed website workspace implementation

Owner requested completion of code-edit/test/fix before another physical round. This extension uses the existing owner dashboard, pairing identity, qualified internal provider route, spend governor and Emergency Stop. It does not change production, create credentials or use arbitrary shell execution.

## Implemented scope, under CI verification

- Owner selects a small static HTML/CSS/JavaScript folder through a native picker. Dot/config files, symlinks, binary/oversized source and traversal/device paths are refused. Source review and explicit provider-sharing consent precede any provider call.
- Authenticated owner/device permissions are checked against current file-read, browser-control and file-write grants. Only the dashboard can invoke project IPC. Each async operation is bound to owner identity and a revocable execution ticket.
- The existing qualified external route generates a strictly validated complete-file proposal and 1–6 exact DOM text postconditions. Mock output is refused. A real proposal-only JobRun records provider execution; it explicitly does not claim files changed or tests ran.
- Provider calls reserve spend through the existing governor, with a conservative ceiling of $0.25 per call and existing tenant/agent budgets. Two optional repair calls must reference the original owner-scoped proposal, keep the exact tests and approved paths, and cannot expand scope. Reservations for this new handler participate in existing global spend accounting.
- Edits apply to an in-memory copy. Real sandboxed Chromium runs the website and fixed DOM read assertions. No Node/native bridge, host shell, package install, external HTTP, dialogs, downloads, navigation, remote frames or permissions are available. A private loopback server serves only the selected source map. Test deadlines and Stop destroy the test window.
- Repair attempts use observed failed postconditions. Original files are preserved. Passing means only the listed DOM assertions passed, not all website behavior or arbitrary project tests.
- Owner reviews the resulting source and explicitly exports into a fresh subfolder. Existing files are never overwritten or published. Local audit receipts contain source/result hashes, actual rounds, test results and original_changed=false.

This supports bounded static website editing and repair. Python/Node package execution, arbitrary repositories, operating-system shell commands and autonomous production edits are not supported and must not be presented as general-purpose coding autonomy.

## Evidence

Previous source d8d4efad7e4cab85f0bd3a2514eaaf9540d43e82 combined run 39576066807 succeeded: 705 API tests, Android unit/debug/release compile, Windows real avatar/voice/browser smoke, shared Android 3D/phonetic smoke, relay and real phonetic analyzer.

This new batch has local source/proposal contract tests and copy/repair scope tests. Its complete backend authorization/governor integration, TypeScript build and real sandbox browser smoke must pass in CI before packaging or rollout. No live-provider claim is made for the new project proposal endpoint before isolated deployment qualification.

Android 0.4.4 code 9 still needs existing-key signing. Final consolidated delivery and the single combined Windows/paired-Android physical round remain separate gates. Main, original runtime, shared proxy, live Astra/CINEON, pairing and protected signing identity remain unchanged by this source batch.
