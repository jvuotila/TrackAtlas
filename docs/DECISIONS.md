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
