# TrackAtlas — architecture decision log

This log records decisions and evidence, not implementation progress. Read [SPECIFICATION.md](SPECIFICATION.md), [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) and [ARCHITECTURE.md](ARCHITECTURE.md). Product requirements below summarize the agreed direction; technical proposals are not approved or verified merely by appearing here.

### Recovery key and portable backups — experimental implementation

- The maintainer requested a recovery key for existing and new vaults, with
  support in future backups. Generation belongs under General settings for an
  unlocked vault and is hidden when a key is already configured. New vaults
  also use this settings action; setup does not yet prompt for a key. The maintainer
  chose one portable backup file, accepting that older TrackAtlas versions will
  not read the new format. Existing backups must remain restorable with their
  original passphrase; generating a key cannot change those files.
- A legacy SQLCipher database is keyed directly with the passphrase.
  A recovery credential therefore cannot simply be stored inside that same
  database. The current candidate design uses a randomly generated vault
  encryption secret as the recovery key. A small SQLCipher database protects
  a copy of that secret with the user's passphrase. The recovery key can open
  the main database directly, without storing it unencrypted on the host. A
  disposable local probe also evaluated a separate recovery slot; the direct
  key design avoids retaining an unauthenticated second slot when restoring a
  backup. These observations are feasibility evidence, not a security review
  or an independently reviewed format. SQLCipher's integrity check may return error rows
  for a wrong key rather than raising an exception.
- For an existing vault, build and verify a separately encrypted candidate
  using the new secret before any publication. Preserve the old vault on
  failure, serialize against other operations, and handle interruption and
  uncertain publication without silently retrying. Passphrase changes must
  update the passphrase slot safely without requiring or invalidating the
  recovery key. Existing archived vaults retain their original format and
  credentials.
- A versioned single-file backup must carry the matching encrypted database and
  passphrase slot as one consistent snapshot. Restore must retain support for legacy
  backups, treat all input as untrusted, enforce bounded memory and avoid
  plaintext staging. The owner may authenticate a new-format backup with
  either credential before restoring it to an authorized destination. Restore
  with the recovery key must require a new passphrase; it must not persist an
  unauthenticated uploaded passphrase slot. A
  recovery key opens the vault or backup and must be kept separately and
  protected like the passphrase; loss or theft has corresponding consequences.
  Passphrase changes and key rotation cannot retroactively revoke credentials
  for copies already exported.
- Key setup must not be reported as complete merely because a secret was
  generated: browser disconnection, reload, cancellation and failure after
  publication must not leave the user believing they saved a key they never
  received. Specify a confirmation protocol, protect against stale concurrent
  requests and never persist the displayed recovery key or return it again
  from status endpoints. Bind slot metadata to the intended vault and format;
  reject substitution, malformed or unsupported metadata, and inconsistent
  slot/database pairs. Archives and interrupted-restore recovery must preserve
  the required encrypted slot file together with the database.
- The experimental implementation exposes setup, passphrase reset and
  recovery-enabled backup restore for disposable synthetic testing. It retains
  an encrypted pre-migration archive, which remains accessible with the old
  passphrase. Direct archive restoration still requires that archive's
  passphrase. There is no recovery-key rotation or automatic setup prompt.
  English and Finnish have dedicated recovery text; other locales currently
  fall back to English for these new strings.
- Required before release or use with private data: a reviewed format and key lifecycle,
  failure-atomic migration and passphrase reset, supported-library and HAOS
  compatibility, backup/restore and archive integration, owner/transport and
  lock enforcement, secret-free logs and staging, and tests for interruption,
  tampering, old and new formats, wrong credentials and cross-installation
  restore. These gates have not yet been met; the prototype is not a security
  assurance.

### Explicit locked-vault abandonment — 2026-12-26

- The maintainer requested a way to start over without a forgotten passphrase.
  An active authenticated owner may confirm setting aside their locked vault.
  This does not reset a passphrase or decrypt any data. Retain the complete
  encrypted directory and owner binding as a separate recovery archive; new
  vault setup is a separate action. The archive consumes disk space and is not
  automatically restored or deleted.
- Serialize with vault operations, clear external-service and local HTTP
  consent, and fail closed when archiving cannot be confirmed. Prevent a
  legacy vault from being set aside if another active per-user vault could
  otherwise unexpectedly become visible. HA account access is sufficient to
  initiate the operation, so a compromised account can disrupt access.
- The maintainer subsequently requested restoring and explicitly deleting
  archives. An owner can select their own archive and authenticate its original
  passphrase. Restore verifies a separate encrypted copy, retains the source
  archive and any replaced vault, and does not merge data. Deletion is available
  only to the unlocked owner after confirmation; it does not promise physical
  erasure or affect independent backups. Encrypted staging prevents raw
  unverified archive bytes reaching temporary files in plaintext. Reject
  archives with journal/WAL sidecars rather than silently omitting data.
- This operation does not change existing backups. Archive recovery and
  deletion require HAOS device validation.

### Portable backups without a fixed size limit — design in progress

- The maintainer requires no fixed application-level backup size limit.
  Bound memory independently of total size, serialize conflicting operations,
  and report storage exhaustion, interrupted transfers and uncertain results
  explicitly. A slow but progressing transfer must not fail solely because
  its total duration exceeds the current five-minute timeout.
- Candidate under investigation: stream untrusted bytes into an ephemeral
  SQLCipher-encrypted staging database, then access that staged input through
  a read-only SQLite virtual filesystem. SQLCipher verifies the original
  database and creates an encrypted candidate using its backup API. The
  ephemeral staging key is held only in memory. This retains the existing
  backup format and does not require trusting the uploaded bytes as ciphertext.
- A disposable native VFS proof of concept passed synthetic local read,
  encrypted-copy, wrong-passphrase, corruption, truncation and plaintext-input
  rejection checks. A separate probe migrated a synthetic v1 vault to v9 and
  rebound its owner. The prototype is not production
  code: callback safety, cleanup, concurrency, crash recovery, disk exhaustion,
  SQLCipher version compatibility, HAOS deployment and independent review
  remain open. No VFS implementation or extra dependency has been selected.
- The browser download must also avoid requiring memory proportional to the
  backup where platform APIs permit; compatible behavior on browsers without
  streaming-to-file support uses the normal Blob download and cannot confirm
  saving. Where the file picker is available, wait for the writable stream to
  close before closing the export dialog. A denied picker reports an error.
- Report snapshot page-copy progress and the number of completed verification
  checks through transient, owner-scoped authenticated requests. Download
  progress is a separate phase when the response length is known. Verification
  percentages count completed checks and do not estimate time within a check.
- Restore uses the same transient authorization model. The client can declare
  the uploaded file size for byte progress; a mismatch is rejected. Input
  checks and candidate preparation report completed steps, while incremental
  SQLite backup steps report copied pages. Publication is indeterminate.

### Portable vault backup and restore — synthetic testing

- The maintainer approved restoring an encrypted backup to the authenticated
  user of a different Home Assistant installation, even when user IDs differ.
  If a destination vault already exists, replacement requires explicit
  confirmation and a recommendation to back up the existing vault first.
- Restore must not silently merge data or activate external-service consent.
  Authenticate bounded uploads in memory using SQLCipher's public C API
  before any upload bytes reach disk, and fail closed if that API is absent.
  Migrate in a private encrypted candidate; retain the encrypted previous
  vault after explicit replacement. Recover interrupted directory renames
  on the next load; report an uncertain result when publication may have
  occurred. Crashes can leave encrypted temporary directories.
- The maintainer confirmed that the original HA account need not be available:
  the backup passphrase authenticates the vault, while the destination user
  must still be authenticated and authorized. The restored copy is bound to
  that destination owner; this does not change the source vault.
- Restore supported older schemas by migrating and verifying an encrypted
  candidate before publication. Leave the uploaded backup unchanged and reject
  unsupported newer schemas. Before publication the existing destination
  remains unchanged; after publication begins, preserve its encrypted copy
  and report an uncertain result if the final outcome cannot be confirmed.
- SPECIFICATION.md and SECURITY_ARCHITECTURE.md now permit this explicit
  portable-backup exception. Other security, authorization and data-retention
  requirements remain in force. Local synthetic tests are not a substitute
  for cross-instance HAOS testing or an independent security review.

### Vault passphrase change — 2026-12-23

- Require the unlocked owner's current passphrase and confirmation of the new
  passphrase. Use SQLCipher's existing rekey API via `sqlcipher3`'s `reset_key`,
  not SQL containing a passphrase or a plaintext export. Serialize the operation
  with vault access, wait for an in-flight rekey even if its caller is cancelled,
  and independently reopen with the new passphrase before reporting success.
  An error after rekey begins locks the vault and reports an uncertain result.
- Existing backups retain their original passphrase and are not rewritten.
  Recommend a closed-vault backup before changing the passphrase. SQLCipher's
  [rekey documentation](https://www.zetetic.net/sqlcipher/sqlcipher-api/#rekey)
  describes the supported operation; `sqlcipher3` 0.6.5 forwards `reset_key`
  to `sqlite3_rekey` and reports errors.
- Tests use real encrypted vaults, check old and new passphrases, data and
  backup preservation, authorization, transport, failures and cancellation.
  One synthetic local process-interruption experiment recovered the old vault;
  that is not proof of recovery at every interruption point or on HA OS.

### Named poster styles — 2026-12-23

- Store user-named style settings in the owner's encrypted vault, not browser
  storage or Home Assistant configuration. Names can contain private text.
  Reuse the versioned import/export setting set and exclude activity-specific
  state. Bound names and the total style count; require explicit replacement.
- Migrate vault schema 7 to 8 transactionally. Private style operations use
  the existing owner authorization, transport and unlocked-vault checks.

### Printable route posters — 2026-12-23

- Use checkbox-selected activities and validate adjacent original endpoints
  against a 500 m WGS84 distance. Chronologically order activities when every
  recorded start is available; otherwise preserve selection order.
- Generate the preview and PNG in browser memory. Derive geometry and metrics
  through the authenticated vault without persisting rendered poster data or
  modifying source files. Weight existing moving averages by their cleaned
  moving times.
- Frame only the route, not countries; no country boundary data is bundled.
  Existing OSM consent controls tile requests and attribution. Without
  consent, use a local blank background. Export explicitly warns about private
  data. The selected long-side sizes are 1000, 2000, 4000 and 8000 pixels.
- For a multi-activity speed-colored poster, use each activity's existing
  moving-average reference and accepted speed legs, intersected with its
  screened display geometry. Missing speed evidence is green. Top speed is
  the maximum filtered activity peak only when every peak is known.
- Map style thumbnails are illustrative and generated locally. Apply the same
  color filters to the consented OSM tiles or local blank background; the
  styles do not introduce new map providers or network requests.
- Standard OSM raster tiles bake place labels into the map image. Keep the
  consented OSM layer intact and do not offer a map-details switch that removes
  the whole basemap. Do not add a separate label-free provider without informed
  consent. Overnight pins mark the last sample before a gap of at least six
  hours, including gaps between selected activities; calendar-day changes alone
  do not create markers, and the final endpoint is omitted.
- Default poster route width is 3.0 pixels per 1000 output pixels.
- Tests use synthetic data and mocked tiles. Actual HA deployment, live tile
  behavior and real-device rendering remain unverified.

## Baseline requirements

| ID | Decision / requirement | Rationale |
| --- | --- | --- |
| D001 | Local-first HA custom integration, domain `trackatlas`; HACS-compatible layout | Fit the existing HA environment and avoid mandatory cloud accounts. |
| D002 | Mandatory encryption at rest for all private persisted data; no plaintext fallback | Location history can reveal private routines, home locations and periods of absence. |
| D003 | Alpha: one vault, explicitly selected active admin owner; manual unlock after restart, idle/manual locking | Minimize access scope and avoid stored usable unlocking secrets. |
| D004 | Original GPX bytes and recorded geometry immutable; editable metadata separate; derived data recalculable | Preserve data provenance and support flexible organization. |
| D005 | User-defined categories, equipment and tags; multi-association without double counting | Avoid activity-specific assumptions. |
| D006 | Dedicated map panel, no default external map requests; explicit opt-in basemap | Preserve privacy and avoid unsupported native map modifications. |
| D007 | Mobile-first, responsive desktop, EN/FI, HA light/dark theme, accessible controls | All users must be able to complete core flows on phones and larger screens. |
| D008 | Meaningful risk-based tests, real encryption tests and explicit validation evidence | Coverage percentages and mocks alone do not establish correctness or security. |
| D009 | Initial scope is GPX and personal history; defer additional providers, road discovery and planning | Deliver a manageable first version without speculative abstractions. |
| D010 | No automatic commits, pushes, releases or tags; preserve existing licensing and branding | Maintainer retains control of repository changes and distribution. |

## Pending technical decisions

| ID | Question | Candidate / direction | Required evidence before acceptance |
| --- | --- | --- | --- |
| P001 | HA minimum version and supported platforms | HA 2026.4+ proposed; amd64 and arm64 candidates | Reproducible installation and tests on each declared target, with exact versions and runtime. |
| P002 | Encrypted storage and native packaging | SQLCipher or equivalent maintained implementation | Real encrypted read/write/reopen, wrong-key rejection, journal/temp protection, dependency installation on HA targets, license review. |
| P003 | Passphrase handling and lock implementation | Documented library KDF/key interface; in-memory unlocking material | Reviewed configuration, attempt limits, no persisted usable key, concurrency and lock tests. |
| P004 | Authenticated API and upload transport | Supported HA HTTP/WebSocket mechanisms | Owner identity verified server-side; bounded requests, no plaintext upload spooling, lock race tests. |
| P005 | Frontend implementation and build | TypeScript or modern JS; Lit if justified | Working custom panel, packaged local assets, maintainability and responsive tests. |
| P006 | Map engine | MapLibre GL JS or supported HA extension point | Local blank map, heatmap capability, mobile touch, licensing, bundle/performance checks; no private HA frontend hooks. |
| P007 | GPX parser, size and point limits | Hardened maintained parser, bounded imports | Malformed XML and resource-limit tests, reliable timestamps/segments, documented safe limits. |
| P008 | Database schema, migrations and backup | Small relational schema, transactions and explicit migration versions | Integrity/rollback, encrypted backup/restore and migration tests. |
| P009 | Heatmap implementation | Distance-based samples; 25 m candidate spacing | Deterministic output, no stationary oversampling or segment bridging, measured rendering performance. |
| P010 | Exact tooling and CI | pytest, HA test utilities, frontend tests, browser runner candidates | Compatible dependency versions, reproducible commands, meaningful passing checks. |

All pending entries are unverified at initialization. Do not select a candidate simply to avoid investigating an alternative. A failed gate is a blocker, not permission to reduce privacy or security.

## Decision record template

Add entries when decisions are made; avoid duplicating routine implementation notes.

### ADR-NNN — Short title

- Date:
- Status: Proposed / Accepted / Rejected / Superseded
- Context and requirement:
- Alternatives considered:
- Decision and rationale:
- Privacy, security, compatibility, licensing and maintenance impact:
- Evidence: commands, test results, references and environments actually verified
- Limitations and follow-up:
- Maintainer approval (where required):

Never include real activity data, credentials or sensitive diagnostics in this log.

### ADR-011 — Foundation panel and config entry

- Status: Accepted for M01 (2026-12-16).
- Home Assistant owns the single-entry constraint and setup permissions through
  `single_config_entry` and the admin config flow endpoint. The entry is empty.
  Owner selection, vault setup, credentials and private operations are outside M01.
- The panel uses Home Assistant's custom panel API, local module registration,
  and a WebSocket command protected by HA authentication and its admin
  decorator. The command returns an empty success only while a config entry is
  loaded. The admin sidebar flag controls navigation visibility. The static JS
  file is public and contains only UI assets and strings. The command and
  static route are registered once per Core process. Unload removes the panel
  and disables status access; reload does not add another route.
- The no-bundle Web Component keeps the panel small and uses HA theme variables
  and the HA menu button. The alternative of adding Lit and a bundler would add
  dependencies before the panel has enough state to justify them. Backend and
  frontend need no TrackAtlas runtime packages beyond HA itself.
- Evidence: [Core 2026.4.0 panel API](https://github.com/home-assistant/core/blob/2026.4.0/homeassistant/components/panel_custom/__init__.py),
  [Core config entry API](https://github.com/home-assistant/core/blob/2026.4.0/homeassistant/config_entries.py),
  [frontend menu source](https://github.com/home-assistant/frontend/blob/20260325.5/src/components/ha-menu-button.ts),
  and the real Core HTTP/WebSocket tests in tests/test_integration.py.
  Browser checks used the actual asset with a controlled host. Full HA browser
  navigation and Companion App behavior remain to be verified.

### ADR-012 — SQLCipher is a storage candidate

- Status: Candidate with an x86-64 HA OS runtime pass (2026-12-16).
- Evaluated `sqlcipher3==0.6.5` (zlib binding license; bundled SQLCipher
  Community uses BSD-3-Clause) against Python 3.14.2 alongside the locked
  Core 2026.4.0 test dependencies. On macOS ARM64, the wheel reported SQLCipher
  4.20.0 community and passed encrypted write/reopen, wrong-passphrase and
  ordinary SQLite rejection, rollback, and the cipher integrity check. The
  scan covered a live rollback journal and a separate WAL run including SHM.
  The probe set and read back `temp_store=MEMORY`; this did not prove the
  absence of every possible plaintext temporary artifact. See the probe and
  [SQLCipher design](https://www.zetetic.net/sqlcipher/design/).
- Candidate wheel listing includes CPython 3.14 wheels for both x86-64 and
  aarch64 on musllinux 1.2 and manylinux 2.28. This is packaging evidence.
  It does not show that the HA requirements installer selects or loads them
  inside HA OS. The optional group is for experiments, outside the HA manifest.
  Review the final native dependency, bundled cryptography and notices before
  adopting a wheel for distribution.
- M02 checked the downloaded CPython 3.14 musllinux 1.2 wheels against
  [PyPI's published digests](https://pypi.org/project/sqlcipher3/0.6.5/#files),
  verified the x86-64 and ARM64 ELF headers, and passed the isolated probe
  on Core 2026.4.0/macOS with the already-installed wheel. The
  [HA OS startup probe](../experiments/haos/README.md) passed on the
  maintainer's Home Assistant OS 18.4 x86-64 instance (Core 2026.12.2, Python 3.14.10,
  `cp314-cp314-musllinux_1_2_x86_64`, SQLCipher 4.20.0 Community).
  Rollback journal and WAL cases both passed. The log confirms the native
  wheel ran in Core on that installation.
- Ordinary SQLite is ruled out for private persistence. A separately managed
  encrypted storage service would add deployment and trust boundaries. Keep
  the in-process candidate open pending the remaining HA OS checks, encrypted backup
  restore, temp spill verification, key lifecycle, and security review.

- The M02 candidate uses the
  [Home Assistant manifest requirements](https://contributors.home-assistant.io/core/integrations/manifest/#requirements)
  for automatic installation. The existing config flow remains unchanged.
  An opt-in test started with a clean Core 2026.4.0 environment on macOS ARM64
  and showed that opening TrackAtlas's UI flow installed 0.6.5, the entry
  loaded, and the synthetic storage probe passed. In a separate clean Proxmox
  HA OS VM, Core reported the package absent before TrackAtlas installation
  and version 0.6.5 after UI setup. The maintainer then created, locked and
  unlocked a synthetic vault through the panel, confirming installation and
  basic runtime operation on that VM. ARM64 HA OS runtime and release
  verification remain open. See [PROGRESS.md](PROGRESS.md) for deployment
  evidence.

### ADR-013 — MapLibre feasibility and no default basemap

- Status: Candidate pending map milestone (2026-12-16).
- `maplibre-gl@5.24.0` (BSD-3-Clause) rendered a local route and heatmap over a
  neutral background in the Codex in-app browser, using a handwritten in-memory
  style and synthetic GeoJSON. No tile, glyph, sprite, or style requests were
  needed. The experiment rejects map resource requests. The local distribution
  files measured 1,056,837 bytes of JS and 70,024 bytes of CSS before compression.
- HA's published custom-panel interface provides a dedicated host. No supported
  route/heatmap extension for HA's native map was established. MapLibre offers
  explicit [line and heatmap layers](https://maplibre.org/maplibre-style-spec/layers/)
  and separate control of map sources. Defer selecting or bundling a map library
  until real touch, WebGL availability, performance, CSP and distribution notices
  can be checked. M01 ships no map components, map data, or network integration.

### ADR-014 — Development baseline and validation

- Status: Accepted as a test baseline only (2026-12-16).
- Pin Python 3.14.2, Core 2026.4.0 through
  `pytest-homeassistant-custom-component==0.13.321`, and the corresponding
  HA frontend 20260325.5. Home Assistant's [tagged package metadata](https://github.com/home-assistant/core/blob/2026.4.0/pyproject.toml)
  specifies Python 3.14.2 as the minimum. The helper is MIT with bundled
  Apache-2.0 HA test code; Core and HA frontend are Apache-2.0.
- Ruff and mypy (MIT) check Python. TypeScript (Apache-2.0) type-checks the
  no-bundle JS. Playwright (Apache-2.0) runs the browser tests in CI. The
  package checks use Pillow (MIT-CMU) from the pinned test dependencies to
  verify the preserved PNGs. None of these tools ship with TrackAtlas.
- HACS layout and the custom-integration manifest are checked independently
  of marketplace listing and release metadata. The baseline pins and CI
  workflow do not imply a supported HA OS architecture matrix.

### ADR-015 — Bind the encrypted vault to the active HA administrator

Superseded for account eligibility and vault selection by ADR-017.

- Status: Implemented for synthetic M02 testing (2026-12-17); release
  verification remains open.
- The admin selecting **Create encrypted vault** explicitly opts into owning
  the vault. Creating it in the authenticated sidebar keeps the passphrase
  out of HA config flows, including on an existing M01 entry. Every
  operation checks the actual authenticated account and its current status.
  Being another administrator is insufficient. The generic M01 status
  command still exposes only integration availability.
- Secrets are accepted in bounded authenticated HTTPS request bodies, with
  direct loopback allowed for local testing. Credentials are passed through
  the binding's native key method so they are not interpolated into SQL
  text. Raw-key syntax is rejected. The pinned SQLCipher backend uses
  version 4 compatibility, page HMAC, zero plaintext header and memory
  temporary storage. See the [SQLCipher API](https://www.zetetic.net/sqlcipher/sqlcipher-api/).
- The public owner ID is stored beside the encrypted database and bound
  again inside it. Publishing the directory only after a checked encrypted
  write keeps owner identity and database together without a separate
  update to the HA config entry. A missing or damaged part fails closed.
  Reinstalling the integration does not reset ownership. No activity schema
  is introduced.
- HA executor calls handle filesystem and database work. The runtime
  serializes calls before sharing a connection across executor threads.
  The HTTP operation continues under HA ownership if a browser disconnects,
  so unload can wait for it and close the connection. Unlock attempts are
  spaced after failures. Status reads cannot extend the idle deadline.
- Synthetic tests exercised wrong credentials, admin and non-owner denial,
  revocation, lifecycle locks, and incomplete vaults. Core 2026.4.0’s
  configuration backup and startup restore preserved a closed encrypted
  vault and its owner binding without an integration-specific backup hook.
  The restored vault still required its own passphrase. A maintainer also
  reported a successful HA OS Supervisor restore on a clean Proxmox VM
  snapshot, with TrackAtlas operational and the saved setting preserved.
  See [PROGRESS.md](PROGRESS.md) for the scope of that check. Live-vault
  consistency and future private operations require separate evidence.

### ADR-016 — Explicit local HTTP option for LAN-only setups

- Status: Implemented for synthetic testing (2026-12-17).
- HTTPS stays the default. A direct private-LAN session can request an
  explicit, reversible HTTP exception from the TrackAtlas panel. The UI
  explains that HTTP exposes the vault passphrase, Home Assistant session
  and data in transit. Encryption at rest and owner-only authorization
  remain unchanged.
- The backend checks the effective client address and socket peer, plus
  the target hostname. It rejects plain HTTP on other connections,
  including requests using forwarding headers. Private addressing is an
  eligibility check, not a way to prove a network safe.
- During creation the opt-in travels with the owner's explicit consent.
  Existing vault settings can change only through the owner's authenticated
  session. The config entry stores a non-secret flag; the vault closes when
  the flag changes. Transport checks and policy changes share the vault
  mutex to prevent a queued HTTP unlock after the opt-in is revoked.
- See [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md#9-m02-vault-slice)
  for limitations and [PROGRESS.md](PROGRESS.md) for validation.

### ADR-017 — Give each Home Assistant account its own vault

- One administrator installs TrackAtlas. Active HA users can see the sidebar
  and create a vault for their own accounts. System-generated users cannot use
  the vault. The HTTP API chooses the vault from HA's authenticated user ID.
- Each vault has a separate encrypted database, owner binding, unlock state,
  idle timer, retry window and local HTTP choice. HA account deactivation or
  removal locks that user's vault. HA admins and privileged host processes
  remain part of the trust model.
- Legacy vaults retain their original location, owner and settings. The
  original owner can unlock with the same passphrase. No ciphertext rewrite,
  ownership transfer or version bump is needed. The backup test covers the
  new directory layout on Home Assistant Core. On HA OS, the maintainer
  successfully restored a Supervisor backup taken while both synthetic
  vaults were unlocked. See [PROGRESS.md](PROGRESS.md) for the scope.

### ADR-018 — Keep activity data and schema migrations inside the vault

- Schema v2 adds the activity tables to each existing SQLCipher database.
  Private records, source digests and indexes share the same encryption
  and owner boundary. Stable text IDs identify activities and labels.
  Ordered composite keys retain track, segment and point boundaries.
  Recorded instants use UTC Unix microseconds, date overrides are local
  ISO calendar dates, and unavailable measurements are SQL NULL.
- The encrypted source is a byte-for-byte BLOB. A per-vault unique
  SHA-256 digest supports exact duplicate detection. A trigger rejects
  in-place source updates, while foreign keys cascade activity deletion
  to dependent rows without deleting shared classifications. The schema
  includes unique name keys for classifications. Normalization, import
  and editing operations belong to subsequent milestones.
- V1 stores only the encrypted owner binding. The upgrade authenticates
  that binding before changing the file. DDL and `PRAGMA user_version`
  run in one explicit transaction, so an error leaves v1 intact. Versions
  outside the supported range fail closed. Keep an encrypted v1 backup
  before upgrading if you need to return to a v1-only build.
- The synthetic tests recovered after a writer process exited with a hot
  rollback journal and restored activity rows through Core's backup
  pipeline. See [PROGRESS.md](PROGRESS.md) for the runtime and evidence
  limits.

### ADR-019 — Receive one raw GPX file and commit it atomically

- Send the file as a raw same-origin binary HTTP body with a declared
  length. TrackAtlas reads only that bounded body and never calls
  aiohttp's multipart/form reader, which can create temporary files.
  Filenames are encrypted database values and are never filesystem paths.
  The endpoint rejects content encodings. HA's HTTP parser and any
  deployment proxy remain outside TrackAtlas's application limits.
- Use Python's ElementTree with a tree builder that rejects every DTD
  and caps nesting and the number of XML elements. Parse only GPX 1.0
  and 1.1 track points in their corresponding namespaces. Unrecognized
  extensions are excluded from normalized records. Timestamps require
  an explicit offset and support up to microsecond precision.
- Use SHA-256 of the original bytes with the existing encrypted unique
  constraint. Keep the duplicate check inside the same transaction as
  the activity, source, and geometry inserts. Different bytes are kept
  distinct in this slice.
- The vault mutex protects the executor write from a concurrent lock
  and the vault generation prevents an upload submitted before a lock
  from writing after re-unlock. HTTP responses contain only the outcome
  or a sanitized error. See [PROGRESS.md](PROGRESS.md) for test results
  and deployment checks still open.

### ADR-020 — Queue GPX batches as independent uploads

- The panel sends a sequence of individual authenticated requests. It
  retains only transient file handles and outcome labels in the browser.
  There is no multipart staging or batch-wide transaction. A malformed
  or duplicate file cannot roll back a successful file from the same
  selection.
- Replace the XML tree builder with direct normalization from XML events.
  Keep DTD rejection and parser limits. Raise the input caps to 16 MiB and
  150,000 points per file, while limiting the integration to two active
  uploads. The real Core and SQLCipher test stored two concurrent
  synthetic files at both caps. See [PROGRESS.md](PROGRESS.md) for the
  measured test environment and remaining HA OS validation.

- Raise the panel selection cap to 100. Preview and import still send
  one file at a time with the existing per-file and server concurrency
  limits. Oversized selections are rejected at the picker, and the user
  can clear the selection or pending preview without reopening the panel.

### ADR-021 — Stream explicitly requested original GPX bytes

- Select a file using an opaque activity ID in the POST body. Resolve
  that ID in the caller's unlocked vault and return the stored bytes
  as a non-cacheable attachment. The browser uses the original filename
  from the saved list. The request creates no plaintext server file.
- Bound the source read to the GPX import cap and allow up to two
  concurrent exports. The server holds vault serialization through the
  transfer, which has a 10-second network timeout so an already
  authorized stream cannot continue after a lock completes. The
  plaintext copy intentionally downloaded by the owner is outside the
  vault's encryption boundary.

### ADR-022 — Derive metrics from ordered GPX samples

- Use Home Assistant's uncached WGS84 Vincenty inverse helper so private
  coordinates do not remain in the process-wide cache used by the
  distance wrapper. Sum within segment boundaries and report unknown
  when a leg does not converge. No new dependency is required.
- Persist meters and integer elapsed microseconds in the encrypted
  v2 metrics table with algorithm version 1. Elapsed duration depends
  on the recorded endpoints and known timestamp order. No moving time,
  elevation adjustment or timestamp interpolation is used.
- Commit metrics together with new imports. For previous imports, an
  explicit owner action calculates missing metrics from the indexed
  point rows. This preserves the source and user metadata and avoids
  running an unbounded calculation during vault unlock.

### ADR-023 — Fingerprint fully timed normalized GPX tracks

- After checking the original SHA-256, compare a separate versioned
  SHA-256 fingerprint of ordered samples. The canonical binary
  representation includes track, segment, and point positions, UTC
  microseconds, coordinates, and the presence and value of elevation.
  Signed zero is canonicalized. No coordinate rounding or similarity
  threshold is applied. Require timestamps on every point, in
  nondecreasing order with a positive time span.
- Schema v3 stores the new digest only in the encrypted vault, with a
  nullable record for files excluded from normalized matching. It
  retains existing sources and metadata. A first-point index narrows
  v2 candidates without rereading original XML or eagerly fingerprinting
  every activity during unlock.
- Process at most eight previously unindexed candidates in the import
  transaction. Save comparison results for retry before accepting an
  upload whose check is incomplete. A confirmed match reports a distinct
  outcome and keeps the original import. Older duplicate records are
  retained if they already existed before the change.

### ADR-024 — Preview GPX without staging an import

- Reuse the authenticated raw upload handler, per-vault serialization,
  upload bounds, parser and metric calculations for preview. The
  preview calculation takes only GPX bytes and returns a bounded summary
  without an encrypted database handle. The HA HTTP test verifies that
  preview leaves the existing vault bytes and saved activity list
  unchanged.
- Keep valid file selections in browser memory until explicit
  confirmation. A changed selection or loss of vault access clears
  the preview. Confirmation submits the files to the usual import
  endpoint, which validates again and makes the duplicate decision
  against the current vault in the import transaction.

### ADR-025 — Edit activity metadata with a revision check

- Reuse the existing encrypted activity fields and revision. Save
  all editable fields in one update conditioned on the revision
  read when the editor opened. Reject stale updates and let the
  user reopen the current values. Original source, recorded points,
  metrics and fingerprints stay in their existing tables. The
  authenticated integration test compares these rows before and
  after editing and verifies byte-identical GPX export.
- Treat the date override as a calendar date, with an empty value
  clearing it. Preserve all recorded instants. Read notes only when
  opening an individual activity. The paginated list needs only
  the display name in addition to its existing summary.
- Bound metadata requests to 32 KiB and accept a name of at most
  255 characters and plain-text notes of at most 2,000 characters.
  Use the vault's existing authorization, transport and locking
  policy for both metadata reads and writes.

### ADR-026 — Keep classifications and activity links in each vault

- Use the existing encrypted classification and association tables.
  Normalize display whitespace and use an NFKC, case-folded,
  whitespace-normalized name key. Uniqueness is scoped to the vault
  and collection. Use stable IDs so renames preserve links.
- Hide archived categories and equipment from new assignments. Keep
  links already in place and let users remove them from an activity.
  Reject permanent deletion of any referenced label. Deleting a label
  never deletes an activity or unlinks it implicitly.
- Save links and basic fields in the same revision-checked transaction.
  When a supplied ID is missing, belongs to another vault, or would
  create a new archived link, roll back the entire save. An older
  metadata request that omits associations preserves existing links.
  Bound each collection to 200 labels and each activity to 50 links
  per collection. The synthetic integration tests exercise the
  transaction and access checks against real SQLCipher.

### ADR-027 — Apply bulk classification edits in one transaction

- Apply a single operation to one collection across up to 50 selected
  activities. Add takes the union with existing links, remove subtracts
  the chosen links, and replace sets the links to the chosen selection.
  An empty replacement clears the collection. Confirm remove and
  replace in both the panel and request validation.
- Carry each activity's current revision from the activity list. Check
  every revision inside the encrypted transaction before editing and
  increment revisions only for changed activities. This prevents a bulk
  edit from overwriting unseen changes and invalidates earlier individual
  editors. Tests verify that a late archived-link failure rolls back
  prior writes in the same batch.
- Reuse the vault lock and association validation, including the 50
  links per activity per collection bound. The panel selects activities
  from the current page and clears its draft when the vault locks.

### ADR-028 — Cascade confirmed single-activity deletion

- Require an explicit confirmation and the activity revision from the
  reviewed list row. Hold the existing vault mutex through the SQLCipher
  transaction. Delete the activity row so the existing foreign keys
  remove its source, geometry, metrics, duplicate fingerprint and links.
  Keep shared classification records. An injected failure in a child
  deletion verifies transaction rollback in the integration test.
- Reload the current filtered list after deletion and back up a page if
  needed. The panel discloses old copies and physical erasure limits
  before confirmation. The operation has no schema migration.

### ADR-029 — Filter by effective date inside the unlocked vault

- Use the explicit date override at Home Assistant local midnight, or
  the recorded first point timestamp. Leave activities without either
  undated. Use half-open local calendar intervals converted to UTC,
  with Monday-start ISO weeks and an inclusive custom end date in the UI.
  The test checks both sides of a daylight-saving boundary and a
  previous import whose recorded date is available from its points.
- Match alternatives within one classification dimension and combine
  dimensions with AND. Use existence checks so multiple associations
  do not duplicate results. Include archived labels and explicit
  unassigned choices. Use dated status, effective start and row ID
  for keyset paging. The filter request carries private search text
  in its bounded body. The query and its classification information
  remain scoped to the authenticated, unlocked vault.

### ADR-030 — Local route map and bounded activity geometry

- The M07 route workspace uses a local Canvas 2D layer so the first
  deployed layout can draw the normalized GPX data without a new runtime
  dependency, tile provider or native Home Assistant map hooks. The
  separate MapLibre feasibility result in ADR-013 remains relevant to
  later heatmap and basemap decisions.
- The panel reads the Home Assistant configuration already provided to the
  custom panel. Core 2026.4.0 exposes latitude, longitude and location
  name in its configuration response. An azimuthal equidistant
  projection preserves distance from that origin. The fit and drawing
  are limited to a 500 km radius. Without a configured origin the view
  uses the first route coordinate and omits the home marker.
- The existing authenticated, non-cacheable activity query offers an
  explicit option to include map geometry. This keeps calendar and
  classification filters shared and ties route selection to the current
  activity page. The vault applies its existing owner, transport and
  unlock checks before reading points in the executor.
- Display geometry keeps original segment breaks. For long activities
  it deterministically samples point indices and includes each segment's
  first and last points when within the output budget. The maximum is
  1,000 rendered coordinates per activity and 50 activities per page.
  If a segment count exhausts the output budget, the panel reports the
  limit. The database, source GPX and measurements are unchanged.
- Synthetic tests cover segment boundaries, eligibility, owner lock,
  point limits, and centering across the dateline. Whole-library map
  aggregation, distance-sampled heatmaps, and device performance checks
  remain open.

### ADR-031 — Filtered library map and distance-weighted heatmap

- Use the same SQL activity selection for the paginated list and map
  layers. The map query starts at the newest filtered activity
  independently of the visible list page. It returns up to 200
  matching activities and a limit indicator, with a combined route
  budget of 60,000 vertices. Draw coordinates remain separate from the
  immutable originals. Route selection uses the associated activity
  record even if it is outside the visible page.
- Heatmaps use normalized original segment points. Sampling accumulates
  spherical leg distance and emits a point every 25 m by default,
  interpolating position along the leg using the shorter longitude
  interval. A shorter final interval contributes its measured length.
  Consecutive identical points add zero distance and each segment starts
  fresh. The sample weight expresses approximate traveled meters rather
  than recorded GPS point frequency.
- Use one coarser spacing for the filtered selection when known distance
  would exhaust the 40,000 sample budget. An independent sample cap and a
  600,000-point input cap also cover missing metrics and many short
  segments. Process newest matching activities first and show when a
  display cap is hit. The browser bins visible weighted samples and
  normalizes color to the strongest visible bin at the current zoom.
  The legend describes the resulting relative intensity.
- Use the existing owner, transport, and unlocked-vault checks for both
  map modes. Map results have `Cache-Control: no-store`. The panel aborts
  superseded responses and clears the layer, hit targets, and activity
  records when locked. The renderer is local Canvas 2D with no map
  provider requests or additional persistence.
- A synthetic 51-activity API and browser test verifies coverage across
  list pages. Sampling tests cover distance invariance with added
  stationary fixes, antimeridian wrapping, segment gaps, and work limits.
  Large-library performance and HA OS behavior remain to be tested.

### ADR-032 — Opt-in OpenStreetMap raster basemap

- ADR-034 supersedes the basemap selector and session-only consent. The
  tile delivery and attribution decisions still apply.

- Keep the grid as the default. The Basemap menu requires explicit consent
  before loading OpenStreetMap. Consent covers the current unlocked panel
  session. The warning describes IP address, Home Assistant origin, and
  viewport exposure. Account changes, locking and panel reload clear consent
  and remove tile elements. Nothing is written to the vault or browser storage
  to remember the choice.
- Request only visible XYZ image tiles from the standard OpenStreetMap HTTPS
  endpoint. Let the browser honor cache headers and send the origin as the
  referrer. Display a visible copyright link while tiles are active. TrackAtlas
  does not send source GPX, overlay geometry, vault metadata or credentials in
  the tile URLs. The provider can infer the approximate area from the tile
  indexes, including when the view is fitted to imported activities.
  [OpenStreetMap standard tile policy](https://operations.osmfoundation.org/policies/tiles/)
- Keep the Canvas 2D route and heatmap layers. With tiles enabled, project
  overlays in the same Web Mercator space as the tiles, using the existing
  home-centered distance coordinates for the 300 km starting view. Panning
  and zooming can reveal geometry outside that area. Continue to use the
  original local projection for the grid. Require a configured
  Home Assistant home location within Mercator coverage for tile requests.
  This adds no map engine or backend dependency. The browser test intercepts
  tiles to avoid service traffic and uses synthetic GPX fixtures.

### ADR-033 — Initial view, map-center readout and route selection

- The 300 km radius is an initial zoom around Home Assistant's home
  coordinates. Reset map view returns to that center and zoom. The home
  pin returns to the center at the current zoom. Filter and layer changes
  preserve the camera. Routes and heat samples remain drawable beyond the
  initial view. Mouse-wheel zoom keeps the location under the cursor in
  place and leaves browser zoom shortcuts available.
- Display the current map center as localized latitude and longitude,
  calculated by reversing the active projection. Use the existing Home
  Assistant coordinates for the starting center. Clear the readout when
  locked. No reverse geocoding or location lookup is involved.
- Match route clicks to the rendered line. The selected route gets an
  outline and a separate action to open activity details. This keeps the
  map visible when selecting a route while preserving access to editing
  and original GPX export through the details drawer.

### ADR-034 — One basemap with remembered consent

- Remove the basemap selector. OpenStreetMap is the only basemap and
  loads automatically while the vault is unlocked after its owner
  accepts the disclosure once. Keep the neutral background available
  while consent is pending or when map imagery is unavailable.
- Store only the consent boolean in the existing per-vault Home
  Assistant options. The owner can revoke it from Vault settings.
  No coordinates, images, activity data or unlocking material enter
  the options. Older vaults start with consent unset, and each user
  makes their own choice. The existing vault lifecycle clears imagery
  on lock and account changes.

### ADR-035 — GPX calendar, import rules and bulk deletion

- Group the library by the original recorded date in Home Assistant's
  time zone. Show newest years and populated months first, with
  earliest recordings first within each month. Open only the latest
  year and month by default. Activities
  without recorded timestamps appear under Undated. Date filters
  continue to use the effective activity date.
- Start the read-only preview when files are selected. Require explicit
  confirmation to save valid files to the vault. Optional prefix
  removal matches the beginning of each filename and supports
  YYYY-MM-DD and DD.MM.YYYY date tokens. Live preview shows the activity
  name and the vault preserves the original filename and bytes. Year
  tags use the recorded local year, and the same rule can fill in
  missing tags in the existing library.
- Require explicit confirmation for bulk deletion. Individual
  selections include the revisions they reviewed. Select all takes a
  snapshot of the activities matching the current filters across pages.
  If that snapshot changes before deletion, ask the owner to review it
  again. Commit the deletion and dependent-row cleanup together.
- A map route click highlights the route and directly opens its
  read-only card, superseding the separate action in ADR-033. The
  activity library continues to provide editing and original GPX
  download. The export notice appears when starting a download.

### ADR-036 — Draw heatmap intensity along routes

- Keep bounded distance resampling in the vault and return each
  activity's recorded segments as separate paths. Include segment
  starts and skip stationary segments. The existing input and output
  limits also apply to this geometry.
- Draw continuous lines on the local canvas. Each activity contributes
  at most once to each rendered location, including GPX recordings
  that double back within one activity. Use five discrete colors from
  light gray (RGB 204, 209, 209) for one activity to red for five or
  more. Counts reflect
  overlapping GPX lines at the current zoom. The overlay has no
  dependency on map-provider data.
- Darken the existing basemap when Heatmap is active so lighter lines
  stand out. The tile source, consent and attribution are shared with
  Routes, which uses the original appearance. This supersedes the
  viewport-normalized blur in ADR-031.

### ADR-037 — Classification editing and confirmed detachment

- Categories, equipment and tags each use unique normalized names.
  The panel sorts by the Home Assistant frontend locale. Previously
  stored auxiliary fields remain in the encrypted schema for compatibility.
  Category editing exposes the optional route color. Equipment and tags
  remain name-only. Other auxiliary fields are excluded from editing.
- Route mode uses the first linked category with a valid color in normalized
  name order. Categories share a local swatch chart and can use the default
  map color. Heatmap and selected-route highlighting use their own palettes.
- Show a warning for labels attached to tracks. Require the reviewed
  link count before deleting a used label, and remove its associations
  in the same transaction. Increment affected activity revisions so
  an open editor cannot restore a deleted association with stale data.


### Zoom detail and optional local road matching

- Routes fetch a buffered, bounded area when the map is zoomed in. The
  overview stays visible during the request. Detailed runs keep original
  vertices and stay separate across GPX segments and out-of-view spans.
- Opening an activity fetches its whole route with a base simplification
  tolerance of 2 m so the first selected view retains road bends. The map
  quality multiplier and per-activity detail point budget still apply.
- The owner can choose a 1–1,000 km starting radius or fit the filtered
  geometry. These map preferences and the idle timeout save on change.
- Optional road matching uses Valhalla on the Home Assistant process's
  loopback interface and requires an administrator-configured port plus an
  explicit owner action. Requests send coordinates in the POST body over
  loopback. Matched geometry is version-4 vault data, separate from the
  immutable GPX. Low-confidence, disconnected and implausible matches
  fall back to recorded geometry. The heatmap uses shared matched geometry
  and still counts each activity at most once per rendered pixel.

### ADR-038 — Shared route palette and map-style outlines

- Replace the category swatch chart with the ordered 12-color route palette in
  `frontend/route-colors.js`. Its first entry defines the shared default Blue.
  Reuse category color persistence and normalized category-name precedence;
  introduce no per-activity field or migration. A missing or invalid color
  renders Blue. Valid legacy colors remain supported without palette coercion.
- The category picker preselects Blue for new entries and preserves existing
  values while editing. Reset continues to clear the category override.
  Accessible labels are localized in English and Finnish.
- Keep the existing Canvas 2D path for the route, outline and hit testing.
  Determine the outline from the actual map appearance, independent of HA's
  card theme. Sample the neutral grid CSS background on a separate one-pixel
  canvas to avoid reading back the route rendering canvas. OSM Routes tiles
  are light. Selected routes keep their assigned color with a wider outline,
  superseding ADR-037's separate selected-route color.

### ADR-039 — Color the active GPX route by relative speed

- Status: Accepted for M07 (2026-12-22), following the requested product
  behavior.
- Keep the existing moving average as the single denominator for the active
  route's segment-speed ratios. Derive segment speeds with the same accepted
  timed-GPS analysis and spike rejection used by the existing speed metrics.
  Draw the active route over the other routes with a uniform green base.
  Project valid leg endpoints onto the displayed path within 60 m in the
  map projection and color the intervening edges using the fixed ratio
  ramp. Accept only forward spans on the same display run and reject
  disproportionate lengths at crossings. Uncovered sections stay green.
  Rebuild the color geometry when the displayed path or speed data changes.
  The alignment affects rendering and hover only; speed analysis remains
  based on recorded positions and times.
- Apply this behavior to a map-selected route and an individually opened
  activity only when it belongs to the shared filtered activity set. A detail
  selection cannot bypass filters. Checkbox multi-selection does not replace
  the individually opened activity as the focus. Opening or closing details
  changes local selection without reloading route geometry. In heatmap mode no
  individual route is active. The legend and interactive ratio tooltip live
  with activity metrics, not as a floating map control.
- Remove the old selected-route color, width and shadow preferences, including
  their API action and UI. Remove only the legacy option keys on load and
  preserve other saved preferences. Do not persist derived speed legs; compute
  them from the immutable encrypted GPX when requested.
- The new renderer uses round Canvas joins/caps and the same map projection as
  the base path, including OSM's local tile projection. Unselected routes keep
  their existing styling. The selected route uses a black outline, subtle
  shadow and 1.5× stroke width; its center is speed-gradient colored when
  reliable speed legs exist, otherwise green. This supersedes ADR-038's
  selected-route center-color behavior while retaining its map palette for
  other routes.
- Evidence: all 234 tests passed, including ratio stops/interpolation,
  timestamp and spike fallbacks, focused route queries, legacy-option cleanup,
  and Chromium map/legend checks. Strict TypeScript, JavaScript syntax, Ruff,
  mypy and `git diff --check` passed. No dependencies or database migrations.
- Deployed Home Assistant, real-device and OSM live-service behavior remain
  unverified.

### ADR-040 — Share map and activity-list filters

- Status: Accepted for M07 (2026-12-22).
- Superseded for name/notes search by ADR-048; other shared filters remain.
- Keep one frontend filter state for map and activity-list requests. Activity
  name/notes search, date, rating, favorites, and classifications therefore
  select the same activity set in both views. The speed range remains a
  geometry-only map filter, so the activity list still represents the same
  underlying activities rather than only legs that intersect the range.
- An individually opened activity may become the active route only within the
  filtered set. Checkbox selection remains independent. Selection and detail
  close do not reload map geometry. Opening a listed activity additionally
  requests its focused route geometry so the map can fit the complete track;
  other visible routes are retained.
- Apply name/notes search from the shared filter state to both requests.
  Filter the current list locally during the debounce, preserve checked
  activities and their revisions across list refreshes so bulk actions include
  selected activities hidden by the current filter, and defer a list refresh
  while its activity editor is open. A pending list refresh is superseded by a
  later full list refresh.
- Reject the former unfiltered `focus_activity_id` map-query bypass. Focused
  route requests now apply the same filters as the activity list before
  returning geometry. No persisted data or migrations change.
- Evidence: all 234 tests passed, including map/list filter parity, search,
  checkbox selection, bulk edits, and route styling. Strict TypeScript,
  JavaScript syntax, mypy, Ruff and `git diff --check` passed. Deployed Home
  Assistant, real-device and live OSM behavior remain unverified.

### ADR-041 — Frame the map when opening a listed activity

- Status: Accepted for M07 (2026-12-22).
- Opening one activity from the list fits the map to its complete route bounds.
  Request focused geometry only for that activity; the API applies the same
  active filters before returning it, so focus cannot bypass filtering. Other
  visible routes remain rendered. Checkbox selection and closing details do
  not change the map camera.
- Keep the clear-filter action within the activity-filter accordion's bordered
  control group, aligned with the summary in collapsed and expanded states.
- At desktop viewport widths of at least 1280 px, cap the activity workspace at
  half the viewport and at 1000 px maximum, including its detail layout.
- Evidence: 84 browser tests and 70 GPX/API tests passed; Ruff, mypy,
  JavaScript syntax checks and `git diff --check` passed. HA deployment,
  real-device and live OSM behavior remain unverified.

### Scrollable activity library and monthly summaries

- The maintainer requested a continuous scrollable library instead of paging.
  Keep bounded authenticated API requests and follow cursors in memory; expose
  the complete list only after loading finishes so monthly totals are complete.
  Existing cancellation and lock clearing also apply between requests.
- Monthly summaries count matching activities once, sum known measurements,
  and show coverage for partial totals. Display elapsed time using the existing
  localized day/hour/minute formatter. Recorded calendar grouping is unchanged.


### Zoom-dependent geometry for both map modes

- Keep the buffered viewport query and include a quantized ground-space
  tolerance based on the canvas scale. The panel targets approximately
  half a CSS pixel and keeps the previous layer while requesting detail.
- Read recorded vertices and accepted local road matches before clipping.
  Simplify each visible run using Douglas–Peucker in Earth-centered
  meters. Preserve run endpoints and prioritize the largest deviations
  within the vertex and work budgets. Surface the existing geometry
  limit notice if a cap prevents full detail.
- Routes and Heatmap share the resulting paths. Heatmap ignores stationary
  paths and still counts each activity at most once per pixel. This replaces
  the fixed distance resampling in the overview. Road matching sends
  bounded chunks of recorded vertices to the configured loopback
  Valhalla service following an explicit owner action. Display
  simplification happens after matching and requires no schema migration.

### Owner-selectable map detail

- Save Fast, Balanced, and High as a per-vault display preference. Apply it
  to both map modes after authorization. Balanced keeps the existing tolerance
  and budget. Fast uses four times the tolerance and a 20,000-vertex layer
  budget. High halves the tolerance and retains the existing 60,000-vertex
  ceiling. Preserve the existing input bounds and use the same camera when
  reloading geometry after a change.

### Activity name search and selection

- Search the displayed name (or fallback filename) in memory within the
  loaded, filtered activity list. A query shows flat results and leaves
  the map and its filters alone. Clearing the query restores the calendar.
- Use effective-date descending order for any flat list produced by search or
  an activity-selecting filter; undated activities follow dated results.
  Preserve recorded-calendar ordering and month groups when the full list is
  unfiltered. Speed-only map geometry filters do not change the activity set.
- Keep row selections when switching between the calendar and search.
  The existing bulk editor reviews the selected IDs and submits the current
  revisions to the same vault transaction.
  Clear row selections on reload, drawer close, or vault lock.

### Shared activity selection for classification and deletion

- Select activities in the activity list. The bulk editor shows categories,
  equipment, and tags as toggleable badges, with no second activity picker.
  Apply one operation across the chosen collections in a single transaction.
  Replace changes only explicitly chosen collections, with an explicit badge
  to clear a collection and the existing remove/replace confirmation.
- The trash button shows the shared selection count and requests confirmation
  before deleting the selected IDs and reviewed revisions. Select All selects
  every activity in the calendar or every matching result when filtered,
  including across loaded pages. Bulk actions appear when at
  least one activity is selected. Bulk edits and both deletion modes use a
  1,000-activity bound and bounded request bodies. Each action stays atomic.
  The backend retains its filtered deletion and single-collection edit
  contracts for compatibility.

### Category icons

- Use the existing encrypted category icon field for identifiers from the
  bundled picker. A missing, unsupported legacy, or reset icon displays
  the default route symbol. Clients may omit the field when editing a name
  or color to preserve the saved icon.
- Activity rows use the first linked category with a valid icon, in normalized
  category name order. Category filters and badges use each category's own icon.
  The icon choice does not affect route colors or activity filters.

### Live activity filter badges

- The activity list has a separate name search. Its filter panel shows
  rating, favorites, category, equipment and tag badges, with no date
  controls or Apply step. Existing map date controls and shared backend
  filter semantics remain available.
- Apply each badge choice to the activity list. Keep the panel open across
  reloads and cancel superseded list requests so late results cannot replace
  the latest selection. Clear the panel and filter choices on vault lock.
- Show a broom next to the accordion when filters are active. Its badge counts
  active choices. Clearing keeps the accordion state and separate name search.

### Map speed filter

Superseded for Tracks mode by ADR-055.

- Read speed bounds only when the speed popover opens. Use the same activity
  selection as the map, ignoring the speed range and viewport so the scale is
  stable while the user adjusts it. Use the highest corroborated rolling
  speed from the normalized samples, then round up to a 5 km/h increment.
  Disclose when the existing map point budget limits the scan.
  Both handles move in 5 km/h increments.
- When the speed range is active, use timed recorded GPS legs for both map
  modes. Form separate runs for matching legs before clipping and simplifying.
  Use red strokes for matching routes in Tracks mode. Heatmap retains its
  density palette.
  The existing unfiltered rendering path does not read timestamps for speed
  calculations. Valhalla paths have no point timestamps and are used again
  when the speed filter clears. Keep the range in the unlocked map-view state.

### Activity speed cards

- Compute speeds when the owner opens saved activity details. Reuse the speed
  filter’s definition of a GPS leg and do not read timestamps for map or list
  rendering. Calculate moving average by weighting eligible leg speeds by
  elapsed time. The 1 km/h minimum suppresses GPS drift at a stop and the
  60-second interval limit avoids treating long recording gaps as movement.
- Share the same speed cards in the map popup and the activity drawer. The
  bounded read returns only the derived speeds and changes no activity data.
- The per-vault top-speed display limit defaults to 120 km/h and is enabled
  by default. For higher values, the normal card displays the configured limit.
  Activating the card flips around the center of the grid cell to reveal the
  actual speed. Activating the revealed card flips back to the limit.
  Reduced-motion mode switches faces immediately. Closing or changing the
  activity resets the reveal. Disabling the preference shows all top speeds
  and retains the configured limit. Moving average stays visible in either mode.

### Adaptive GPX top speed

- Analyze adjacent GPX points with horizontal Haversine distance. Retain the
  recorded order and split at missing or non-increasing timestamps and gaps
  over `SpeedConfig.max_gap_s` (60 seconds by default). Read optional dilution,
  satellite count and fix quality from the encrypted original on demand. They
  can make a local spike more suspect. GPX speed tags and elevation do not
  enter the calculation. The map speed filter retains its per-leg semantics.
- Detect one- or two-point round-trip excursions using their departure and
  return speeds and direct displacement. Apply a local median/MAD speed check
  to isolated high legs and retain short bursts supported by adjacent legs.
  The physical guard at 12,000 m/s is above terrestrial travel speeds.
- Report the highest rolling distance/time result over at least
  `SpeedConfig.window_s` (3 seconds by default) and twice the median sample
  interval. Use all available data for runs shorter than the window. Return
  the raw peak before spike rejection, retained-leg p99, number of rejected
  excursions or legs, retained run count and a sustained multi-regime flag.
  Moving average uses the retained legs above the existing movement floor.

### Map appearance preferences

- Save heatmap colors and the selected-track border and shadow as per-vault
  display options. They contain no activity data and require the unlocked owner
  to change them. Existing vaults keep the original heatmap ramp by default.
- Reuse the route palette. Interpolate custom heatmap endpoints in RGB over the
  selected number of intermediate steps. Each step represents one overlapping
  activity, capped at the final color. The selected-track shadow uses the border
  color; zero pixels disables it. Settings samples update during adjustment.
  Save committed changes automatically and serialize writes through the vault
  request queue. A newer pending change for the same preference supersedes the
  earlier pending value.
- Present the total number of heatmap colors (including endpoints) in settings
  and the legend. Keep the existing stored intermediate-step count and API
  unchanged; convert by two at the UI boundary so saved ramps do not change.

### Road-match status and coverage

- Keep rejected attempts in a separate encrypted table keyed by activity and
  travel profile. Schema v5 adds that table without rewriting existing match
  geometry. A failed match leaves any previously accepted geometry intact.
  Save the selected profile immediately and show the saved outcomes for the current
  filtered map. Match new tracks or retry rejected ones on explicit request.
- Share the geometry input budget across displayed activities. If an activity
  exceeds its share, take a bounded overview of the recorded path and show
  the geometry limit notice. A dense match cannot consume the full input
  budget before the next activity is read.
- The Valhalla app accepts allowlisted countries through its Supervisor
  options. TrackAtlas can download an app with default country selections.
  Use a separate graph directory per selection and combine matching-date
  extracts into a single Valhalla input with Osmium. Preserve the existing
  Finland directory and keep the listener on loopback.

### Encrypted GPX map caches and segment candidates

- The SHA-256 index identifies immutable GPX bytes before XML parsing. Filename,
  file modification time and editable activity revision do not identify
  uploaded bytes. The browser upload has no trusted modification timestamp.
  A renamed file hits the same digest, and changed bytes go through the existing
  normalized duplicate check. Import preview remains a separate read-only
  validation request.
- Vault schema v6 adds bounds and derived caches to SQLCipher. Upgrades build
  segment bounds from normalized points in the existing migration transaction.
  New imports write bounds, summary metrics and their balanced overview in the
  same transaction as the original. Other overview tiers and old-import
  overviews populate on demand. A derived row's activity ID binds it to the
  immutable source digest through the source table.
- Overview caches use the existing bounded Douglas–Peucker implementation.
  Cache identity includes tolerance and algorithm version. Reuse an incomplete
  overview only under the same limiting budget. Charge the same source-point
  count, including points dropped during display-gap screening, and preserve
  the truncation flag on hits. Version 4 invalidates previously cached
  overviews that might have stored the screened count instead. Detail rendering
  continues to clip original or road-matched geometry before simplifying.
- Vault schema v9 caches whether a complete, immutable source segment contains
  display gaps. Matched overview and detail requests can skip repeated screening
  for gap-free segments; segments with gaps are still screened to reconstruct
  their safe fallback paths. The encrypted cache is versioned with the display
  screening algorithm, populated only for complete segments, and deleted with
  the source segment. Replacing road matches does not change the source result.
- The speed card cache keys on the adaptive algorithm version, time-gap cutoff
  and rolling window. It reads original GPX on a miss to preserve quality
  fields. Slider maxima use the same validated peak calculation on normalized
  samples and follow its algorithm version. A cached partial scan can only
  serve the same scan budget and retains the limit notice.
  Active speed-range geometry
  still measures every adjacent eligible pair before display simplification.
  Editable labels and names do not invalidate geometry or speed caches.
  Foreign-key cascades remove derived rows when the source activity is deleted.
- Use overlap searches against authoritative encrypted segment bounds. A
  temporary R*Tree is populated at unlock if the SQLCipher build provides the
  module. The connection's verified in-memory temp store keeps the virtual
  index off disk, and temporary triggers follow imports and cascaded deletes.
  A build without the module uses indexed relational bounds. Date and map
  summaries still apply to whole selected activities. Bounds that span the
  longitude seam are conservative. For accepted road matches keep the prior
  read-and-clip path, since recorded boxes cannot exclude matched roads safely.
- Keep the existing reused connection, parameterized statements, batched point
  insertion, per-file transaction, cipher compatibility, rollback journal,
  and in-memory temp storage. Measurements do not justify changing page size,
  page cache, or durability settings.
- Keep the authenticated, non-cacheable JSON endpoint and existing Canvas
  renderer. Measure transfer, JSON parsing and rendering on Home Assistant
  before adding a delivery format. If payload size dominates, try a compact
  coordinate encoding on the same endpoint. MVT can fit later if tile BLOBs
  stay in SQLCipher and the route endpoint keeps owner and lock checks.
  PMTiles is a read-only range-request archive, which would add rebuilds and
  an authenticated archive-serving layer for an editable private library.
  [MVT specification](https://mapbox.github.io/vector-tile-spec/)
  [PMTiles concepts](https://docs.protomaps.com/pmtiles/)

### Corroboration for short speed peaks

- Screen isolated boundary legs against a one-sided local baseline when
  enough neighboring samples are available. For dense tracks, accept a rolling
  peak only when three meaningful timed legs support it without a large speed
  spread. Sparse tracks use their longer cadence-scaled window and require two
  timed intervals. A naturally short original run may provide a fallback when
  the recording otherwise has insufficient coverage. A fragment left by spike
  rejection cannot supply the fallback peak.
- The corroboration rule is relative to nearby recorded speeds. It does not
  set maximum speeds for particular activities. Bump the speed algorithm
  version so previously cached speed-card and slider values refresh from the
  saved tracks. This requires no additional schema change.
- For densely sampled tracks, check the neighborhood around each candidate
  for repeated large reversals in measured speed. A quiet-looking window
  inside a noisy stretch cannot establish the peak alone. The broader check
  uses the samples before other outlier filtering splits the recording.

### Valhalla trace sampling

- Reduce dense traces only for Valhalla requests. Place anchors after roughly
  15 metres of recorded travel and preserve bends between them with the
  existing shape simplifier at a 2-metre tolerance. Keep longer legs, original
  chunk endpoints, and the original gap check. If a match is rejected, render
  the full recorded chunk. This sampling does not feed speed calculations.

### ADR-042 — Split isolated unreliable legs in route display

- Status: Accepted for M07 (2026-12-23), following the requested map cleanup.
- Preserve original GPX bytes, normalized points, and activity metrics. Apply
  screening only to derived route geometry; never join the two sides of a
  rejected interval with a new line.
- For fully timed GPX segments, split on non-increasing timestamps and reuse
  the existing local speed-spike screen. Also split an interval only when its
  distance exceeds 5 km, its duration exceeds 60 seconds, and both values are
  more than four times the median of up to six neighboring legs on either
  side. This relative check avoids treating a consistently sparse recording as
  an isolated gap. Require at least two neighboring legs for that distance/time
  check. If a segment has missing timestamps, retain its existing display
  geometry rather than guessing where a gap begins.
- Apply the same rule to the cached overview, viewport detail, and speed-filter
  route paths. Bump the overview algorithm version so old cached geometry is
  rebuilt. Timestamp fields remain internal to the owner-authorized map query;
  no database migration or frontend dependency is added. Existing rounded
  route caps and joins continue to render the separate paths.
- Apply screening to saved road-match geometry as well: a saved segment can
  contain recorded fallback chunks with no timestamps of their own. Re-read
  its original timed points within the existing map input budget; if screening
  removes any source edges, render the screened source paths for that segment
  instead of the saved match. This prevents a road-match fallback from drawing
  a connector over an interval already rejected from the original route.

- Treat a leg of at least 10 km as an absolute display gap only when it also
  exceeds 60 seconds. Shorter long legs require a three-times local
  distance-and-time outlier check or membership in an unstable cluster of
  changing kilometre-scale, minute-scale intervals. A cluster must contain at
  least three such legs and show more than two-times median distance or time
  spread. This removes corrupt point sequences that the earlier 5 km/60-second
  rule missed while preserving consistently sparse recordings. Bump the
  overview cache version whenever these display rules change.

### ADR-043 — Derive and display GPX elevation profiles

- Status: Accepted for the activity-detail elevation feature.
- Preserve original GPX bytes, normalized elevations and existing distance,
  duration and speed calculations. Elevation gain and loss are separate
  reproducible derived values; they never modify source data.
- Require at least three plausible elevation samples and at least 80% valid
  elevation coverage. Split calculation and drawing at missing elevations and
  source segment boundaries. Apply a three-point median to each continuous
  elevation run, then a 3 m directional hysteresis before accumulating gain or
  loss. This suppresses isolated spikes and small stationary/barometric noise
  without connecting across recording gaps.
- Use the existing WGS84 Vincenty distance helper for the profile x-axis.
  If a leg prevents reliable distance accumulation, use point order and omit
  distance labels. Bound the cached profile to 700 samples and 250 separate
  paths; values are cached lazily in the encrypted SQLCipher vault using a
  versioned v7 schema table.
- Show whole-meter gain and loss tiles and a localized, responsive profile in
  both activity-detail surfaces. SVG paths remain split across source gaps;
  tooltips expose the plotted distance/point and filtered elevation. No new
  runtime dependency or plaintext persistence is introduced.
- Tests use synthetic points for flat, monotonic, noisy, incomplete and
  multi-segment tracks, plus migration and both detail views. Home Assistant
  deployment and real-device rendering still require separate verification.

### ADR-044 — Link elevation samples to the active map

- Status: Accepted for the elevation profile interaction.
- Cache the source latitude and longitude alongside each existing sampled
  profile point, preserving profile paths and their existing value pairs.
  Bump the elevation algorithm version to rebuild older encrypted cache entries.
  No timestamps or new persistent storage are needed.
- Desktop pointer and keyboard interaction select the nearest sample within a
  profile path. Hide the marker in gaps and on close, selection change or lock.
  Do not interpolate across gaps or change the displayed route. The marker
  uses original GPX positions and may differ from a road-matched map line.
  The map interaction is not supported on mobile.

### ADR-045 — Shade poster frame edges

- Status: Accepted for poster rendering.
- Keep the frame in the exported raster image and use a separate preview
  overlay at `z-index: 1000 !important` so it remains above the map layer.
- Originally, the shadow blended the right and lower frame edges 10% toward
  white. This is now configurable from 10% to 50% in 5-point steps, retaining
  10% as the default for existing styles. Preserve the selected base color on
  the top and left edges, and draw map attribution above the frame to keep it
  readable.

### ADR-046 — Configure poster pauses and route direction

- Status: Accepted for poster rendering.
- Return GPX timestamp gaps of at least 15 minutes with their duration and
  pre-pause position. The poster's quarter-hour duration control filters these
  candidates consistently for individual tracks and selected activity gaps.
- Place route-direction arrows one third into each drawable route section.
  Split at pause boundaries only when pause markers are active, and derive
  their angle from the rendered route geometry.

### ADR-047 — Filter existing poster map tiles for styles

- Status: Accepted for poster rendering.
- Use local CSS canvas filters on the already-authorized OSM tiles; do not
  add a tile provider or send route geometry to another service.
- Offer City Atlas, Graphite, Soft Pastel, Parchment, Ocean and Midnight.
  Raster labels remain part of the tiles and cannot be removed by these filters.

### ADR-048 — Keep activity name search local to the list

- Status: Accepted (2026-12-23); supersedes the search portion of ADR-040.
- Search displayed names in the complete in-memory activity list, without
  searching notes or changing the map. All other shared filters retain their
  existing behavior. This avoids requests and geometry redraws while typing
  or clearing the search.
- Include effective sort keys in calendar-ordered list pages so search results
  retain the server's effective-date order without another request. Keys and
  loaded activities are transient and cleared when the vault locks.

### ADR-049 — Keep the approved layout in one documented layer

- Status: Accepted (2026-12-24) on the `lovable/layout-refactor` branch.
- Keep design tokens and window layout in `frontend/panel-layout.js`, loaded
  as a second style element after the base rules in `panel.js`. Describe the
  patterns and the rejected alternatives in `docs/LAYOUT_PATTERNS.md`, so
  later changes follow one source instead of overriding rules ad hoc.
- Surfaces and text follow the Home Assistant theme; greens, tints and
  borders are derived from them. The panel keeps the Home Assistant font;
  the owner declined bundling a separate typeface.
- Base rules that the layer overrides are folded into it window by window,
  each step with the browser tests updated. Until then the layer maps five
  Home Assistant variable names to its tokens inside the panel only.

### ADR-050 — Use existing filters for classification totals

- Status: Accepted (2026-12-24), following maintainer feedback.
- Use the existing category and equipment filters to inspect matched activity
  totals rather than adding dedicated statistics views. Average distance is
  not required.
- The map summary remains bounded and reports when its activity limit is
  reached. This decision does not establish that other documented statistics
  requirements, including the last effective equipment date, are implemented.

### ADR-051 — Reuse complete map responses within an unlocked vault

- Status: Accepted for repeated map requests; first-load performance is not
  addressed by this decision.
- Keep at most two least-recently-used bounded map results in memory per open
  vault. Include request parameters and relevant geometry limits in the key;
  bypass this cache for focused, speed-bound and date-month queries. Copy
  results to isolate mutations and discard entries on database changes or
  vault lock and unload. Do not retain results computed in a transaction.
- The cache does not persist private data or change authorization. Database
  revision checks cover writes through the vault connection and committed
  writes by other connections. Confirmed deletions discard cached results before
  writing. Map cancellation waits for the executor before closing and clearing
  the vault.
- Synthetic CPU-only measurements suggest a reused process pool can accelerate
  geometry, while threads did not. No pool is included: real pipeline budgets
  depend on prior tracks, and process lifetime, private-data handling, memory,
  cancellation and end-to-end performance on the Home Assistant host have not
  been verified.

### ADR-052 — Calculate equipment and tag reports on demand

- Status: Accepted following the maintainer's Reports request; supersedes the
  dedicated equipment-report portion of ADR-050.
- Recompute report aggregates from current activities when requested, not on
  startup or import. This accounts for imports, edits, classification changes
  and deletion without an aggregate cache that could become stale.
- Reuse the versioned per-activity speed analysis inside the encrypted vault,
  adding moving time to new cache entries and lazily rebuilding older entries.
  Group by effective local date, count each activity once in totals and credit
  the full activity to every associated equipment item or tag. Undated
  activities are excluded from period reports and their number is disclosed.
  Equipment reports filter by category and tag; tag reports filter by category
  and equipment. Filters default to All and are hidden only when no
  corresponding labels exist. Filters select activities; all linked labels
  appear in the grouping. The latest year with data and All months are
  selected by default; only populated years and months are offered. All years
  includes all dated activities and cannot be combined with a specific month.
- Equipment usage omits the unassigned equipment row, while its summary still
  counts every matching activity once. Tag usage retains its unassigned row.

### ADR-053 — Keep panel translations in local JSON resources

- Store panel, category-icon and poster translations in local per-language JSON
  files, separate from Home Assistant's integration setup translations.
  Serve these files with the integration's local assets; fail visibly if loading
  fails. Keep a minimal bilingual bootstrap error in JavaScript so that failure
  can be reported even when the resources are unavailable.
- Load resources using fetch instead of JSON module imports to avoid imposing
  newer import-attribute syntax requirements. Device and Companion App
  compatibility has not been verified.

### ADR-054 — Update map metadata without reloading geometry

- Creating a classification does not change existing routes. Refresh the
  activity list after edits to classifications or activity metadata and apply
  its category-derived route colors to the existing map layer. Category color
  precedence remains identical to the map query. Do not fetch geometry solely
  for classification labels, colors, or unfiltered association edits.
- Reload the map when a changed value can affect an active filter, a date
  override changes the date bounds, or an older map request is still in flight.
  Keep the shared activity editor available from the map detail panel as well
  as the activity list, and clear it when the detail is closed or vault locks.

### ADR-055 — Filter whole routes by recorded speed

- In Tracks mode, match activities using their reliable recorded legs across
  the entire activity, independently of the current viewport. Draw matching
  activities normally, with their category colors, road-matched geometry when
  enabled, and the active route's existing speed gradient. The map summary
  describes the matching activities. The speed scan remains bounded and
  reports truncation when its input budget is exhausted.
- Keep Heatmap mode's existing per-leg speed filtering. The activity list
  continues to ignore this map-only filter.
- On mouse or pen hover, display the active route's accepted leg speed next to
  the pointer using the same speed data as the gradient. Hide the tooltip for
  missing or rejected samples and when the route is deselected or locked.

### ADR-056 — Panel language preference

Language scope superseded by the 2027-01-01 decision below.

- Save the panel language in the owner's existing integration options.
  Automatic mode is the default and follows the Home Assistant system
  configuration language; unsupported languages fall back to English.
  Explicit English, Finnish, Estonian, Swedish, Norwegian Bokmål, Danish,
  German, French, Spanish, Polish, Greek and Italian choices also control
  formatting and poster text. Treat Home Assistant's `no` as Bokmål.
- Allow changes only through the unlocked owner's settings. Apply saved
  preferences to the lock screen as well, and reset them between accounts.

### ADR-057 — Season highlights by equipment

- Season highlights compares each equipment item's best single activity in
  the selected year, rather than summing its activities. An activity contributes
  to every linked item; unassigned activities are excluded.
- Reuse activity distance, elapsed duration, moving average speed and elevation
  gain calculations and their existing encrypted caches. An unknown measurement
  is never treated as zero. Compute only the selected measurement on demand,
  and default to the latest year and descending measurement order.
- Include the winning activity's ID and name with each known value. For ties,
  retain the first activity in the existing descending activity-date order.
  Fetch its details on demand independently of map filters; only highlight
  geometry already present on the map.

### ADR-058 — Show equipment's last use while editing

- Show the latest effective date across all activities linked to an equipment
  item below its name when editing it, independent of map and report filters.
  An override takes precedence over the recorded start in the configured
  Home Assistant time zone. Distinguish unused equipment from equipment with
  associations but no known date.
- Calculate dates on demand when equipment management opens or refreshes,
  without persisting an aggregate. Ordinary classification requests do not
  perform this scan.


### Activity-level road matching preferences

- Store the owner's choice in the encrypted vault independently of the
  original GPX, category and derived geometry. Existing matches keep
  their display behavior. A missing choice waits for explicit assignment.
- Separate the control that displays accepted matches from the action
  that runs Valhalla. Query the matching queue by activity ID without
  joining the current viewport or returning source geometry.
- Check the preference revision before publishing an asynchronous match.
  A change away from and back to the same profile invalidates a request
  started before those changes. An exclusion remains reversible from
  activity details.

### TCX originals and normalized activities

- Vault schema v11 stores the original TCX bytes once in SQLCipher. Each
  activity keeps its own source row and a reference to a stable document
  ordinal. Existing row IDs and foreign keys continue to work for GPX.
- Downloading any member returns the exact original document. Deleting a
  member leaves the original accessible from surviving members. Deleting
  the final member removes the stored document from the active vault.
- TCX uses the same normalized map and analytics paths as GPX. Lap geometry,
  explicit track breaks, and gaps without a position stay separate. Indoor
  activities use declared lap summaries when available and have no map path.
  Keep all sensor data in the immutable source for future measurement views.
- Store import classifications and road preferences in the same transaction
  as each source. A multi-activity TCX document is atomic. The frontend
  starts any requested road matching only after the imports return
  successfully. An unavailable matcher leaves imported activities available.

### FIT originals and mixed ZIP imports

- FIT uses the MIT-licensed `fitdecode` decoder. The integration checks
  file type, integrity and record sizes before normalizing sessions.
- FIT and TCX share the encrypted document and membership tables under
  their existing schema names. GPX retains its current storage and
  duplicate detection. Each FIT or TCX document is imported atomically.
- The authorized preview unpacks one ZIP in memory and returns bounded
  entries to the browser. The browser reviews them through the ordinary
  preview and import endpoints. It never writes an extracted member to
  the filesystem. The archive itself is transient.
- FIT timer intervals only change chart presentation. Route analytics,
  raw timestamps and retained originals remain independent of that display.


### Cross-format suggestions before attaching sources

- Preview checks saved summary metrics and original route endpoints in the
  unlocked vault. It uses recorded start times, and compares either reported
  duration or the span of recorded timestamps so exports can handle pauses
  differently. Suggestions are bounded and advisory. The exact duplicate
  checks remain in the import path.
- Review skips a suggested file by default. Importing it separately requires
  including the file explicitly. Review preserves the existing whole-file
  transaction for recordings with multiple activities.


### Attached originals and measurement precedence

- Vault schema v12 stores additional originals once in SQLCipher, with
  member links to the existing activities. A primary activity can have
  one attached source per other supported format. Preview suggestions are
  revalidated in the attachment transaction. For a multi-activity document
  each member needs a distinct target, and all links are saved together.
- The primary source continues to own map geometry and derived analytics.
  The primary recording's measurements take precedence. Attached FIT then
  TCX can fill missing sensor series and summaries. Supplemental charts
  retain their original sample timestamps and display their source filenames.
- Attached files can be downloaded independently. Deleting the final
  linked activity removes its attached document from the active vault.


### Shared chart time across activity measurements

- Choose a single clock for timed elevation, speed and sensor charts.
  Prefer explicit FIT timer events, including those from an attached source.
  Otherwise use timestamp gaps and stationary runs of at least 30 seconds
  in the unsimplified GPS track. Detect stationary runs with the existing
  moving-speed threshold. Indoor recordings use gaps in their full
  observation stream, independent of individual sensors.
- Project original timestamps onto the shared clock. Synchronized cursors
  still use the original timestamps and recorded positions. Untimed
  elevation retains its distance or sample-order axis.
- Use straight lines between measured heart-rate endpoints across dropouts
  of up to 10 seconds within a recording section. Keep longer dropouts
  and recording breaks visible. The displayed clock and lines leave
  the original files, summary durations and analytics unchanged.


### Source speed and FIT active calorie estimates

- Keep reported speed separate from GPS speed analysis. Use the FIT
  session maximum when available, otherwise the maximum of a complete
  set of reported lap values. TCX uses the reported lap MaximumSpeed.
  Activity details use the reported value in the top-speed tile and fall
  back to the GPS-derived maximum when the source provides no value.
- A FIT estimate subtracts resting energy for the device's timer
  duration from reported total calories. Resting energy uses the
  Mifflin–St Jeor formula with a 1.2 factor. Require a complete FIT
  profile and a valid timer duration. Prefer explicitly recorded active
  calories. Omit an estimate that would be negative.
- Evaluate the estimate while reading the retained encrypted original
  for activity details. Profile inputs are transient. Only the derived
  estimate is returned, with its source identified as an estimate.

### Route planning and local vector maps — 2026-12-29

- **Accepted product direction:** integrate manual route planning with passive
  filtered activity history in TrackAtlas. Plan on a local OSM-derived vector
  map with independent history and gate/barrier toggles, surface-aware
  routing and drag-to-insert waypoint editing. Keep plans separate from
  recorded activities. Automated unvisited-road preferences and round-trip
  optimization follow once network coverage is reliable.
- The maintainer accepts a Finland storage planning budget of 20 GB including
  build/update overhead. This is an estimate, not measured deployment evidence.
- **Pending technical decision:** evaluate MapLibre, custom Planetiler tiles
  and locally served PMTiles with the existing local Valhalla app. The prior
  MapLibre feasibility experiment and current Canvas renderer do not establish
  production suitability. Validate tile schema, routing constraints, resource
  use, deployment and licenses before selecting dependencies or adding a
  second routing engine. No change to encryption, owner access or local-first
  requirements.
- See [ROUTE_PLANNING.md](ROUTE_PLANNING.md) for requirements, candidate
  references and RP01–RP06 exit gates.

### Reproducible map assets and HA OS backups

- Route planning must keep large public OSM downloads and generated tiles/
  graphs separate from the backed-up encrypted private vault and app settings.
  Use the Supervisor app backup exclusion mechanism as the preferred
  candidate, with a dedicated public-data directory and a safe migration
  of existing Valhalla graph directories.
- Retain small recovery settings and network version metadata. Redownload or
  rebuild missing public artifacts after restore; preserve saved geometry and
  identify stale network-dependent coverage. Verify actual archive contents
  and restore in HA OS before claiming backup exclusion works.
- See [ROUTE_PLANNING.md](ROUTE_PLANNING.md#home-assistant-os-backup-and-restore-policy).

### RP01 candidate vector-map pipeline — partial evidence

- Use the isolated [RP01 spike](../experiments/route_planning/README.md)
  to evaluate Planetiler's custom YAML schema, MapLibre GL JS 5.24.0 and
  PMTiles JS 4.5.0. Public road surface values remain independent of
  highway/track purpose; retain unknown tags rather than inferring them.
  A read-only local archive keeps public maps separate from private
  overlays. Candidate licenses: MapLibre and PMTiles BSD-3-Clause,
  Planetiler Apache-2.0, Valhalla MIT; review transitive notices and OSM
  ODbL attribution/distribution requirements before production use.
- Socket-free tests passed for style construction and the HTTP range
  handler, including fixed paths and actual requested bytes. The local
  Valhalla probe contract passed synthetic stub tests only.
- **Pending:** actual package installation (including lockfile), schema
  compilation, real vector tiles, MapLibre rendering, network capture,
  routing behavior, resource measurements, HA deployment and backup
  verification. Environment restrictions prevent those checks. This is
  not a renderer/engine selection or approval to add runtime dependencies.

### RP01 synthetic archive evidence

- The maintainer built and rendered a synthetic PMTiles archive with
  Planetiler 0.12.0-SNAPSHOT and the pinned MapLibre/PMTiles candidates.
  Decoded z16 MVT features preserve the test fixture's surface, highway,
  tracktype, smoothness and barrier/access attributes. Missing surface
  stays absent. Both map styles pass the installed style validator.
- Retain the tested image digest for the real-data spike; the SNAPSHOT
  build is not yet a production choice. Real-data coverage, browser
  network/interaction tests, resource use and routing remain open.

### RP01 real-data archive evidence

- The pinned candidate pipeline successfully generated and visually
  rendered a small Nuuksio map (1.365 MB, 1,419 addressed tiles).
  Decoding confirmed useful surface/track/access/barrier attributes
  in real MVT data. Keep this direction for further validation.
- Explicit regional tile bounds are needed when the source includes
  complete ways extending beyond the crop. Validate the corrected
  bounds and the remaining map, routing and deployment gates before
  adopting a production pipeline. Full basemap layers/labels are deferred
  to RP02, not claimed by the spike.

### RP01 synthetic routing evidence

- The existing pinned Valhalla image (3.9.3-266e7d5da) successfully
  served local motorcycle routing and edge-walk trace attributes.
  In the synthetic parallel-road case, baseline and avoid-unpaved
  chose the paved detour; adventure chose the shorter gravel road.
- Continue evaluating this engine rather than introducing another
  dependency now. One synthetic result does not establish strict
  gravel-only, exclusion of unknown surfaces, access correctness,
  or real-world route quality; those checks remain open.

### RP01 real short-route evidence

- Valhalla 3.9.3-266e7d5da successfully routed and returned edge-walk
  attributes on a 542 m real Nuuksiontie route for all three profiles.
  A different pair of road points in the same small extract returned
  442. Keep routing and map coverage boundaries distinct in the spike;
  use a wider graph sample to test whether missing connecting roads
  explain the failure. No confirmed root cause or new engine choice.

### RP01 wider-graph routing evidence

- Increasing the public graph extract from the small Nuuksio crop to
  the surrounding region resolved the original no-path case. All three
  profiles produced the same 14.635 km paved route with successful
  traces. Preserve adequate graph coverage around map areas; do not
  treat a cropped graph's failure as proof of engine limitations.
- The builder reported 172 restrictions exceeding max vias. The impact
  and actual access/turn correctness remain open. Real-data gravel
  behavior, strict constraints and HA OS suitability are not yet proven.

### RP01 surface preference versus strict constraint

- Real paved-to-gravel destination: all three motorcycle profiles used
  gravel. The [Valhalla route API docs](https://valhalla.github.io/valhalla/api/route/api-reference/)
  describe exclude_unpaved as allowing unpaved start/end sections and
  use_trails as a preference. Do not equate either with a strict surface
  rule. The observed case is consistent with the documentation, not
  evidence of a true paved-only or gravel-only routing mode.
- Keep soft preferences separate from strict rules in RP04. Strict
  routing must verify known surface/access over the returned geometry
  and never relax constraints silently; rejecting an invalid result alone
  does not prove no compliant alternative exists. Investigate engine-level
  custom costing if strict search cannot meet requirements. No new engine
  selected at this point.

### RP01 private access and normalized surface limitation

- In the synthetic batch, Valhalla rejected destinations beyond the locked
  gate and on the prohibited path. It allowed access=private way 105 to
  its endpoint and reported paved_smooth even though the source surface
  was absent. All three profiles behaved identically in this case.
- Keep Valhalla as a candidate for ordinary routing, not authoritative
  source-tag semantics. Use matching OSM dataset provenance and raw
  access/surface/barrier metadata for strict validation and composition.
  Do not permit a private destination exception to bypass project rules.
  A compliant alternative route requires constrained search, not just
  rejection of the first invalid result. RP04 must validate that capability
  before exposing strict modes. Turn restrictions and complete coverage
  remain separate unresolved checks.

### Route planner: per-leg mode and explicitly drawn geometry

- The maintainer requires independent routing mode selection between any
  pair of waypoints, including arbitrary user-drawn geometry when the road
  network cannot provide a route. Implement this in RP03 rather than as
  a future optional feature. The default mode applies to new legs only;
  edits to existing legs are local and keep the other modes intact.
- Start with point-by-point free drawing using exact user coordinates,
  no snapping or routing-engine requests. Preserve its provenance and
  geometry during edits, save/reopen, network updates and GPX export.
  Manual drawing is not automatic fallback, permission or verified access;
  warnings and unknown surface/time status remain explicit. RP04 retains
  strict routing validation independently of intentional manual drawing.

### RP01 live map rendering evidence

- The corrected regional PMTiles rendered successfully across phone,
  tablet and desktop Chromium viewports. Touch/mouse gates, dark map
  and zoom passed; all observed archive requests used the local service,
  with HTTP 206 reads, zero external requests or page errors. Initial
  readiness 343–453 ms on the maintainer's Mac. Keep the explicit
  regional bounds and same-origin local tile delivery approach.
- These are emulator results and a limited map schema, not complete
  mobile device/HA OS compatibility or country-scale performance.
  Wider-region resource measurement and deployment/license review remain.

### RP01 decision — production map direction

- Select MapLibre GL JS 5.24.0 and PMTiles 4.5.0 as tested renderer/delivery
  baseline, Planetiler custom schema as tile generator and existing local
  Valhalla as ordinary routing engine. Pin released production versions
  after compatibility and notice review; the tested Planetiler digest is
  a SNAPSHOT, not automatic production approval. Preserve OSM attribution
  and source-tag semantics. The full planner remains gated by RP03/RP04.
- Basis: actual synthetic and regional tile/graph builds, decoded raw tags,
  successful local browser tests at three viewports (343–453 ms; no observed
  external requests), real routing and quantified limitations of Valhalla.
  Wider 23.49 MB public input produced 30.34 MB map and 42.51 MB graph;
  sampled build RAM 868.7/303.3 MiB on the 6-vCPU ARM64 VM. Sampling is not
  exact peak or country-scale evidence. See experiment README and PROGRESS.
- Initial RP02 deployment choice: extend the existing optional local app
  rather than add a second mandatory app; share the public OSM source and
  manage reproducible maps/graphs under the excluded cache. Run heavy
  generation outside Core, use a local range service and authorized Core
  endpoint. No privileged container or Docker socket requirement. Validate
  stable Java/Planetiler packaging, process lifecycle, local transport,
  resource limits and backup exclusion on HA OS; retain build-elsewhere
  option. Keep existing private vault and app settings outside the cache.
- Preliminary licenses reviewed: [Planetiler Apache-2.0](https://github.com/onthegomap/planetiler/blob/main/LICENSE),
  [Valhalla MIT](https://github.com/valhalla/valhalla/blob/master/COPYING),
  installed MapLibre/PMTiles BSD-3-Clause and transitive npm package license
  metadata (MIT/ISC/BSD/Apache alternative). [OSM ODbL](https://www.openstreetmap.org/copyright)
  remains separate from TrackAtlas code, with attribution and applicable
  data distribution obligations. [Supervisor backup exclusion docs](https://contributors.home-assistant.io/apps/reference/configuration/#backups)
  identify the candidate mechanism, not proof it works for this deployment.
  Complete actual bundle/image license and notice review before release.

### RP02 decision — public cache migration and backup boundary

- Keep the existing app slug and loopback endpoint. Version 1.2.0 moves
  all 15 known country combinations from `/data/<selection>` into
  `/data/map_cache/<selection>` before the routing service starts.
  Preserve the container's existing logical `/custom_files/<selection>`
  path so the graph configuration can continue to reference it.
- Preflight every supported source and destination, fail on conflicts
  or invalid directory paths, and rename on the same filesystem rather
  than copy. A stopped migration can resume at the next startup. Do not
  automatically delete either copy in a conflict or move unrelated data.
- Declare only `map_cache` and `map_cache/**` as Supervisor backup
  exclusions; leave options and unique settings outside. Future public
  maps and scratch files use this boundary; source/build metadata and
  private data must stay outside. Use the existing container Python
  runtime (explicitly installed) and standard library only.
- Local tests cover migration and packaged manifest, not live Supervisor
  filtering, graph reuse or restoration. Require the actual HA OS test
  before relying on backup exclusion; a rollback to 1.1.0 needs deliberate
  cache migration. No vault schema or private-data flow changes.

### RP02.2 decision — versioned Finland map candidate

- Use the published Planetiler 0.12.0 multi-platform image digest
  `sha256:299c15ae274958c668d5b8fce4c162582becf7c944e7639865dc44006c996e2c`
  from the [upstream registry](https://github.com/onthegomap/planetiler/pkgs/container/planetiler).
  This replaces the RP01 SNAPSHOT for this candidate only; live build and
  HA packaging/notice review remain pending.
- Maintain a separate version-1 country schema so the regional RP01
  fixture remains reproducible. Add major roads at z6; preserve road
  surface/access/track classification and gates independently. No
  inferred surface or access permission. Road-centric cartography,
  not a finished all-purpose basemap.
- Build on the development host using one read-only public PBF source,
  an isolated container without networking, limited CPU/RAM and an
  output directory outside the repository. Record SHA-256 of source,
  schema and artifact and available replication metadata; do not assume
  a source download date establishes the exact snapshot. Stage results
  and retain earlier versions. A map is ready only after the actual
  PMTiles decoder and metadata/sample validation succeeds. Manifest
  remains outside the public cache. This is a preparatory implementation
  for the RP02.5 app build/update workflow, not an existing HA service.
- Declare already installed transitive BSD-3-Clause packages
  @mapbox/vector-tile 2.0.5 and pbf 4.0.2 explicitly as dependencies
  of the isolated experiment for actual MVT inspection. No new Core
  dependency or production asset bundling in this slice.

- RP02.2 host build evidence: release 0.12.0 successfully created the
  full Finland candidate (1,991,949,949 bytes; 4,816,278 addressed
  tiles, z6–16). Country inspector passed independently. Maintain the
  selected pinned image for this candidate. Sampled resource limits
  were sufficient on the Mac; retain the conservative free-space
  budget until graph/update and representative HA OS tests.

### RP02.2 correction — usable country zoom pyramid

- V1 browser checks passed at detail zoom but manual zoom-out showed
  bare roads and then empty canvas. Promote the country profile to
  version 2 with z4–16 coverage and earlier contextual layers and
  road classes, without changing original access/surface tags.
  Use the dated v1 output as a measured baseline; retain its artifact
  until v2 succeeds. Do not equate visual continuity with routing.
- Clamp view minimum to the actual archive header; low-detail maps
  are intentional, disappearing approved coverage at the zoom-out
  limit is not. Regional RP01 archives remain supported in the
  preview. Require actual country v2 build, tile inspection and
  zoom-out/zoom-in browser regression before proceeding.

### RP02.2 correction — map context and names

- V2 build and inspection succeeded but maintainer reports sparse overview
  and absent place names. Include OSM coastline lines and named places
  in v3; draw road labels at high zoom, with road-class width independent
  of raw surface. Use system-local glyphs supported by installed
  MapLibre, no glyph URL and no external fonts. Preserve v1/v2 archives.
  Do not misrepresent coastline lines as filled oceans. V3 live build,
  rendering and graphical quality pending.
- Show actual archive schema version in preview; optional --preview
  starts newly built validated file, avoiding accidental old-path reuse.

### Route planner — local address search

- Maintainer requires address/place search as a core RP03 capability.
  Build a local public OSM search index with matched snapshot provenance;
  no external geocoding by default (search locations are sensitive).
  Choose result to center/highlight, explicitly confirm waypoint
  insertion; no unsolicited route edits. No persistent private query
  logs/history, lock clears search. Validate index technology, actual
  address coverage, ranking, performance and mobile UX in RP03.

### RP02.2 correction — unpaved road color

- At maintainer request, display known gravel and other recognized unpaved
  surfaces in the same brown (light) / amber (dark) color and a single
  Gravel / unpaved legend item. Preserve raw OSM tags and unknown surfaces;
  this is a visual grouping, not a gravel-only routing classification.
  Road type, width, track grade and access remain independent of surface.

### RP02.2 correction — gravel stroke width

- Refine the previous color grouping: retain the common brown/amber
  palette, but draw gravel and fine_gravel at 80% of the normal road-class
  stroke width, with distinct same-color legend samples. This is a
  maintainer-requested visual heuristic based on local observations, not
  a physical-width estimate or a change to OSM tags, access or routing.

- Finnish legend terminology: Hiekkatie for the thinner Gravel category,
  Soratie for the wider Other unpaved category. This is a UI naming
  preference, not an OSM material/width reclassification; original tags
  stay visible in details. Apply when the planner is localized.

- Add a dark 1.6 CSS-pixel wider casing behind the brown/amber Other
  unpaved ordinary roads for clearer separation. Tracks and paths keep
  their existing dash patterns; a wider dashed casing would not align
  with the inner stroke. No changes to routing or source attributes.

### RP02.2 correction — unified unpaved styling restored

- Maintainer found both large and small roads under Other unpaved in
  practice. Supersede the width, casing and separate Finnish legend
  experiments: use identical colors and widths within each road class,
  and a common legend item. Do not equate surface tags with road size.
- Surface coverage is a separate data-quality problem. In six public
  z14 tile neighborhoods, 5,596 ordinary-road feature occurrences lacked
  surface and 24 had unrecognized surfaces, out of 15,984. Investigate
  Finland-specific public sources (MML Maastotietokanta, Digiroad or its
  successor) for reconciliation and provenance, subject to licensing,
  accuracy/coverage and spatial matching validation. No new data source
  or inference adopted yet.

### RP02.3a decision — Finnish road attributes and condition

- Maintainer approved adopting Digiroad and public road-condition data.
  Pilot the enrichment before authenticated local tile delivery (now
  RP02.3b); the remaining RP02 production gates are unchanged.
- Select Kanta-Häme (Tervakoski–Riihimäki and surrounding road network)
  as the initial public regional pilot.
- Use Fintraffic Digiroad 2/2026 as the first surface/width/seasonal
  attribute candidate (CC BY 4.0 per official data instructions). Also
  evaluate Väylävirasto Päällysteiden kunto at published 100 m intervals
  and Soratieluokka. Verify separate dataset licenses, vector retrieval,
  observation dates, coverage and actual matching accuracy before use.
- Keep surface, width, measured condition, OSM smoothness/tracktype,
  seasonal risk and access independent. No gravel quality inferred from
  importance class; preserve unknown, conflict and partial coverage.
  Present condition separately as a default-off local layer; do not
  change current routing costs. RP04 may evaluate condition-aware costs.
- Keep public downloads/build artifacts outside backups under map_cache,
  with small attribution/version manifests retained. Preserve OSM-only
  operation with explicit status; no private data or online lookups.
  No implementation, data acquisition or license changes in this decision.

### Route planner — optional roadworks overlay

- Maintainer requested roadworks visibility. Fintraffic Digitraffic's
  documented simple GeoJSON ROAD_WORK endpoint and CC BY 4.0 terms are
  suitable candidates. Actual response coverage, timing, geometry and
  rate limits remain to be verified before implementation.
- Treat notices as a changing public overlay, not baked-in map data.
  Explicit network opt-in, fixed nationwide backend feed, public cache
  excluded from backups, no private route/view-dependent queries, clear
  freshness/validity and source attribution. Default-off map toggle.
- Plan RP03–RP04 follow-up: display notices, locally warn about affected
  planned routes and evaluate avoidance of verified applicable closures.
  No silent route edits, no claims of complete coverage, no RP02 scope
  expansion. Basic local planner remains usable offline.

### RP02.3a — initial public regional pilot

- Use fixed public bounds 24.40,60.68,24.91,60.87 for initial regional
  measurements. Prefer bounded public OGC Features collection downloads
  from Väylävirasto over downloading an entire country archive for the
  first pilot. Digiroad API snapshot is frozen as of September 2026,
  not verified identical to the separate 2/2026 release. The pavement
  condition collection describes the 2025-12-31 snapshot. Also inspect
  annual state-road frost damage inventory separately from gravel class.
- Use an intentionally regional local metric approximation and fixed-cell
  index, 10 m fragments, continuous aligned projection coverage within
  5 m / 25 degrees, reject ambiguous source and parallel OSM candidates.
  Reciprocal check sampled at three points; thresholds/accuracy are
  unverified against actual roads, not a production matching guarantee.
- Surface mapping is conservative: 1/2/10/20/99 paved, 40 unpaved;
  30/50 and other codes unknown. Preserve raw attributes and conflicts;
  no changes to route costs, access, OSM source or tile archive.
- No new Python dependencies. Use existing Osmium Docker workflow and
  standard library. OGC downloads, license review, live extraction and
  map overlay remain pending; do not present candidate output as
  confirmed road attributes or close RP02.3a.

- CRS acquisition refinement: accept explicit known CRS84 and legacy
  EPSG:4326 names for default GeoJSON responses, as described in
  [GeoServer's OGC API documentation](https://docs.geoserver.geo-solutions.it/edu/en/ogcapi/features/filtering-extracting.html).
  Verify WGS84 coordinate ranges and regional extent before dropping
  the legacy declaration from normalized GeoJSON. Record source CRS
  names in the manifest; reject unsupported declarations and axes
  instead of guessing transformations. Actual provider response is
  pending host validation.

- Host validation subsequently showed valid longitude/latitude geometries
  beyond the exact query rectangle in all six collections. Supersede the
  requirement for every feature bbox to intersect the pilot: preserve
  source features and report overlap/outside/null counts, enforce WGS84
  ranges and check for clearly reversed Finnish axes separately. Retain
  exact local OSM clipping and the existing 5 m source matching margin.
  A successful download does not establish matching coverage.

- Reuse verified public source snapshots for failed downstream pilot
  runs rather than requesting unchanged data again. Explicit reuse
  validates the original OSM input hash, region, collection identities,
  file sizes and checksums, and copies to a fresh working directory.
  Preserve acquisition metadata and unavailable-layer errors. No reuse
  of unverified generated OSM or candidate geometry artifacts.

- The completed regional acquisition contains surface codes 1, 3, 4 and
  99. Replace the old code scheme with the newer one described in
  [Fintraffic-hosted report 272](https://www.fintraffic.fi/sites/default/files/2025-03/Raportti-272-Yksityistietiedon-tietomallit.pdf)
  and [report 278](https://www.metsateho.fi/wp-content/uploads/Raportti-278-Yksityistietiedon-tietolajit-ja-mallit.pdf):
  1/2/99 paved, 3 unpaved, 4 mixed/unknown; 99 does not identify asphalt.
  Do not assume missing rows mean unpaved. Treat this mapping as a pilot
  interpretation until the exact snapshot and sample roads are validated.
  Store raw codes and separate conflicts; no production routing change.

- Visual QA uses the existing local Finland PMTiles map with a separate
  loopback development page on port 8766. Verify matching OSM snapshot
  and archive hashes; recalculate with the current code mapping. Include
  unmatched and rejected fragments in compact regional GeoJSON; only
  merge adjacent pieces with identical diagnostic properties. Compare
  baseline, accepted additions/conflicts, surface-match status and raw
  source geometry, with an independent default-off condition overlay
  and width details. No production tile rebuild, routing cost changes,
  private data, or network fallback. The regional GeoJSON is temporary
  QA data, not a scalable nationwide map architecture.

- Maintainer feedback (2026-12-29): Tervakoski pilot data quality is
  acceptable for continuing development. Defer refinement of map colors,
  road markings and other cartographic details to a later iteration.
  This is qualitative regional feedback, not a waiver of licensing,
  nationwide scaling, matching accuracy, browser or production gates.

### RP02.3a — nationwide feasibility and cartographic follow-up

- Retain the proven six OGC collections for a resumable public experiment;
  use a single filtered Osmium GeoJSON sequence and disk-backed SQLite
  R-tree, then fixed half-degree x quarter-degree public query cells with
  capacity-driven subdivision. Process sequentially with 0.5 s delay per
  page; sample Helsinki, Tervakoski area and Inari before full processing.
  The separately published Digiroad nationwide release is not assumed to
  match the OGC snapshot; assess offline bulk acquisition if API throughput
  or provider usage limits warrant it. Exact supplemental dataset licenses
  and redistribution review remain open; no redistribution or production use.
- Use per-region latitude scaling, a query halo, reciprocal 10 m road
  index margin and half-open region clipping to avoid double counting or
  ignoring parallel competitors at seams. Checkpoint verified collections
  and gzip candidate shards, keep original attributes, aggregate clipped
  lengths rather than duplicated features. Preserve OSM-only map and routing;
  no private data, runtime network lookup or HA cache/backup change. National
  tile packaging follows measurement instead of sending all GeoJSON to a browser.
- Maintainer requested visible national boundaries and wider road-condition
  strokes. Country schema v4 adds tagged OSM level-2 administrative boundary
  ways at z4+, dashed neutral violet-gray in both themes. Older v3 remains
  usable without boundaries. Condition overlay alone becomes thicker; no
  change to original road classification, colors, or routing. Full source
  border coverage and visual verification remain pending host rebuild.

- National acquisition correction: explicit `crs: null` can be accepted
  only for a complete empty FeatureCollection, because no coordinates
  need interpretation. Nonempty null CRS and malformed/incomplete empty
  responses remain rejected. Preserve zero-feature provenance rather than
  treating absence as a known attribute. Allow a narrow checkpoint upgrade
  from the exact pre-fix code manifest with unchanged source/plan/algorithm;
  preserve checksum guards and reject unknown previous versions. Reassess
  this compatibility exception if future processing changes.

### ADR-059 — Future desktop editions and one-time licensing

- Date: 2026-12-29. Status: accepted product direction; implementation
  and technical choices proposed. The maintainer approved independent
  Windows and macOS editions with a one-time purchase and requested that
  one license work on both platforms while discouraging license sharing.
- Keep HA as the current primary deployment. Share frontend, domain,
  vault format, map and routing logic; isolate host-specific integration
  at practical boundaries during normal development. No parallel fork,
  premature refactoring, runtime dependencies or reprioritization of RP02.
- The candidate commercial design is a limited-device activation API with
  digitally signed, device-bound grants verified locally. Two devices,
  OS-protected device keys and periodic renewal are candidates, not fixed
  requirements. Offline grant revocation and license-service continuity
  are unresolved trade-offs requiring maintainer approval. Do not make
  access to private data dependent on entitlement or transmit it to the
  licensing service. Existing HA distribution and repo license unchanged.
- Evidence: current source inspection shows reusable GPX/storage/map
  modules, HA-dependent vault/API lifecycle and a synthetic frontend
  harness rather than a standalone production runtime. No desktop build or
  license implementation/validation yet. Follow the gates and legal review
  in [ARCHITECTURE.md section 13](ARCHITECTURE.md#13-future-desktop-editions-and-licensing)
  and [ROADMAP.md](ROADMAP.md).


### ADR-060 — Optional local terrain and independent map overlays

- Date: 2026-12-29. Status: accepted product direction; data sources,
  cartography, packaging and performance remain candidates to validate.
  The maintainer approved topographic contours and the shared map-layer
  controls for activity-independent route planning.
- Prefer an optional public terrain archive distinct from the OSM map
  and road enrichment. Keep it local, reproducible and excluded from HA
  backups. Do not transmit private geometry to an elevation provider.
- Independent overlay visibility must not change routing or make private
  history clickable. Preserve the existing network opt-in, authorization
  and default-off roadworks/condition requirements.
- Pilot contours before nationwide packaging; later assess reliable local
  elevation profiles, ascent/descent and climb-aware routing. No
  interruption to RP02.3a or new prerequisite for the basic planner.
  See ROUTE_PLANNING.md and UI_GUIDELINES.md. No implementation or
  measurements yet.


### RP02.2 — Complete national boundary and interim road palette

- Maintainer identified missing eastern boundary on schema v4 and asked for
  prominent borders, a less gray basemap, the previously proposed road and
  five-grade track palette, and a full-height desktop map.
- Inspected the local public PBF: Finland relation 54224 includes 241
  boundary ways; 77 lack admin_level=2. Decoded v4 near border locations:
  Vaalimaa 9 features, Vartius 0, Raja-Jooseppi 0, Tornio 18 at z10.
  Replace tagged-way selection with Osmium relation assembly and original
  ring lines in schema v5; fail publication if border samples are absent.
  No remote boundary requests or changes to the OSM input.
- Use a violet solid boundary with halo, warm land background, greener
  land cover and blue water. Use terracotta/gold/light paved hierarchy,
  blue ordinary unpaved roads and explicit grade colors for tracks.
  Unknown ordinary surfaces and unknown track grades remain separate from
  known values. Preserve raw tags and semantics; no routing changes.
- Use remaining desktop viewport height, not fixed 75dvh. Keep mobile
  scrolling and legend accessible. No new runtime dependencies or
  enrichment checkpoint changes. Host build and visual QA pending.

### ADR-060 follow-up — regional KM10 prototype

- Use MML Korkeusmalli 10 m (10 m raster, N2000, EPSG:3067;
  stated vertical accuracy 1.4 m) as the initial source, under CC BY 4.0.
  Record actual delivery date and input checksums. The resolution is
  sufficient to trial 5 m contour spacing for route planning, not a
  guarantee of road-grade or microtopographic accuracy.
- Use manually acquired public GeoTIFFs and disposable GDAL tooling.
  Mosaic before deriving contours; retain optional independent local
  overlay. For regional QA only use bounded GeoJSON; nationwide tiling,
  detailed elevation profiles and hillshade remain unverified follow-ups.
- Keep the existing national enrichment run independent and unchanged.
  See README in experiments/route_planning for host validation.

### ADR-060 follow-up — nationwide terrain packaging prototype

- Use the public CSC/Paituli 2019 MML KM10 snapshot for the first national
  prototype, avoiding an API key and a new provider account. This is a
  dated snapshot, not the current monthly MML product. Record data
  supplier, original snapshot year, retrieval date, source and checksums.
  The provider documents rsync bulk access; the public transfer is not
  encrypted. Local hashes verify reuse, not remote authenticity.
- Keep source acquisition and derived contours separate from road
  enrichment. Use lazy GDAL mosaic, EPSG:3067/national N2000 heights,
  5 m contours, 50/10/5 m zoom differentiation, intermediate GeoPackage
  and separate local PMTiles. Reuse existing pinned Planetiler; no
  additional runtime dependency. No private-data processing or remote
  basemap requests in preview.
- Require successful independent map-sheet-index and geographically
  distributed MVT checks before publishing the national terrain
  manifest. Host resource measurements and live visual QA remain pending.
  Later evaluate current MML acquisition using its official keyed API.

### ADR-061 — User-selectable public map packages

Accepted by maintainer 2026-12-30. National inputs and intermediate files
are substantially larger than final tiles; the observed 5 m contour
archive alone is 1.775 GB versus approximately 2.1 GB for the basemap.

- Separate public packages by region and purpose (basemap, routing,
  Digiroad, optional terrain and later optional datasets). Selection is
  independent of layer visibility. Contours are not installed by default.
- Keep installed artifacts shareable across local views and make package
  lifecycle independent of private vault data. No automatic external
  fallback, implicit download or loss of user data when packages disappear.
- Prefer prebuilt, independently versioned and verified artifacts for HAOS.
  Decide distribution and exact package sizes after licensing, storage,
  security and compatibility validation. Keep package semantics reusable
  for future macOS/Windows editions.
- Compare compact 10/20 m contour variants before choosing a delivery
  variant; the suggested <500 MB target is not a measured result.
- See ROUTE_PLANNING.md for lifecycle, compatibility, backup and acceptance
  gates. Documentation only; no runtime package manager implemented.


### ADR-061 addendum — Independent map updates are a blocking requirement

Accepted by maintainer 2026-12-30. An ordinary integration/HACS or
companion app software update must incur zero public map artifact
downloads and must not rebuild, discard or replace compatible installed
packages solely because the software version changed. Persistent package
identity and data versions are independent of software releases.
Package updates are separately owner-controlled; automatic package
updates default off. Require explicit approval for affected dependencies
and preserve other installed packages. Keep incompatible/missing
artifacts and report unavailable functionality without silent download.
These are mandatory RP02-A01/RP02-A02 release gates in ACCEPTANCE.md,
including online/offline real HAOS update tests in TESTING.md.
This addendum specifies future implementation and testing, not verified
runtime behavior.

### ADR-062 — Finland-only Route Planner

Accepted by maintainer 2026-12-30. Prioritize a high-quality Finnish
planner rather than a geographically broad planner with inconsistent data.

- Finland is the supported scope for the Route Planner, its detailed local
  basemap and automatic planning, enrichment, terrain/elevation, address
  search, roadworks and related data pipelines. Foreign planner coverage
  is not a committed follow-up.
- Existing Valhalla Finland, Sweden, Norway and Estonia country selection
  and historical road matching are explicitly retained; recorded activity
  history/import/view/export remain independent of geographic coverage.
- Keep package identifiers and generic architecture geographically explicit
  and reusable. No automatic external fallback or new package downloads
  when the planner reaches its coverage limits.
- Additional planner countries require a separate product decision and
  evidence of usable, legally distributable and sustainable data coverage,
  maintenance effort and resource impact. No new licensing assumptions.
- Supersedes the earlier direction to expand planner country selection
  after the Finland candidate. See ROUTE_PLANNING.md.


### ADR-061 addendum — RP02.4 package management boundary

Accepted development direction 2026-12-30. Start with a read-only inventory
of the existing public map cache and compatible manifests. The versioned
inventory contract distinguishes package identity, schema compatibility
and checksum-based data version independently of the app release.
Do not hash multi-gigabyte archives on ordinary inventory requests; use
full checksum verification when installing or explicitly verifying data.
The first HA endpoint is authenticated and administrator-only because it
reports host storage. No write operation or external retrieval is exposed.
Explicit host cache roots and a shared data contract support later desktop
adapters without selecting desktop tooling or weakening existing file
safety. See RP02.4 in ROUTE_PLANNING.md. Catalog trust, network distribution,
updates, rollback and Windows filesystem behavior remain implementation
and validation work; RP02-A01/A02 are not marked passed.


### RP02.4.2b — explicit control-plane pairing

A loopback service on HAOS host networking is not an administrator security
boundary. Require a separately configured random 256-bit shared management
key for state-changing requests, in addition to the HA backend's active
administrator check. Never forward HA login credentials or expose the
management credential to the browser. Keep unconfigured installations
read-only and preserve the existing first-import behavior for unmanaged
packages. The HA-specific credential and transport are adapters; package
lifecycle functions accept host-owned paths and stable package identities
for later Mac/Windows hosts. A future desktop adapter must provide native
storage and authority rather than copying the HA pairing flow.


### RP02.4.3 — initial catalog trust and acquisition

Use an operator-pinned local catalog, explicit HTTPS origin and existing
authenticated management boundary rather than an unapproved network
distribution service. A catalog pin is trusted only when obtained through
an independent trusted channel. Select one package before any acquisition;
resume by exact archive identity, verify all bytes, and never implicitly
fetch dependencies. The release host and automatic trusted catalog update
mechanism are future decisions. Data licenses and source credits are kept
separate from the TrackAtlas software/license model. RP02-A03 blocks
production distribution pending full review.

### RP02.5 — separate app software distribution

Maintainer requested store-based Valhalla updates before the next HAOS
acceptance round (2026-12-31). Use Supervisor's supported custom app store
mechanism and versioned multi-architecture GHCR images, rather than copying
files from the integration into Supervisor-owned filesystem paths. Keep one
canonical source tree; generate the store repository from the reviewed
revision. The app repository URL is a persistent identity. Publish a tested
image before the corresponding store metadata and never reuse a release tag.
The integration remains independently distributed through HACS/Marketplace.

The implementation must not give TrackAtlas Docker/host access, expose
Supervisor credentials, auto-update data packages or weaken RP02-A01/A02.
Existing local and store app identities differ; preserve the old generation
until a tested one-time migration transfers the public cache, graph and
selection markers without downloads. The integration may subsequently guide
administrators to the native update UI or use an authorized, exact native
update entity with explicit approval. Do not infer the target from its
friendly name. Production migration, direct update controls, publication,
third-party redistribution review and appliance tests remain separate gates.

### RP02.5.3 — preserve local app during cross-slug migration

Use an operator-run, offline copy rather than destructive cache moves across
Supervisor app identities. Preserve the full original public cache until
real migration and rollback acceptance. A standalone helper in an already
installed image, with no network, an explicit read-only source mount and a
fresh destination, checks Supervisor identities/settings, hashes cache files,
rejects unresolved journals, preflights disk space and publishes a verified
staged copy only on explicit approval. It never writes Supervisor's options,
private HA data or the source. Never permit a partially populated target to
start or retry automatically. A low-space host must expand storage or use a
separately reviewed migration strategy; no silent sacrifice of the original.
The reference HAOS 18.4/Proxmox migration from local 1.6.0 to store 1.6.1
passed on 2026-12-31, including rollback, reboot and approved cleanup.
Broad production qualification and the update UI remain separate gates.

### RP02.5.4 — read native software version identities

Resolve native Home Assistant update entities through the entity registry,
not display names, guessed entity IDs, raw Supervisor credentials or a new
GitHub network client. HACS uses TrackAtlas's immutable repository ID
1499202876; Supervisor uses the exact official store slug
`b14f2bd8_valhalla_finland` and native `version_latest` key. A local
installation remains distinguishable and is not a store update target;
when both native states exist, report ambiguity. The manifest's running
version is separate from the HACS-installed tag or commit. Missing,
unavailable, disabled or contradictory native data must not be interpreted
as up to date. Expose read-only status to administrators; add any update
operation only with exact target, explicit confirmation and a fresh check.

The settings card now offers explicit updates only when the exact native
entity advertises install capability, known current/latest versions and
an idle state. HACS must also support SPECIFIC_VERSION; dispatch the
confirmed version to HA's native `update.install` service with the
administrator's user context. Supervisor supports latest-only installs,
so revalidate the confirmed versions immediately before dispatch and
explicitly disclose its remaining latest-version race in confirmation.
Do not target legacy local apps or dispatch raw Supervisor/Docker calls.
Valhalla requires authenticated package management and a known idle or
terminal package-operation state. Serialize TrackAtlas package mutation
dispatch and native software service calls with a host-local lock. This
does not serialize external HA UI, Supervisor options or direct host
operations; do not make those changes concurrently. Do not configure
an unconsumed routing graph request alongside a software-only update.
Native service completion is not acceptance of the new version or proof
of data preservation: refresh native state and verify archive and graph
checksums in HAOS. No automatic HA restart, graph rebuild, data download,
cache cleanup or map selection changes are requested by this action.

### RP02/RP03–RP04 — surface defaults, Finnish barriers, hillshade and avoidances

Maintainer approved the following follow-ups on 2026-12-31. These are
planned changes, not implemented or validated capabilities.

- **Surface display:** when a compatible Digiroad package is installed,
  use reliable, unambiguous matched Finnish road-surface observations
  automatically; fall back to recognized OSM surface if absent, uncertain,
  incompatible or not installed, otherwise show unknown. Preserve raw
  provenance, conflicting values, dates and matching confidence. Do not
  conflate surface with track grade, condition or access. Validate
  conflicting/partial/stale cases and both themes; remove the normal
  Digiroad surface toggle after validation. Keep package install/remove
  independent. Move the coverage layer to diagnostics (default off).
  The previous Digiroad release ended in September 2026; the successor
  Digitraffic Road Network is planned to phase in during 2027, so avoid
  assuming Digiroad is always newer than OSM; retain a replaceable
  source/adapter boundary and validate freshness, schema and licensing
  before adopting the successor.
- **Barriers:** evaluate the National Land Survey (MML) Maastotietokanta
  Esterakenelma (12200, road barrier points) and Portti (45200, public-use
  fence gates), plus available Digiroad/successor closure-device records,
  alongside OSM. Pilot local point packaging, spatial deduplication
  with provenance and uncertainty retained, source dates, coverage and
  map/cluster rendering. A mapped gate is not proof of locked status
  or legal access; do not infer a prohibition or permit from its
  presence. Initially visualization only; route exclusion needs
  separately validated matching and access semantics. MML open data
  is CC BY 4.0; verify dataset-specific terms, notices and ODbL
  implications before distributing any combined database.
- **Hillshade:** evaluate MML's ready-made open grayscale hillshade
  raster, initially 8 m and 32 m with coarser overview levels. Pilot
  separate local raster PMTiles, measured size/rendering/RAM and
  visual compatibility with elevation tint, contours, labels and
  both map themes. Default visible when installed, independently
  switchable; optional installation. Do not assume nationwide 2 m
  is viable or treat hillshade as elevation measurements. Preserve
  package lifecycle, offline operation and backup-exclusion rules.
- **Aerial imagery (RP02, superseded 2027-01-01):** the original plan was to evaluate MML's nationwide natural-color
  orthophoto (open CC BY 4.0, native 0.5 m pixels, normally renewed
  every three years and every twelve years in Upper Lapland). Preserve
  source attribution, acquisition and imagery dates separately.
  Use an optional, independently versioned offline raster PMTiles
  basemap with OSM roads, names, routes, barriers and surface overlays;
  allow switching between standard and aerial maps without changing
  routing or private history. Pilot representative areas first:
  compare 4, 2, 1 and 0.5 m target resolution, zoom limits, compression,
  regional packages, storage, download/build cost and rendering.
  Do not assume nationwide full-resolution packaging is practical on
  HAOS. Retain the same explicit installation, integrity, offline,
  update/rollback and backup-exclusion requirements. Reject Esri World
  Imagery as an offline redistribution source under its current
  standard terms; no tile harvesting, self-hosting or distribution
  without separate explicit licensing.
- **Routing avoidances (RP03–RP04):** consider highways, toll roads,
  ferries/lossis, unpaved roads, poor condition, gates/barriers and
  private roads as explicit per-route/profile preferences, with
  independently validated strict exclusions where supported. Native
  Valhalla options are candidates; test the pinned engine and each
  costing profile. A preference is not a guarantee of exclusion:
  inspect returned edges for strict exclusions and disclose no-route
  or unknown outcomes without silently relaxing them. Respect access
  restrictions regardless of preferences. Condition-aware routing,
  MML barriers and history-aware traversal require additional evidence;
  keep display and routing independent.

Official references for future source verification:
- [MML terrain object definitions](https://www.maanmittauslaitos.fi/media/31472/download)
- [MML open data CC BY 4.0 terms](https://www.maanmittauslaitos.fi/avoindata-lisenssi-cc40)
- [MML hillshade product](https://www.maanmittauslaitos.fi/kartat-ja-paikkatieto/aineistot-ja-rajapinnat/tuotekuvaukset/rinnevarjostus)
- [MML orthophoto product](https://www.maanmittauslaitos.fi/kartat-ja-paikkatieto/aineistot-ja-rajapinnat/tuotekuvaukset/ortokuva)
- [Esri hosted item terms summary](https://www.esri.com/content/dam/arcgisonline/docs/tou_summary.pdf)
- [Fintraffic successor service news](https://www.fintraffic.fi/fi/digitaalisetpalvelut-30)
- [Fintraffic closure-device data description](https://www.fintraffic.fi/fi/digitaalisetpalvelut-25)
- [Valhalla route API](https://valhalla.github.io/valhalla/api/route/api-reference/)

#### RP02 surface display implementation boundary (2027-01-01)

Use the existing independently installed schema 1 Digiroad archive for
display only. A compatible package must identify the exact base archive
reported by the preview; the companion already checks the source OSM
snapshot identity. Only accepted matched surface fragments with recognized
raw codes (1, 2, 99 paved; 3 unpaved) correct the ordinary-road base style.
Agreement needs no overlay; mixed/unknown or rejected data leaves the
OSM color untouched. Do not use the legacy reconciled candidate's
`unknown` conflict marker as the display surface; retain it and the
original values for diagnostics. Keep track grades and paths separate.
At native overlay zooms (10+) display the matched fragment, not the
whole OSM way; use flat line ends and cover obsolete paved minor-road
casings on unpaved corrections. Diagnostic coverage and condition are
separate opt-in layers; no routing or access decisions change.

This is a candidate display rule, pending real rendering and freshness
acceptance. The existing schema records accepted-match provenance and
aggregate retrieval dates but not a verified date/confidence for each
surface observation. A matching base snapshot does not imply a current
surface measurement. Do not invent a freshness threshold or equate
retrieval with observation date; retain the existing raw provenance and
warn about potentially outdated data. Verify actual fragment rendering,
both themes, mobile/desktop diagnostics and a source-specific freshness
policy before marking the approved follow-up fully accepted.

#### RP02 MML barrier pilot — current source and display boundary (2027-01-01)

Use a bounded, local development candidate before any production package.
The [KMTK product description](https://www.maanmittauslaitos.fi/kartat-ja-paikkatieto/aineistot-ja-rajapinnat/tuotekuvaukset/kansallinen-maastotietokanta)
and [KMTK feature definitions dated 16.12.2026](https://www.maanmittauslaitos.fi/sites/maanmittauslaitos.fi/files/attachments/2026/12/KMTK_kohteiden_kuvaus.pdf)
identify the successor collections as `barrier` and `gate`, not the
legacy numeric class identifiers. A fence opening may lack a movable
structure; a KMTK barrier can be movable, fixed, a ditch or unspecified.
Until the actual exported attribute schema has been reviewed, render
MML-only road barriers generically and fence openings separately. Do
not infer passability or closure. Retain the supplied original attributes
and source geometry; supplier delivery and observation dates differ.

Use the existing public OSM barrier overview and explicit separate WGS84
MML point exports. The regional candidate uses a provisional 5 m local
metric distance, reciprocal unique compatible pairs only. All other
neighbors (including same-source competitors, incompatible types and
boundary-near candidates) remain separate; no chaining or snapping.
Source IDs, raw values/coordinates, source delivery dates, explicit
uncertainty, hashes and counts remain available. Coordinate proximity,
particularly with quantized OSM overview positions, is not proof of
identity. A fence opening and a bollard/block are not equivalent.
MML also receives Digiroad obstacle feedback, so shared data provenance
does not establish independent corroboration.

The pilot preview deliberately replaces barrier markers with the
regional candidate only when explicitly selected; the dashed extent and
note disclose limited coverage, and overlapping marker details show
distinct observations. Cluster counts describe display markers. No HAOS,
routing, private data, runtime source downloads or production package
lifecycle changes. The [MML beta API description](https://www.maanmittauslaitos.fi/rajapintapalvelut/maastotietojen-kyselypalvelu-beta/tekninen-kuvaus)
requires a key; verify the actual delivered schema, pagination and
freshness. Fintraffic's [publication schedule](https://www.fintraffic.fi/fi/digitaalisetpalvelut-17)
does not establish a validated current closure-device input. Defer that
adapter rather than guess source fields.

MML KMTK is CC BY 4.0 and requires dataset, organisation and delivery
date attribution. The [OSMF horizontal map layers guideline](https://osmfoundation.org/wiki/Licence/Licence_and_Legal_FAQ/Community_Guidelines/Horizontal_Map_Layers_-_Guideline)
warns that complementary same-type data can be subject to ODbL share-alike
even across separate layers. Keep original sources independent and the
combined candidate local, not distributed, pending dataset-specific
licensing review. No combined real data is checked in. Real data coverage,
association precision, actual rendering/resource measurements and
production acceptance remain open.

#### RP02 MML barrier pilot — detailed OSM input (2027-01-01)

Prefer z16 public base points for local regional association, not the
z12 display overview. The real sample contained 303 points at both
zooms; z12 exported zero feature IDs, z16 exported 303 unique IDs.
The z12 run associated 70 MML observations; z16 retained those 70 MML
IDs and associated one additional observation at the unchanged 5 m
threshold. This supports using detailed tiles for provenance and lower
quantization, not widening the threshold or claiming match accuracy.
The bounded exporter reads only existing local tiles, retains MVT IDs,
geometry and attributes, rejects missing/repeated IDs and excludes
buffered tile duplicates. The ordinary overview and production map
remain unchanged. The actual field values and counts are recorded in
PROGRESS.md. Most road barriers have no subtype; retain raw unknowns
and do not treat fence openings as closures or interpret a code without
its verified codelist. The delivery API supplied no total count in the
available download metadata; do not claim verified exhaustive coverage.

#### RP02 hillshade — bounded grayscale raster candidate (2027-01-01)

Use the official MML [Rinnevarjoste product](https://www.maanmittauslaitos.fi/kartat-ja-paikkatieto/aineistot-ja-rajapinnat/tuotekuvaukset/rinnevarjostus)
(8 and 32 m from KM10, EPSG:3067 GeoTIFF, CC BY 4.0). Explicit offline
file delivery only. The regional prototype clips/reprojects a mosaic
of supplied Byte grayscale sheets to EPSG:3857, preserves transparent
uncovered areas, and writes separate PNG raster PMTiles (256 px,
z8–13 for 8 m and z8–11 for 32 m). At the latitude of the pilot these
are approximately 9 and 37 m ground pixels at maximum source zoom;
source pixel size does not describe the reprojected output exactly.
Use GDAL's existing raster tools and go-pmtiles converter, not custom
raster reprojection or PMTiles writer. The optional local layer sits
above land tint and below water, contours and all road-related layers,
with provisional light/dark opacity 0.36/0.24 and independent default-on
visibility when loaded. Never treat pre-rendered shadows as elevation.
Validate the manifest, archive size, SHA-256, type, zooms and extent
before local preview. Only source delivery date (not terrain acquisition
date) is asserted in attribution. Source sheets and outputs stay outside
Git and no production package/download behavior changes. Actual source
pixel type, transparency, visual rendering, relative sizes, CPU/RAM
and licensing notices for production remain validation tasks, not proven
by the synthetic preview. No new runtime dependency.

The maintainer accepted comparing the two delivered sheets before
obtaining complete 8 m coverage. L4241 (8 m) is a partial pilot,
L42 (32 m) covers the region. Use the same shaded area for visual
comparison and leave missing imagery transparent; do not infer relative
full-region resource costs from unequal coverage. Actual MML sidecars
record file update timestamps, not observation or delivery dates.
Retain the optional per-sheet metadata records and source extents in
the manifest. The [MML CC BY 4.0 terms](https://www.maanmittauslaitos.fi/avoindata-lisenssi-cc40)
and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) allow
modified and redistributed data with attribution (provider, dataset,
delivery date, license link and modifications), without further
restrictions on the data. Keep these rights separate from the software
license; this does not resolve other datasets' licenses or approve
production distribution.

The real Docker run exposed incomplete GDAL MBTiles overviews for
both small regional rasters. Preserve z8–13 and z8–11 rather than
weakening the completeness check. Generate each zoom independently
using GDAL's exact Web Mercator pixel size (average for coarser levels),
copy the encoded PNG tiles without changing TMS coordinates, update
the MBTiles zoom metadata, validate the entire pyramid and use the
same go-pmtiles converter. The change remains a bounded regional
development workflow, with no custom raster encoder, and awaits
successful real Docker rerun.

#### RP02 hillshade — prefer 32 m for follow-up (2027-01-01)

Both real packages passed technical validation and rendered in the
maintainer's light-theme preview. The maintainer found no useful added
value from 8 m for route planning; 32 m shows the major terrain shapes
while exact visual elevation detail is represented by the separate
contour layer. Prefer the 32 m grayscale source (z8–11) for subsequent
validation; retain the 8 m developer candidate for reproducibility.
For the same ground area 32 m imagery has one sixteenth the native
pixel count of 8 m imagery, but compressed package size does not
scale predictably from unequal pilot coverage. Do not equate this
visual choice with elevation or route slope accuracy, and do not
commit to nationwide downloads or production availability until
the remaining theme/mobile, resource and packaging checks pass.

The maintainer explicitly chose 32 m and reported dark-theme and
mobile preview acceptance. Proceed with a bounded 32 m national
development conversion (z8–11), not production data delivery.
Using measured 479,431-byte regional archive and density per Web
Mercator area, estimate approximately 0.4 GB by area of the
existing Finland administrative polygon or 0.77 GB by its enclosing
rectangle. Retain uncertainty for compression, terrain and coverage.
Provision 12 GiB scratch and a 2 GiB candidate archive ceiling.
The 100–256 unique source-sheet guard is not a completeness check;
audit the actual nationwide delivery. No OSM geometry is used to
clip the MML raster; the OSM polygon is for size estimation only.
The national manifest remains distinct from regional previews and
will not be recognized by the production package installer.

#### RP02 orthophoto — initial bounded PNG baseline (2027-01-01)

Use a fixed Tervakoski rectangle (24.62, 60.78, 24.69, 60.82)
and compare nominal 4/2/1/0.5 m targets (z14/15/16/17) using the
same public source sheets. These are nominal ground resolutions;
the Web Mercator ground pixel size varies with latitude. Start with
PNG so partial coverage remains transparent with the existing GDAL 3.6.2
development image. This is not a compression or packaging decision:
test alternative encodings, actual storage and rendering before adoption.
Keep delivery date separate from imagery capture date; retain matching
source metadata checksums and verify capture dates from the real delivery.
The standard basemap remains default. This experimental plan is superseded
by the rejection below.


#### RP02 orthophoto — rejected after pilot (2027-01-01)

Maintainer explicitly decided not to implement aerial imagery because
of the storage requirements. The four PNG variants of the same roughly
17 km² Tervakoski rectangle rendered successfully and passed archive
validation. Measured sizes were 2,265,426 bytes (4 m), 8,409,427 bytes
(2 m), 32,608,226 bytes (1 m) and 125,719,538 bytes (0.5 m).
4 m was coarse; 2 m improved readability, while 1 m and 0.5 m added
detail primarily at close zoom. Direct area extrapolation for Finland
(338,493 km² excluding seawater) gives approximately 167 GB at 2 m,
with substantial uncertainty due to coverage, raster projection and
content. This is not a measured national archive or a compression
benchmark. JPEG and WebP were not tested. No regional or national aerial
imagery package, basemap option, compression follow-up or production
download implementation will be pursued. Retain the local downloaded
data and documented experiment results, remove the experimental
builder, preview layer and related CI tests, and preserve the approved
32 m hillshade, automatic elevation colors and all existing overlays.

#### Frontend resource generations (2027-01-01)

A maintainer observed that two HAOS instances with the same TrackAtlas
revision showed different inventory layouts; restarting HAOS did not help,
but bypassing the browser cache did. Use a SHA-256 fingerprint of the
explicitly served public frontend files (including local map dependencies,
styles, locale JSON and branding) in the static path at HA setup. Hash
files in the executor, and register the entire asset graph under that
path. Static and dynamic imports resolve relative to their owning module
so a change to any asset changes its URL and all related module URLs.
Do not version private API URLs or map archive paths, change cache security
headers, expose the whole frontend directory, or require map reinstallation.
An already-open browser page must still be reloaded normally after an
integration update and restart; this is not hot replacement of a registered
custom element. An obsolete asset generation is not served after restart.

Use explicit translated country names for the existing Finland-only inventory
rather than relying on client ICU region-name support. No new dependency.


### Supported languages — 2027-01-01

The maintainer approved narrowing TrackAtlas localization to English,
Finnish and Swedish following the Finland-only route-planning scope.
This does not restrict imported activity locations or historical maps.
Remove the other nine language resources from both the panel and native
Home Assistant setup translations. All future UI changes must maintain
key and placeholder parity across the three supported locales.

Keep automatic Home Assistant language detection and English fallback
for unsupported system languages (including Norwegian). On integration
load migrate existing unsupported explicit per-owner and legacy language
preferences to explicit English, retaining all other options. Automatic
and supported preferences remain unchanged. Reject new unsupported
language selections through the API. No vault data or schema changes.
#### RP02 independent release catalog and compatible update indicators (2027-01-01)

Maintainer approved this design, including the map workspace wrench as
the first notification entry point and the requirement to exclude releases
unsupported by the installed TrackAtlas integration or Valhalla companion
app. Implement in a separate PR after PR #128 has been merged. This
decision is not evidence that remote discovery already works.

- Publish the small public catalog independently of TrackAtlas and companion
  app software releases. Updating the catalog must not require updating
  either software component. Maintain multiple immutable releases for each
  stable package ID. Each release specifies a data version/content hash,
  ordered release identifier, format/schema, dependencies, sizes, source
  provenance, acquisition path and applicable minimum released TrackAtlas
  and companion app versions. The catalog's own format version is separate.
- Keep the existing locally pinned catalog workflow until a compatible,
  reviewed replacement exists. For independently refreshed catalogs use
  an authenticated digital signature verified against an independently
  trusted key, a bounded HTTPS metadata response, expiration and an
  explicit trust/key rotation and replay/downgrade policy. A checksum
  supplied by the same untrusted server is insufficient authentication.
  Do not choose a public host, publish artifacts or claim licensing
  clearance before the agreed distribution review.
- Automatic catalog metadata checks are opt-in: at startup and approximately
  every 24 hours, with a manual refresh and bounded retry/timeout behavior.
  No artifact bytes, rebuild or package installation may be initiated by
  these checks. Do not send activity data, coordinates, vault information
  or private machine identifiers; no external provider is needed for
  offline use. A software update must not cause map artifact transfers.
- Determine compatibility before announcing a release, using the backend's
  explicit supported package IDs, schemas and required capabilities,
  installed software/companion release constraints and installed package
  dependencies. Development Git hashes are not ordered software versions;
  use verified capability/schema support and reliable release metadata.
  Unknown or unverifiable requirements are not compatible. Select the newest
  compatible release by explicit release order, not lexicographic SHA-256
  or the latest catalog entry; never silently offer a downgrade.
  Do not let unsupported package IDs/releases suppress other compatible
  releases in an otherwise valid catalog. Unknown catalog format or failed
  trust verification must fail closed.
- The backend revalidates the exact installed and candidate versions,
  trust, capabilities, dependencies and available storage before download
  and before atomic installation. Display applicable dependencies and
  size/space constraints; no silent dependency update or fallback.
- The badge uses a single count of distinct installed packages with
  a confirmed actionable, newer compatible release or eligible newer
  local candidate, deduplicated across sources. Do not count uninstalled
  optional packages, same-version candidates, rollback generations, or
  incompatible/unverified/blocked candidates. Explain blocked updates in
  the package dialog without representing them as actionable. A local
  candidate whose ordering cannot be established remains an explicitly
  labeled manual replacement, not a confirmed newer release.
- Show the count on the map workspace wrench, corresponding settings
  section, and Map packages launcher; reuse the current filter badge
  language, hide zero, provide accessible translated status, and update
  after refresh and package operation. Preserve admin/unlock and session
  state boundaries; clear stale frontend state on lock/account change.
  Failed, disabled, expired or unavailable remote discovery is not proof
  that packages are up to date; distinguish that status without displaying
  misleading stale counts. Installed maps remain usable offline.
- Do not implement silent updates. Reuse the explicit selected package
  confirmation, resumable transfer, checksum verification and rollback.
  Public distribution remains subject to dataset license and hosting
  approval and the mandatory HAOS release gates.

#### RP02 implementation — signed catalog trust and update indicators (2027-01-01)

Use existing OpenSSL in the reviewed Valhalla image to verify an exact
bounded JSON payload with ECDSA P-256/SHA-256; no new dependency. Keep the
trusted public key and origin explicitly configured in the companion app,
and persist the highest accepted sequence and payload digest per trust
identity outside the disposable map cache. Rotation is an explicit trust
configuration change, not server-directed. Reject expired, replayed and
conflicting payloads and clear notification eligibility on refresh failure.
Do not infer stable release versions from development commit hashes or
the unchanged development manifest. Numeric constraints require confirmed
stable version metadata; capability-only releases are supported.

Use a separate small authenticated update-status endpoint; the full
inventory remains opened explicitly. Render all three indicators from
one count, with the existing filter counter styling. Keep local unverified
replacement explicit and still protected by the existing import checks.
Revalidate signed local and remote release metadata at publication.
No release version bump, production publisher, artifact distribution
or automatic artifact transfer is part of this PR.


#### RP02 — remaining ordering, national hillshade and roadworks (2027-01-01)

The maintainer approved the remaining sequence in ROADMAP.md. After the
current notification PR is merged, implement the separate national 32 m
MML hillshade package from updated main. The national development candidate
contains 120 sheets and its archive is 240,349,381 bytes (approximately
229 MiB). The maintainer accepted national rendering, dark/mobile preview
and the combination with elevation colors. This is not yet a production
package or a published release. Keep hillshade independent of contours,
elevation colors and OSM; enable its visibility when installed and allow
independent control. Apply existing package compatibility, verified
installation, rollback, attribution and backup exclusion.

Next pilot the three annual Väylävirasto pavement layers using 2026
nationwide data, followed by a separate optional production package if
accepted. Preserve source years, retrieval dates, geometry and available
project/date attributes; retain at least one previous year and update to
2027 only after a nonempty, validated release is available. The maintainer
approved direct source updates (see pavement source acquisition below),
superseding the previous central publisher/signed artifact plan for this
package only. Distinguish planned, in-progress and reported completed work
only when supported by the source; unknown stays unknown. Do not equate
historical works with current surface, access, closure, or strict routing
exclusion. Keep this independent of future Digitraffic live roadworks.
Provide independent layer toggles and feature details; settle colors and
local representation in the pilot.

Source: [Väylävirasto pavement works metadata](https://avoindata.suomi.fi/data/fi/dataset/paallystystyot/resource/79384d2c-dafc-407f-9edf-63dd9dc3328e)
declares CC BY 4.0; retain attribution and complete dataset-specific
distribution review before publication. No public artifacts, publisher
credentials or software releases are authorized by this decision alone.

#### RP02 — local map workspace transition (2027-01-01)

The maintainer requested early removal of the separate Local map (test)
dialog. The existing full-workspace Route planner mode requirement in
ROUTE_PLANNING.md applies before the complete route editor is implemented.
Approved ordering: focused PR after hillshade and before pavement pilot.
Keep Routes as default, preserve independent layer state, authenticated
local tiles, owner/unlock restrictions, and existing Routes/Heatmap
behavior. Remove the obsolete preview entry point only once the third
mode has equivalent controls, loading/empty/error states, and mobile
and desktop regression coverage. Full route editing remains RP03–RP04.

The maintainer explicitly excluded all recorded-activity shortcuts, filter
ribbon, activity-list launcher and lower-left history summary from the
initial Route planner UI. Keep shared map settings (including update
notification), About, lock, mode switch and map navigation. Do not copy
activity actions into the planner or change Routes/Heatmap. Define new
planning controls with the maintainer later; the initial UI is a full-size
local map, not the route editor. See ROUTE_PLANNING.md section 3.


#### RP02 — direct source acquisition for pavement works (2027-01-01)

The maintainer prefers the three Väylävirasto pavement works/change
datasets to update directly from their public source because freshness
is central to their usefulness. Acquire and form this optional local
package in the Valhalla companion, not through TrackAtlas-hosted map
artifacts or a software update. Preserve a small local verified snapshot,
its data identity, schema, year, source dates, retrieval/check timestamps,
license and attribution. This decision applies only to these three
datasets; prebuilt heavy packages retain the existing signed catalog
workflow. Do not use shared credentials or remote executable recipes.

Use the fixed official nationwide source and an explicit manual refresh;
network access and automatic refresh must be opt-in and off by default.
Propose a bounded daily scheduled refresh after opt-in and provider
capacity/terms and HAOS resource testing; do not enable a schedule merely
by installing or updating TrackAtlas. No viewport, private activity or
planned-route data is sent to the provider. Validate the entire candidate
locally and publish atomically only on success. A changed schema, empty
new-year layer, interruption, or provider error must never silently erase
a valid snapshot; keep offline use and show failure/freshness honestly.
Retain at least the previous year, distinguish historical and current
year, and do not infer completion. A failed check is not an up-to-date
result. Keep the existing independent lifecycle and backup exclusion.
Direct source status is separate from signed artifact discovery; never
assert an actionable update solely because an interval elapsed. No
public re-distribution or production implementation authorized by this
source-selection decision.

### RP02 — first controlled map distribution pilot (2027-01-01)

The maintainer approved moving the distribution pilot ahead of the
remaining hillshade work. Use only the already tested Finland relief
package, not all national map archives. Prepare a signed capability-gated
catalog, serve through a private HTTPS origin with a normally trusted
certificate and no redirects, explicitly enable metadata discovery on
test HAOS, then install from the Map packages UI. No automatic archive
transfer or weakened trust checks. Verify checksums, attribution, restart
persistence and failure handling. Do not publish production artifacts or
the companion release before their separate approval and acceptance.

For user-facing Valhalla setup, document the store repository installation
and normal update path only; the historic local-to-store migration
instructions are no longer needed. Retain the historical acceptance
evidence and migration tooling for maintainers.


### RP02 — National hillshade production package contract (2027-01-01)

- Use the maintainer-approved, nationwide 32 m MML raster as independent
  `finland.hillshade` package, schema 1, with the original national
  `finland-preview` manifest and fixed files `hillshade.json` and
  `hillshade.pmtiles`. Require national bounds, 256 px tiles, PNG PMTiles
  v3 at zooms 8–11, valid delivery date, source/license/change attribution,
  byte limits and verified archive SHA-256 before publication. Regional
  and 8 m candidates are not supported. No new dependencies.
- Reuse the existing install/update/rollback/removal, retention, recovery,
  backup exclusion and bounded authenticated range-read infrastructure,
  with a separate cache and no graph/basemap dependency for installation.
  The raster only displays when a basemap is available. The approved
  light/dark opacity and layer order preserve relief, water, contours,
  roads and gates. Visibility is default-on and independently selectable.
- Keep old six-row inventory clients compatible through a capability
  header derived by the running integration, never a browser assertion.
  Signed hillshade catalog entries require both `map-catalog-v2` and
  `hillshade-png-v1`, in addition to the manifest and normal version
  constraints. No public catalog entry or companion version release is
  approved by this change.

### RP02 — Remember route planner layer preferences (2027-01-01)

The maintainer requested gates/barriers off by default and persistent
layer choices. Store the five ordinary planner display switches in the
existing owner-specific integration options, not persistent browser
storage. Restore them when the panel obtains an unlocked session.
Hillshade remains enabled by default; the other four switches are off.
Do not persist diagnostic coverage, map position or personal data as
part of this preference. Writes require the existing owner, transport
and unlocked-vault checks. No change to routing restrictions.

### RP02 — Route planner interaction and mode preference (2027-01-02)

Remember the active planner separately from the last history mode in
existing owner options. After an unlocked session is established,
restore the planner directly without requesting history geometry; restore
history filters when returning to the history views. The option contains
only a boolean and never map position or personal data. Apply the existing
owner authorization, secure transport and unlocked-state requirements.
Use local map feature attributes for road and gate popups independently of
condition coloring. Preserve the existing cluster zoom and layer switches.
Keep all three map mode labels visible on mobile in every mode.


### RP02 — Road readability and further optional Finland layers (2027-01-02)

The maintainer approved the documented road-stroke hierarchy and refined
it to 200% of the old motorway width for motorways; golden main and smaller
numbered paved roads use 100/150/200% at matched 650/700 cm cutoffs. Blue
ordinary gravel/unpaved strokes use the existing class-specific base as
100%, with 100/170/240% at 450/600 cm cutoffs (normalized 50:85:120).
A measured overlay must never be narrower than its underlying base stroke. The older identical-width decision is superseded
only for this approved visual rule. Keep unknown values and tracks/paths
unchanged. The current schema lacks road numbers; use existing road classes
as the first style-only approximation and validate the visual result.
This is not a classification, routing, access or physical-scale change.
The nationwide analysis supports the cutoffs; see ROUTE_PLANNING.md for
input digest, methodology, lengths and scope limitations.

Also approved as later separate packages: speed limits (summer/winter,
manual source refresh, condition and speed visible together, circular
red/yellow/black limit labels), fuel stations (ABC/Neste/SEO/St1/other,
verified source/freshness and closures), and outdoor/overnight locations
(campsites, lean-tos, wilderness huts). Source licensing, operational status,
coverage and safe refresh validation remain mandatory. No provider feed,
release, hosting or redistribution has been approved solely by this scope
approval. Do the style-only PR after #136 merges and before the pavement
pilot; iterate visual styles after acceptance, then follow ROADMAP.md.

The maintainer subsequently specified motorway `#FE7F01`, gold main and
smaller numbered paved `#F4D03F`, and blue ordinary gravel/unpaved
`#155DFC`. Add a one-pixel casing on each side of ordinary non-blue roads,
30% darker by RGB channel (motorway `#B25901`, golden paved `#AB922C`),
without casing on blue roads; retain track/path patterns. These supersede
the prior proposed muted palette, subject to light/dark visual QA.

Add the road legend to the same style PR. The planner-only icon button
sits after the map mode ribbon, with the shared toolbar gap; the native
modal reuses production style definitions and the existing × close
control. Show width classes as illustrative matched-data categories,
not measured screen scale or a promise of access/road condition.


The maintainer's subsequent visual review overrides the grey unknown
ordinary-road styling only: draw unknown/other surfaces using the
narrow blue class-specific base stroke without casing, regardless of
width-only observations. Unknown source classification, diagnostics,
track/path styles, routing and access behavior remain unchanged.
A recognized matched surface remains authoritative for display. This
is a visual assumption, not a finding that all unknown roads are gravel.

### RP02 — Restore the planner after interrupted panel access (2027-01-02)

The maintainer observed a return to the last history view after leaving
the HAOS tab inactive, without a vault unlock prompt. The panel must
restore the saved mode and layer preferences after authorized access is
re-established, including transport recovery while the vault still
reports unlocked. Do not initialize history geometry in that case.
Recheck read-only vault status when the document becomes visible,
the browser returns online or a page is restored; continue the existing
30-second status checks after transient read failures. These checks do
not renew the vault idle deadline. Preserve only a pending explicit
planner-mode preference across a recoverable status interruption,
reconcile it with the next authorized response, and do not replay other
mutations. Discard pending state on lock, terminal failure, account
change or disconnect. Keep the existing fail-closed teardown and
manual unlock requirement. No browser storage, new data or dependency.

### RP02 — Bottom-centered planner layer controls (2027-01-02)

Move the existing layer switches into a bottom-centered toolbar, with an
upward-opening menu. Place gates, road condition and future speed limits
in the quick controls. The menu groups dark map, hillshade/contours,
ABC/Neste/SEO/ST1 and campsites/lean-tos/wilderness cabins. Keep the
upper-left development panel for status, refresh and diagnostics. Use
native keyboard/touch controls, green selected and sage hover states,
responsive wrapping and scrollable menu. Close the menu on outside click,
Escape and leaving the planner. The maintainer clarified that visibility
depends on installed compatible data: no unavailable switches or empty
groups, including their headings and dividers. Existing saved layer
preferences remain unchanged when their packages disappear. The future
speed, fuel and outdoor controls remain hidden until their supported
data and rendering are implemented, not just disabled or falsely active.
This UI-only work joins the planner resume PR; the separate data package
work and release/licensing gates remain unchanged.

### RP02 — Estimated good pavement condition after resurfacing (2027-01-02)

The maintainer approved the display-only estimate to address the delay
between resurfacing and updated published condition data. Keep planned,
ongoing or undated work at the published condition. A passed reported
paving completion date may produce an explicitly labeled estimated-good
green condition on the reliably matched paved section, unless evidence
contradicts completion or a newer measurement exists. A past date is
not proof that work occurred. Never replace the original measurement or
conflate retrieval date with measurement date. Preserve source values,
provenance and uncertainty in details and the legend. Do not infer
motor-road improvements from walking/cycling work or gravel conversion.
No changes to routing or access decisions. Follow the detailed
precedence, matching, validity and test requirements in ROUTE_PLANNING.md.

Approved delivery order: pavement works/change package, direct-source
refresh, estimated condition, speed limits, fuel stations, and outdoor/
overnight locations. Keep the existing pilot, CI, HAOS, companion
release and licensing gates. Start pavement work in a separate PR from
updated clean main only after the current planner resume/layer-toolbar
PR has merged; do not add pavement runtime changes to that PR.

### RP02 — Complete the map-data foundation before route editing (2027-01-02)

The maintainer approved completing all agreed map datasets in RP02 before
starting RP03. Proceed through pavement works/surface changes and their
direct-source refresh, estimated pavement condition, speed limits,
fuel stations and outdoor/overnight points. The later approved
three-PR bundling decision supersedes the original per-dataset PR split.
All require independent install/update/remove,
package-aware layer visibility, retained owner selection, offline local
feature details, source/freshness information, and fi/sv/en UI.

Complete combined HAOS acceptance of the supported layers on both
reference instances, including concurrent speed/condition styling,
mobile and desktop behavior, data lifecycle, failure recovery and
performance, before RP03. Existing source licensing, verification,
privacy, distribution, companion version/release and security gates
remain unchanged. This decision changes milestone ordering, not the
approved distribution rights or scope of route-engine functionality.


### RP02 — Repair alternating road strokes and plan Street View (2027-01-02)

For schema-1 installed road archives, the short matched fragment overlay is
temporarily removed from automatic road styling. Raw observations,
coverage and condition remain available. Stable class-based widths and a
missing-tag fallback for numbered-class roads and residential streets
address the observed artifacts without asserting measured width or changing
source attributes. Explicitly recorded unpaved surfaces remain blue.
Restore measured classes and surface corrections after whole-road
reconciliation; the previous cutoffs remain the target. No routing or
package migration. See ROUTE_PLANNING.md.

The maintainer initially approved an external Google Street View link
as part of redesigned road details, then deferred it after reviewing the
availability-check API credential and billing requirements. A keyless
Maps URL cannot establish coverage; do not infer availability from main
road classes or gravel width above 4.5 m. No Google key, credential
setting, requests or speculative link is approved. Keep the localized road
details redesign in RP02; Street View is not an RP02 exit requirement.
Revisit only with a documented, reliable, acceptable-cost availability
mechanism and new maintainer approval. If approved later, retain the
requirement to open in a separate browser tab with referrer isolation.
See ROUTE_PLANNING.md. No Google runtime integration exists.


### RP02 — Three larger functional implementation PRs (2027-01-02)

The maintainer approved more functionality per PR to make each HAOS test
round more useful. The previous per-dataset/lifecycle PR split is
superseded for remaining RP02 work; retain focused commits and validation
of individual features within each bundle.

1. Pavement works and road condition: three Väylävirasto datasets,
   direct-source acquisition/refresh and local package lifecycle, layer
   controls and clickable work details, display-only estimated-good
   condition, localized road details redesign and complete-road
   reconciliation to restore measured width/surface styling.
2. Speed limits: nationwide optional data, user-controlled seasonal
   refresh, sign-like labels, simultaneous condition and speed display,
   speed in details and updated legend.
3. Fuel stations, outdoor and overnight points: independent optional
   packages, chain filters ABC/Neste/SEO/St1/other, campsites, lean-tos,
   wilderness huts, symbols, clickable details and layer controls.

Start bundle 1 from updated clean main after the current pavement pilot
and visual/touch regression PR is merged and required QA recorded.
Start each subsequent bundle only after the predecessor is merged and
accepted. Preserve source-specific attribution, license and data
validation, independent package lifecycles, local-first operation,
privacy, source provenance, CI and HAOS acceptance. Preserve separate
maintainer approval for software releases, Docker publication and
public data distribution. Street View remains deferred. Combined
desktop/mobile HAOS acceptance on both reference systems still precedes
RP03. See ROADMAP.md and ROUTE_PLANNING.md for bundle acceptance.

### RP02 — Local map partial failure handling (2027-01-02)

Individual optional source/tile failures are not proof that the entire map
service is unavailable. Ignore explicit request cancellation; distinguish
startup failure from a partial map-load warning identifying affected
sources. Keep persistent errors visible and offer refresh. For a temporary
503 on an archive range, retry once using the same bounded range and
pinned version; respect cancellation. Let up to eight pending/active
companion requests wait at most 750 ms for one of four read slots, without
increasing parallel disk reads. This is a bounded overload mitigation,
not a confirmed diagnosis of the reported HAOS issue. The published
package integrity, authentication and private-data boundaries do not
change. Verify on HAOS after both software components are updated.

### RP02 — Conservative road reconciliation and condition estimation (2027-01-02)

Use a new local schema-2 Digiroad archive from the same verified OSM
snapshot and national candidate cache. Preserve schema-1 installation and
rendering. Raw fragments remain observations, not automatic road strokes.
Only a complete OSM way, with union of matched intervals covering every
original segment (2 cm rounding tolerance), can receive an agreed surface
or width class. Reject conflicting surface evidence, mixed width classes
and incomplete coverage; preserve all raw observations for road details.
The national run produced 5,720 accepted whole-way features, a small
subset of candidate ways. Keep the existing class-based widths as the
minimum rather than neutralising the entire fallback map. The maintainer
confirmed the stable class-based presentation removed the jagged widths.
Add a 1 CSS-pixel casing on each side of the widest blue gravel stroke
only (30% darker, #0F41B0), including the matching legend sample; no extra
fill width or casing on other gravel classes or tracks. Where a measured
class cannot exceed the minimum, report the measured range in details
rather than claiming the visual stroke represents a physical measurement.

Condition estimation is display-only, uses the existing condition toggle,
and retains the original measured class. Require a schema-2 overview
bound to the actual base and Digiroad checksums. Only an eligible measured
class 1–3, a matched single-carriageway/main-lane address, full work address
containment, compatible geometry in both main directions, and a past
reported completion date are eligible. Conflicting or uncertain overlap,
gravel conversion and newer/same-day measured dates block improvement.
Unknown measurement dates are disclosed, not manufactured from retrieval.
The source is also a plan; a past completion date is not verified physical
completion. Require installed road and gravel conversion evidence for
every installed road-work year; the first tested year is 2026. Preserve
measured condition when requirements or resource limits are unmet. Recompute
from local inputs after changes and calendar-day rollover. No routing
changes, new runtime dependencies, external map requests or public
distribution. Review data licensing before any public release.

### RP02 — Planner toolbar and attribution separation (2027-01-02)

Keep on-map attribution and the standard renderer toggle rather than
defaulting all credits to hidden or shortening them before a source-by-source
license review. The centered layer toolbar reserves the actual attribution
space plus 12 CSS pixels, with a 44-pixel minimum bottom inset; the mobile
navigation controls stay above the toolbar while attribution remains on the
bottom edge. The layer menu scrolls within the remaining height. Preserve
existing source credits, links and Data and licenses dialog.
