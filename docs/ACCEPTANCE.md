# TrackAtlas — MVP acceptance checklist

Target: `0.1.0-alpha.1`. This checklist tracks release evidence; it does not replace the detailed requirements in [SPECIFICATION.md](SPECIFICATION.md), [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md), [TESTING.md](TESTING.md) and [UI_GUIDELINES.md](UI_GUIDELINES.md). All checks start unverified. For each completed item, reference reproducible test results or explicitly approved manual evidence in PROGRESS.md. A skipped or unrun check is not a pass.

## Foundation and storage

- [ ] A01 — Installation and UI config flow succeed on every declared HA target; branding, panel, reload/unload and restart behavior verified.
- [ ] A02 — Actual encrypted backend verified with wrong-key rejection, encrypted DB/journal/temp artifacts, atomic writes and no plaintext fallback.
- [ ] A03 — Owner-only authorization on every private operation; anonymous, non-owner and inactive-owner requests denied, including direct API calls.
- [ ] A04 — Manual unlock after restart, explicit and idle lock, in-flight request handling, cache/UI clearing and no persisted usable key verified.
- [ ] A05 — Encrypted backup/restore and applicable migration/recovery cases tested; portable restore across different user IDs preserves authorization and data, rejects wrong passphrases and unsafe uploads, and protects existing vaults on replacement failure; passphrase loss and runtime threat limitations documented.

  Partial evidence: the maintainer reported a successful cross-HAOS restore
  and checked the lock state, activities and metadata. The maintainer also
  reported rejection of a restore with a wrong passphrase and a successful
  replacement using the correct passphrase. With the new restore progress
  implementation on HAOS, they also reported cancelling the replacement
  confirmation and a successful restore with informative percentages.
  One route downloaded from the original and restored vaults had matching
  SHA-256 checksums, according to the maintainer; the original imported source
  file was not part of that comparison.
  The maintainer reported that a second user saw their own vault rather than
  the first user's vault, and that a non-backup file was rejected while the
  existing vault remained usable after reload. These are UI observations, not
  direct API authorization checks or proof of byte-for-byte preservation.
  Synthetic HTTP tests cover
  cross-user original-byte and metadata preservation, locked-state and
  unrelated-user access checks, replacement behavior and rejection of damaged
  backups. The maintainer also reported a successful clean-install test of
  recovery-key generation, passphrase reset, recovery-enabled backup restore
  to a separate test environment, and wrong-key rejection without replacing
  the existing vault. Exact versions and device details were not reported.
  See [PROGRESS.md](PROGRESS.md); the complete acceptance procedure remains
  open.

## Functional behavior

- [ ] A06 — Single and batch GPX import preserve original bytes/segments, reject unsafe inputs, enforce limits and report per-file results and duplicates.
- [ ] A07 — Missing measurements remain unknown; date override does not modify recorded timestamps; distance/duration and elevation algorithms, reliability thresholds, and boundaries verified.
- [ ] A08 — Activity metadata edit/bulk edit, classification CRUD/archive and multi-association behavior preserve immutable sources and refresh affected views.
- [ ] A09 — Shared date/category/equipment/tag/rating/favorite/search filters select the same activities in list, maps and statistics; filtered flat lists are newest-first; calendar/DST/undated and overlapping associations verified.
- [ ] A10 — Track display and zoom-dependent heatmap preserve segment gaps; route overlays avoid connecting isolated unreliable GPS legs; heatmaps avoid stationary oversampling and use understandable legends; no external map calls by default.
- [ ] A11 — Statistics and equipment/category views are correct, without global double counting; original export is byte-identical with plaintext warning; confirmed deletion removes dependent private records/caches.

## Privacy and usability

- [ ] A12 — No private data leaks to HA Recorder, entities/events, logs, diagnostics, public static paths, persisted browser data, plaintext staging or default external services; opt-in basemap disclosure and network behavior verified.
- [ ] A13 — All core workflows usable on mobile, tablet and desktop in EN/FI and light/dark themes; viewport, keyboard, touch and accessibility checks recorded.
- [ ] A14 — Companion App and real-device support verified where claimed; unverified environments clearly disclosed.
- [ ] A15 — Representative synthetic large-history and bulk-import performance measured; agreed bounds and failure behavior met.

## Release gate

- [ ] A16 — Relevant automated tests, lint, type checks, frontend build and HA/HACS metadata checks executed successfully; CI and reproducible commands documented.
- [ ] A17 — No known critical/high security failures, failing mandatory checks or unusable core workflows; remaining non-blocking limitations explicitly documented.
- [ ] A18 — Maintainer review completed; installation, configuration, privacy, recovery and release notes accurately reflect actual behavior; license and third-party notices preserved.
- [ ] A19 — Maintainer explicitly authorizes release/tag. No automated publishing before approval.

Use synthetic activity data until A02–A05 and A12 security controls are implemented and verified. Do not claim a formal audit or full accessibility conformance based solely on automated checks.

## Route planning — mandatory RP02 and later release gate

- [ ] RP02-A01 — **Zero map-package downloads on software update.** A normal
  TrackAtlas integration (including HACS) or companion HAOS app software
  update, restart or reload must reuse every installed compatible public map
  package. No package artifact bytes may be downloaded, rebuilt, deleted or
  replaced solely because the software version changed. Verify this on a
  representative HAOS installation with installed base map, Digiroad,
  contours and routing graph, both online and offline.
- [ ] RP02-A02 — Independent map-package update management. Each package has
  its own identity, data/schema version, compatibility, verified manifest
  and persistent storage independent of software release versions.
  Check/install/update/remove are separate owner-controlled operations;
  automatic package updates are off by default. Update only the selected
  package and explicitly approved incompatible dependencies, preserve
  unrelated installed packages, support interrupted download resume and
  atomic verification/rollback. When a package becomes incompatible or is
  missing, report the issue without silently downloading or removing it.
  Verify using the [HAOS package lifecycle test](TESTING.md#haos-software-updates-and-public-map-package-lifecycle).

- [ ] RP02-A03 — Visible map attribution and accessible application Data and
  licenses dialog. Verify exact source names, release/transfer dates,
  modification notices, license texts/links and obligations for each
  distributed dataset; retain all required third-party software notices.
  Review merged/derived database distribution and commercial terms separately.
  No public artifact catalog or commercial distribution until reviewed.

- [ ] RP02-A04 — Trusted, compatible update discovery and notification.
  The independent catalog can publish multiple releases without a software
  update. Verify authenticity, supported catalog/package schemas, package
  capabilities, applicable software version requirements, explicit release
  ordering, dependency compatibility and storage eligibility on the backend
  before advertising an update and again before download/install. Select
  the newest compatible release, not the newest incompatible one; exclude
  unsupported and unknown candidates without disabling otherwise compatible
  packages. With opt-in, startup/24-hour/manual refresh downloads metadata
  only; no automatic artifact transfer. Show the same deduplicated actionable
  installed-package count on the map wrench, settings and Map packages
  launcher, hide zero, update after operations, and distinguish unverified
  discovery from up to date. No private data transmission, implicit upgrade,
  downgrade, destructive action or offline dependency. Verify using the
  compatible package update discovery tests in TESTING.md.

All four criteria are blocking for RP02 production acceptance and all later
releases that ship or support map packages. A planning document or a local
prototype is not evidence that these criteria pass.

## Release gate

- [ ] A16 — Relevant automated tests, lint, type checks, frontend build and HA/HACS metadata checks executed successfully; CI and reproducible commands documented.
- [ ] A17 — No known critical/high security failures, failing mandatory checks or unusable core workflows; remaining non-blocking limitations explicitly documented.
- [ ] A18 — Maintainer review completed; installation, configuration, privacy, recovery and release notes accurately reflect actual behavior; license and third-party notices preserved.
- [ ] A19 — Maintainer explicitly authorizes release/tag. No automated publishing before approval.

Use synthetic activity data until A02–A05 and A12 security controls are implemented and verified. Do not claim a formal audit or full accessibility conformance based solely on automated checks.
