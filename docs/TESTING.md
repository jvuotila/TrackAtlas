# TrackAtlas — testing strategy

## Mandatory principles

Tests are a product requirement, not a post-release task. Every material requirement, known regression and security invariant must have proportionate automated coverage. Each test must have an identifiable purpose: what behavior or risk it protects, under which conditions, and what observable result is expected. Express this through clear test names and a short comment only when the rationale is not obvious. Prefer behavior and contract tests over implementation details. Use Arrange–Act–Assert where useful. Do not duplicate tests simply to increase coverage, test trivial accessors, or mock the system under test into passing.

Use synthetic, deterministic fixtures only; never commit personal tracks, real locations tied to a person, production credentials or vaults. Use fixed clocks/time zones, bounded resource fixtures, isolated storage and explicit setup/teardown. Tests must not require external network services, accounts or secrets. Real encryption, database transactions, authorization and migrations must be exercised against the production storage implementation; test doubles are suitable for external boundaries, not as evidence of encryption. Do not weaken production security to simplify tests.

## Test layers and rationale

| Layer | Scope and purpose |
| --- | --- |
| Unit | Domain invariants, parsing, geospatial calculations, validation, time filters and classification logic; quick diagnosis of edge cases. |
| Integration | Real encrypted repository, transactions, migrations, Home Assistant lifecycle and authenticated API contracts; catch boundary failures. |
| Security | Confidentiality, integrity, authorization, lock/unlock, malformed input, leakage and fail-closed behavior; prevent exposure of private history. |
| Frontend component | State, filters, validation, keyboard/touch controls, localization, loading/error/locked states; catch interaction regressions. |
| Browser E2E | Actual user journeys through packaged frontend and a real or controlled HA test environment; verify end-to-end behavior and responsive layout. |
| Performance | Representative small and large synthetic histories, bounded imports, map queries, memory and event-loop responsiveness; catch unacceptable scaling. |
| Recovery | Interrupted writes, encrypted backup/restore, restart and migration failures; prevent data loss and plaintext fallbacks. |

Use pytest for Python, HA-compatible test helpers for lifecycle tests, a suitable TypeScript test runner for frontend logic, and Playwright or an equivalent browser runner for E2E. Confirm tooling against the target repository and supported HA versions; reuse maintainer-approved conventions. Keep external providers mocked at their boundaries. Record commands, versions and exact results.

## Required coverage matrix

| Area | Mandatory cases and reason |
| --- | --- |
| Encryption | Verify actual encrypted persistence with the real backend; wrong passphrase fails; ordinary SQLite cannot read the vault if a SQLite-compatible encrypted backend is selected; known synthetic markers absent in persisted DB, WAL/journal, staging, caches and logs. Verify restart locked, failure closed, correct unlock, lock clears private views/caches, no persistent key. These checks complement, not replace, review of crypto configuration and threat model. |
| Authentication / authorization | Anonymous, non-owner (including other administrators), and inactive-owner calls denied for reads, writes, imports, exports and lock controls; locked vault denies private operations; direct API access cannot bypass UI; stale requests cannot disclose data after locking. |
| GPX | Valid single/multiple segments, batch partial failure, malformed XML/DTD/XXE, invalid/nonfinite coordinates, empty and oversized files, missing times/elevation, duplicate detection, byte-for-byte export, interrupted import. Ensure no invented segment bridges or silent corruption. |
| Calculations | Known geodesic fixtures, segment gaps, repeated points, known/unknown durations, DST and date boundaries, deterministic distance-resampled heatmap and stationary points. Compare with independently calculated expected values and documented tolerances. |
| Metadata | Valid/invalid rating, optional fields, multiple categories/equipment/tags, renames/archiving, bulk edit, stale updates, delete, immutable original bytes and geometry. Ensure metadata updates propagate and totals count each activity only once. |
| Filtering | Day, ISO week, month, year, all time, custom range, undated entries, OR within a dimension / AND across dimensions, rating and search. Confirm list, map and summary select the same activity set. |
| HA lifecycle | UI setup, owner restrictions, restart, reload/unload, duplicate registration, unavailable dependencies, resource cleanup and no blocking IO on the event loop. |
| Privacy | No external requests in default mode; no private data in Recorder, events, diagnostics, logs, browser persistent storage or static paths. Test tile opt-in and verify no private overlays, metadata or activity payloads are sent to external map sources; tile requests inherently disclose a viewed geographic area. Render hostile notes/tags as text; verify upload and API bounds. |
| Recovery | Restore encrypted backup with correct passphrase; reject wrong passphrase; migrate representative previous schemas once they exist; interrupted migration/transaction preserves recoverable data. No plaintext fallback. |
| UI | Import, edit, filter, map mode switch, classification CRUD, export, delete, lock/unlock, empty/loading/error states across supported viewport sizes. Verify keyboard and touch interactions, portrait/landscape, themes and translations. |

## Responsive and accessibility checks

Use the viewport and interaction matrix in `UI_GUIDELINES.md`. Automated browser tests must cover core journeys on a narrow phone and desktop at minimum; include tablet and wide desktop layout checks. Test touch emulation and keyboard use; supplement with actual Android/iOS device and HA Companion App checks before claiming support. Browser emulation is not a substitute for real-device verification. Test light/dark themes, Finnish/English, long labels and system/browser text scaling. Check horizontal document overflow, hidden/overlapping controls, scroll traps, map resize and modal action visibility. Automated accessibility scans plus manual keyboard/focus review; do not claim formal conformance from automated checks alone.

## CI and release gates

- Run lint, type checks, Python tests with branch coverage reporting, frontend tests, frontend build and browser smoke/E2E tests in CI. Use synthetic data and no credentials. Validate HACS/HA metadata with appropriate tooling once configured.
- Coverage reports are diagnostics, not the definition of quality. Review untested branches and high-risk modules. All security invariants and MVP acceptance criteria require meaningful tests or a documented, approved manual verification where automation is impractical. Establish any numeric coverage threshold after baseline measurement; do not substitute a global percentage for risk-based coverage.
- No skipped or expected-failing security tests may count as passing acceptance. Explain any skipped tests and unsupported environment. Regression fixes include a test that would have failed before the fix where practical.
- Benchmark on a documented reference environment, with reproducible synthetic track counts/point counts, latency and resource usage. Agree budgets after the initial architecture spike; do not invent performance results or claim arbitrary device compatibility.
- Do not use real private tracks until encrypted storage, authorization, lock behavior and backup/restore are verified. No release with known critical/high security failures, failing required checks or unusable core flows on mobile/desktop. Report what actually ran, failures, coverage gaps and manual checks still pending.
