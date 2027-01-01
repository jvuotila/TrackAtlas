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
| Calculations | Known geodesic fixtures, segment gaps, repeated points, known/unknown durations, DST and date boundaries, zoom-dependent shape preservation, heatmap overlap and stationary points. Compare with independently calculated expected values and documented tolerances. |
| Metadata | Valid/invalid rating, optional fields, multiple categories/equipment/tags, renames/archiving, bulk edit, stale updates, delete, immutable original bytes and geometry. Ensure metadata updates propagate and totals count each activity only once. |
| Filtering | Day, ISO week, month, year, all time, custom range, undated entries, OR within a dimension / AND across dimensions, rating and search. Confirm list, map and summary select the same activity set. |
| HA lifecycle | UI setup, owner restrictions, restart, reload/unload, duplicate registration, unavailable dependencies, resource cleanup and no blocking IO on the event loop. |
| Privacy | No external requests in default mode; no private data in Recorder, events, diagnostics, logs, browser persistent storage or static paths. Test tile opt-in and verify no private overlays, metadata or activity payloads are sent to external map sources; tile requests inherently disclose a viewed geographic area. Render hostile notes/tags as text; verify upload and API bounds. |
| Recovery | Restore encrypted backup with correct passphrase; reject wrong passphrase; migrate representative previous schemas once they exist; interrupted migration/transaction preserves recoverable data. No plaintext fallback. |
| UI | Import, edit, filter, map mode switch, classification CRUD, export, delete, lock/unlock, empty/loading/error states across supported viewport sizes. Verify keyboard and touch interactions, portrait/landscape, themes and translations. |

### Experimental recovery-key validation

Use only disposable synthetic vaults. Exercise setup on both existing and newly
created vaults, confirmation and cancellation, expiration, lock or account
changes during setup, wrong credentials and uncertain publication. Verify
that the displayed key disappears and is absent from logs, persistent browser
storage and unencrypted disk artifacts. Test legacy and recovery-enabled
backups with their supported credentials, wrong keys, damaged and interrupted
uploads, owner changes, and archive retention. Test reset with the key, and
confirm old backups and retained archives keep their original credentials.
Browser harness tests are not HAOS end-to-end or independent security review.
Both remain release blockers.

## HA OS Supervisor recovery during GPX import

Use a disposable Proxmox VM with a synthetic TrackAtlas vault. Keep a
known-good backup taken with the vault locked and keep the vault passphrase
separate from the backup. Use the existing Home Assistant UI for this check.

1. Import a baseline synthetic GPX. Record its filename and a checksum of
   its downloaded original.
2. Open **Settings → System → Backups** in one tab and preview a batch of
   distinct synthetic GPX files in another. Start a protected backup
   containing Home Assistant configuration and confirm the GPX import
   while the backup is running. Download the completed backup.
3. Restore that backup to the disposable VM from a clean snapshot or to
   another isolated VM. Before unlocking, optionally inspect the restored
   vault directory for `vault.db-journal` if you have read-only file
   access. Record whether the archive captured a rollback journal.
4. Verify that the vault starts locked, opens with the original passphrase,
   and retains the baseline GPX with a matching export checksum. Check
   that any restored batch entries export byte-for-byte, and that absent
   entries can be imported again. The backup may contain only part of
   the batch because each file commits separately.
5. Record the Core, Supervisor and OS versions and the restored results.
   If the only overlap evidence is the two UI progress messages, record
   the result as a restore smoke test. They do not establish that the
   vault files were copied during an open transaction.

The automated Core test holds a real GPX write before commit and checks that
the restored archive contains the matching database and rollback journal.
This verifies that capture point. A changing database and journal can
produce an inconsistent file copy, so keep the closed-vault backup as the
recovery reference. See [SQLite's backup consistency notes](https://www.sqlite.org/howtocorrupt.html#_backup_or_restore_while_a_transaction_is_active).

## Portable backup between HAOS installations

The maintainer reported a successful cross-HAOS restore and checked the locked
state, activities and metadata. A separate wrong-passphrase restore was
rejected. The user IDs, byte-for-byte source comparison and other scenarios
below were not reported; see [PROGRESS.md](PROGRESS.md).
The maintainer compared one downloaded GPX from each vault and reported
matching SHA-256 checksums; this did not compare the originally imported file.
They also reported that a second user saw only their own vault, and that a
non-backup file was rejected with the existing vault usable after reload.
These observations do not verify direct API authorization or every saved byte.
Archive management has synthetic tests for owner isolation, original-passphrase
verification, retaining the source and replaced vault, deletion confirmation,
and cancelled preparation. HAOS device validation remains required.
The full procedure remains unverified. Use two disposable HAOS installations,
the same TrackAtlas test version on both, different HA user IDs, and synthetic
activities only. Keep an independent recovery backup of each installation.

1. Import a synthetic GPX and set synthetic metadata on the source. Download
   an encrypted backup using the source vault's passphrase. Check the separate
   creation, completed-check and download phases. Where the browser offers a
   save picker, confirm the dialog closes only after saving; otherwise verify
   the download in the browser and close the dialog manually.
2. Sign in as the destination user and restore the file from the uninitialized
   vault screen. Confirm the restored vault starts locked, opens with the
   backup passphrase, and contains the activity and metadata. Download the
   original GPX and compare it byte-for-byte with the synthetic input.
3. If testing replacement, first download and retain an independent destination
   backup. Confirm that cancelling replacement changes nothing, then explicitly
   replace it and check the restored contents. Check the separate restore
   progress phases; percentages for checks and preparation count completed
   steps, while upload finalization and publication are indeterminate. Verify
   that map/road-service consent is disabled and the previous encrypted vault
   is retained.
4. With a separate disposable destination, try a wrong passphrase and an
   unsupported newer backup; verify that neither replaces the existing vault.
   Wait for the retry delay after an invalid backup or passphrase.
   If a genuine older supported backup is available, restore it and verify its
   content after migration. Keep the uploaded backup unchanged.
5. Record Core, Supervisor, OS, TrackAtlas and device architecture versions,
   backup size, results and any failures. Browser downloads may require
   substantial memory or storage; this test alone does not establish a safe
   resource limit for all devices.

### Larger portable backups

The experimental implementation has no fixed application-level size limit.
The opt-in HTTP integration test
`TRACKATLAS_LARGE_BACKUP_TEST=1 .venv/bin/pytest -q tests/test_vault.py::test_large_portable_backup_through_http`
exercises a 320 MiB synthetic payload. For broader validation, also test 1 GiB
by adding `TRACKATLAS_LARGE_BACKUP_MIB=1024`; measure peak memory, disk usage
and elapsed time for export and restore separately. Repeat on supported HAOS
architectures and representative low-memory devices; local measurements do not
set a device-independent budget.

Exercise slow but progressing transfers, disconnects, cancellation, concurrent
operations, disk exhaustion and restart at each publication phase. Verify
wrong passphrases, truncation, corruption, arbitrary plaintext uploads and
supported old-schema migrations without damaging an existing vault. Inspect
database, journal, temporary and recovery artifacts for synthetic plaintext
markers. Check browser download behavior and memory use both with a
streaming file picker and with the Blob fallback, including local HTTP and
embedded Home Assistant contexts. Do not
equate an isolated staging or VFS experiment with an end-to-end portable backup
test.

## HAOS software updates and public map package lifecycle

Mandatory release evidence for RP02-A01 and RP02-A02
([ACCEPTANCE.md](ACCEPTANCE.md)); use a disposable supported HAOS instance
with synthetic private data and verified public map packages, not the
maintainer's production instance.

1. Install compatible base, Digiroad, contours and routing packages.
   Record package IDs, versions, sizes and SHA-256 checksums, active
   selections, file locations, application versions and a baseline map
   and routing smoke test. Disable scheduled map updates.
2. With the network available, install a normal integration software
   patch via the supported HACS workflow; reload/restart as required.
   Repeat for a companion app/container-only software update. Monitor
   package-provider requests and artifact transfer byte counts (backend
   instrumentation or controlled test provider), local build invocations
   and file state. Package artifact requests/bytes, builds, deletions and
   replacements caused by each software update must all be zero.
   A matching final checksum alone is not sufficient evidence.
   After the integration update and normal browser reload, verify the panel
   and its lazy map inventory use the new content-versioned asset paths,
   including translations. Repeat with the same HA instance without
   disabling or clearing the browser cache; verify the new behavior is
   displayed and unchanged map archives are still available.
3. Repeat restart/reload and, after staging the new software locally,
   software update without map-provider network access. The previously
   installed compatible map and routing functionality remain available.
   Verify unchanged package hashes, versions and selections, and
   accessible synthetic vault contents.
4. Test deliberately missing/incompatible package metadata after a
   software upgrade. Show an actionable state, retain all existing
   artifacts and do not initiate download or rebuild. Unavailable
   functions must not silently fall back to external providers.
5. Offer an independent Digiroad update compatible with the installed
   basemap. Approve only that update; verify the exact selected package
   is acquired, checked and atomically published, other package files
   and versions remain unchanged and no optional unselected packages
   are fetched. Test an update requiring an incompatible dependency:
   show the dependency and total size and await explicit approval.
6. Interrupt a package download, restart and resume the partial
   download; simulate corrupt data and insufficient disk space. Keep
   the last verified compatible package active until a replacement
   passes integrity checks. Verify cancellation/rollback and no
   changes to private route or activity data.
7. Record real HAOS/Core/Supervisor and package versions, test commands,
   artifact request and byte counts, unchanged hashes, build events,
   offline behavior, peak staging space and any failures in PROGRESS.md.
   Do not mark the gate passed until the real HAOS evidence exists.

### RP02.4.5 reproducible preflight and acceptance evidence

From the repository root, run the focused appliance lifecycle preflight:

```sh
uv run --locked pytest -q tests/test_public_map.py tests/test_map_cache.py \
  tests/test_graph_startup.py tests/test_package.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
npm run check
npm test
npm run build
```

The entrypoint tests execute the actual shell control flow and Python graph
lifecycle in a temporary directory, with fake Valhalla build/service and
network commands. They need Bash and jq (available on the CI runner).
The map tests simulate an excluded-cache restore; neither simulation
qualifies as real Supervisor or real Valhalla image evidence.

On a **disposable HAOS appliance** (or isolated VM with a synthetic vault),
after an explicitly approved candidate software install, use the actual
Valhalla container from the test host's authorized administrative shell.
Do not enable additional access or change protection settings on a live
production appliance merely to collect evidence. Determine the container
name locally with `docker ps --format '{{.Names}}'`; substitute it below.
The diagnostic command is read-only and intentionally hashes every fixed
public active/previous archive and graph file. It does not read settings
credentials or the private vault, start the map service, or use the network.

```sh
# Replace with the actual container name on the disposable test host.
CONTAINER=app_local_valhalla_finland
docker exec "$CONTAINER" python3 /public_map.py --evidence finland > before.json
# After each ordinary integration/app update or restart:
docker exec "$CONTAINER" python3 /public_map.py --evidence finland > after.json
jq -S '.files' before.json > before-files.json
jq -S '.files' after.json > after-files.json
diff -u before-files.json after-files.json
```

Run only while package operations are idle. A nonzero exit or invalid
archive is not a pass. JSON files include hashes, byte sizes, allocated
disk bytes, inode and mtime of fixed files, inventory, and free bytes.
After a container-only update where the app cache lives on the same
filesystem, require identical file identities as well as hashes. On a
restored filesystem, inode differences are expected. Do not compare
`free_bytes` as a fixed invariant. Evidence snapshots alone cannot prove
zero provider requests or zero build invocations: record those separately
via a controlled test provider, isolated network observation and build
logs. Never include HA tokens, URLs containing credentials, private routes,
or actual backups in a PR.

Use the following real appliance run order, recording each actual result:

| Test | Required observation |
| --- | --- |
| Baseline | All desired packages and graph installed; map and route smoke tests pass. Capture evidence and app/Core/Supervisor versions. |
| Online software-only update | HACS and app updated separately; no artifact requests, bytes, builds or file replacements. |
| Offline software-only update/restart | Block map-provider connectivity on the test VM, not production HA; stage software locally. Same evidence and map/route availability. |
| Independent update | Compatible Digiroad only; verify installed and previous digests, unrelated files unchanged, dependency warning if applicable. |
| Failure and resume | Controlled HTTPS provider records exact range, partial length and transferred bytes. Interrupt, restart, resume; test corrupt artifact and low-space preflight on isolated storage. |
| Rollback and cleanup | Restore predecessor, validate map and routing; explicitly delete retained data, confirm unrelated assets and synthetic vault unchanged. |
| Backup/restore | Clear temporary staging copies only, back up isolated instance; inspect actual Supervisor archive contains selection/configuration but not map_cache. Restore to a separate disposable instance; no automatic fetch/build, selected missing state, deliberate verified restore and synthetic vault check. |
| Independent graph | Actual Valhalla build from a trusted public extract, fail/rollback and route smoke test; compare map evidence, measure real graph peak disk and RAM. |
| Resource qualification | Capture baseline and peak usage, map load, median/p95 route/tile latency on each supported hardware profile. |

Record the measured results in PROGRESS.md, including exact software/graph
and package versions, test environment, request/byte/build counters,
backup size, restoration time, sample count and peak allocated disk/RAM.
Until every mandatory HAOS row is supported by evidence, leave RP02-A01/A02
unchecked. RP02-A03 requires its own license and attribution review.

## HAOS resource and performance qualification

Follow the [hardware benchmark matrix](HARDWARE_REQUIREMENTS.md#reference-benchmark-matrix-before-publishing-support). Compare lightweight and full Finland installations on actual representative HAOS hosts under normal HA workloads. Development-host Docker measurements are not HAOS support evidence. Record host and client resource peaks, latencies, failures and profile-specific limitations before stating minimum or recommended hardware.

## Responsive and accessibility checks

Use the viewport and interaction matrix in `UI_GUIDELINES.md`. Automated browser tests must cover core journeys on a narrow phone and desktop at minimum; include tablet and wide desktop layout checks. Test touch emulation and keyboard use; supplement with actual Android/iOS device and HA Companion App checks before claiming support. Browser emulation is not a substitute for real-device verification. Test light/dark themes, Finnish/English, long labels and system/browser text scaling. Check horizontal document overflow, hidden/overlapping controls, scroll traps, map resize and modal action visibility. Automated accessibility scans plus manual keyboard/focus review; do not claim formal conformance from automated checks alone.

## CI and release gates

- Run lint, type checks, Python tests with branch coverage reporting, frontend tests, frontend build and browser smoke/E2E tests in CI. Use synthetic data and no credentials. Validate HACS/HA metadata with appropriate tooling once configured.
- Coverage reports are diagnostics, not the definition of quality. Review untested branches and high-risk modules. All security invariants and MVP acceptance criteria require meaningful tests or a documented, approved manual verification where automation is impractical. Establish any numeric coverage threshold after baseline measurement; do not substitute a global percentage for risk-based coverage.
- No skipped or expected-failing security tests may count as passing acceptance. Explain any skipped tests and unsupported environment. Regression fixes include a test that would have failed before the fix where practical.
- Benchmark on a documented reference environment, with reproducible synthetic track counts/point counts, latency and resource usage. Agree budgets after the initial architecture spike; do not invent performance results or claim arbitrary device compatibility.
- Do not use real private tracks until encrypted storage, authorization, lock behavior and backup/restore are verified. No release with known critical/high security failures, failing required checks or unusable core flows on mobile/desktop. Report what actually ran, failures, coverage gaps and manual checks still pending.

### RP02.5.3 cross-slug migration

On disposable HAOS with both app identities installed, follow the offline
preflight and copy flow in VALHALLA_SETUP.md. Preserve the source data until
a successful rollback and repeat cutover. Record exact slugs and software
versions, all package identities, graph archive hash, required/free bytes,
actual copy duration and peak available disk. Test absent options file at
fresh target, mismatched settings, offline state guards, insufficient space,
corrupt archive, nonempty target, a copy interrupted before publication,
and original app restart after each failure. Require matching package and
graph hashes before and after new app startup, no map-provider requests or
graph builds, successful map/routing smoke tests, rollback to old app,
repeat startup, and HAOS restart with only the store app enabled. Never
include credentials or private activity data in evidence. Synthetic tests
alone do not establish HAOS acceptance.

Reference appliance outcome (2026-12-31): PASS for the real local 1.6.0
to store 1.6.1 happy path on HAOS 18.4/Proxmox, including verified copy,
map layers and road matching, rollback, repeat cutover, full reboot, and
approved removal of the old app and quarantine with matching archive
hashes. The maintainer observed no archive downloads or graph rebuild;
provider request counters, copy duration, peak disk and the full physical
failure-injection matrix were not measured. Synthetic failure tests passed
locally; this reference acceptance does not satisfy all RP02.4.5 or general
production acceptance requirements.

### RP02.5.4 settings card and explicit software updates

In addition to the preservation evidence above, verify administrator-only
visibility and mutation; exact HACS/Supervisor identity; unknown, stale,
disabled or ambiguous states; confirmation cancellation; native progress;
failure and refreshed installed version. Confirm HACS receives the
selected version and Supervisor receives no unsupported version argument.
Test that active TrackAtlas package operations block Valhalla updates and
that package mutation dispatch is blocked while native updates run.
On the test HAOS instance, make no concurrent Supervisor/host changes
or pending routing graph requests; retain a backup and measure the
data-preservation evidence before declaring acceptance. Native service
completion by itself is insufficient.

For the RP02.5.4 map inventory presentation, test narrow phone, tablet and
wide desktop layouts, sticky heading/actions while scrolling, Finnish dark
theme with enlarged text, valid/unknown archive totals, and download progress.
Retain existing read-only/administrator, exact command payload, confirmation,
failure, dependency, pause and refresh/focus tests. UI checks do not replace
any physical HAOS package or software-update acceptance gate.


### Supported-language regression checks

Require matching keys and interpolation placeholders across English,
Finnish and Swedish frontend catalogs, and native setup resources for
exactly those languages. Verify that only these three resources are
served by the versioned frontend allowlist. Check explicit choices,
automatic system language (including regional variants), unsupported
system languages falling back to English, and migration of removed
saved preferences without affecting other owners or settings. Preserve
lock-screen language, keyboard navigation, and narrow-screen usability.
## Compatible map package update discovery (RP02-A04)

Approved requirements; no current automation or production hosting
acceptance is implied. Use synthetic signed catalogs and a controlled
metadata/artifact endpoint, with synthetic installed packages.

- Verify trusted/newer catalogs, tampering, invalid signature, unsupported
  catalog format, unknown key, expiration, replay/downgrade, malformed or
  oversized responses, and network failure. Keep the pinned local path
  available. Unknown/expired discovery must not imply all packages current.
- Verify multiple candidates per identity: a newer incompatible release
  and an older compatible update, same hash, older than installed,
  uninstalled optional package, rollback, duplicate local/remote candidate,
  unknown type, unsupported schema/capabilities, missing or too-old
  TrackAtlas or companion version, commit-based build without provable
  capability and incompatible dependent package. Count only distinct
  installed packages with confirmed actionable newer updates. Unknown
  ordering of local manual candidates must not become a newer update.
- Verify initial/24-hour/manual checks with explicit network opt-in,
  disablement and offline reuse. Observe metadata traffic; artifact
  requests/bytes, installation, builds and private data transmission
  must remain zero until explicit approval. Test unchanged map hashes
  and selections across software and catalog-only changes.
- Test exact version, trust and compatibility revalidation when the
  selected candidate, installed dependency or software changes between
  discovery, download and installation; blocked dependencies and storage
  failures must not silently update or replace installed packages.
- Browser tests: identical count on the map workspace wrench, settings
  section and Map packages launcher; zero hidden; blocked/update status
  distinguishable, accessible Finnish, Swedish and English locale resources,
  light/dark and representative narrow/wide sizes. Refresh after update
  success/failure, no stale result after lock, user change/logout or abort,
  no notification for non-administrators. Verify no badge-only disclosure
  of private information and no automatic download.
- Real HAOS acceptance: publish a compatible catalog-only update, test
  normal use and explicit package install, then an incompatible update
  requiring newer software. Verify use of the still-compatible previous
  release or current installed package unchanged. Repeat offline and
  record actual version, network, storage and UI evidence.
