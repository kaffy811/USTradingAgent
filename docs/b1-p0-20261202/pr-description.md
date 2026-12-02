Alpaca inferred ordinary-stock identity from issuer display names, rejecting valid names such as Apple Inc. and Northern Trust. Reuse the existing Massive structured type CS metadata, match exact ticker/exchange/CIK with Alpaca and SEC, and isolate legacy identity caches, queued jobs and report reuse. Prices, bars and news remain on Alpaca; the frozen report Schema and SSE event payloads remain compatible.

Implement the user's confirmed product decisions: every authenticated request checks current database account status, including warm-cache and open-circuit cases; established SSE rechecks within 10 seconds, bounds dependency/send waits, and stops/closes within 30 seconds of disablement. Revocation closes only the connection and never fails a shared research job. Administrators can use normal one-time email verification with an existing verified login binding; conflicts, disabled accounts and shared admission rules remain enforced. Security scope stays active CS only.

Complete the B1 REST/authentication/ownership/SSE compatibility supplement and record the product decisions explicitly as supplements, not original PRD text. Add the Massive credential, reference-call/cache/cost and failure handoff. Explicit licensed live requests missing the reference key or actual daily allowance fail with the existing identity error, without a Demo or market-provider fallback. No paid services were purchased and no live supplier calls were made.

Validation:

- Local backend: 461 passed, 17 real PostgreSQL/Redis checks skipped, zero failures/errors/xfail; 478 collected, including 85 added against main.
- Schema: 54 checks passed; frozen section 5 and both schema copies unchanged. Configuration diagnostics: 11 passed.
- Added 26 decision cases cover cached old tokens, all protected paths, refresh/reconnect/replay, circuit failure, verified admin fallback, wrong/replayed OTP, collisions, cap enforcement, stream batches/idle/terminal/failures/stalled send, and shared-task survival.
- Frontend, STATUS.md, ORM/migrations and production deployment remain unchanged. SSE events/IDs/replay/terminal shapes and authentication error families remain compatible.

Base: original main 40bc36d. Its six-file difference from production 7f207e4 is diagnostics, CI and documentation, so that baseline sync alone needs no app deployment. This new backend fix requires its own review and CI.

The user assigned remote import, PR creation and complete isolated CI to technical development 2. This Mac cannot resolve GitHub or run disposable services. Required before B1 closure: merge the PR, pass the necessary isolated workflow with real PostgreSQL/Redis (no 17-case skip), existing 45 browser checks, 54 Schema, 11 diagnostics, Compose and encrypted restore; verify final implementation against the contract. Old CI #28 does not validate this code. Live supplier/entitlement/actual billing acceptance remains separate.

See docs/b1-p0-20261202/{README.md,REMOTE_HANDOFF.md,MASSIVE_HANDOFF.md,SKIPPED_TESTS.md,evidence.json}. No further product confirmation is requested.
