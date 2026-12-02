Alpaca previously inferred ordinary-stock eligibility from the issuer display name. Names without “Common Stock”, and legitimate issuers such as Northern Trust, were rejected. This change reuses the existing licensed Massive reference adapter to verify type CS, checks the exact ticker/exchange/CIK against Alpaca and SEC, and keeps prices, bars and news on Alpaca.

The B1 supplement records the existing REST fields, required and nullable values, authentication error families, ownership checks, module states and SSE frame/replay/terminal exceptions. It preserves the existing authentication and SSE payloads, the 16-field report Schema, and the current disclaimer.

Identity verification uses a new cache namespace and isolates older queued/completed work that lacks the new type proof. Unverified old jobs fail before provider/model calls and release their original quota reservation; historical reports remain readable. The shared HTTP budget still applies, with separate Alpaca and Massive limiters. Alpaca live configuration now also requires the reference key and its actual allowance; production remains Demo and is not deployed by this PR.

Validation:

- Full local backend: 435 passed, 17 real PostgreSQL/Redis checks skipped, zero failures/errors/xfail; 452 collected, including 59 added cases.
- Frozen report Schema: 54 checks passed, hash unchanged; 11 configuration diagnostics passed. Report-contract section 5 remains byte-for-byte unchanged.
- Ordinary-stock target cases failed on the original adapter and pass after the fix. Coverage includes AAPL, NVDA, BRK.B/BRK-B, NTRS, ETF/ADR/preferred exclusions, malformed metadata, cross-source conflicts, legacy-state bypass, request budgets and credential isolation.
- Frontend, database migrations, public SSE routes and STATUS.md are unchanged by this change.

The branch is based on the original main 40bc36d commit, verified locally against the user-supplied commit/tree fingerprint and the PR #5 review tree. Its six-file difference from production 7f207e4 contains operational diagnostics, CI and documentation; it does not require an application image rebuild by itself. This new identity fix is separate and must complete its own review and isolated CI before release.

Remote CI has not run for this change. The local environment cannot reach GitHub or Docker. Required before merge: the existing complete isolated workflow, including real services, 45 browser checks, 54 Schema checks, 11 configuration diagnostics, containers and encrypted restore. Existing CI #28 does not validate this new code.

See docs/b1-p0-20261202/README.md, version-diff.json, security-coverage.json and evidence.json. Remaining product questions are administrator email fallback, the revocation SLA for disabled accounts/open SSE, and any future scope beyond structured type CS. No credentials, production data or real supplier calls are included.
