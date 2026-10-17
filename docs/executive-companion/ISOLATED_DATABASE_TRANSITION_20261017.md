# Isolated companion database transition — 17 October 2026

Verified owner VPS evidence:
- Source ed0db86d5e2bf31fd22f11060f4a1c1fd12be82a candidate built; offline runtime PASS.
- Existing candidate/live API database target is SHARED. No live migration or route switch occurred.
- Enforced PostgreSQL read-only metadata plan: 38 MiB database, 42858 MiB free disk, 110 schema tables, exactly one active Windows+Android paired owner/workspace scope.
- Existing runtime unchanged; Android protected signing identity present (not accessed/signed).

Next deployment script creates a fresh internal Docker network, named volume and PostgreSQL instance from the existing pinned PostgreSQL image. It migrates only that new database and copies the selected workspace plus required foreign-key dependencies under a source REPEATABLE READ READ ONLY transaction. A fresh destination database/role and private random fence are required before destination tables can be cleared. Other workspace dependencies are refused, not pulled implicitly. Existing role-permission associations are retained; cyclic references are checked before commit. Source pairing/device profiles/credential hashes/grants are preserved. Copied queued jobs and device commands are cancelled only in the new staging snapshot to prevent replay.

Source data never leaves the existing owner VPS. No database contents, actual tenant/owner IDs, passwords, private keys or signing material are saved to GitHub; the private project repository holds implementation and synthetic test fixtures only.

Disposable PostgreSQL integration tests verify isolation, actual source write rejection, preservation of pairing/permissions/source queues, cross-workspace refusal, wrong-fence refusal and atomic rollback on missing foreign-key dependencies. CI 39015920748 succeeded before the subsequent conservative RAM preflight addition; the final script commit must have its own guard CI success and checksums recorded before owner execution.

This phase does not start the new API or companion worker, copy Company Brain binary objects, change shared/isolated HTTPS routing, activate providers/specialists or sign/install APKs. Original containers remain running. New database is not publicly exposed. New resources and private logs are retained on failure; do not rerun/overwrite them blindly. Preparation requires 2 GiB MemAvailable and conservative free disk; services are memory/CPU bounded.

Following verified database copy: isolate/copy selected Company Brain objects, configure independent Redis, verify matching API/companion worker, then validate and switch only isolated :8443 proxy with rollback. Existing production Caddy/Astra/CINEON remain unchanged. Existing-key Android signing and remaining implementation must precede a single consolidated owner physical test. No final download/retest is requested here.
