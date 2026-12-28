# TrackAtlas — development progress

### Reports with mixed activity formats

- Use stored TCX and FIT metrics in usage reports, season highlights and
  their activity details. Calculate missing legacy GPX metrics on demand.
  Previously, a GPX-only metrics check rejected TCX and FIT activities,
  leaving report results and period options unavailable.

### Backup download and restore layout

- Use the same themed card, encryption notice, input treatments and
  divided action row in the download and restore dialogs. Highlight
  recovery-key selection as a separate field in the restore dialog.
- Give both dialogs the standard header close button. After a browser
  download starts, label the remaining dismissal action Close.
- The standalone synthetic preview opens either dialog without saving or
  restoring a vault. Existing localized strings and backup behavior
  remain in use.
- The maintainer verified backup download and restore in HAOS.

### Archived-vault management layout

- Show archives newest-first with the selected archive's date and ID next
  to distinct restore and delete cards. The cards stack on narrow screens
  and share a sticky dialog header. Both confirmations reset on selection.
- Restore requires the selected archive's passphrase and confirmation.
  Deletion is available from the unlocked vault and has its own confirmation.
  An uncertain deletion disables further deletion in the open dialog.
- Added preview data and the new UI strings in all 12 locales. Verified the
  preview at phone and desktop widths.
- The maintainer verified deletion of an archived vault in HAOS.

### Selected route speed colors on road-matched geometry

- Draw the active route on the geometry already chosen for the map,
  including accepted Valhalla paths and screened recorded fallbacks.
  Attach speed colors to that same path without drawing a second route
  from the original GPS coordinates.
- Keep uncovered sections green when the original speed cannot be
  associated with the visible path. Reuse the aligned colors between
  geometry changes and skip off-screen color strokes.
- The maintainer verified that the selected route no longer draws twice
  in HAOS. Opening it still used the overview's 100 m simplification,
  which could hide road bends until zooming. The focused request now uses
  a 2 m base tolerance. A synthetic regression verifies that a saved road
  bend appears both on opening and after zooming.

### FIT calorie estimates and source-reported top speed

- Estimate FIT active calories from reported total calories and the FIT
  profile when the device did not provide an active value. The estimate
  uses Mifflin–St Jeor scaled by 1.2 and by recorded timer duration.
  Profile inputs remain inside the FIT detail parser. Both activity detail
  views identify calculated active calories as an estimate.
- The top-speed tile uses the FIT or TCX maximum when available and falls
  back to the GPS-derived maximum. The display limit applies to either
  value. Route analytics use the GPS analysis.
- The standalone preview has a synthetic FIT calorie estimate and reported
  speed. All 12 language resources include the calorie estimate label.

### Moving time in activity details

- Both activity detail views show moving time after elapsed duration when
  the existing GPS speed analysis can determine it. This is the same moving
  time used by the usage reports. Unknown moving time is omitted.
- Verified that active and total calories show in separate tiles when
  both are present. A total alone leaves the active-calories tile hidden.

### Shared activity chart time

- Both activity detail views align timed charts on active recording time.
  FIT timer events define pauses when available. Timed GPS tracks skip
  recording gaps and stops of at least 30 seconds. Indoor TCX uses gaps
  in the full recorded observation stream.
- Heart-rate charts join measured endpoints across dropouts of up to
  10 seconds within a recording section. Longer dropouts stay visible.
  Chart changes require no migration or reimport.
- Elevation and temperature charts join consecutive measured endpoints
  across gaps for the line and fill. Hover and synchronized cursors use the
  original sample runs, so a visual connection has no position or reading.
- Passed 127 Python tests, 13 targeted Chromium tests, and 11 JavaScript
  tests. Verified the offline preview at phone and desktop widths.

### Map framing after filtering or selection

- Changing shared filters fits the filtered routes or heatmap tracks from
  overview geometry. An empty result keeps the current camera position.
- A route clicked on the map uses the same full-route framing request as an
  activity opened from the list. Later viewport loads retain manual zoom.

### Activity detail layout

- Activity metadata uses two columns in the map and library detail views.
  The recording device, equipment and tags appear on the left. The rating
  and original filename appear on the right. Notes span both columns.
- All three speed legend labels show the multiplier unit.
- Chart captions, the laps caption, the speed legend title and metadata
  labels share the same typography. Charts begin with their individual
  captions. Attached filenames are shown with the downloadable files.
- Original and attached filenames share the same outlined appearance.
- TCX and FIT details place distance, elapsed and moving time, calories,
  and temperature first. Ascent, descent, speed and heart rate follow in the
  second group, with cadence and power in the third. Each group wraps on
  narrow screens. Without a temperature chart, the first row's last column
  stays free at full width.
- GPX details place distance and times in the first group, then elevation
  gain, elevation loss, and speeds in the second. Four-column layouts keep
  the last position in the first row free when only those three metrics are
  available. Elevation, speed, heart rate, cadence, power and temperature
  tiles share their corresponding chart fills.
- In both activity detail views, the title and close button stay visible
  while scrolling through the details. Closing the activity list clears its
  map selection and returns directly to the map.

### Cross-format import review

- GPX, TCX and FIT previews suggest existing activities from another format
  using recorded start time, duration, distance and track endpoints. A file
  with a suggestion is skipped by default and can be imported separately.
  A matching source can also be attached. All members of a multi-activity
  document require distinct matching targets for an atomic attachment.
  Activity details show downloadable attached originals.
- The maintainer verified in HAOS that two Garmin FIT files imported from
  ZIP archives could be attached to their suggested TCX activities. The
  detail view showed the FIT source link and supplemental measurements.
- The same check exposed a TCX duration display issue: a recorded lap timer
  value can appear as elapsed duration while moving time uses the GPS
  timestamps. At import, TCX elapsed duration now takes the longer of
  the known recording span and the complete lap timer total. Vault version
  13 corrects saved TCX durations from existing timestamps and preserves
  the original files and activity associations.
- Activity details prefer the FIT session's elapsed time when a FIT source
  is available, including existing attachments. Round this elapsed time to
  the nearest second for display. Prefer FIT moving time calculated from
  recorded speeds during active timer intervals with at least 95% sample
  coverage. Fall back to the GPS estimate when available. Resolve both from
  the retained FIT on opening details, so existing attachments update
  without reimporting. Preserve the chart clock and map and statistics data.
- Chart traces use a thinner stroke while retaining the existing average lines.

### FIT and mixed ZIP import

- FIT activity files use the same import preview, categories, original
  download and map pipeline as GPX and TCX. Original FIT bytes are
  retained in the encrypted vault. Existing vaults need no schema migration.
- ZIP contents are previewed as individual files. A selection can contain
  at most 500 files after counting ZIP members. Each activity file is
  limited to 16 MiB and each compressed archive or expanded ZIP selection
  to 64 MiB. Invalid files are reported without saving them.
- FIT sensor and elevation charts use the recorded timer intervals when
  those events describe the session. They use the recorded Celsius
  measurements and synchronize the cursors using original timestamps.
- FIT details show the recording device when it is identified by the creator
  message or the file metadata. Existing FIT activities can show the device
  from their retained source files.
- The standalone preview includes a synthetic FIT ride with a timer pause.
- Activity details plot speed from screened GPS legs in both map and library
  views. The speed chart follows the moving average. Heart rate, cadence, and power
  also show their averages. Chart cursors remain synchronized.
  Elevation and speed use the taller layout when they are the only charts.

### TCX measurements in activity details

- Both activity detail views show available heart rate, cadence, and power
  summaries, elapsed-time charts, and lap rows. Indoor recordings show
  sensor data without requiring a GPS position. Missing measurements
  leave chart gaps and absent lap columns are omitted.
- The detail request reads the selected recording from its original TCX
  inside the unlocked encrypted vault. Existing imports work without a
  migration or reimport. Charts retain extrema in a bounded payload and
  summary values use the full recorded samples when present.
- The detail metric grid includes the available active and total calories,
  average and maximum heart rate, cadence, and power, and average temperature.
  Lap calories are summed only with complete coverage. Active calories
  and Celsius temperature require corresponding recorded fields.
- The TCX recording device name appears below equipment in a separate
  badge. The device identifier is excluded from the detail response.
- Sensor charts share the elevation profile renderer and map marker.
  The marker uses the original position of each timed sample and clears
  over gaps or samples without coordinates. Temperature has its own
  chart when timed Celsius samples are available.
- Each chart shows a hover and keyboard-focus cursor. The other charts
  in that activity use the same recorded instant and leave gaps clear.
- TCX details use the same 840 px target in the map and library, with six
  metric columns when space permits. The library keeps its list width
  when split. TCX charts use a compact height. GPX elevation retains
  its original height.
- The standalone TCX ride shows all four sensor charts, the elevation
  profile, and two laps. Verified all five profiles and summary tiles on
  Finnish mobile and English desktop previews. The 25 focused tests,
  frontend type and syntax checks, and 11 JavaScript tests passed.

### Shared GPX and TCX import

- The existing preview accepts mixed GPX and Garmin TCX v2 files and expands
  multi-activity TCX documents into individual recordings. It shows lap
  counts, recorded measurements, and when an activity has no GPS route.
- Choose categories and road profiles for the batch or individual recordings.
  The preview suggests a category when a recognized TCX sport uniquely
  matches the user's categories. Optional matching starts after the import
  commits and keeps the recordings available if Valhalla cannot match them.
- Vault schema v11 keeps one encrypted copy of each original TCX document.
  Indoor activities appear in the library without map geometry. Downloading
  a member returns the complete original. Added strings to all 12 locale
  resources and refreshed the offline preview with a synthetic TCX example.
- Backend verification covered multi-activity import, exact original
  export after deleting a sibling, timestamp and coordinate validation,
  rejection of DTDs and plan-only TCX, and rollback of invalid choices.
  The offline preview was verified in Finnish on mobile and English on
  desktop. The preview uses simulated Valhalla responses.
- All 322 Chromium tests and 340 backend tests passed. One opt-in backend
  test was skipped. The focused migration suite also covered v10 and v11
  backup restores. Frontend type checks, the build, 11 JavaScript tests,
  Ruff, mypy, and the diff check passed.
- A deployed check on `5c5ba14` confirmed bicycle matching, activity
  retention, and original TCX download. The user also saw a GPX-only
  picker when trying to import without matching. The picker in the
  release serves GPX/TCX strings and accepts both extensions. A dedicated
  Chromium test passed against that release without Valhalla, along
  with seven Home Assistant integration and TCX API tests. Reloading
  without the browser cache restored TCX import on the deployed instance.
- Import shows batch and activity road profiles only when Valhalla is
  configured. Without it, outdoor tracks remain eligible for matching
  later. Indoor activities and category choices still work during import.

### Dedicated road matching for GPX activities

- The map toolbar opens a road matching view beside Classifications when a
  local Valhalla endpoint is configured. The view lists eligible unmatched
  routes across the vault, assigns profiles per activity or in bulk, and
  runs one profile at a time. The existing setup guide and display option
  stay in Integration settings.
- Vault schema v10 stores explicit matching preferences, including exclusions.
  Existing matches carry forward. Prior unmatched activities start without
  a profile and need an explicit selection. An in-flight result cannot be
  published after its profile changes or the vault locks.
- All 12 UI locale resources have dedicated strings. The offline preview
  uses synthetic GPX entries and simulated matching. A deployed Home
  Assistant and Valhalla check is still pending. No runtime dependencies
  were added.
- All 320 browser tests passed in the full run. Two legacy migration
  fixtures in that run needed updates for v10. After updating them, all
  334 non-browser tests passed with one opt-in case skipped, and all 27
  targeted backend and Chromium checks passed. The 11 JavaScript tests,
  frontend type and syntax checks, Ruff, mypy, and the diff check passed.
  The offline preview was checked at mobile and desktop widths and in
  all 12 locales.

### Session — 2026-12-26 / Top-speed display limit

- The normal top-speed card now shows the configured display limit when the
  actual speed exceeds it. Activating the card flips to the actual speed and
  back; the underlying speed and saved setting are unchanged. The switch and
  accessible action labels were updated in all supported locales.
- Three targeted browser tests and two package tests passed. Frontend type
  checking, build, 11 JavaScript tests, Ruff and `git diff --check` passed.
  HAOS, physical-device behavior and linguistic review remain unverified.

### Session — 2026-12-26 / Recovery-key user test

- The maintainer reported completing the proposed clean-install recovery test:
  creating a vault with synthetic GPX and metadata, generating a recovery key,
  resetting the passphrase with it, and restoring a recovery-enabled backup to
  a separate test environment. They reported that the wrong-key case also
  behaved as expected without replacing the existing vault.
- This is a maintainer-reported functional test, not an independent security
  review or a complete A05 acceptance run. Exact software versions and device
  details were not reported; byte-for-byte comparison was not specified.
  Recovery remains experimental and A05 and M09 remain open.
- The maintainer confirmed that independent security review remains open;
  no paid assessment is planned. Do not treat other tests as its replacement.

### Session — 2026-12-26 / Archived-vault dialog

- Removed the archive dialog's Cancel button and aligned its restore action
  to the left. Escape and the close button dismiss the dialog, except while
  archive deletion is pending. The separate backup dialog is unchanged.
- Increased spacing between the local HTTP consent checkbox and its label.
- Aligned the recovery-key checkbox and label in the backup restore dialog.
- Nine focused browser tests, frontend type checking and build, Ruff checks
  and formatting, and `git diff --check` passed. HAOS and physical-device
  behavior remain unverified.

### Session — 2026-12-26 / Locked-screen recovery options

- Moved backup restoration, starting over, recovery-key reset and archived
  vaults into an initially collapsed, keyboard-accessible section on the
  locked screen. Backup restoration and available archives remain directly
  visible during first-time setup. Existing confirmation and authorization
  behavior is unchanged.
- Added an accessible copy button and indeterminate progress indication for
  recovery-key setup. Fixed archive confirmation layout, added a close button,
  and aligned backup and archive dialog actions. The clipboard may retain a
  copied key after the panel clears its own state.
- The browser and package suites passed 316 tests before the final archive
  action reorder and progress-expiry adjustment; 20 focused browser checks
  passed afterward. `npm run check`, `npm run build`, `npm test` (11 tests),
  Ruff lint/format and `git diff --check` passed. A separate local-HTTP browser
  check exercised copying a synthetic key without a mocked clipboard.
- The changes remain local and have not been verified on HAOS or physical
  devices. The recovery feature remains experimental and requires independent
  security review before use with private data.

### Session — 2026-12-26 / Experimental recovery-key implementation

- Connected recovery-key setup, passphrase reset and versioned single-file
  backup/restore to the vault API. An unlocked owner can create a key in
  General settings; the locked screen and backup restore dialog accept it.
  New vaults use the same settings action rather than an automatic setup
  prompt. Recovery-enabled backups are incompatible with older TrackAtlas
  versions; legacy backups and retained archives keep their original
  credentials. The pre-migration archive remains accessible using its old
  passphrase. Direct archive restore with a recovery key and key rotation
  are not implemented.
- Setup displays the key temporarily, requires confirmation and the current
  passphrase, and clears the display on cancellation, expiry, locking or
  account change. English and Finnish have dedicated strings; other locales
  currently use English for recovery text. Browser tests use a controlled HA
  harness rather than the real server.
- Recovery, vault, schema and package suites passed 166 tests with one opt-in
  large-backup test skipped. The browser suite passed 299 tests before the
  final recovery error-handling changes; afterward 19 focused browser and API
  checks passed, including owner isolation and synthetic secret checks.
  `npm run check`, `npm run build`, `npm test` (11 tests), Ruff, mypy and
  `git diff --check` passed.
- This is an experimental prototype for disposable synthetic data only.
  Independent security review, interruption and key-leakage coverage,
  HAOS integration and physical-device validation remain open. No new
  dependencies were added. Do not treat successful local tests as a release
  or private-data security approval.

### Earlier session — 2026-12-26 / Recovery-key design

- The maintainer chose a single-file format for future recovery-key-enabled
  backups, accepting that older TrackAtlas versions cannot read that format.
  Existing backups must remain restorable with their original passphrases.
- Recorded a candidate recovery-key and migration design in
  DECISIONS.md. The present SQLCipher vault is encrypted directly with the
  passphrase, so implementation affects vault migration, passphrase changes,
  archives, and portable backup/restore rather than only the settings screen.
  A disposable local SQLCipher 4.20.0 probe verified encrypted synthetic
  database copying, separate credential slots, incorrect-credential
  rejection and passphrase-slot rekeying. It is not integrated production
  code or an independent security review.
- Initially added a SQLCipher-encrypted passphrase slot and synthetic tests
  independently of the active vault. The later integration and its outstanding
  security and platform validation are recorded above.
- Added preparation of a separate encrypted recovery-enabled candidate, with
  an authenticated vault/slot binding, and passphrase-slot replacement using
  either the passphrase or a randomly generated direct recovery key. Local
  synthetic tests cover original-vault preservation, incorrect credentials,
  mismatched bindings and replacement failures. These
  functions initially did not publish the candidate or expose a user-facing
  operation; subsequent integration is described above.
  The key-slot, activity schema, vault and package suites passed 151 tests,
  with the opt-in large backup test skipped. Ruff and mypy passed.
- Added bounded random-access reads of finalized encrypted backup staging as a
  foundation for parsing a future single-file backup without plaintext disk
  staging. The existing SQLite VFS now uses the same range reader. The activity
  schema, vault and package suites passed 137 tests with the opt-in large
  backup test skipped; Ruff, formatting, mypy and `git diff --check` passed.
  The new backup format was added subsequently as described above.

### Session — 2026-12-26 / Archived vault management

- Added owner-scoped archive listing and restoration on the vault screen and in
  backup settings. Restoration requires the archive's original passphrase,
  verifies an encrypted copy and retains both the selected archive and any
  replaced vault. An unlocked owner can explicitly delete a selected archive;
  other backups are unaffected and physical erasure is not guaranteed.
- Synthetic backend tests cover different owners, incorrect passphrases,
  deletion, unexpected archive contents, cancellation and uncertain
  publication. Browser tests cover confirmation and mobile/desktop layouts.
  Archives containing unexpected files or SQLite journal/WAL sidecars are
  rejected without modifying the archive or active vault. HAOS and
  physical-device validation are still required.
- `.venv/bin/pytest -q tests/test_vault.py tests/test_package.py` passed
  90 tests with the opt-in large backup test skipped; the browser suite
  passed 292 tests. Frontend type checking, build and 11 JavaScript tests,
  Ruff checks and formatting, mypy, and `git diff --check` passed.
- The maintainer subsequently requested a recovery key for existing and newly
  created vaults. The experimental implementation and remaining release
  blockers are recorded above.

### Session — 2026-12-26 / Start over after passphrase loss

- Added an explicit locked-screen action for the authenticated owner to set
  aside an encrypted vault and create a new one. A confirmation explains that
  the old data is not transferred, the old passphrase is still required, and
  the archive consumes disk space. The operation retains the vault and owner
  binding; it does not provide password reset or a recovery key.
- Authorization, locked-state and transport checks, preservation of another
  user's vault, legacy vaults, cancellation, and uncertain publication are
  covered by synthetic tests. The vault suite passed 80 tests; the opt-in large
  backup test was skipped. Browser and package suites passed 287 tests.
  Frontend type check and build, JavaScript tests, Ruff, mypy and
  `git diff --check` passed.
- The maintainer reported that a second user saw their own vault rather than
  the first user's, and a non-backup upload was rejected while the original
  vault remained usable after reload. These are partial device observations,
  not direct API or full data-integrity verification.
- This new action and manual recovery of its retained archive have not been
  verified on HAOS or physical devices. A05 remains open.

### Session — 2026-12-26 / Original GPX download in map details

- The maintainer downloaded one route from the original and restored vaults
  and reported that both files were exactly 5,804,230 bytes with matching
  SHA-256 checksums. This compares one pair of vault exports, not the
  originally imported source file or every activity.
- Added the existing plaintext-confirmed original GPX download to map
  activity details, including activities opened from reports. The action is
  unavailable while editing and uses the existing authorized export endpoint.
- Added space for editor focus outlines, including the activity name and
  notes fields in both list and map details.
- The full browser suite passed 273 tests before the focus adjustment; 12
  focused download and editor outline cases passed afterward. Frontend type
  checking, build, Ruff and `git diff --check` passed.
  This change has not been verified on HAOS or physical devices.

### Session — 2026-12-26 / Search and editor investigation

- Activity name search now matches composed and decomposed Unicode characters
  consistently, retaining case-insensitive and accent-sensitive matching.
  The search focus outline has space within the scrollable controls.
- Synthetic browser checks show that opening the editor after a local search
  does not request or filter the map. Opening an activity does request its
  focused route and a subsequent viewport update; a delayed viewport response
  can arrive after the editor opens. Both map and metadata operations share the
  vault mutex, but the cause of the reported HAOS delay has not been measured
  and no editor performance fix is claimed.
- `.venv/bin/pytest -q tests/test_panel_browser.py` passed all 269 browser
  tests. Frontend type checking, build, 11 JavaScript tests, Ruff checks for
  the browser tests and `git diff --check` passed. The changes have not been
  verified on HAOS or physical devices.

### Session — 2026-12-26 / Restored notes and progress feedback

- The maintainer reported that activity notes survived another backup restore.
  The uploaded backup was approximately 663.7 MB and a backup created after
  restore was approximately 665.2 MB. These file sizes do not demonstrate
  equality or inequality of the underlying activity data; original GPX bytes
  have not yet been compared.
- The maintainer observed a long 0% and a 50% step during backup checking,
  with 100% passing too quickly to see. This phase reports two completed
  checks, not continuous progress within either integrity check. No
  time-based or inferred percentage was added.
- Activity details now load the selected activity's notes through the existing
  authenticated metadata endpoint and show nonempty notes above the original
  filename, including in map details. Empty notes are omitted.
- `.venv/bin/pytest -q tests/test_panel_browser.py` passed all 263 browser
  tests. Frontend type checking, build, 11 JavaScript tests, Ruff checks for
  the changed tests and `git diff --check` passed. The new notes display has
  not yet been verified on HAOS or physical devices.

### Session — 2026-12-26 / Restore progress on HAOS

- After installing main commit `193a6b0` and restarting Home Assistant, the
  maintainer tested the replacement confirmation in a regular browser using a
  deliberately wrong passphrase. They reported that the confirmation appeared
  and they cancelled it. After reloading the shared browser, the unlocked
  test vault still showed 170 activities; this is not a byte-for-byte check.
- The maintainer then reported that a restore with the correct passphrase
  succeeded, its content looked correct, and the progress percentages were
  informative. Backup size, duration, individual phases and byte-for-byte
  GPX comparison were not reported. This verifies a device smoke test, not
  every phase or the complete A05 procedure.
- The test device served frontend code containing the new restore progress and
  OSM layout. In the shared browser the OSM prompt had a pale red background
  and a visible gap above the map summary. Other devices, themes and viewport
  sizes remain unverified on HAOS.

### Session — 2026-12-26 / HAOS restore follow-up

- On a disposable HAOS test installation, the maintainer confirmed synthetic
  data and an independent recovery backup. With TrackAtlas `234c50a`, a
  restore using a wrong passphrase reported that the backup was invalid,
  unsupported or had the wrong passphrase. After reloading, the unlocked
  vault still displayed 170 activities and the same aggregate metrics.
  This does not establish byte-for-byte preservation of all data.
- While attempting to test cancellation, the maintainer reported that no
  replacement confirmation appeared after pressing the restore button.
  A restore with the correct passphrase proceeded instead. The restored
  vault appeared locked; the maintainer reported that it opened successfully
  and that its content looked correct, with 170 activities. Cancellation
  remains unverified. The deployed frontend calls `window.confirm` before
  submitting a replacement, but why no confirmation was observed in the
  shared browser is unknown. A separate harmless `window.confirm` probe in
  that browser failed with `plugin:dialog|confirm not allowed by ACL`; this
  does not establish how the restore confirmation was handled. Investigate
  in an ordinary browser before further replacement tests.
- The new restore progress implementation was not installed on this device,
  and its HAOS behavior remains unverified. A05 remains open.

### Session — 2026-12-26 / Restore progress and consent layout

- Restore reports received bytes, completed input checks, copied database
  pages and completed candidate-preparation steps through a transient,
  owner-scoped progress endpoint. Percentages apply to each phase, not the
  complete restore; upload finalization and publication remain indeterminate.
  Checks and preparation counts are not estimates of elapsed time. The
  endpoint respects the existing transport policy and explicit local-HTTP
  setup consent. No restore upload size cap or plaintext staging was added.
- Backup downloads use `YYYY-MM-DD_trackatlas_backup.db`; the browser uses its
  local date and the API's suggested filename uses Home Assistant's local
  date. The OSM consent prompt now keeps a gap above the resizable map summary
  and uses a theme-aware pale red tint.
- In local tests, `.venv/bin/pytest -xq` passed 549 tests with the opt-in large
  case skipped; a separate 320 MiB synthetic HTTP transfer passed with actual
  intermediate restore-copy progress. `.venv/bin/ruff check .`,
  `.venv/bin/ruff format --check .`, `.venv/bin/mypy`, `npm run check`,
  `npm run build`, `npm test` (11 tests) and `git diff --check` passed.
  The new progress behavior and layout have not been verified on HAOS or
  physical devices; translations require linguistic review and an independent
  security review remains outstanding.

### Session — 2026-12-26 / M09 portable restore validation

- Extended the cross-user HTTP restore test to check restored synthetic
  metadata, the locked state before unlock, the new owner binding, rejection
  of an anonymous user and an unrelated administrator, and replacement of
  destination-only metadata rather than a merge. The full vault and migration
  suites passed again: `115 passed, 1 skipped`; the skipped opt-in large
  transfer was not rerun in this session. Ruff and formatting checks passed.
- The maintainer reported: "Voin vahvistaa että holvin palauttaminen
  varmuuskopiosta toimii." They subsequently confirmed a transfer between two
  HAOS installations using TrackAtlas commit `234c50a`, Core 2026.12.3 on the
  source and 2026.12.2 on the destination, and Supervisor 2026.12.4 on both.
  The accounts had the same name but belonged to different installations;
  their underlying user IDs were not reported. The maintainer checked the
  locked state, activities and metadata after restore. A wrong passphrase
  failed to unlock the vault, and changing the passphrase with a wrong current
  passphrase displayed an error. They reported the backup file size had not
  changed, without stating its size. Data type, a byte-for-byte GPX comparison,
  and replacement of an existing vault were not reported. This smoke test
  does not complete the cross-installation acceptance procedure.
- The maintainer subsequently reported that a restore attempt with a wrong
  passphrase was rejected with the message "Varmuuskopio on virheellinen, sitä
  ei tueta tai tunnuslause on väärä." The test environment and whether an
  existing destination vault was preserved were not reported for this attempt.
- The maintainer later reported that restoring with the correct passphrase
  replaced an existing vault without errors and that the vault worked normally
  afterward. The restore took a long time; no elapsed time or additional
  content comparison was reported.
- Extended the synthetic authenticated HTTP test to compare the original GPX
  bytes after restoration to another simulated user. Added HTTP tests verifying
  that corrupt and truncated backups are rejected without replacing the
  existing vault or losing its synthetic GPX. Wrong-passphrase, plaintext and
  schema rejection cases were also run.
- On the local development environment, the focused HTTP selection passed
  7 tests; the staged-input, supported-migration and recovery selection passed
  17 tests. The complete vault and migration suites then passed 115 tests with
  one opt-in large test skipped, and 28 backup/restore browser tests passed.
  These results are not HAOS or independent security-review results. Acceptance
  A05 remains open pending the remaining documented scenarios.

### Session — 2026-12-26 / Backup phase progress

- Export reports snapshot page-copy progress and completed verification checks
  through an authenticated, transient owner-scoped endpoint. The browser
  displays each phase separately, and download progress when its size is known.
  Verification counts three completed checks, not progress within a check.
  Restore remains indeterminate.
- Supported file pickers stream the response to the selected file and close the
  dialog only after the writable stream closes. A cancelled picker does not
  start export; denied pickers report an error. Without a picker the Blob
  download starts and the dialog remains open because saving cannot be
  confirmed. Browser or embedded-HA support and memory use remain unverified.
- Focused export authorization and browser tests passed, including checking
  phases, owner isolation, insecure transport, fallback and simulated save
  failures. A 320 MiB synthetic HTTP export and restore passed with progress
  enabled. The full Python suite passed 531 tests with one opt-in large test
  skipped; the same large test passed separately. Ruff, formatting, mypy,
  frontend type checking and build, and all 11 JavaScript tests passed. A
  full HAOS acceptance procedure, language review and independent security
  review remain outstanding. See the later restore report above.

### Session — 2026-12-26 / Backup interface

- Moved backup and restore to the end of integration settings. The encrypted
  backup file selector is now visible only for restore; a CSS display rule had
  overridden its hidden state for export.
- Export and restore show an indeterminate progress bar while the operation is
  running, including export preparation and browser response reading. Export
  errors now use the backup-specific error message rather than the GPX one.
- Eighteen focused Chromium backup/restore tests passed at mobile and desktop
  widths, including delayed export and restore and failure handling. Frontend
  type checks, build and 11 JavaScript tests passed. Real-device behavior
  remains unverified.

### Session — 2026-12-26 / Large portable backups

- The experimental implementation now streams uploads into an encrypted
  SQLCipher staging database and reads them through a custom read-only SQLite
  VFS. The active export, restore and frontend paths no longer impose the
  128 MiB cap. Download still uses a browser Blob; client resource consumption
  and real-device limits remain unverified. Encrypted staging, the candidate,
  the original vault and a retained recovery copy require free disk space.
- An opt-in local HTTP integration test exported and restored 320 MiB and
  1 GiB of synthetic source payload between different simulated HA users.
  On macOS ARM64 these passed in 11.99 and 36.99 seconds; peak RSS for the
  entire pytest processes was 284,950,528 and 267,796,480 bytes respectively.
  These are not HAOS or browser memory measurements.
  Staged validation tests cover wrong keys, damaged and truncated input,
  plaintext input, appended bytes, missing chunks and encrypted staging
  journals. Disk-full simulations and restore cancellation are also tested.
- The required VFS symbols were found in the CPython 3.14 musllinux aarch64
  and x86-64 `sqlcipher3` 0.6.5 wheels. Exported symbols alone do not prove
  ABI behavior or successful execution on HAOS. Real HAOS transfer,
  independent security review, browser memory,
  slow-transfer and device-resource validation remain open. The older test ZIP
  still contains the 128 MiB cap and must not be used for a large vault.
- Before removing the obsolete in-memory restore path, the complete local suite
  passed 519 tests with the opt-in large test skipped. After removal, 65 focused
  backup, restore and browser tests passed (one large test skipped), and the
  320 MiB HTTP test passed again. Ruff, formatting, mypy, frontend type checking
  and build, and all 11 JavaScript tests passed.
- The maintainer reported 315.5 MB of original GPX files in a four-year vault
  and requested no fixed application-level backup size limit.
- On the local macOS ARM64 development machine, a disposable SQLCipher staging
  experiment wrote and read 320 MiB and 1 GiB of synthetic untrusted bytes in
  1 MiB chunks. Peak process RSS was 50,872,320 and 53,329,920 bytes; encrypted
  database sizes were 342,761,472 and 1,096,830,976 bytes. Synthetic markers
  were absent from the database and an observed rollback journal, and a wrong
  key was rejected. These are isolated staging checks, not HAOS results.
- A separate disposable native SQLite VFS proof of concept read SQLCipher
  backups from such encrypted staging and copied them into encrypted candidate
  databases. With 320 MiB and 1 GiB of synthetic payload, peak RSS was
  74,547,200 and 69,386,240 bytes and total local runtime 6.92 and 21.20
  seconds respectively. The experiment verified read-only access, contents,
  SQLCipher integrity, encrypted output and wrong-passphrase rejection; a
  separate 2 MiB run rejected damaged, truncated and plaintext inputs. Another
  synthetic probe copied a schema-v1 backup, used the existing migration to
  v9 and rebound the owner. It did not exercise the HA endpoint, frontend or
  interrupted restore.
- The separate native proof of concept was not integrated; the application
  uses a new Python VFS implementation, which remains experimental.

### Session — 2026-12-26 / Portable encrypted vault

- Implemented encrypted export and cross-user restore in integration settings,
  with a restore option before vault initialization. The destination user must
  be authenticated and authorized; the backup passphrase is required. Restore
  ends locked, migrates supported schema versions 1–9 in an encrypted candidate,
  rejects newer schemas and requires explicit confirmation to replace a vault.
- In this earlier implementation uploads were limited to 128 MiB and checked
  in memory before writing to disk. Replacement retains the previous encrypted
  vault and startup recovers interrupted renames. Publication failures can have
  uncertain outcomes; the UI warns against blind retries. External-service
  consent is cleared. Encrypted recovery archives and crash-abandoned temporary
  directories are not automatically deleted; see README for their location.
- Synthetic tests on macOS ARM64 exercise cross-user transfer, validation,
  migration, interruption, encrypted artifacts and responsive browser flows.
  Published `sqlcipher3` 0.6.5 CPython 3.14 musllinux and manylinux wheels for
  ARM64 and x86-64 export the required C symbols; executing the workflow on
  HAOS and verifying memory use and actual wheel behavior remain outstanding.
- Validation: `.venv/bin/pytest -xq` passed 506 tests. One subsequently added
  export-size test passed separately; the final `.venv/bin/pytest -q
  tests/test_vault.py tests/test_activity_schema.py` passed 103 tests.
  Ruff, formatting, mypy, `git diff --check`, `npm run check`,
  `npm run build` and `npm test` (11 tests) passed. Browser checks use
  Chromium emulation, not real HAOS devices.
- At this point no cross-HAOS test or independent security review had been
  recorded. See the later restore report above. Use only synthetic data until
  security and privacy acceptance gates are met. The project-instruction
  conflict concerning per-user vaults remains unresolved.

### Session — 2026-12-26 / M09 synthetic map performance

- On Apple M4 Max, 36 GiB RAM, macOS 27.3.1, Python 3.14.2 and SQLCipher
  4.20.0, ran `/usr/bin/time -l .venv/bin/python -m
  experiments.map_pipeline_benchmark --tracks 50 --points 8000 --repeats 4`,
  then repeated it separately with `--fallback` and `--legacy-overview`.
  Each run imported 50 generated tracks of 8,000 points into a temporary
  encrypted vault; road matching was off.
- Normal / R*Tree-disabled / cleared-overview runs respectively returned 50
  overview routes and 13 buffered-viewport routes. First overview times were
  4.28 / 3.84 / 976.10 ms, buffered-viewport medians 47.05 / 45.02 / 45.18 ms,
  and cold speed-bounds times 1,880.86 / 1,834.22 / 1,882.99 ms. Median
  import times per file were 65.42 / 64.14 / 64.17 ms; the benchmark does not
  measure the full browser batch-import workflow.
- Overall process elapsed times were 6.54 / 6.39 / 7.39 s, with maximum
  resident sizes 165,412,864 / 163,397,632 / 166,084,608 bytes. These include
  fixture generation and all operations, not just map rendering. Clearing
  overviews simulates a cold cache, not an actual migration.
- These are single local runs, not HA OS, network, browser, concurrent-user or
  road-matching measurements. No agreed performance budget was applied.
  A15 remains open pending representative end-to-end batch measurements,
  supported-device resource measurements and agreed bounds.

### Session — 2026-12-26 / M09 validation baseline

- The maintainer confirmed that the equipment last-use date appears in edit
  mode. This does not independently verify every date calculation.
- The maintainer confirmed that GPX download works and uses the original
  filename rather than the edited activity name. This observation does not
  independently verify byte-for-byte equality of the downloaded content.
- The maintainer also reported successful import, editing, map display,
  locking after restart, restoration and vault passphrase change. The exact
  tested versions, data and restoration procedure were not specified in
  this report; it does not by itself close the broader acceptance gates.
- On macOS ARM64, Python 3.14.2 and Node 26.15.1, the code tree at
  `01be0d60772b198695f00f01bf160ebb9e94fb8e` (identical to merged main
  `19632daab34bba0d74cb29908386a6558e72c639`) passed:
  - `.venv/bin/pytest --cov=custom_components.trackatlas --cov-branch --cov-report=term -q`:
    451 passed, 92% combined coverage; coverage is not acceptance evidence by itself.
  - `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .`,
    `.venv/bin/mypy`, `npm run check`, `npm test` (11 tests) and
    `npm run build`.
  - `.venv/bin/python experiments/sqlcipher_probe.py`: SQLCipher 4.20.0
    synthetic DELETE-journal and WAL probes passed. An initial invocation
    reported a missing `sqlcipher3` module, and `uv` was unavailable; the
    later invocation succeeded. This does not verify every temporary path or
    a deployed Home Assistant installation.
- The project instructions require one vault and one configured active admin
  owner, while ADR-017 and the security architecture describe per-user
  vaults. The maintainer confirmed that vaults should be per-user. The
  conflict remains unresolved; do not declare the authorization and
  ownership requirements accepted or silently change existing data.
- M09 remains in progress. Acceptance items remain open, including integrated
  privacy and recovery evidence, supported HA environments, performance,
  accessibility, real devices and explicit release approval.

### Session — Equipment last-use date

- Equipment editing shows the latest effective activity date across all linked
  activities, independent of filters, and distinguishes unused items from
  those with no known dates (ADR-058). No dependency or migration was added.
- Validation: 310 GPX/backend and browser tests and 11 JavaScript tests passed.
  Ruff, formatting, mypy, frontend type/build checks and `git diff --check`
  passed.
- Live Home Assistant and real-device behavior are unverified; new translations
  require linguistic review. M09 integrated validation remains open.

### Session — 2026-12-25 / Report and poster refinements

- Omit the unassigned row from equipment usage while retaining all matching
  activities in its summary. Tag usage still includes its unassigned row.
- Open the existing poster dialog directly from map activity details, including
  report-opened activities, without changing checkbox selections.
- Update README development status and remove obsolete claims that GPX import
  is unavailable. Mobile real-device and Companion App validation remain open.
- Validation: 64 focused browser cases, three backend report cases and 11
  JavaScript tests passed. Ruff, formatting, mypy, frontend type/build checks,
  and `git diff --check` passed. No dependency or database migration was added.

### Session — Season highlights activity details

- Show the winning activity in each Season highlights row. Open its existing
  detail editor alongside the report; highlight only routes already visible
  under the current map filters. Details remain above the report on narrow
  screens (ADR-057).
- Fetch activity details on demand using the existing owner authorization and
  vault locking checks. No dependency or database migration was introduced.
  Live Home Assistant and real-device behavior remain unverified.
- Validation: 222 browser tests and 81 GPX import/backend tests passed; the
  added report-switch race test passed separately. Ruff, mypy, frontend type
  and build checks, and `git diff --check` passed.

### Session — 2026-12-25 / Season highlights

- Add a third report showing each equipment item's largest single-activity
  distance, moving average speed, elapsed duration or elevation gain for a
  selected year (ADR-057). Activities with multiple items contribute to each;
  activities without equipment are excluded and unknown values remain unknown.
- Reuse existing encrypted measurements and compute only the selected type.
  No dependency or database migration was introduced. New report labels follow
  the existing language resources; translations require linguistic review.
  Live Home Assistant and real-device behavior remain unverified.
- Validation: 216 browser tests and 105 backend, metrics, integration and
  package tests passed. Focused tests also passed after the final unit-format
  and missing-value changes. Frontend type/build checks, 11 JavaScript tests,
  Ruff, mypy and `git diff --check` passed.

### Session — 2026-12-25 / Panel language

- General settings allow the owner to choose English, Finnish, Estonian,
  Swedish, Norwegian Bokmål, Danish, German, French, Spanish, Polish, Greek,
  Italian, or the Home Assistant system language with an English fallback
  (ADR-056). The selection is stored per owner and applies to panel and poster
  formatting; no dependency or database migration was introduced.
- The new translations are machine-generated drafts. Review found incorrect
  vault terminology and mixed-language text, including in privacy-related
  messages. Some issues were corrected, but all translations still require
  language review; resource and browser tests cannot establish their quality.

### Session — 2026-12-25 / Speed filter and route hover

- In Tracks mode, the speed filter now selects whole activities by their
  recorded speeds and draws their routes normally; Heatmap mode retains
  per-leg filtering. The active route displays a reliable leg's speed on
  pointer hover (ADR-055). No dependency or migration was added.
- The speed scan remains bounded and may report truncation for large libraries.
  Live Home Assistant and real-device behavior remain unverified.
- Validation: 185 browser tests and 120 map, GPX and speed backend tests
  passed; focused tests also cover excluded activity selection and unavailable
  hover speeds. Ruff, mypy, frontend type/build checks and 11 JavaScript tests
  passed.

### Session — 2026-12-25 / Map editing and classification updates

- The map track detail now offers the same activity editor as the activity
  list, with a wider responsive panel. The editor is cleared on close or lock.
- Classification and association changes update activity data and route colors
  without refetching map geometry unless relevant filters, date bounds or an
  in-flight map request require it (ADR-054). No dependency or migration was
  introduced. Live Home Assistant and real-device performance remain unverified.
- Validation: 183 browser tests, 101 backend tests and 11 JavaScript tests
  passed; Ruff, mypy and the frontend type check and build also passed.

### Session — 2026-12-25 / Frontend resources and appearance settings

- Move English and Finnish panel, category-icon and poster text to locally
  served JSON resources. Home Assistant setup translations remain separate;
  failed frontend resource loads display an error rather than a partial UI.
- Show the total number of heatmap colors, including endpoints, in settings
  and the map legend. Stored intermediate-step values and existing palettes
  remain unchanged. Inset native settings select arrows, retaining a native
  forced-colors fallback.
- Default equipment and tag reports to descending distance and remove the
  explanatory aggregation text. No dependency or vault migration was added.
  Live Home Assistant and real-device behavior remain unverified.
- The browser suite passed 177 tests; integration, package and vault checks
  passed 45. Ruff, formatting, mypy, frontend type/build checks, 11 JavaScript
  tests and `git diff --check` passed.

### Session — 2026-12-25 / Report filter and period controls

- Equipment usage filters by category and tag; tag usage filters by category
  and equipment. Separate year and month selectors default to the latest year
  with data and All months, showing only populated months for the chosen year.
  The date selectors precede the classification filters, with a divider
  between them. Filter changes select the latest matching year and All months.
  All years aggregates dated activities across years and disables Month.
- The report API accepts an optional equipment filter and retains compatibility
  with existing requests. No dependency or database migration was introduced.

### Session — 2026-12-25 / Equipment and tag reports

- Add an on-demand Reports workspace with equipment and tag usage, year/month
  periods, sortable columns and category/tag filters. Filters appear whenever
  at least one label exists; All includes unlabelled activities. Only periods
  with matching activities are offered. Reports use effective local dates,
  show undated exclusions and measurement coverage, and credit every linked
  label while counting each activity once in summary totals (ADR-052).
- Aggregate from current vault data on request. Reuse encrypted per-activity
  speed analysis, lazily upgrading older cached results with moving time.
  No new dependency or database schema migration is required. The first
  report for uncached activities may take longer; live Home Assistant and
  real-device performance have not been verified.
- The import, vault, speed and schema suites passed 160 tests; the full browser
  suite passed 161, and subsequent focused checks covered Finnish controls,
  responsive layout, sorting, filters, retry and lock cleanup.
  Ruff, formatting, mypy, frontend type/build checks, 11 JavaScript tests and
  `git diff --check` passed.

### Session — 2026-12-25 / Avoid unnecessary display-gap calculations

- Skip neighborhood and median calculations when a leg cannot satisfy the
  existing relative distance-and-time gap rule. Absolute gaps and unstable
  long-leg clusters retain their existing checks, including boundary values.
  Display geometry, cache versions, vault schema and dependencies are unchanged.
- In an encrypted synthetic vault with 170 winding tracks of 10,000 points,
  high map quality and the existing 600,000-input-point limit, median backend
  timings over three alternating runs were 4.762 s before / 4.252 s after for
  a road-matched overview, 4.235 / 3.792 s for matched detail, and
  5.089 / 4.358 s for original detail. The complete results matched exactly.
  The result cache was disabled and derived database caches were warmed; this
  is not a Home Assistant or cold-start measurement. The synthetic comparison
  script is in the session workspace at `files/benchmark_gap_screening.py`
  and runs with `PYTHONPATH=. .venv/bin/python -u <script>`.
- A separate deterministic comparison matched 15,198 synthetic leg decisions,
  including threshold and cluster cases. Actual Home Assistant performance
  remains unverified.
- Speed, map and road-matching tests passed 45 cases; GPX import and vault
  tests passed 117. Ruff, formatting, mypy and `git diff --check` passed.

### Session — 2026-12-25 / Reuse repeated map results

- Keep at most two recently used complete map responses in the unlocked vault's
  memory. The key includes filters, date, time zone, mode, viewport, quality,
  road-match choice and relevant limits. Changes on either database connection
  invalidate results; active transactions are not cached. Results are copied
  before reuse, and locking or unloading clears the cache. Cancellation waits
  for the map operation to finish before closing the vault. Confirmed deletions
  immediately discard cached results (ADR-051).
- On macOS ARM64, Python 3.14.2 and SQLCipher 4.20, a synthetic high-quality
  map with 170 winding tracks of 4,000 points each measured matching-on overview
  at 3.081 s cold / 0.005 s cached and detail at 2.847 s cold / 0.029 s cached.
  These are backend timings; only identical repeated requests benefit, and
  memory use and actual Home Assistant performance remain unverified.
- In a separate synthetic CPU-only test with 32 tracks of 3,500 points each,
  serial screening and simplification took 0.697 s; four threads took 0.692 s
  including startup. Four processes took 0.638 s including startup and 0.178 s
  with an already running pool. Results were equal. This excludes database
  queries, shared input-budget allocation and deployment overhead; it is not
  evidence of an end-to-end speedup on the Home Assistant host. No process pool
  was added.
- Map, road-matching, import, vault and schema suites passed 151 tests. Ruff,
  formatting, mypy and `git diff --check` passed. No dependency or migration
  was added. The first map request and the live bottleneck remain unresolved.

### Session — 2026-12-25 / Map cache investigation

- Two comparable live HARs with high map quality showed the matching-on
  overview/detail taking 13.36/13.73 s and matching-off 12.26/12.55 s.
  Each returned 170 routes; matching alone does not explain the delay.
  Both vault-status requests were fast. These captures do not identify
  backend cache hits or CPU time. The owner reported restarting HA Core
  after updating, and hashes of the deployed query, geometry, vault and speed
  files matched the merged backend revision.
- A local synthetic profile with 170 winding single-segment tracks of 4,000
  points each and high quality retained approximately 48,000 detail vertices.
  On macOS ARM64, Python 3.14.2 and SQLCipher 4.20, a repeated matching-off
  detail request took 4.31 s unprofiled. With profiler overhead it took 9.95 s,
  including 4.87 s in gap screening and 4.57 s in simplification. These are
  inclusive profiler timings and are not measurements of the HA host.
  The repeated matching-off overview took 0.009 s locally, so the synthetic
  result does not explain the live overview delay. The one-off profile script
  is in the session workspace at `files/profile_synthetic_map.py`; it used
  `PYTHONPATH=. .venv/bin/python -u <script> 4000 rough`.
- Fixed a separate overview-cache accounting defect: points discarded by gap
  screening must still count against the input budget. Previously a cache hit
  could change later routes' budgets, geometry and cache reuse. Overview
  cache version 4 rebuilds old derived entries on demand; no vault schema
  migration or dependency was added. The first overview after updating can
  therefore be slower. This fix has not been shown to resolve the live delay.
- Map, road-matching and schema tests passed 30 cases; vault and GPX-import
  tests passed 113. Ruff, formatting, mypy and `git diff --check` passed.

### Session — 2026-12-25 / Matched-map performance

- A live browser capture showed map requests taking roughly 14–15 seconds,
  with most of that time before the response began. Road matching was enabled.
  The capture does not identify the exact backend bottleneck.
- Profiling synthetic matched tracks showed repeated source-gap screening.
  Schema v9 adds an encrypted, versioned per-source-segment screening cache.
  Gap-free segments reuse the result; segments with gaps still reconstruct the
  screened fallback. Complete source segments alone can populate the cache.
- On macOS ARM64, Python 3.14.2 and SQLCipher 4.20, a synthetic benchmark of
  60 matched tracks with 2,000 points each measured 0.505 s for the first
  overview and a 0.204 s median for repeats. The same setup without this cache
  measured approximately 0.487 s per repeated overview. A separate cold/warm
  viewport measurement was 0.449 s versus 0.146–0.159 s. These are backend
  measurements, not Home Assistant or end-to-end timings.
- Reproduce with `.venv/bin/python -m experiments.map_pipeline_benchmark
  --tracks 60 --points 2000 --repeats 3 --road-matches`.
  The generated matched paths use synthetic source points.
- Map, road-matching, import, vault and migration suites passed 142 tests;
  Ruff, formatting, mypy and `git diff --check` passed. No dependencies were
  added. The v8-to-v9 migration and failure rollback were tested with SQLCipher.
  Older releases cannot open the migrated v9 vault; take a closed-vault backup
  before upgrading if rollback may be needed.
  Live performance and the first request after upgrading remain unverified; the
  first request must screen uncached segments. Further profiling may be needed.

### Session — 2026-12-24 / M08 existing statistics

- The maintainer chose to keep the current interface and verify or improve
  statistics already shown rather than introduce a new statistics window.
- The maintainer considers category and equipment filters sufficient for
  inspecting their totals and does not require average distance (ADR-050).
- The map summary now shows measurement coverage for partial or wholly
  missing distance and elapsed-duration totals. Coverage applies to the
  bounded map result; the existing limit warning still indicates when
  additional matching activities are excluded.
- The full Chromium panel suite passed 152 cases. Two focused backend tests
  covering filtered map totals and owner authorization passed. Frontend type,
  syntax, 11 JavaScript unit tests, Ruff and formatting checks passed.
- The maintainer reported that Home Assistant showed `2 min (1/2)` for two
  synthetic tracks after refreshing the frontend. Other live cases and
  real-device behavior remain unverified.
- No dependencies or migrations were added. Other documented requirements,
  including the last effective equipment date, remain unverified or open.

### Session — 2026-12-24 / Layout layer and layout guide (branch `lovable/layout-refactor`)

- Added `docs/LAYOUT_PATTERNS.md` with the approved window patterns, design
  tokens, action roles and the decisions that must not be reversed. Linked it
  from `AGENTS.md` and `UI_GUIDELINES.md`; recorded ADR-049.
- Added `frontend/panel-layout.js` with the tokens and window layout, served
  as a static asset and appended after the base panel styles.
- Import GPX: stage headings, generic translated prefix placeholder, sticky
  footer with the ready-file count and the existing import button, and a
  `data-import-state` on each file row. Map filters: category, equipment and
  tag choices are badges without checkmarks. Classification listings: edit
  and delete tooltips repeat their accessible names.
- Ran in a sandbox without Home Assistant, so only these ran: frontend type
  check (no errors in repository files), `npm test` (11 passed),
  `npm run build`, Ruff check and format, and the Chromium panel tests with
  `--noconftest`: 120 of 147 passed.
- Fixed two regressions the tests found: the prefix help bubble covered its
  own button once the options heading was added (it now hangs below its
  row), and rows scrolled into view landed under the sticky list controls
  (the list now reserves their height).
- The owner approved updating the 24 earlier-layout cases. Their expectations
  now cover compact 48px poster orientation choices, the wider preview and
  two-column options, the 16px window radius, sticky import footer, no width
  transition, stable activity-index width, independent list/details scrolling,
  compact two-column clickable filters and the 1040px desktop detail workspace.
- The prefix help bubble no longer intercepts pointer events over the input;
  the help button retains its keyboard and click behavior. Selection tests
  explicitly scroll the checkbox into view and use normal, unforced clicks.
- Updated `UI_GUIDELINES.md` to describe the approved independent activity
  scrolling and wider details column rather than the previous comparable widths.
- The focused regression checks passed (29 cases, followed by all seven
  navigation/header/sticky-control cases). The full 147-case run passed.
  Ruff check/format, frontend type checking with isolated sandbox type roots,
  all 11 poster tests and frontend syntax checks passed. The standard type-check
  command imports unrelated `/tmp/node_modules` packages in this sandbox; its
  unchanged CI invocation passed on the parent branch commit.
- GitHub passed lint, mypy, frontend checks and hassfest, but found one
  short-screen assertion comparing the sticky footer with off-screen list
  content. Updated it to compare with the visible scroller, and to verify
  the footer does not move while expanded previews scroll at 720px and 1800px.
  Both added viewport cases pass locally; the suite now has 148 cases.
- Not run locally: pytest with Home Assistant (including the new static-asset
  assertion in `test_integration.py`), mypy, and live Home Assistant or
  real-device checks. The dark theme has not been reviewed by the owner.

### Session — 2026-12-24 / M07 live map smoke check

- On a maintainer-provided test vault confirmed to contain synthetic data,
  observed Routes and Heatmap rendering with an already-enabled OpenStreetMap
  basemap on Home Assistant Core 2026.12.3. The map displayed its geometry
  limit warning for the 170-activity library.
- A category with no matching activities showed an empty map summary. Another
  category showed 169 activities in both the map summary and activity list;
  an activity opened from that list. These count checks do not prove that the
  displayed map geometry contains every matching activity.
- The browser canvas reported a 713 × 1965 viewport and a Safari 27 user
  agent. The deployed layout asset was present, but its exact revision was
  not verified. The category filter was cleared after the check.
- This was a partial smoke check, not the full M07 workflow: touch interaction,
  other filters, route/heatmap correctness at the display limits, dark theme,
  other viewport sizes and real-device behavior remain open.
- The maintainer deferred the remaining filter, dark-theme and phone/touch
  checks for now while considering the desired phone workflows. This does not
  change the existing release requirements or mark those checks as passed.

### Session — 2026-12-23 / Configure poster frame shading

- Added a 10–50% frame-lightening slider in 5-point steps, defaulting to 10%.
  Preview and PNG use the same setting; named and portable styles retain it,
  while older styles default to 10%. The slider is disabled without a shadow.
- All 38 poster Chromium cases, the named-style vault test and 11 JavaScript
  tests passed. Frontend type and syntax checks passed. Live Home Assistant
  and real-device rendering remain unverified; no dependencies or migrations
  were added.

### Session — 2026-12-23 / Preserve poster statistics proportions

- Allow footer statistics to use the space remaining beside the date or title,
  rather than limiting them to 48% of the poster. Scale both dimensions only
  when the complete row still cannot fit.
- All 38 poster Chromium cases and 11 JavaScript tests passed. Frontend type,
  syntax, Ruff and formatting checks passed. Live Home Assistant and real-device
  rendering remain unverified; no dependencies or migrations were added.

### Session — 2026-12-23 / Restore activity detail width

- Let the activity workspace expand beyond its desktop list-only width when
  details are open, keeping the list width while restoring room for details.
  The workspace remains bounded by the available panel width.
- Seventeen focused Chromium cases passed, covering narrow and wide layouts,
  list width, detail width and route framing. Frontend type and syntax checks
  and Ruff passed. Live Home Assistant and real-device layouts remain unverified.
- Updated the scrolled-results header regression test to wait for the wider
  detail workspace rather than the old list-only width.

### Session — 2026-12-23 / Make passphrase-change feedback visible

- Display progress above the submit button, followed by a prominent green
  success or red error message. Editing the form clears the old result.
  An uncertain change remains a red warning on the lock or unavailable screen.
- Placed the HTTP connection control first in General settings and added
  separators between it, the remaining general settings and passphrase form.
- Browser tests cover Finnish and English, mobile and desktop, light and dark
  themes, deferred responses and uncertain results. Live Home Assistant and
  real-device appearance remain unverified. No dependencies or migrations added.

### Session — 2026-12-23 / Portable backup and restore

- The maintainer approved cross-installation restore to the authenticated
  user and replacement of an existing vault only after confirmation. The
  feature is not implemented: encrypted upload validation without plaintext
  staging and crash-safe replacement still need a verified design.

### Session — 2026-12-23 / Change vault passphrase

- Renamed the inactivity section to General settings and added passphrase
  change with current-passphrase verification and new-passphrase confirmation.
  SQLCipher rekeys the existing encrypted vault; old backups keep their old
  passphrase. Failure after rekey begins locks the vault with an uncertain
  result instead of retrying.
- All 138 browser and 39 vault tests passed, including authorization,
  transport, preservation, failure and cancellation cases. Frontend
  type/syntax checks, 11 JavaScript tests, Ruff and mypy passed. A synthetic
  interrupted-rekey experiment recovered the old vault, but other interruption
  points and HA OS remain unverified. No dependencies or database migrations
  were added.

### Session — 2026-12-23 / Preserve activity list width

- Keep the activity list at its original width when details open beside it,
  preventing the selection toolbar from wrapping. Narrow layouts still show
  one view at a time; the existing desktop workspace width cap remains.
- Fifteen focused Chromium cases passed at phone, tablet and desktop sizes,
  including Finnish toolbar controls. Frontend type/syntax checks and Ruff
  passed. Home Assistant and real-device layout remain unverified.

### Session — 2026-12-23 / Poster total duration

- Added an optional total duration and matching clock icon to poster previews
  and PNGs. It sums the existing elapsed duration of each selected activity;
  if any duration is unknown, the total is unknown. The setting is included
  in saved and imported/exported styles and defaults to off for older styles.
- All 34 poster Chromium cases, four focused backend cases and 11 JavaScript
  tests passed. Frontend type/syntax checks, Ruff and mypy passed. No dependency
  or database migration was needed. Live Home Assistant and real-device
  appearance remain unverified.

### Session — 2026-12-23 / Named poster styles

- Save up to 100 named styles in the owner's encrypted vault using the
  existing import/export settings. The editor starts with defaults and offers
  selection, saving under a new name, confirmed replacement and confirmed
  deletion. Style names are limited to 80 characters.
- Schema 8 adds the style table through a transaction. Tests cover a v7
  upgrade and failed-migration rollback, locked access, owner isolation,
  persistence, replacement and deletion, and absence of a synthetic name
  in the closed encrypted vault.
- The full pytest run passed 311 cases; subsequent focused browser tests
  covered the final style controls at phone, landscape, tablet and desktop
  sizes, Finnish text and style-loading failure. Ruff, mypy, frontend type,
  syntax and JavaScript checks passed. Live Home Assistant and real-device
  behavior remain unverified.

### Session — 2026-12-23 / Import and export poster styles

- Added local, versioned JSON style import and export with per-setting
  defaults for missing or unsupported values. Invalid or oversized files
  are rejected without changing the editor. Activity titles, individual
  arrow positions and map pan offsets are excluded.
- All 27 poster browser cases passed, including round trips at 320, 390 and
  1440 pixels. Frontend type/syntax checks, ten JavaScript tests and Ruff
  passed.
- No dependencies or persistent application storage added. Live Home
  Assistant and real-device behavior remain unverified.

### Session — 2026-12-23 / Compact poster inclusion controls

- Moved the shared icon switch directly below Top speed, with extra space
  above it, and tightened inclusion rows. Coarse-pointer devices retain
  44-pixel-high switch targets.
- Seven focused Chromium cases passed, including a touch-emulated Finnish
  viewport. Frontend type/syntax checks, ten JavaScript tests and Ruff passed.
- Live Home Assistant and real-device appearance remain unverified.

### Session — 2026-12-23 / Rearrange poster footer

- Aligned equipment with the title, using the same font size while preserving
  its original capitalization. Moved numeric statistics below equipment, or
  back beside the title when equipment is absent.
- Gave dates and statistics the same base font size; a long statistics row can
  shrink independently without scaling the date.
- Grouped Dates and Equipment above a separator and added another before
  available pause controls. One green, unindented switch at the end controls
  all numeric icons. Only Dates is enabled by default.
- Preview and exported posters use the same layout. Live Home Assistant and
  real-device appearance remain unverified.

### Session — 2026-12-23 / Reduce map redraw work

- Reuse projected heatmap paths while panning and skip offscreen activities
  when drawing routes or heatmaps. Overlap counts, route hit testing, selected
  styling and the original track data remain unchanged. Clear transient paths
  and speed gradients when locking the vault.
- Synthetic headless Chromium on macOS, 1500×1000 CSS pixels at DPR 2, 200
  activities of 300 points and 25 warm redraws: heatmap draws averaged
  approximately 3.41 ms before and 1.89 ms after with all activities visible;
  with 10 visible, approximately 1.80 ms before and 0.23 ms after. These
  measurements exclude data loading and do not represent real-device or
  Home Assistant performance.
- Browser regressions exercise overlap colors, viewport crossings, panning,
  zooming, selection and cache clearing. No dependencies or migrations added.

### Session — 2026-12-23 / Make name search local and clear selections

- Made activity name search local to the fully loaded list, without filtering
  the map or searching notes. Other filters still apply to both views. List
  pages include effective ordering keys so search preserves the previous sort.
- Added a bilingual clear-selections button that also clears selections hidden
  by search or other filters, without closing an individually opened track.
- Browser regressions cover routes and heatmaps, request counts, pagination,
  shared filters, keyboard operation and Finnish/mobile controls. Live Home
  Assistant and real-device behavior remain unverified.

### Session — 2026-12-23 / Adjust individual poster arrows and frame color

- Added numbered per-arrow position sliders. Pause settings rebuild the
  controls as route sections change, preserving values for unchanged or
  returning sections and defaulting new sections to 33%.
- Added an independent frame-color lock, enabled by default, that keeps the
  frame synchronized with the font color until unlocked.
- Poster Chromium tests cover individual arrows, pause changes, preview/PNG
  agreement, frame locking and Finnish/mobile controls. Frontend type/syntax
  checks, JavaScript unit tests, Ruff and `git diff --check` passed. Live Home
  Assistant and real-device behavior remain unverified.

### Session — 2026-12-23 / Add illustrative poster palettes

- Added Propia, Camilo and Fantic color filters inspired by the linked Google
  Maps styles, with explicit disclosure that OSM raster features cannot be
  colored independently. These are approximations, not the original styles;
  no new tile provider or dependency was introduced.
- Three targeted Chromium cases passed for preview, PNG export and mocked OSM
  tiles. Frontend type/syntax checks and ten JavaScript tests passed. Actual
  OSM tiles and real-device appearance remain unverified.

### Session — 2026-12-23 / Add light monochrome poster style

- Added a pale monochrome option inspired by Snazzy Maps' Light Monochrome
  using local filtering of the existing OSM tiles. Raster features and labels
  remain visible; no additional provider or dependency was introduced.
- All 19 poster Chromium tests passed with synthetic activities and mocked
  tiles. Frontend type/syntax checks, ten JavaScript tests, Ruff and
  `git diff --check` passed. Live OSM and real-device appearance are unverified.

### Session — 2026-12-23 / Standardize poster layout

- Fixed map, elevation-profile and footer positions for matching aspect ratio,
  orientation and margin, including routes without elevation data. Positioned
  the footer closer to the bottom and used the available space for the map.
- Kept preview map interaction and exported images on the same proportional
  layout; reserved enough room between the profile and title on short posters.
- Portrait and landscape Chromium regressions passed for two synthetic
  tracks, elevation presence/absence, preview and 1k/4k exports.

### Session — 2026-12-23 / Adjust poster details

- Aligned distance and elevation icons to the vertical center of their values,
  enlarged equipment text by 30%, and scaled pause pins to 1.5 times their
  previous size in the shared preview/export renderer.
- Nine targeted Chromium cases, ten poster unit tests, frontend type/syntax
  checks, Ruff and `git diff --check` passed. Live HA and real devices remain
  unverified.

### Session — 2026-12-23 / Refine activity controls and poster layout

- Kept activity-list actions, search, filters and select-all visible while
  scrolling, with independently scrollable controls on short screens. Reused
  the poster creation icon in the list toolbar.
- Widened the poster settings columns on desktop and inset both orientations
  of the OSM attribution from the map and frame edges.
- Added a shared left/right selector for all driving-direction arrows,
  relative to travel direction; the previous right-side placement remains the default.
- Focused Chromium regressions passed for list scrolling and filters, poster
  preview/export, attribution and arrow side. Frontend type/syntax checks,
  ten poster unit tests, Ruff and `git diff --check` passed. Live Home Assistant
  and real-device behavior remain unverified.

### Session — 2026-12-23 / Remove activity heading focus outline

- Kept initial focus on the activity-list heading for context, but removed its
  non-interactive focus outline. Added a browser regression assertion during
  delayed activity loading.

### Session — 2026-12-23 / Refine poster editor controls

- Added map panning in the preview, horizontal/vertical OSM attribution,
  adjustable outer margin and frame width, and distance/elevation icons.
- Ordered map styles as Normal (default), Parchment, Ocean, Graphite,
  Grayscale, and Midnight. Added left-column heading spacing, a full-color
  locked route-color swatch, and a 1–10 route-width slider.
- Replaced the footer close action with an image-icon “Create poster” button
  and darker hover state. Driving-direction arrows now use a shaft-and-head
  shape and have a separate distance-from-route slider.
- All 16 targeted Chromium tests and 10 poster JavaScript tests passed.
  Frontend type/syntax checks, Ruff, and `git diff --check` passed.

### Session — 2026-12-23 / Make poster route arrows adjustable

- Kept the route-direction switch below Equipment for a single activity;
  for multiple activities, placed it after the pause controls. Added a 5–95%
  position slider (default 33%) that applies within each activity or
  pause-delimited section.
- All 16 poster browser tests and nine poster JavaScript tests passed.
  Frontend checks/build, Ruff and `git diff --check` passed.

### Session — 2026-12-23 / Refine poster arrows and frame

- Limited direction arrows to one per activity or pause-delimited section,
  regardless of how many source path fragments it contains. Kept OSM
  attribution inside the map area and mitered the frame's shaded corners
  with 45-degree joins.
- Poster browser tests (including the seven-style count and frame overlay),
  nine poster JavaScript tests, frontend type/build checks, Ruff and
  `git diff --check` passed.

### Session — 2026-12-23 / Keep distinct poster map styles

- Restored the original Normal and Grayscale options alongside City Atlas and
  Graphite; removed the redundant Soft Pastel choice, leaving seven styles.

### Session — 2026-12-23 / Guard optional pause timestamps

- Added an explicit guard for the previous GPX point's optional timestamp.
  The full mypy check and all 74 GPX import tests pass.

### Session — 2026-12-23 / Poster settings layout and default title

- Split poster settings and “Include on poster” switches into adjacent columns
  on wide screens, stacking them on narrow screens. The title now defaults to
  the first selected activity's name, including multi-activity posters.
- All 16 poster browser tests passed, including desktop/mobile layout and
  multi-selection title coverage. Frontend type/build checks, Ruff, formatting
  and `git diff --check` passed. No dependencies or storage changes; Home
  Assistant and real-device rendering remain unverified.

### Session — 2026-12-23 / Add poster map styles based on references

- Renamed the standard and grayscale choices to City Atlas and Graphite,
  increased Graphite contrast, and added a Soft Pastel filter. The styles
  operate locally on the existing consented OSM tiles; labels remain baked
  into those raster tiles. No new provider or dependency.
- All 16 poster browser tests and the focused style/customization tests passed.
  Frontend type/build checks, Ruff and `git diff --check` passed. Home
  Assistant and real-device rendering remain unverified.

### Session — 2026-12-23 / Poster frame, pauses and route direction

- Added an optional frame shadow that lightens the right and bottom edges
  toward white by 10%. The preview frame uses an overlay above the poster map;
  the exported image keeps the frame and attribution in the same rendering
  order. Renamed overnight markers to pauses and added a nested duration input
  in quarter-hour increments, defaulting to six hours. The backend returns
  timestamp-gap candidates so both activity-internal and between-activity
  pauses use the configured threshold. Added optional route-direction arrows,
  positioned one third along each section and repeated after selected pauses.
- All 16 poster browser tests, three poster API tests and nine JavaScript
  tests passed. Frontend type/build checks, Ruff, formatting and
  `git diff --check` passed. No dependencies or persistent storage changes;
  Home Assistant and real-device rendering remain unverified.

### Session — 2026-12-23 / Refine poster frame and overnight stops

- Hide frame color and width controls unless the frame switch is active; raised
  the frame-width maximum to 50. Changed overnight markers to use the font
  color and placed them at the last point before a six-hour timestamp gap,
  including gaps between selected activities. Calendar changes alone no longer
  create markers.
- Poster browser tests (16), poster API tests (3), and JavaScript tests (7)
  passed. Frontend type/build checks, Ruff, formatting and `git diff --check`
  passed. No dependencies or storage changes; Home Assistant and real-device
  rendering remain unverified.

### Session — 2026-12-23 / Poster styling controls

- Linked poster route color to font color by default, with a central lock
  control for switching to independent colors. Re-locking synchronizes the
  route color; speed-gradient mode continues to disable that color picker.
  Added an optional solid-color map frame with independently adjustable width
  and color. Shortened the route-width label and enlarged map-style choices in
  a three-column grid.
- All 16 poster browser tests and seven JavaScript tests passed. Frontend
  type/build checks, Ruff and `git diff --check` passed. No dependencies or
  storage changes. Home Assistant and real-device rendering remain unverified.

### Session — 2026-12-23 / Keep poster basemap intact

- Removed the map-details switch because it hid all map tiles rather than
  selectively removing place labels. The consented OSM basemap and attribution
  remain intact; no new tile provider is used.

### Session — 2026-12-23 / 8k poster export

- Added 8k (8000 px long side) to poster resolution choices and dimension
  coverage. No new dependencies or storage changes.

### Session — 2026-12-23 / Poster map and overnight options

- Added a map-details switch (later removed because it hid all map tiles).
  Added an overnight-stop switch only when timestamps cover multiple local dates;
  markers use each date's last timestamped sample and omit the final date.
  Raised the default route width to 3.0.
- Added API, browser and JavaScript regression tests. Targeted poster tests
  passed (20); JavaScript tests (7), frontend type/build checks, Ruff and
  `git diff --check` passed. No dependencies or storage changes. Live OSM,
  Home Assistant and real-device behavior remain unverified.

### Session — 2026-12-23 / Poster equipment text

- Replaced equipment badges in poster exports with a right-aligned plain-text
  line using the statistics font and ` | ` separators. OSM attribution remains
  visible for consented OSM tiles; the local blank map does not add attribution.
- Fifteen poster browser tests and Ruff checks passed. No dependencies or
  storage changes. Frontend type/build and JavaScript tests were previously
  verified for this change; live Home Assistant and real devices remain
  unverified.

### Session — 2026-12-23 / Poster controls and alignment

- Removed the Sand and Forest map styles and lowered the speed icons to align
  with their values. Replaced individual equipment choices with one switch
  that includes the selected activities' deduplicated equipment, if any.
  All poster inclusion switches now precede their labels; icon switches remain
  indented. Opening the dialog no longer fetches the classification list.
- Fifteen poster browser tests and six JavaScript tests passed. Frontend
  type/build checks, Ruff and `git diff --check` passed. No dependencies or
  storage changes. Live Home Assistant and real devices remain unverified.

### Session — 2026-12-23 / Poster map styles and speed icons

- Added seven light-to-dark map styles with local illustrative thumbnail
  controls. Styles recolor the existing consented OSM tiles or the local blank
  background; dark routes have a light outline and attribution remains legible.
  Added separate switches for average- and top-speed icons.
- Twelve poster browser tests and six JavaScript tests passed. Frontend
  type/build checks, Ruff and `git diff --check` passed. No dependencies or
  storage changes. Live OSM tiles, real devices and browser support beyond
  the tested Chromium environment remain unverified.

### Session — 2026-12-23 / Poster customization

- Rearranged the responsive poster dialog around settings and a live preview.
  Added validated HEX text/route colors, route width and a choice between
  solid color and the existing speed gradient. Each activity uses its own
  moving-average reference; rejected display edges stay absent and unknown
  speed legs remain green. Partial selections cannot export while loading.
- Added optional filtered top speed, using the maximum when all selected
  activities have a known peak, and distinct average/top speedometer icons.
  No new dependencies, persistent settings, or vault migrations.
- Nine poster browser tests, two poster API tests and six JavaScript tests
  passed. Frontend type/build checks, Ruff, mypy and `git diff --check` passed.
  Live Home Assistant, real devices, live OSM tiles and performance with large
  speed-colored selections remain unverified.

### Session — 2026-12-23 / Correct poster route framing

- Fixed a floating-point rounding error in longitude wrapping that could move
  the westernmost route point into the next world copy and frame the poster
  around the globe. The original boundary value is now reused without modulo
  arithmetic; antimeridian routes still use the shortest longitude span.
- Verified the reported failure and corrected framing locally with the supplied
  GPX files without persisting them. Synthetic unit and browser tests cover
  route framing, the exported image, OSM tile zoom and the antimeridian.
  Five poster browser tests and six JavaScript tests passed; frontend
  type/build checks, Ruff and `git diff --check` passed.

### Session — 2026-12-23 / Elevation profile map marker

- Removed visible profile sample circles and corrected each filled area's
  baseline. The profile now uses its existing sampled GPX points to move a
  marker on the selected map route, with desktop pointer and keyboard support.
  Profile gaps have no marker; the marker clears on close, selection and lock.
- Added sample coordinates to the encrypted, versioned elevation cache without
  changing GPX originals or the existing profile pairs. Old cache entries
  rebuild on demand. No new dependencies or database schema changes.
- All 271 Python/browser tests and five JavaScript tests passed. Ruff, mypy,
  frontend type/syntax checks and `git diff --check` passed.
- The marker shows original GPX positions and can differ from a road-matched
  or screened map line. The map interaction is not supported on mobile.
  Live Home Assistant and real devices remain unverified.

### Session — 2026-12-23 / Printable route posters

- Added a checkbox-selection poster dialog with preview, configurable text,
  statistics, equipment, orientation, aspect ratio, map style and PNG export.
  Consecutive original endpoints must be within 500 m; timed activities are
  sorted chronologically, while undated selections retain selection order.
- The route is fitted with 10% padding along the limiting map dimension.
  Country-based framing and Natural Earth data were explicitly dropped.
  Without OSM consent the export uses a local blank background. With consent,
  it loads visible OSM tiles and includes attribution. Output sizes use a
  1000, 2000 or 4000 pixel long side. At most 1000 activities and one million
  displayed points may be prepared.
- Speed analysis exposes its existing cleaned moving time for weighting
  activity averages. Distance, elevation and speed use the existing source
  algorithms; incomplete totals are unknown. No vault schema or dependency
  changes; generated images are explicit browser downloads.
- Full local suite passed 265 tests; five poster JavaScript tests, Ruff,
  mypy, frontend type/build and diff checks passed. Browser checks cover
  mobile and desktop, 1k and 4k output, disconnected routes, OSM tile export
  and lock cleanup. Actual Home Assistant, real devices and live OSM export
  remain unverified.

### Session — 2026-12-23 / Strengthen unreliable GPX leg rendering

- Replayed both supplied GPX recordings through the display-path screener.
  The strengthened logic now removes isolated `>=10 km` long gaps and cuts
  changing clusters of multi-kilometre, minute-scale legs. Consistently sparse
  recordings remain continuous.
- Bumped cached overview geometry to version 3 so existing live vaults rebuild
  display-only route geometry instead of reusing old paths.
- Added a synthetic multi-jump cluster regression. Focused route-gap, GPX
  and speed-analysis suites passed 32 tests; Ruff and `git diff --check`
  passed. The attached GPX replay showed 17 and 54 separate rendered paths
  respectively with no changes to original bytes.

### Session — 2026-12-23 / GPX elevation gain, loss and profile

- Added an on-demand elevation analyzer for sufficiently complete GPX
  `<ele>` data. Continuous runs use a three-sample median and 3 m hysteresis;
  missing elevations and source segment boundaries remain separate paths.
  Gain/loss are rounded at display time and profiles are bounded and
  cached in encrypted vault schema v7.
- Added gain/loss tiles and a responsive SVG elevation profile to both
  activity-detail surfaces, with Finnish/English labels and point or
  cumulative-distance tooltips. Existing source GPX bytes and metrics remain
  unchanged.
- Added synthetic unit, migration, API and browser regressions. The elevation
  and relevant backend suites passed 131 tests; strict frontend type checking,
  JavaScript syntax/build checks and `git diff --check` passed. Live
  Home Assistant and real-device rendering remain unverified.

### Session — 2026-12-23 / Screen road-match fallback geometry

- The supplied GPX tracks were correctly split by the raw-route screen, but
  saved road-match geometry could bypass that screen. Road-match records can
  include original GPX chunks when matching rejects or skips them; those
  coordinate-only chunks were drawn without their source timestamps.
- Re-read timed source points for matched segments within the existing map
  budget. If screening removes any source edges, render that segment's screened
  source paths instead of its saved road-match geometry. The original GPX bytes
  remain unchanged, and no schema or dependency change was needed.
- Replayed both supplied files through an encrypted temporary vault with saved
  fallback geometry; each rendered as separate screened paths and retained its
  original bytes. All 247 tests passed; targeted Ruff, mypy, and
  `git diff --check` passed. The user's live vault settings and map rendering
  remain unverified.

### Session — 2026-12-23 / Newest-first filtered activity list

- The activity list previously requested recorded-calendar ordering for every
  query. Keep month grouping for the unfiltered library, but request effective
  date descending for searches and activity-selecting filters. Date-period
  filters also show flat results; speed-only map filters do not alter the
  activity list's matching set.
- Backend ordering, calendar pagination, filter state, and date-filter browser
  regressions passed (4 targeted tests). Mypy, Ruff, frontend checks/build, and
  `git diff --check` passed. Deployed Home Assistant and real-device behavior
  remain unverified.

### Session — 2026-12-23 / Split unreliable route legs

- Route overlays now break at non-increasing timestamps, locally detected GPS
  speed spikes, and isolated gaps that exceed 5 km and 60 seconds and are more
  than four times the nearby median distance and duration. Consistently sparse
  tracks are retained; segments with missing timestamps keep the prior display.
- Apply the display-only screening to imported overview geometry, viewport
  detail, and speed-filtered routes. Original GPX and metrics remain unchanged;
  cached overviews are invalidated by an algorithm-version bump. No schema
  migration or dependency was added.
- All 246 tests passed. Mypy, Ruff, frontend checks/build, and `git diff
  --check` passed. Deployed Home Assistant, real-device, and live OSM behavior
  remain unverified.

### Session — 2026-12-22 / Refresh list after map filters change

- Reopening the activity drawer now reloads its results even when the last
  drawer area was already the activity list. Previously, map filters changed
  while the drawer was closed could leave stale list results beside the newly
  filtered map.
- Added a browser regression test that filters the map while the activity
  drawer is closed, then verifies the reopened list matches the map result.
- The filter-reset button now has the same 4 px gap from the accordion as its
  right-side inset. When hidden, the accordion spans the full control wrapper.
- The regression test, frontend type/build checks, Ruff and `git diff --check`
  passed. Home Assistant and real-device behavior remain unverified.

### Session — 2026-12-22 / Unified activity detail headers

- Move the activity category above the title and the effective date directly
  below it in both the activity-list detail pane and map-route popup. Share the
  header typography, preserve multiple categories and their icons, and retain
  the no-category and undated fallbacks.
- Preserve the workspace's outer frame and desktop list/detail divider. Keep
  the existing metrics and speed-gradient legend; do not add planned elevation
  or profile data.
- Frontend type checking, JavaScript syntax checks, Ruff and
  `git diff --check` passed. Seven targeted Chromium cases passed for detail
  layout, category icons, map popups and desktop route framing. Home Assistant
  and real-device behavior remain unverified.

### Session — 2026-12-22 / Activity filter layout and route framing

- Group the activity-list filter accordion and its clear action in one bordered
  header layout, keeping the icon-only clear action aligned and visible in
  English and Finnish. Show the map-filtered activity count on the launcher.
- At desktop widths of 1280 px and above, cap the activity workspace at half
  the viewport and 1000 px, including when an activity detail is open.
- When opening one activity from the list, request only its geometry, fit the
  viewport to the complete route bounds, and retain other visible routes. The
  API verifies the selected activity against the active filters.
- Validation: 84 browser tests and 70 GPX/API tests passed; Ruff, mypy,
  JavaScript syntax checks and `git diff --check` passed. HA deployment,
  real-device and live OSM behavior remain unverified.

### Session — 2026-12-22 / Shared map filters and active-route styling

- Activity-list filters and name/notes search now share the map's filter state,
  so list and map requests select the same activities. An individually opened
  route is highlighted only within that result set; checkbox multi-selection
  never changes the active route.
- Opening or closing a list activity only changes local map selection and
  gradient state; it no longer refetches route geometry. The active route uses
  a black outline and subtle shadow, with its route/gradient strokes 1.5× wider.
- Simplified gradient labels to `<0.5`, `1.0x`, and `>2.0`; orange now
  interpolates continuously to dark red through the 2.0 endpoint.
- Activity-name search filters the same result set as the map, including while
  its debounced request is pending. Preserve selected activity records and
  checkbox state across filtered list refreshes so bulk actions retain hidden
  selections; defer refreshes while activity operations are open. Opening or
  closing a list activity does not reload map geometry.
- All 234 tests passed. Strict TypeScript, JavaScript syntax, mypy, Ruff and
  `git diff --check` passed. No dependencies or data migrations. Deployed Home
  Assistant, real-device and live OSM behavior remain unverified.

### Session — 2026-12-22 / Speed-relative GPX track highlighting

- Always color the active route by each accepted timed GPS leg's speed relative
  to the existing moving average. Keep unselected routes unchanged; opening one
  activity from the library focuses it on the map when it belongs to the shared
  filtered result set. Checkbox selection does not change the active route.
  Missing or invalid speed evidence leaves the selected route uniformly green.
- Add the interpolated blue/green/yellow/orange/red scale and accessible
  activity-detail legend with ratio tooltip; remove the selected-route style
  settings and clean their saved values on vault load without changing other
  preferences. Speed legs are returned on demand and are not cached.
- All 234 tests passed. Strict TypeScript, JavaScript syntax, Ruff, mypy and
  `git diff --check` passed. No dependencies or database migrations. Deployed
  Home Assistant and real-device verification remain pending.

### Session — 2026-12-20 / Top-speed display limit

- Add an enabled-by-default 120 km/h display limit and a switch in activity
  detail settings. Higher top speeds show the bundled `ajolasipossu.svg` until
  the user activates the image. Moving average speed is always displayed.
- The setting is per vault. Switching it off keeps the configured limit and
  displays all top speeds. Revealing a speed applies only to the open detail.
- All 201 tests passed. The updated offline preview verified the image,
  reveal action and saved switch at 390 px and 1440 px. Build, types, Ruff and
  diff checks passed. No dependencies or data migrations.

### Session — 2026-12-20 / Activity speed cards

- Add moving average and top speed cards to the activity details and map popup.
  Derive both from adjacent timed GPS points on demand. The moving average is
  time-weighted and excludes legs below 1 km/h or longer than 60 seconds.
- All 199 tests passed, including GPX pauses, missing timestamps, and
  both displays. The refreshed standalone preview verified the cards in
  both views at 390 px and 1440 px. Build, types, Ruff and diff checks passed.
- No dependencies, storage migrations, or changes to original GPX data.

### Session — 2026-12-20 / Map speed filter

- Add a speedometer filter with the same two-handle range control as Date.
  Load bounds on demand from the existing map activity selection. Speed
  derives from adjacent timed GPS points. Split matching runs before clipping
  and simplification so routes and heatmaps preserve the gaps.
- Keep the existing map query and road geometry when Speed is off. Active
  ranges use recorded geometry, respect the map input budget, and stay in
  the unlocked map-view state. No dependencies or storage migrations.
- All 198 synthetic tests passed. JavaScript syntax, TypeScript, mypy, Ruff
  and diff checks passed. The updated offline preview verified speed bounds,
  clipping, clearing, and the map appearance samples at 390 px and 1440 px.

### Session — 2026-12-20 / Map appearance settings

- Save per-vault heatmap endpoints and 0–10 intermediate color steps with the
  shared category picker. The renderer and legend use the same ramp. Preserve
  the previous five-color ramp for vaults using the default style.
- Save the selected track's border color, thickness and shadow radius. Both
  settings sections show live canvas samples before saving. Zero shadow radius
  disables the shadow.
- All 196 tests passed in the clean feature checkout. JavaScript syntax,
  TypeScript, mypy, Ruff and diff checks passed. The updated offline preview
  verified both live samples and saving at 390 px and 1440 px.
- No new dependencies or storage migrations. These preferences save through
  the authorized vault settings API. Deployed Home Assistant verification is
  pending.

### Session — 2026-12-20 / Selected map route highlight

- Draw the active route above other routes with a solid red outline and a
  translucent red halo while retaining its category color in the center.
- Two targeted Chromium checks passed. The refreshed standalone preview
  verified selection and clearing at 390 px and 1440 px. JavaScript syntax,
  Ruff and diff checks passed.

### Session — 2026-12-20 / Activity filters and bulk selection

- Show a filter-count broom beside the activity filter accordion only when
  filters are active. Clearing preserves the accordion state and name search.
- The map toolbar broom adds up the active choices across all map filters.
  Its light red badge is covered at phone and desktop widths.
- The OpenStreetMap zoom stack shows only zoom in and out. Reset view is
  available on the local map.
- Hide bulk edit and delete when the selection is empty. Select All includes
  every activity in the calendar or every matching result across pages. Each
  bulk edit or deletion is atomic and bounded at 1,000 activities.
- Regression checks cover open and closed accordions at phone and desktop
  widths, bulk editing the full 68-activity calendar, deleting 66 search
  results, editing and deleting 201 API targets, and the 1,000-target request
  boundary.
- No dependencies or migrations. Deployed Home Assistant verification is
  pending.

### Session — 2026-12-19 / Preserve viewport between map modes

- Switching between Routes and Heatmap now preserves pan and zoom with
  Fit to screen enabled. Remembering the selected mode no longer triggers
  initial framing; initial restoration, changed framing settings and explicit
  Reset map view retain their existing framing behavior (ADR-033).
- Added synthetic browser regression coverage at 390 px and 1440 px, with
  fit enabled and disabled: repeated mode switches retain the center,
  detail query and rendered route pixels; explicit reset restores the view.
- **Validation:** `pytest tests/test_panel_browser.py -k
  'map_mode_switch_preserves or map_framing_settings_and_zoom_request_details'
  -q`: 5 passed using the existing temporary Python environment and Chromium
  outside the macOS sandbox. TypeScript check, Node syntax checks for both
  frontend entry files, Ruff check/format and `git diff --check` passed.
- No dependencies, storage or migration changes. Camera state remains in
  memory. Real-device and deployed Home Assistant verification remain open;
  next, verify the switch on the maintainer's installation.

**Target:** `v0.1.0-alpha.1`
**Last updated:** 2026-12-24
**Current milestone:** M09 integrated validation, synthetic data only.

This file is the handover between development sessions. Read the relevant
requirements and decision records before starting work.

| ID | Scope | Status |
| --- | --- | --- |
| M01 | Project foundation, minimal HA integration/panel, CI and feasibility spikes | Merged ([PR #1](https://github.com/jvuotila/TrackAtlas/pull/1)); maintainer verified the sidebar |
| M02 | Verified encrypted storage, key lifecycle and owner authorization | Vault merged; maintainer verified clean SQLCipher installation, synthetic vault operation, and HA OS backup and restore on Proxmox |
| M03 | Domain model, encrypted schema, transactions and migration | Schema v2 merged ([PR #14](https://github.com/jvuotila/TrackAtlas/pull/14)); synthetic HA OS upgrade smoke test passed |
| M04 | GPX parsing/import, duplicates, metrics and original export | [PR #19](https://github.com/jvuotila/TrackAtlas/pull/19) merged. Maintainer verified the v2-to-v3 upgrade, GPX preview, normalized duplicates and a Supervisor restore smoke test on Proxmox |
| M05 | Activity metadata and classifications, edit/delete, filters | Merged ([PR #20](https://github.com/jvuotila/TrackAtlas/pull/20)); full synthetic HA OS walkthrough remains pending |
| M06 | Responsive frontend, activity workflows and localization | Activity workspace merged ([PR #22](https://github.com/jvuotila/TrackAtlas/pull/22)); maintainer observed the updated Finnish lock card and activity list in HA OS. Full workflow verification pending. |
| M07 | Maps, heatmaps and shared filter state | Routes and heatmap received a partial HA smoke check. Remaining filter, dark-theme and phone/touch checks are deferred; full workflow verification remains open. |
| M08 | Statistics and equipment/category summaries | The remaining equipment last-use date has been implemented; integrated release validation remains in M09. |
| M09 | Integrated security, lifecycle, recovery, mobile and release validation | In progress: automated baseline recorded; acceptance and ownership-model conflict remain open. |

### Session — 2026-12-16 / M01

- **Task and scope:** Implement the foundation only for the alpha release target.
- **Implemented:** Single-entry UI installation, sidebar registration and
  lifecycle, authenticated admin-only status, EN/FI config and panel strings,
  HACS layout, locked development environments, and GitHub Actions validation.
  Confirmed AGENTS.md is complete and verified the committed 256 and 512 px
  brand PNGs. Corrected the case of the full license link and included the
  existing copyright notice and license URL in the installed component.
  Verified repository-relative documentation links.
- **Decisions:** ADR-011 to ADR-014 in [DECISIONS.md](DECISIONS.md).
- **Validation:** macOS ARM64, Python 3.14.2, Core 2026.4.0, HA frontend
  20260325.5, Node 24.22.3 and uv 0.13.16.
  - `pytest tests/test_integration.py tests/test_package.py --cov=custom_components.trackatlas --cov-branch --cov-report=term-missing`:
    5 passed. The report showed 100% statement and branch coverage of the
    two foundation Python modules. Tests exercise UI config through HA
    HTTP, read-only and anonymous denial, duplicate setup, loaded/unloaded
    status, removal, local asset serving, both config languages and packaging.
  - Locked Python and Node dependency installs and workflow YAML parsing
    passed. `ruff check .`, `ruff format --check .`, `mypy`, `npm run check`,
    `npm run build` and `uv lock --check`: passed. The build checks the
    shipped JS syntax; there is no generated bundle.
  - Tagged Core 2026.4.0 Hassfest:
    `python -m script.hassfest --integration-path custom_components/trackatlas --core-path <core-root>`
    passed (1 integration, 0 invalid), using the 2026.4.0 validator and
    installed Core source. The offline HACS package test passed. HACS
    installation and listing validation were not performed.
  - `python experiments/sqlcipher_probe.py`: passed for SQLCipher 4.20.0
    Community (sqlcipher3 0.6.5); see ADR-012 for artifact and runtime limits.
  - Codex in-app browser, controlled HA host: verified Finnish dark rendering
    with no horizontal overflow at 320×568, 768×1024, and 1440×900, plus
    English loading and unavailable states. Visually observed the synthetic
    MapLibre route and heatmap on a blank background. The map guard saw no
    requests for map resources. See ADR-013.
- **Hosted validation:** [Actions on the merged PR head](https://github.com/jvuotila/TrackAtlas/actions/runs/49904782889)
  passed all 15 tests, including Playwright, plus Hassfest and the synthetic
  SQLCipher probe on Linux x86-64.
- **Maintainer install check:** On 2026-12-16 the maintainer reported that
  TrackAtlas was working in their Home Assistant instance. The supplied
  screenshot shows the selected sidebar item and “The TrackAtlas preview is
  ready,” confirming real HA frontend navigation and an authenticated
  status response. The Core/OS versions, CPU and install method were not
  supplied with this verification.
- **Open checks:** HACS installation, the HA OS platform matrix, real device
  coverage and the Companion App remain unverified. The maintainer's smoke
  test does not close the full A01 platform acceptance gate.
- **Security and compatibility:** M01 is a synthetic-only foundation and
  persists no activity data or unlocking secrets. Its standard HA config
  entry contains no settings that require migration. Core 2026.4.0 is a
  tested library baseline, not a deployment compatibility claim. No
  production storage or map engine is selected.

### Session — 2026-12-16 / M02 deployment probe

- **Task and scope:** Test SQLCipher on HA OS using synthetic data exclusively,
  before selecting a production storage backend.
- **Implemented:** [Standalone HA OS probe](../experiments/haos/README.md)
  with its own manifest. It uses HA's dependency loader and runs the existing
  encrypted journal and WAL checks in the executor. Temporary files are
  written on the configuration volume and cleaned up after normal exit.
- **Validation:** Downloaded the CPython 3.14 musllinux wheels for ARM64 and
  x86-64, verified both SHA-256 digests against PyPI, and checked their wheel
  tags and native ELF architectures. The standalone probe and a Core 2026.4.0
  startup check both passed on macOS ARM64 with the preinstalled 0.6.5 wheel.
  The startup check verified logging and removal of the temporary directory.
  This is packaging and harness evidence only.
- **Maintainer HA OS result:** The one-shot synthetic probe reported PASS.
  Home Assistant OS 18.4, Core 2026.12.2, Python 3.14.10, x86-64,
  `sqlcipher3==0.6.5`,
  `cp314-cp314-musllinux_1_2_x86_64`, SQLCipher 4.20.0 Community.
  Both rollback journal and WAL runs passed, including wrong-passphrase
  rejection, encrypted reopen, integrity checks and checks for the synthetic
  marker in the observed files. The log establishes runtime compatibility
  on this instance. The Supervisor version and whether HA fetched a fresh
  wheel remain unverified.

### Session — 2026-12-16 / M02 automatic dependency installation

- **Implemented:** The local candidate pins `sqlcipher3==0.6.5` in TrackAtlas's
  own manifest. The same UI config entry remains the only setup path. The
  production component does not run the synthetic probe or handle activity
  data. See ADR-012 in [DECISIONS.md](DECISIONS.md).
- **Validation:** A fresh test environment used Core 2026.4.0, Python 3.14.2
  and macOS ARM64. Before setup, the test confirmed SQLCipher was absent.
  Opening the config flow through HA's authenticated HTTP endpoint caused
  Core to install the wheel. Submitting the form loaded TrackAtlas.
  `python -m pytest -q -s experiments/haos/test_trackatlas_ui_install.py`
  passed for the UI setup case with wheel tag `cp314-cp314-macosx_11_0_arm64`.
  A separate fresh Core environment with an existing config entry also
  installed the wheel on startup. Both passed the synthetic rollback journal
  and WAL checks and cleaned up temporary artifacts.
- **Open check:** No disposable HA OS instance was available and the local
  Virtualization framework reported no VM support. The earlier x86-64 HA OS
  probe remains separate runtime evidence; it does not establish a fresh
  TrackAtlas dependency install. The candidate is for development testing.
- **Recommended next task:** Run the
  [clean HA OS check](../experiments/haos/README.md#automatic-installation-through-trackatlas)
  on x86-64 before shipping the dependency, then test ARM64 if it will be
  supported. Owner authorization, key lifecycle, lock behavior and
  encrypted recovery remain open. Use synthetic data until all gates in
  [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) are met.

### Session — 2026-12-17 / M02 encrypted vault and owner access

- **Implemented:** The TrackAtlas panel initializes a SQLCipher vault using
  the authenticated administrator's explicit ownership confirmation. The
  owner can unlock, lock and change the idle policy in the UI. Other users
  cannot use the vault API. Existing M01 entries stay valid. The vault is
  closed after setup, on reload or restart, and when owner access is revoked.
  The passphrase is never put into HA configuration or a TrackAtlas file.
- **Decisions:** See ADR-015 in [DECISIONS.md](DECISIONS.md). Scope is the vault
  only; no import, activity storage or owner-transfer UI is present.
- **Validation:** Core 2026.4.0, Python 3.14.2, macOS ARM64, SQLCipher 4.20.0.
  `pytest tests/test_vault.py tests/test_integration.py tests/test_package.py`
  passed 14 cases with synthetic data. Coverage included concurrent owner
  claims, anonymous and non-owner denial, revoked owner locking, idle
  expiry, reload and re-add, wrong passphrases and throttling, preserving a
  damaged vault, and restoring an encrypted closed directory snapshot.
  Ruff, mypy, TypeScript, JavaScript syntax and tagged Hassfest passed.
  The app browser exercised create, unlock, idle settings and lock in the
  controlled Finnish dark-mode UI, including 320 px and 1440 px layouts.
  The automated local Playwright run was blocked by the Chromium launch
  restriction before any browser assertion.
- **Security and compatibility:** Passphrase entry requires HTTPS or direct
  loopback. Native HA backup/restore and clean HA OS dependency installation
  remain unverified. The HA OS 18.4 evidence above is for the synthetic
  feasibility probe, separate from this vault implementation. No real
  activity data should be used, and release gates remain open.
- **Recommended next task:** Exercise the vault UI and encrypted HA backup
  restore on disposable HA OS with synthetic data, including permission
  changes and interrupted startup. Verify clean dependency installation
  and run the automated browser suite before enabling any private data.

### Session — 2026-12-17 / M02 local HTTP opt-in

- **Implemented:** HTTPS remains the default. The TrackAtlas panel offers an
  explicit, warned opt-in on a direct private-LAN HTTP connection. For a new
  vault, consent is saved only as part of successful creation. For an
  existing vault, only the active owner can enable or revoke it. Switching
  the policy locks the vault. No YAML, ownership, or encryption changes.
- **Validation:** Twenty-four backend and package checks passed with
  synthetic data, including direct private/public transport classification,
  opt-in persistence, wrong-user denial, encrypted storage, and revocation.
  Ruff, mypy, TypeScript, JavaScript syntax, and Hassfest passed. The app
  browser exercised the warning, synthetic create/unlock, revocation and
  nonlocal HTTP denial using the controlled UI. Playwright collected 13
  tests; the local Chromium launch restriction prevented running them.
- **Next:** Verify the direct LAN IP path and the default HTTPS path on
  HA OS with synthetic data. The HA OS backup and real-data gates remain
  open. See ADR-016 in [DECISIONS.md](DECISIONS.md).

### Session — 2026-12-17 / M02 idle policy and passphrase minimum

- The maintainer showed successful vault creation, lock and unlock over
  opted-in LAN HTTP on their HA OS installation.
- Added idle lock choices of one day, one week, and 30 days, and clarified
  that the no-idle-lock option still allows manual locking and locks on HA
  reload or restart. The default is 15 minutes.
- Set an eight-character minimum for new passphrases in the UI and backend.
  The setup form recommends a longer, unique passphrase.
- Twenty-nine backend and package tests passed with synthetic data,
  including idle expiry, reload locking and the seven/eight-character
  boundary. Ruff, mypy, TypeScript and JavaScript syntax checks passed.
  The browser harness accepted an eight-character synthetic passphrase for
  creation and unlock, and saved the 30-day and no-idle-lock options.

### Session — 2026-12-17 / M02 HACS verification and Core backup recovery

- **Maintainer verification:** The maintainer updated TrackAtlas through
  HACS after [PR #6](https://github.com/jvuotila/TrackAtlas/pull/6) and
  confirmed that the new idle-lock options worked in Home Assistant.
  This verifies the update and settings on that installation.
- **Synthetic recovery:** Replaced the directory-copy check with a test that
  generates a password-protected Home Assistant Core configuration backup
  of a closed TrackAtlas vault and restores it through Core’s startup
  restore routine into a temporary configuration directory. The owner
  binding and encrypted database survived. The restored database matched
  the original bytes, rejected the HA backup password as a vault
  passphrase, and passed SQLCipher integrity and synthetic-record checks
  with the original vault passphrase. The synthetic record and vault
  passphrase were absent from the raw restored vault files.
- **Validation:** Core 2026.4.0, Python 3.14.2, macOS ARM64, securetar
  2026.2.0 and SQLCipher 4.20.0. All 29 backend and packaging tests, Ruff,
  mypy, TypeScript, JavaScript syntax and the synthetic SQLCipher journal
  and WAL probe passed. The local browser suite stopped before assertions
  because the macOS sandbox blocked Chromium. The browser suite passed in
  GitHub Actions for PR #6.
- **Next:** Verify backup and restore through the HA OS Supervisor on a
  disposable synthetic installation, and verify a clean HACS dependency
  install with SQLCipher initially absent. The local Core check covers a
  closed vault. Supervisor backup, live-vault consistency, and the
  real-data and release gates remain open.

### Session — 2026-12-17 / M02 setup failure recovery and final UI requirement

- **Synthetic failure checks:** Injected directory-sync errors immediately
  before and after the encrypted vault directory was published. Both
  requests failed closed and neither saved the LAN HTTP opt-in. After
  reload, the pre-publication case allowed a clean retry. In the
  post-publication case, the original owner could unlock over secure
  transport with the original passphrase, and a repeat setup could not
  replace the encrypted database.
- **Final UI:** The maintainer requested a one-time warning when the owner
  enables local HTTP, with the choice remembered on later visits. The
  [UI guidelines](UI_GUIDELINES.md#final-vault-transport-ui) record this
  requirement. The synthetic-test panel stays as it is.
- **Validation:** 31 backend and packaging tests passed. Ruff, mypy,
  TypeScript, JavaScript syntax, the synthetic SQLCipher journal and WAL
  probe, and the diff check passed. The injected I/O errors cover software
  recovery on reload. Physical power loss and Supervisor backup/restore
  remain unverified. Next, run the clean HACS install and Supervisor
  recovery checks on disposable HA OS with synthetic data.

### Session — 2026-12-17 / M02 HA OS Supervisor restore on Proxmox

- **Maintainer verification:** On a fresh HA OS VM on Proxmox, the
  maintainer installed TrackAtlas, created a synthetic vault, made a
  Home Assistant backup and downloaded it off the VM. They reverted
  the VM to a clean snapshot and restored from the downloaded backup.
  TrackAtlas worked after restore and the saved setting matched its
  pre-backup value.
- **Scope:** This is a hands-on HA OS Supervisor recovery result for
  one installation. The VM's HA OS, Core and Supervisor versions and
  CPU architecture were not reported. Vault lock state when the backup
  was taken, post-restore credential checks and archive contents were
  not separately reported. The earlier Core test provides independent
  evidence for a closed vault, ciphertext preservation and passphrase
  enforcement.
- **Next:** Capture version details and verify automatic dependency
  installation with SQLCipher confirmed absent before TrackAtlas setup.
  Preserve the synthetic-only scope while authorization, live-vault
  backup and release validation remain open.

### Session — 2026-12-17 / M02 clean HA OS SQLCipher installation

- **Maintainer verification:** Before installing TrackAtlas on the clean
  Proxmox HA OS test VM, a Python 3.14 package metadata lookup inside
  the Home Assistant Core container reported `PackageNotFoundError` for
  `sqlcipher3`. After the TrackAtlas installation and UI setup, the same
  command returned `0.6.5`. This verifies automatic dependency installation
  on the tested VM without YAML or the separate probe.
- **Vault smoke test:** The maintainer confirmed that creating, locking
  and unlocking a synthetic vault through the TrackAtlas panel worked on
  the fresh installation.
- **Owner-only access:** The second test account could not see TrackAtlas
  in the sidebar before receiving administrator rights. After promotion,
  the account could open the panel but saw the Finnish owner-only message.
  This confirms the non-owner administrator denial in the UI on the test VM.
- **Restart locking:** The maintainer restarted Home Assistant on the
  test VM and confirmed that TrackAtlas required the vault passphrase
  again.
- **Scope:** The exact HA OS, Core and Supervisor versions and wheel tag
  were not shown. Live-vault backup and release verification remain open.
  Keep testing synthetic only.

### Session — 2026-12-17 / M02 per-user vaults

- **Implemented:** One administrator installs TrackAtlas. Active Home
  Assistant accounts can see its sidebar and create their own vault using
  the existing panel. The server selects the vault from the authenticated
  HA account. Each vault has a separate encrypted database, passphrase,
  lock state, idle policy and local HTTP choice. No YAML or additional
  dependencies are required.
- **Upgrade:** An existing single-owner vault and its settings remain in
  place. After upgrade, that vault opens only for its original owner. New
  accounts use separate vault directories. See ADR-017 in
  [DECISIONS.md](DECISIONS.md).
- **Validation:** 32 backend and package tests passed on Core 2026.4.0
  with synthetic data. Coverage includes non-admin sidebar visibility,
  simultaneous setup, account isolation, lock and settings independence,
  account deactivation, legacy compatibility, and Core backup and restore
  of the new directory layout. Ruff, mypy, TypeScript, JavaScript syntax,
  and the synthetic journal and WAL probe passed.
- **Maintainer verification:** Per-user synthetic vault creation worked
  on the disposable Proxmox HA OS VM after the per-user update
  ([PR #11](https://github.com/jvuotila/TrackAtlas/pull/11)). The maintainer
  confirmed that a Home Assistant account without administrator rights
  could create its own vault, and that locking one account's vault left
  the other account's vault unlocked.
- **Upgrade verification:** After updating the VM to the per-user build,
  the maintainer confirmed that the original single-owner vault opened
  with its existing passphrase and retained its saved settings.
- **Result:** The synthetic two-account and upgrade smoke checks passed
  on the disposable Proxmox HA OS VM. Live-vault backup consistency
  and release verification remain open.

### Session — 2026-12-17 / M02 two-vault Supervisor recovery

- **Maintainer verification:** The maintainer backed up the disposable
  Proxmox HA OS VM through Home Assistant while both synthetic per-user
  vaults were unlocked, then restored that backup to the clean VM snapshot.
  Both restored vaults started locked, accepted their respective original
  passphrases, and retained their separate settings.
- **Scope:** This confirms recovery with open vault connections in the
  current synthetic build. TrackAtlas has no activity import or writes
  during this test. Backup consistency during activity writes, HA OS
  archive inspection, and release verification remain open.

### Session — 2026-12-17 / M03 encrypted activity storage

- **Implemented:** Schema v2 inside each SQLCipher vault, with editable
  activity metadata, immutable source bytes and an encrypted SHA-256 digest,
  ordered tracks, segments and points, nullable measurements, derived
  metrics and classification links. Foreign keys are enabled on every vault
  connection. The panel and HTTP API still expose only vault operations.
- **Migration:** New vaults start at v2. An existing v1 vault upgrades
  in place on the owner's first successful unlock. Schema changes and
  the version stamp commit together. Tests verified an authenticated
  upgrade, repeat open, failed migration rollback and retry, wrong-key
  rejection, and preservation of damaged or unsupported vault files.
- **Interrupted write and recovery:** A subprocess wrote synthetic
  activity rows, spilled encrypted pages to disk, and exited before commit.
  Reopening recovered the previous activity and original bytes, discarded
  the partial write, and passed SQLite and SQLCipher integrity checks.
  The synthetic markers and passphrase were absent from the observed
  database and rollback journal. Core backup and startup restore also
  preserved synthetic activity rows, source bytes and points.
- **Validation:** 39 backend and packaging tests passed on macOS ARM64,
  Core 2026.4.0, Python 3.14.2, sqlcipher3 0.6.5 and SQLCipher 4.20.0.
  Ruff, mypy, TypeScript, JavaScript syntax, Core 2026.4.0 Hassfest,
  the synthetic rollback journal and WAL probe, and diff checks passed.
  The browser suite was not rerun for this backend-only change.
- **Maintainer verification:** On the disposable Proxmox HA OS VM,
  HACS Redownload successfully installed the schema update. The existing
  synthetic v1 vault opened with its original passphrase and retained its
  saved settings. It opened again after an explicit lock. This verifies
  the v1-to-v2 upgrade and subsequent reopen through the panel. Automated
  migration tests separately checked the on-disk schema version.
- **Next:** Test Supervisor recovery during activity writes once import
  is available. The process-exit check does not simulate physical power
  loss. Keep all data synthetic. See ADR-018 in
  [DECISIONS.md](DECISIONS.md).

### Session — 2026-12-17 / M04 bounded synthetic GPX import

- **Implemented:** The unlocked TrackAtlas panel accepts one synthetic GPX
  file at a time. The authenticated endpoint reads a raw, declared body
  into memory. It applies the vault's transport policy and checks the
  owner and unlock session before reading and again before writing.
  Limits are 4 MiB, 25,000 points, 150,000 XML elements, 32 levels of
  nesting, a 15-second read timeout, one active upload per vault and four
  per integration. No YAML or new dependency is required.
- **Storage:** GPX 1.0 and 1.1 track and segment order, coordinates, optional
  elevation and recorded instants are preserved. Original bytes, filename,
  metadata, geometry, and SHA-256 digest are stored in the user's SQLCipher
  vault. One transaction commits the file. Exact duplicates are reported
  per vault, even after a rename or reload.
- **Validation:** 57 backend and packaging tests passed on macOS ARM64
  with Core 2026.4.0, Python 3.14.2 and SQLCipher 4.20.0. Tests covered
  segment boundaries, byte preservation, GPX 1.0 and 1.1, invalid and
  oversized inputs, DTD rejection, independent vaults, a lock/reunlock
  during upload, and rollback after an injected SQL write failure.
  Ruff, mypy, TypeScript, JavaScript syntax, Hassfest and the synthetic
  SQLCipher journal and WAL probe passed. The in-app browser harness
  verified import, duplicate feedback and locking. The local Playwright
  suite stopped before browser assertions because macOS blocked Chromium
  startup.
- **Next:** Verify the single-file path and Supervisor recovery during
  activity writes on disposable HA OS. Batch/preview, normalized track
  duplicate detection, metrics and original export remain open. Keep all
  data synthetic. See ADR-019 in [DECISIONS.md](DECISIONS.md).

### Session — 2026-12-17 / M04 GPX batches and higher limits

- **Implemented:** Select up to 20 synthetic GPX files in the unlocked
  panel. The browser uploads one file at a time and shows a result beside
  each filename. Invalid files and duplicates leave successful imports
  intact. Each file uses the same independent SQLCipher transaction as
  before. Locking the vault clears the displayed results and stops the
  browser's queue.
- **Limits:** Raised the per-file caps from 4 to 16 MiB and from 25,000 to
  150,000 points. The parser now reads XML events directly and retains
  normalized points without building an XML tree. Additional caps are
  4,096 segments, 600,000 XML elements, nesting depth 32, and 4,096
  characters per captured XML field. Two uploads can run concurrently
  across the integration and only one can run per vault. The HTTP read
  timeout remains 15 seconds per upload.
- **Synthetic boundary test:** Two Home Assistant accounts concurrently
  uploaded 16 MiB fixtures with 150,000 timed points each. Both vaults
  retained all points and the full source length. The isolated run took
  2.84 seconds end to end and peaked at 461 MiB RSS, including pytest,
  Core, both requests, SQLCipher, and test fixtures, on macOS ARM64
  with Core 2026.4.0, Python 3.14.2 and SQLCipher 4.20.0. This verifies
  the new boundary locally. Peak resource use on HA OS remains unmeasured.
- **Validation:** 60 backend and packaging tests, Ruff, mypy, TypeScript,
  JavaScript syntax, Hassfest, and the synthetic journal and WAL probe
  passed. The in-app browser showed all four per-file results in a mixed
  synthetic batch and cleared them on lock. The local Playwright case
  could not launch Chromium in the macOS sandbox.
- **Maintainer evidence:** The Finnish panel screenshot showed the
  duplicate result from the previously merged single-file build.
- **HA OS large-file verification:** After updating to the batch build
  ([PR #17](https://github.com/jvuotila/TrackAtlas/pull/17)), the maintainer's
  Proxmox VM screenshot shows `trackatlas-synthetic-100k.gpx` saved to the
  encrypted vault. The fixture is 9.31 MiB with 100,000 synthetic points
  across two segments, exceeding both previous per-file limits.
- **Next:** Verify a mixed multi-file batch and Supervisor restore of
  completed imports on disposable HA OS. Backup consistency during
  activity writes remains open, along with preview, normalized duplicate
  detection, metrics and original export. See ADR-020 in
  [DECISIONS.md](DECISIONS.md).

### Session — 2026-12-17 / M04 saved GPX filenames

- **Implemented:** The unlocked TrackAtlas panel shows a separate
  **Imported GPX files** list from the active user's encrypted vault.
  It loads on unlock or panel reopen and refreshes after a batch.
  The list shows the original filenames, newest first, in pages of 50.
  English and Finnish labels and empty/error states are available.
- **Access:** The endpoint returns filenames and a numeric page cursor.
  It checks the authenticated owner, transport policy and unlocked
  state, reads no file contents, and returns `Cache-Control: no-store`.
  The panel clears the list when locking, leaving the panel, changing
  accounts, or detecting a remote lock. Late list responses cannot
  repopulate the panel after the local session is cleared.
- **Validation:** 62 backend and packaging tests passed with synthetic
  data, including account isolation, lock denial, preserved filenames
  after reload and unlock, and pagination. Ruff, mypy, TypeScript,
  JavaScript syntax checks, and Hassfest passed. The in-app browser
  showed a synthetic filename after import and again after lock/unlock,
  when the batch result was gone. Local Playwright could not launch
  Chromium in the macOS sandbox.
- **Maintainer verification:** On the Proxmox HA OS test VM after the
  saved-list update ([PR #18](https://github.com/jvuotila/TrackAtlas/pull/18)),
  previously imported synthetic GPX files appeared without reimporting.
  The list disappeared on lock and returned after unlock.
- **Scope:** The read-only list needed no database migration. Original
  export and the activity map remain open. Keep all test imports
  synthetic.

### Session — 2026-12-17 / M04 original GPX export

- **Implemented:** The unlocked saved-file list now offers
  **Download original** for each GPX. The panel warns that downloads
  are plaintext and keeps export an explicit user action. The list
  provides opaque activity IDs for selection. It still loads without
  reading original file contents.
- **Access and storage:** The export uses the authenticated owner,
  the vault lock and the existing transport policy. Its response is
  an attachment with `Cache-Control: no-store`. The server reads one
  bounded BLOB and streams it without writing a plaintext file.
  A vault lock waits for an in-flight authorized export to finish or
  time out. The panel cancels the download request on local lock or
  account change.
- **Validation:** 63 backend and packaging tests, Ruff, mypy,
  TypeScript, JavaScript syntax, and Hassfest passed. The HA HTTP
  tests exported byte-exact synthetic sources, including a 16 MiB
  source, and denied anonymous, other-account, locked and disallowed
  transport requests. The in-app browser downloaded a synthetic
  original and its bytes matched the fixture. Local Playwright
  could not launch Chromium in the macOS sandbox.
- **Next:** Verify export on disposable HA OS with synthetic data.
  Metrics, normalized duplicate detection, preview and Supervisor
  recovery while activity writes are in progress remain open.

### Session — 2026-12-17 / M04 GPX distance and elapsed duration

- New imports store distance and elapsed duration inside the encrypted
  activity transaction and show them beside the saved filename. Earlier
  imports offer **Calculate metrics** to fill missing rows from saved
  geometry. This requires neither reimport nor a schema migration.
- Distance sums horizontal WGS84 geodesics within each segment. It skips
  connections between segments and tracks. Coincident samples contribute
  zero. A file with no measurable leg, or a leg where the solver cannot
  converge, displays **Unknown**. Elapsed duration is the difference
  between the first and last point timestamps, including time across
  gaps. It requires two timed endpoints and nondecreasing known
  timestamps. Untimed interior points do not change the elapsed result.
- 73 backend and packaging tests passed with synthetic data. Coverage
  includes known WGS84 distances, separate segments, antimeridian and
  nonconvergent legs, unknown and zero values, rollback during metric
  storage, and a legacy calculation that preserves the original
  export. Two concurrent 16 MiB imports also calculated distance for
  150,000 points each. Ruff, mypy, TypeScript, JavaScript syntax,
  Hassfest and the synthetic journal and WAL probe passed.
- The in-app browser showed calculated distance and elapsed duration for
  a previously imported synthetic fixture in the panel harness. Local
  Playwright could not launch Chromium in the macOS sandbox.
- The export code and its verification docs were committed locally as
  `261c6ea`. Metric changes are local and uncommitted. Next, verify
  the new metrics and export on disposable HA OS with synthetic data.

### Session — 2026-12-17 / M04 normalized GPX duplicates

- The panel now distinguishes exact-byte duplicates from matching
  normalized tracks. A normalized match keeps the first import and
  its original GPX bytes. The comparison uses ordered coordinates,
  elevations, UTC timestamps, and track and segment boundaries.
  Filenames, GPX descriptions, and XML formatting do not affect it.
  Files with missing, decreasing, or zero-span timestamps use only
  the exact-byte duplicate check.
- Vault schema v3 adds the encrypted fingerprint table and lookup
  indexes. The first owner unlock upgrades v1 and v2 transactionally.
  Older imports are checked on demand using their first recorded sample.
  The importer examines up to eight unindexed candidates per attempt,
  saves their results, and asks the user to retry if more candidates
  remain. It does not insert the new file while the check is incomplete.
- 87 backend and packaging tests passed with synthetic data. Coverage
  includes alternate XML and UTC offsets, similar-but-distinct tracks,
  preserved original bytes, account isolation, reload, legacy lookup,
  and migration rollback. Ruff, mypy, TypeScript, JavaScript syntax,
  Hassfest, and the synthetic journal and WAL probe passed. The in-app
  browser displayed the normalized-match result and retained original
  in the saved list. Local Playwright could not launch Chromium in the
  macOS sandbox.
- Metrics and their verification docs were committed locally as
  `1648aad`. Normalized duplicate detection is local and uncommitted.
  Next, verify the v2-to-v3 upgrade and duplicate feedback on the
  disposable HA OS VM with synthetic data.

### Session — 2026-12-17 / M04 GPX preview before import

- The batch picker previews each synthetic GPX file before offering
  **Import previewed files**. Valid rows show the track name when present,
  track, segment and point counts, distance and elapsed duration. Invalid
  rows show their own errors and are excluded from confirmation.
- Preview requires an authenticated user and their unlocked vault over
  an allowed transport. It shares the GPX parser, metrics and upload
  limits with import, including 16 MiB and 150,000 points per file and
  up to 20 files per batch. Preview responses are non-cacheable.
  Preview does not modify the vault or stage a plaintext file.
  Confirmation runs the usual validation, duplicate checks and atomic
  encrypted write for each valid file.
- 89 backend and packaging tests passed with synthetic data. The HA
  HTTP tests verified counts and metrics, unchanged encrypted database
  bytes and an empty saved list after preview, followed by a successful
  import. They also checked anonymous, locked and disallowed transport
  requests, invalid GPX and the upload size cap. Ruff, mypy, TypeScript,
  JavaScript syntax, Hassfest and the synthetic journal and WAL probe
  passed.
- The in-app browser showed a valid preview and an invalid file error
  together. The saved list stayed empty until confirmation, which
  imported only the valid file. The two targeted Playwright tests could
  not start Chromium in the macOS sandbox.
- [PR #19](https://github.com/jvuotila/TrackAtlas/pull/19) merged into
  `main` as `d8cc8ef`. GitHub Actions passed the validation job, including
  the browser suite, and Hassfest.
- **Maintainer verification:** On 2026-12-17, the maintainer reported
  that an existing vault upgraded from schema v2 to v3 and that GPX
  preview and normalized duplicate detection worked on their Proxmox
  HA OS VM. The test used synthetic data only.
- **Next:** Verify Supervisor backup and restore while a synthetic
  activity write is in progress on the disposable HA OS VM.

### Session — 2026-12-17 / M04 backup during synthetic GPX import

- Extended the password-protected Home Assistant Core backup and
  startup-restore test to cover both a closed vault and an authenticated
  GPX import paused immediately before commit. The test reduces the
  SQLCipher page cache to force dirty pages to disk, then confirms the
  archive restored the matching database and rollback journal.
- The active-write restore kept the previous synthetic GPX byte for
  byte and rolled back the in-flight activity, including its source,
  geometry, metrics and fingerprint rows. The restored vault required
  its original passphrase. Cipher, SQLite and foreign-key integrity
  checks passed. The restored vault files did not contain the tested
  synthetic markers or passphrase.
- **Validation:** Core 2026.4.0, Python 3.14.2, macOS ARM64, SQLCipher
  4.20.0 Community. Both Core recovery cases passed. The backend and
  packaging suite passed all 90 tests. Ruff, mypy and the synthetic
  SQLCipher journal and WAL probe passed.
- **Maintainer verification:** On 2026-12-17, the maintainer passed a
  Supervisor backup and restore smoke test on their Proxmox HA OS VM
  using synthetic GPX only. The backup and import progress indicators
  overlapped. The restored vault opened and retained the previously
  imported GPX.
- **Open check:** The Core test covers one fixed pre-commit capture.
  The Supervisor UI shows overlapping operations, but the timing of the
  vault file copy relative to the import commit and the presence of a
  rollback journal in the archive were not confirmed. Keep a
  closed-vault backup as the recovery reference. The synthetic VM
  procedure is in
  [TESTING.md](TESTING.md#ha-os-supervisor-recovery-during-gpx-import).
  No runtime or storage format changes were made.

### Session — 2026-12-17 / M05 basic activity metadata

- **Implemented:** The unlocked saved GPX list offers **Edit activity**
  with English and Finnish labels. Owners can save or cancel changes
  to the display name, plain-text notes, optional 1–5 rating, favorite
  and optional calendar-date override. The saved list shows the display
  name and keeps the original filename available for export.
- **Storage and access:** Saves update only editable fields in SQLCipher
  under the vault mutex. The existing activity revision prevents stale
  saves. The metadata endpoint uses bounded, non-cacheable JSON and
  the existing owner, unlocked vault and transport checks. Locking
  clears the editor and its draft. No migration or dependency was
  required. See ADR-025 in [DECISIONS.md](DECISIONS.md).
- **Validation:** 92 backend and packaging tests passed using synthetic
  data. The tests verified exact original export, unchanged source,
  geometry, recorded timestamps, metrics and fingerprint rows, saved
  values after reload, stale-save rejection, validation, cross-vault
  isolation and lock/transport checks. Ruff, mypy, TypeScript, JS
  syntax, Hassfest and the synthetic SQLCipher journal and WAL probe
  passed on the local setup.
- **Browser validation:** The in-app harness verified save, cancel,
  reopened values, plain-text rendering and lock cleanup in English.
  The Finnish dark-theme editor saved at 320 px without horizontal
  overflow. The automated 320 and 1440 px Playwright tests could not
  start Chromium in the local macOS sandbox.
- **Next:** Verify the editor and original export on disposable HA OS
  with synthetic data. Continue M05 with user-managed classifications
  and associations. Bulk edit, confirmed delete and filters remain open.

### Session — 2026-12-17 / M05 classifications and activity associations

- Basic metadata editing, tests and docs were committed locally as
  `72c9bb1`. The unlocked panel now has **Manage classifications** in
  English and Finnish. Owners can create and rename categories, equipment
  and tags, edit category and equipment details, and archive and restore
  categories and equipment. Referenced labels must be unlinked before
  permanent deletion. The panel asks for confirmation before deleting.
- **Edit activity** can assign multiple labels in every collection.
  Existing links to archived labels remain visible and removable. The
  API saves links and basic fields in one revision-checked SQLCipher
  transaction. Labels and links stay scoped to the caller's unlocked
  vault. This uses the existing schema and introduces no dependencies.
  See ADR-026 in [DECISIONS.md](DECISIONS.md).
- **Validation:** 94 backend and packaging tests passed with synthetic
  data. Coverage includes normalized-name collisions, stable links after
  renaming and archiving, deletion rules, multiple links per collection,
  cross-vault and locked requests, rollback of metadata and links when
  an association is invalid, and byte-identical GPX export. Ruff, mypy,
  TypeScript, JavaScript syntax, Hassfest and the synthetic SQLCipher
  journal and WAL probe passed.
- The in-app harness verified creating and linking labels at 390 px,
  archiving a linked category, reopening the saved links, and clearing
  the editor on lock. The new Playwright case and the metadata cases
  could not launch Chromium in the local macOS sandbox.
- **Next:** Verify classification and association editing on the
  disposable HA OS VM with synthetic data. Bulk edit, confirmed activity
  deletion and filters remain open in M05. Equipment summaries sit
  with the statistics work.

### Session — 2026-12-17 / M05 bulk classification editing

- Classification management, associations, tests and docs were committed
  locally as `187cf51`. The English and Finnish panel now offers
  **Bulk edit classifications**. Select up to 50 activities on the
  current list page, choose categories, equipment or tags, then add,
  remove or replace links in that collection. Removing or replacing
  requires confirmation. Changing the selection clears confirmation.
- The backend verifies each selected revision and updates the batch in
  one SQLCipher transaction. A stale selection, missing or unavailable
  label, or resulting link count over the limit rejects the batch.
  Original GPX, recorded samples, other collections and unselected
  activities are preserved. No schema migration or new dependency was
  required. See ADR-027 in [DECISIONS.md](DECISIONS.md).
- **Validation:** 97 backend and packaging tests passed with synthetic
  data. Coverage includes add, remove, replace, clearing a collection,
  no-op revisions, stale editor and bulk revisions, rollback after an
  archived-link failure, owner isolation, request bounds, vault lock
  and byte-identical GPX export. Ruff, mypy, TypeScript, JavaScript
  syntax, Hassfest and the synthetic SQLCipher journal and WAL probe
  passed.
- The in-app harness verified selecting two activities, requiring fresh
  confirmation after narrowing the selection, and reopening activities
  to check the resulting links. The panel fit 390 px without horizontal
  overflow and cleared the bulk form on lock. The automated Playwright
  case could not launch Chromium in the local macOS sandbox.
- **Next:** Verify the bulk editor on disposable HA OS with synthetic
  data. Confirmed activity deletion and filters remain open in M05.

### Session — 2026-12-17 / M05 confirmed deletion and activity filters

- Bulk editing, tests and docs were committed locally as `47b0faf`.
  The unlocked activity list now supports confirmed single-activity
  deletion and combined filters. This completes the local M05
  implementation. HA OS testing remains open.
- **Deletion:** The panel identifies the selected activity and asks for
  confirmation. A revision-checked SQLCipher delete cascades through
  the original source, recorded geometry and timestamps, metrics,
  fingerprint and classification links. Shared labels and other
  activities are retained. The list reloads after deletion and falls
  back a page if the current page becomes empty. The panel explains
  that older backups and downloads are unaffected and forensic erasure
  is not guaranteed.
- **Activity list:** The panel defaults to newest effective date first
  and displays undated activities last. Filters support day, ISO week,
  month, year, all time, custom and undated periods; category, equipment
  and tags with unassigned choices; minimum rating or unrated;
  favorites; and name/notes search. Archived labels stay selectable.
  The date override affects the displayed date and query without
  changing recorded timestamps. Filter parameters are sent in the
  authenticated request body, and the panel clears them on lock.
- **Validation:** 102 backend and packaging tests passed with synthetic
  data. Coverage includes deletion cascades and rollback, stale and
  missing targets, preserved shared labels and original export,
  post-delete reimport, timezone and daylight-saving boundaries,
  legacy dates, filter composition, pagination and owner isolation.
  Ruff, mypy, TypeScript, JavaScript syntax, Hassfest and the
  synthetic SQLCipher journal and WAL probe passed.
- The in-app browser verified cancellation and confirmation, pagination
  after deletion, search and clearing, and filter draft cleanup on lock.
  The filter form fit 320 px without horizontal overflow. The automated
  deletion and filter Playwright cases could not launch Chromium in
  the local macOS sandbox.
- **Next:** Verify the complete M05 workflow on the disposable Proxmox
  HA OS VM with synthetic data. Shared map and statistics filter
  consumers belong to later milestones. See ADR-028 and ADR-029 in
  [DECISIONS.md](DECISIONS.md).

### Session — 2026-12-18 / M06 activity editor usability

- **Add category** opens a blank category form directly from the unlocked
  panel. After creation, the form stays in add mode so another save
  creates another label. **Manage classifications** still supports
  selecting and editing existing categories, equipment and tags.
- The activity editor groups category, equipment and tag assignments
  near the top. Existing links appear first. Long groups can be searched
  without losing checked items, and show how many items are selected.
  The editor stays in the existing authenticated panel in English and
  Finnish.
- The list response supplies the read-only GPX date independently of
  the effective date. The editor shows **Date from GPX** above the
  optional **Activity date override**. Clearing an override returns the
  activity to its GPX date. Both dates use the existing rule for the
  recorded first point in Home Assistant's time zone. A missing first
  timestamp still displays as undated. No storage migration or new
  dependency was required.
- **Validation:** 102 backend and packaging tests passed with synthetic
  data. The date test checks the GPX date for a legacy row, an overridden
  row and an undated row. Ruff, mypy, TypeScript, JavaScript syntax,
  Hassfest and the synthetic SQLCipher journal and WAL probe passed.
- The in-app browser verified consecutive category creation, retained
  selections across a search, separate date values, clearing an
  override, and lock cleanup at 320 px in English. It saved and reopened
  equipment and tag assignments in Finnish dark mode at 1440 px. The
  automated Playwright cases could not launch Chromium in the local
  macOS sandbox.
- **Next:** Verify the updated activity editor on disposable HA OS with
  synthetic data, then continue the remaining M06 usability work.

### Session — 2026-12-18 / M06 responsive activity workspace

- The unlocked panel opens to **Activities**. Import and preview are
  available from a collapsible **Import GPX** section. Filters,
  pagination and bulk edits operate from the activity list.
- Selecting a row opens **Activity details**. Wide layouts display
  the list and details side by side. Narrow layouts focus on the
  selected activity and return to the same list with **Back to
  activities**. Detail actions include edit, original export,
  confirmed delete and metric calculation when needed.
- **Classifications** has its own area for categories, equipment
  and tags. **Vault settings** has its own area, while manual lock
  is available from the main toolbar. Local HTTP opt-in continues
  to show the full warning before enablement. An enabled vault
  shows its short transport status and the option to require HTTPS.
- First-time setup and unlock use a centered, localized vault card with
  the Home Assistant theme and visible panel branding. Focus moves to the
  vault heading on lock and to the activity navigation on unlock. The
  workspace stays hidden when locked. The existing transport warning and
  remembered local HTTP choice still apply.
- The layout reuses the authenticated vault endpoints and applies
  the same revision, filtering and lock rules. Locking clears
  activity selection, private forms and import state. The HTML
  preview uses a synthetic in-memory catalog with both the M06
  panel and a separate wide-screen map concept with a right drawer.
  The concept uses an illustrative canvas without external map
  resources. Track geometry and live maps remain in M07.
- **Validation:** 102 backend and packaging tests, Ruff, mypy,
  TypeScript, JavaScript syntax and Hassfest passed. Browser
  regression cases were updated for the new navigation. The local
  macOS sandbox blocked Playwright Chromium at startup. The
  in-app browser verified the wide list/detail view, the 320 px
  detail/edit workflow without horizontal overflow, classification
  and vault navigation, lock cleanup, and the standalone preview
  drawer and layout switch. A test of the actual integration panel in the
  browser harness also exercised synthetic vault creation, unlock, activity
  details, classifications, idle settings and relock. No new dependency or
  storage migration was introduced.
- **Next:** Redownload the current main branch through HACS on the
  disposable HA OS VM and walk through the layout and vault setup with
  synthetic data. Map rendering and heatmaps remain M07 work.

### Session — 2026-12-18 / M06 transport switch

- The maintainer confirmed the updated Finnish lock card and activity
  workspace in Home Assistant after reloading past an older cached panel.
- The lock card and Vault settings use a switch for the established
  vault's local HTTP policy. Turning it off requires HTTPS again. Turning
  it back on requires fresh warning acknowledgment. Setup keeps its
  existing explicit consent before showing passphrase fields.
- TypeScript, JavaScript syntax, Ruff and the synthetic browser harness
  passed. The browser check covered keyboard activation, consent,
  revocation in Vault settings, and the passphrase form disappearing
  after revocation. The local sandbox blocked loopback sockets for the
  HTTP-based integration and vault tests. No vault API, storage migration
  or dependency changed.
- The standalone map-first design remains the reference for M07. It uses
  illustrative geometry and ships separately from the activity workspace.

### Session — 2026-12-18 / M07 map-first workspace

- Unlock opens the local activity map with the approved filter ribbon,
  import and classification shortcuts, home summary, and map controls.
  Import and classification maintenance open on the left. The activity
  list, filters and details use the right panel. Close the panel with
  the close button, Escape, or a map click when no form or upload is active.
  The HTTP switch and consent flow remain available.
- The authenticated activity query can include coordinates for the current
  filtered page. The canvas draws each stored segment separately and
  selecting a track opens its activity. It centers on Home Assistant's
  configured latitude and longitude and fits within a 500 km radius.
  The summary uses Home Assistant's location name. No address lookup,
  basemap tile request or browser persistence was added.
- The map follows list pagination and displays up to 1,000 sampled
  coordinates per activity for up to 50 activities per page. It refits
  when a new page or filter result loads. Data remains in the existing
  encrypted vault and rendered geometry is cleared on lock. See ADR-030.
- **Validation:** 104 Python backend and packaging tests, Ruff, mypy,
  TypeScript, JavaScript syntax and tagged Hassfest passed. The in-app
  browser showed the default map, route selection, shared filter results,
  the left import panel, and a cleared canvas after lock. The Finnish
  map fit 320 px without horizontal overflow, and revoking local HTTP
  in settings relocked the vault. Local Playwright Chromium could not
  launch inside the sandbox. Tests used synthetic coordinates and GPX only.
- **Next:** Extend map queries to cover the full filtered library within
  documented limits and build distance-sampled heatmaps. Verify the
  map, touch gestures and Home Assistant configuration on the disposable
  HA OS VM before any deployment claim.

### Session — 2026-12-18 / M07 library routes and heatmaps

- Committed the map-first workspace locally as `b5522e2`. The library
  layer uses a separate authenticated query with the same filters as
  Activities. List pagination leaves the map in place. Selecting a
  mapped activity can open details even when its row is on another page.
- Routes and Heatmap are available in the map workspace. The heatmap
  weights distance sampled from the normalized GPX points, with nominal
  25 m spacing, adaptive coarsening for long selections, and a legend
  relative to the visible area and zoom. Stationary points emit no
  weight, and track and segment gaps remain separate.
- Bounds are 200 matching activities, 60,000 route vertices, 600,000
  normalized input points for the heatmap, and 40,000 heat samples.
  The panel reports when these limits affect the result. See ADR-031.
- **Validation:** 108 backend and packaging tests, Ruff, mypy, TypeScript,
  JavaScript syntax, and tagged Hassfest passed. The in-app browser
  rendered a synthetic 51-activity library across list pages, switched
  to the heatmap, applied the shared filters, and cleared the canvas
  on lock. Local Playwright Chromium remains blocked by the sandbox.
- **Next:** Verify both layers and the local HTTP switch on the disposable
  HA OS VM, including touch interaction and a larger synthetic library
  at the display limits. No dependency, storage migration or external
  map source was added.

### Session — 2026-12-18 / M07 installation feedback

- The maintainer's Home Assistant screenshot showed route overlays and
  the layer selector. The shipped map uses a neutral local background.
  OpenStreetMap or another geographically detailed basemap remains open
  under the explicit opt-in source decision in ADR-013.
- Raised the GPX selection limit to 100. Selecting too many files now
  shows an inline error and disables preview. **Clear selection** resets
  the picker or discards pending previews. Preview and import remain
  sequential, with the existing per-file limits.
- Simplified the enabled local HTTP control to a single switch in the
  vault card. First-time HTTP opt-in still shows the warning and requires
  consent.
- Replaced the full-width TrackAtlas header with the preview's floating
  wordmark beside the import and classification shortcuts. The map fills
  the panel and the wordmark stays visible on lock. The drawer follows
  the toolbar height when controls wrap in narrow panels.
- **Validation:** TypeScript, JavaScript syntax, Ruff and the in-app
  browser harness passed. The browser test rejected 101 synthetic files,
  cleared the picker, previewed and imported 100 synthetic files, and
  verified the unboxed Finnish HTTP switch. The browser also verified
  desktop wordmark alignment and a clear drawer at 320 px. The changes
  are local.

- Updated the live map summary to match the preview. It shows the Home
  Assistant location name with a pin, followed by separate activity
  count, distance, and elapsed-time columns. The card uses localized
  values and keeps loading, limit, and heatmap messages available.
  The panel uses the configured location name for display.
- **Summary card validation:** TypeScript, JavaScript syntax, Ruff and
  synthetic English/Finnish formatting assertions passed. The updated
  Playwright map test covers totals, filtering and spacing at 320 px.
  Local Chromium startup was blocked by the sandbox, so visual and
  end-to-end verification for this card are pending.

### Session — 2026-12-18 / M07 basemap and map polish

- Added an English and Finnish Basemap menu with Local grid as the default
  and an explicit OpenStreetMap opt-in for the unlocked panel session.
  OpenStreetMap has visible attribution. Routes and heatmaps continue to
  render locally. Reduced the track display and fit radius to 300 km.
- Removed the wordmark subtitle and the standalone grid caption. Widened
  the summary, rounded distance to a whole unit, formatted elapsed time in
  days, hours and minutes, and made the pin recenter on home at the current
  zoom.
- **Validation:** 108 non-browser tests passed with Ruff, mypy, TypeScript,
  and JavaScript syntax checks. The in-app browser with synthetic tiles
  verified consent before tile rendering, attribution, heatmap selection,
  and removal of tiles on return to the grid and on vault lock. A
  320 px Finnish test showed all three synthetic summary values on one
  line. Panning and clicking the home pin restored the original tile
  positions at the same zoom. Node geometry assertions covered the
  300 km fit limit and the dateline. Local Playwright Chromium was
  blocked at startup by the sandbox.
- **Next:** Run the full browser suite in CI and verify the opt-in basemap
  and summary interactions on the Proxmox Home Assistant OS VM using
  synthetic tracks. The changes are local.

### Session — 2026-12-18 / M07 map interaction feedback

- Use 300 km for the initial zoom around Home Assistant's home location.
  Distant routes and heat samples remain drawable when panning or
  zooming out. The mouse wheel zooms around the pointer. The reset
  control restores the initial view.
- The Location card ("Sijainti" in Finnish) shows localized map-center
  coordinates and updates as the view moves. The home pin recenters at
  the current zoom. The readout clears on lock and uses no address
  service.
- Clicking the visible route highlights it on the map. A separate
  **View selected activity** button opens its details. Clicking the
  background clears the highlight when no drawer is open.
- **Validation:** 108 non-browser tests passed, with Ruff, mypy,
  TypeScript and JavaScript syntax checks. The in-app browser showed a
  distant synthetic route after wheel zoom and distant heat after
  switching layers. It ignored a click beside the route, highlighted
  it on click, and opened its details from the separate button.
  Panning and recentering updated the coordinates on the grid and on
  the Finnish map with simulated OSM tiles. The browser regressions
  and hassfest passed in [GitHub Actions](https://github.com/jvuotila/TrackAtlas/actions/runs/50296843050)
  before [PR #26](https://github.com/jvuotila/TrackAtlas/pull/26) merged
  to `main` at `c343a74`.
- **Home Assistant OS verification:** After updating through HACS, the
  maintainer confirmed the 300 km starting view, mouse-wheel zoom, live
  map-center coordinates, and click-to-highlight behavior on the
  Proxmox VM using synthetic data only.
- **Next:** Verify the OpenStreetMap opt-in, live tiles, and attribution
  in both Routes and Heatmap on the Proxmox VM using synthetic tracks.

### Session — 2026-12-18 / M07 single basemap

- Removed the basemap selector. OpenStreetMap loads automatically on
  unlock once its owner accepts the privacy notice. Consent is saved
  per vault and can be revoked in Vault settings. The map uses the
  neutral background while awaiting consent or if tiles are unavailable.
- **Validation:** 109 non-browser tests passed, including per-vault
  consent and persistence across integration reload. Ruff, mypy,
  TypeScript, and JavaScript syntax checks passed. The in-app browser
  with simulated tiles confirmed the selector was gone, tiles were
  absent before consent and while locked, tiles returned automatically
  on unlock, and revocation restored the notice. Local Playwright
  Chromium was blocked at startup by the sandbox.
- **Next:** Run the browser regression in CI and verify automatic
  OpenStreetMap loading on the Proxmox VM using synthetic tracks.

### Session — 2026-12-18 / M07 activity and import workflows

- Clicking a route highlights it and opens its read-only card. Close it
  with the close button, Escape, or a click outside. Lock the vault
  with the icon beside Activity list. The original GPX download notice
  appears when starting the export.
- The activity list uses year and month accordions based on the
  original GPX date. Newest years and populated months appear first,
  with the oldest recordings first within each month. Only the latest
  year and month open by default. The activity list fills the drawer
  until a track is selected. Close its details or discard an unsaved
  edit with the × button to return to the full-width list.
- Selecting up to 100 GPX files starts the preview automatically.
  Review the result for each file before confirming the import.
  Optional prefix removal shows the proposed activity name live and
  supports both ISO and dotted dates. Optional year tags use the
  recorded GPX year in Home Assistant's time zone. Auto tagging can
  add missing year tags to previously imported tracks.
- Select individual tracks or all matching tracks across pages for
  confirmed bulk deletion. The API rejects stale selections and rolls
  back a partial deletion.
- **Validation:** 113 non-browser tests passed with synthetic fixtures,
  including original filename and byte preservation, GPX calendar
  dates, year-tag reuse and rollback, and stale deletion selections.
  The in-app browser verified the map card, lock control, calendar
  accordions, and Auto tagging with synthetic data.
- Moved Routes and Heatmap into a separate ribbon beside the map
  filters. The two ribbons stack when space is limited. The
  OpenStreetMap attribution sits separately below the zoom controls.
- Replaced the heatmap blur with continuous violet lines of consistent
  screen width. Shared routes are darker, and GPX segment gaps remain
  clear. Verified these distinctions on the local synthetic preview.
  Local Playwright Chromium was blocked at startup by the sandbox.
- Heatmap now uses ten discrete white-to-red colors. One overlapping
  activity is white, and ten or more are red. A single activity
  contributes once at each rendered location. The existing map tiles
  and local grid use a dark treatment in Heatmap mode. Routes uses the
  original styling.
- **Validation:** The in-app browser matched the exact colors for all
  ten levels and for twelve overlapping synthetic tracks, including
  a single track that doubles back. It confirmed empty pixels between
  segments and beside a route, plus the default tile styling when
  switching back to Routes. Updated the standalone synthetic preview.

- The gear opens classifications only. Activity list has its own button
  and no settings or classification tabs. The wrench beside Lock vault
  opens Integration settings with the idle timeout and the local HTTP
  control. Changing the transport policy still locks the vault. The
  plus button opens the dedicated GPX import drawer.

- Classification management now shows a localized A–Z list in each
  collection. Add and edit require only a name. Normalized names are
  unique within each collection. Deletion warns when tracks use the
  item, then detaches the reviewed links and deletes the item in one
  encrypted transaction. Legacy optional columns are retained in the
  vault schema for existing installations.
- Map ribbon filters now open in place. Categories, equipment and tags
  use selectable badges. The date range uses the oldest and newest
  effective months in the unlocked vault, and the rating range spans
  0–5, including unrated tracks at 0. The activity list keeps its own
  filters. The map summary displays count, distance and elapsed time
  for the same filtered activities as the active map layer.
- Reduced the heatmap to five colors from white for one activity to red
  for five or more. Verified the updated legend and rendered heatmap
  in the in-app browser with synthetic tracks. The heatmap sampling
  tests passed. Local Playwright Chromium was blocked at startup by
  the sandbox.
- Category, equipment, and tag dropdowns now widen with their contents
  and wrap compact badges inside the available map width. Badges have
  distinct unselected, selected, and hover styles. The date slider
  displays and announces month values as MM/YYYY.
- **Validation:** Checked synthetic equipment badges in a 428 px
  preview and a 1440 px layout, where the 920 px dropdown extends past
  the 731 px ribbon. Verified selecting and clearing a badge and the
  Finnish date readout and slider labels. Frontend type checks and Ruff
  passed. The sandbox blocked local Playwright Chromium at startup.
- GPX import options and the confirmation button now sit above the
  preview. Each file has a title, status, and separate metrics. Three
  items appear initially, with a count on the button for the remainder.
  The prefix help uses an information icon. The year-tag option
  previews badges from the recorded start in Home Assistant's time zone.
- Drawer and list-only actions keep the map layer in place. Refreshes
  that need new geometry retain the visible OSM tiles. The five-step
  heatmap now starts at RGB (204, 209, 209) and ends at red.
- The owner’s active filters and layer mode survive a browser reload
  while their Home Assistant vault is unlocked. The runtime keeps
  these choices in memory and clears them on lock or integration unload.
- **Validation:** All 115 non-browser tests passed with synthetic data,
  including map view restoration and the GPX year across a local
  New Year boundary. Type and lint checks passed. The in-app preview
  verified the three-row view, expansion, prefix help, distinct year
  badges, and application of the restored map mode and rating.
  The sandbox blocked local Playwright Chromium at startup.
- Categories can override the default route color through a local chart
  of 24 bright swatches. The first colored category in normalized name
  order supplies the route color. The existing vault column stores the
  setting, and clearing it restores the default when no other category
  supplies a color.
- Closing the activity drawer with its close button, Escape, or a map
  click discards unsaved editor state. The drawer stays open during
  active requests that could save changes.
- **Validation:** All 116 non-browser tests passed with synthetic data,
  including category color persistence, precedence, and reset. The
  in-app preview verified selecting a bright swatch and closing the
  bulk editor with the close button and by clicking the map.

### Session — 2026-12-19 / Zoom detail, local matching, and settings

- Routes fetch finer GPX geometry within a buffered area at close zoom
  and keep the previous layer visible while loading it. GPX segment
  boundaries remain separate. The latest visual preview demonstrates
  overview and detail levels using synthetic tracks.
- Optional Valhalla matching uses an explicitly configured Home Assistant
  loopback port and an owner action for the filtered library. The encrypted
  v4 schema stores derived paths. Routes and Heatmap can use those paths
  and preserve recorded geometry for rejected or unprocessed stretches.
  Original GPX exports remain byte-for-byte identical.
- The lock timeout and starting map framing save on change. The starting
  radius is adjustable, and Fit to screen disables the radius slider and
  frames the filtered layer. Drawer titles share the close button's row.
- The category picker now uses the requested 39 named colors. The brand
  icon fills its badge vertically, with just the badge border at its edge.
- **Validation:** 122 non-browser tests passed with synthetic fixtures,
  including zoom detail, real HTTP transport to a synthetic loopback
  matcher, preservation of GPX bytes, migration, and saved framing
  preferences. Ruff, mypy, and frontend checks passed. The in-app
  preview verified auto-save, the disabled fit slider, the simulated
  matching controls, and the full-height icon. A deployed Valhalla
  instance has not been tested. Local Playwright Chromium was blocked
  at startup by the sandbox.

### Session — 2026-12-19 / Heatmap detail and coverage

- Heatmap now fetches the same viewport detail as Routes at close zoom,
  including accepted road matches and recorded geometry for unmatched stretches.
- If the overview reaches its sampling cap, Heatmap uses the bounded Routes
  overview so the sampler cannot leave a partial track or skip later activities.
  The heatmap still counts each activity once per rendered pixel.
- Viewport filtering retains adjacent track points when their connecting
  line crosses the visible area. Separate GPX segments remain separate.
- **Validation:** 123 non-browser tests passed with synthetic fixtures,
  including an exhausted heatmap budget, sparse viewport crossings, and
  accepted loopback road matches. Ruff, mypy, and frontend type checks
  passed. The in-app browser verified switching to Heatmap at close zoom
  and returning to the sampled overview. Standalone Playwright Chromium
  could not launch in the local sandbox.

### Session — 2026-12-19 / Workspace styling and zoom coverage

- Adapted the supplied design references for the GPX import drawer, map
  filter choices, activity rows, details, and edit fields. The import drop
  zone and file picker share the existing immediate preview and validation.
  The library retains its nested year/month accordions.
- When the detailed map query exhausts its geometry budget, both map modes
  use a bounded overview for the affected activity. Matched and recorded
  stretches share the geometry budget.
- **Validation:** 124 non-browser tests passed with synthetic fixtures.
  Ruff, mypy, and frontend checks passed. The in-app Finnish preview
  verified category selection and reset, calendar groups, activity detail
  and editing, and a four-file drop with three previews initially visible
  and year badges.

### Session — 2026-12-19 / Shared route palette and picker

- Added the ordered 12-color palette and a shared Blue default in
  `frontend/route-colors.js`. The category picker uses a compact 6×2 grid,
  localized accessible labels, selected checkmark, keyboard navigation and
  visible focus. New categories preselect Blue; existing colors outside the
  palette remain valid. Missing route colors render Blue without rotation.
- Reused encrypted category metadata and associations with no schema migration
  or dependencies. Route strokes are 4 px with 6 px outlines, round joins/caps,
  and opacity 1/0.9. The actual map appearance selects the outline color;
  selection widens the outline while preserving the route color. Geometry is
  shared between strokes and hit testing.
- Added browser coverage for palette order, Blue selection, save/reopen,
  keyboard navigation, square two-row layout at phone/tablet/desktop widths,
  legacy/invalid colors, light/dark outlines and light OSM in a dark host.
- **Validation:** `pytest --ignore=tests/test_panel_browser.py -q`: 124 passed.
  `pytest tests/test_panel_browser.py -q`: 58 passed on the combined workspace,
  including concurrent camera and monthly-summary changes. `ruff check .`,
  `ruff format --check .`, `mypy`, `npm run check`, `npm run build`, and
  `git diff --check` passed. Used the existing development tools in `/tmp`;
  no dependency changes. Browser and backend tests required execution outside
  the sandbox because Chromium startup and localhost server binding were
  denied inside it. The initial browser run also exposed the obsolete
  selected-color assertion, which now checks retained color and wider outline.
- Real-device and Home Assistant Companion App verification remains pending.
  Next: verify the picker and map contrast in the deployed HA panel.

### Session — 2026-12-19 / Consistent window close controls

- All workspace windows now share the surface, border, shadow and divided
  header styling, including classifications and integration settings.
- Drawer and activity-detail close controls share a 28 px glyph, 44×44 px
  target, theme-aware hover/pressed feedback and visible keyboard focus.
- **Validation:** `pytest tests/test_panel_browser.py -k window_close_controls
  -q`: 4 passed (390/1440 px, light/dark), including keyboard dismissal and
  focus restoration. Chromium required execution outside the sandbox.
  TypeScript checking, `node --check` for panel.js, Ruff check/format for
  the browser tests and `git diff --check` passed using existing tools.
- No dependencies, storage, authorization or migration changes. Actual HA
  and Companion App rendering remains unverified. Next: check the updated
  windows in the deployed Finnish Home Assistant panel.

### Session — 2026-12-19 / Scrollable activity list and monthly totals

- Removed list paging controls. The panel follows the existing bounded API
  cursors and publishes the complete filtered list with monthly activity count,
  distance, and localized day/hour/minute totals. Unknown measurements stay
  unknown; partial totals include measurement coverage. Undated rows share a
  corresponding summary. No new dependencies or storage migrations.
- Validation: 13 targeted Playwright cases passed for monthly totals in EN/FI
  at 320, 768, and 1440 px, missing durations, calendar groups, filtering,
  deletion, map/list consistency, and late responses after locking. Chromium
  required execution outside the sandbox. Strict frontend TypeScript checking,
  JavaScript syntax checks, Ruff and diff whitespace checks passed.
- Real-device/Companion App behavior and very large library performance remain
  unverified. Next: smoke-test scrolling and monthly summaries in deployed HA.

### Session — 2026-12-20 / Home Assistant panel load repair

- Commit `56193ad` added a shared route palette as a JavaScript module.
  Home Assistant served the entry module and activity map, but had no
  static route for the palette. Register the palette alongside the two
  existing modules and check its JavaScript response through Home
  Assistant's HTTP server after UI setup.
- The repair branch preserves `main`'s existing monthly totals fix and the
  shared close controls.
- The repair requires no data migration or new dependencies. After updating
  the installed integration, restart Home Assistant to register the new
  static route, then verify the sidebar panel on the reported installation.


### Session — 2026-12-20 / Zoom-dependent geometry and local road alignment

- Replaced fixed-stride overview sampling and close-zoom fallback geometry
  with viewport clipping and bounded, shape-preserving simplification.
  Routes and Heatmap share the geometry and use accepted road matches
  whenever enabled. The browser requests finer bends as it zooms in.
- Kept the projection origin stable when Home Assistant has no home
  coordinates. Display simplification runs separately from road matching.
  Original GPX and metrics remain independent of the derived geometry.
- Added regression coverage for zoom tolerance, recording gaps, viewport
  crossings, point limits, and road-match geometry in both map modes.
  The README documents checking loopback reachability and verifying a
  synthetic match. No new dependencies or vault migration.
- **Validation:** `pytest -q --tb=short` passed all 182 checks, including
  Chromium browser cases and synthetic loopback road matching. Ruff lint and
  formatting, mypy, strict frontend TypeScript, JavaScript syntax, and
  `git diff --check` passed. Chromium and the Home Assistant test servers
  ran outside the macOS sandbox.
- Deployed HA and a real Valhalla instance remain unverified. Next, run
  a synthetic match against the deployed local service with road data for
  the test region, then zoom and toggle between map modes.

### Session — 2026-12-20 / Faster track rendering during navigation

- Reviewed the supplied screen recording locally. The map zoomed while the
  previous coarse route geometry remained visible until finer detail arrived.
- Reject out-of-band edges before the longitude math and avoid temporary
  arrays for each edge. On the local Mac, a 600,000-point synthetic clipping
  benchmark (100 paths of 6,000 points, median of seven runs) went from
  114 ms to 21 ms for a narrow view and from 238 ms to 101 ms for a wide
  view with identical retained point counts. These timings cover clipping.
- Keep the buffered geometry through short pans at the same detail level.
  Reuse Canvas route paths at the current scale and avoid resizing the
  drawing buffer on every frame. Refresh just the map when detail arrives
  and no drawer is open. The vault still clears the displayed geometry
  and camera state on lock. No dependencies or migration.
- **Validation:** `pytest -q --tb=short` passed all 183 tests on the isolated rendering branch, including
  a browser check that a small pan reuses the buffer and a larger one
  requests new detail. Ruff, mypy, strict frontend TypeScript, JavaScript
  syntax and `git diff --check` passed.
- Next: repeat the recorded zoom sequence on the same Home Assistant
  instance to measure the full time until fine detail appears.

### Session — 2026-12-20 / Map detail preference

- Added localised Fast, Balanced and High choices under Integration
  settings. The owner preference saves with the existing vault options
  and applies to Routes and Heatmap without reframing the map. Existing
  vaults use Balanced unless the owner chooses a different level.
- Balanced keeps the existing tolerance and 60,000-vertex layer budget.
  Fast uses four times the tolerance and a 20,000-vertex layer budget.
  High halves the tolerance and retains the 60,000-vertex budget. All
  levels preserve the existing input and per-activity limits. No new
  dependencies or vault migration.
- **Validation:** `pytest -q --tb=short` passed the combined workspace tests, including
  browser preference changes without reframing, vault reload and lock
  behavior, and geometry checks for Fast and High. Ruff, mypy, strict
  frontend TypeScript, JavaScript syntax, and the diff check passed.
- Synthetic profiling showed why detail alone may not resolve the delay.
  For a 600,000-point input, regional detail returned about 46,000
  vertices and took 1.31 s in the geometry query. The same fixture returned
  about 240 vertices at close zoom but still took about 245 ms to read
  and clip it. The benchmark used in-memory SQLite and excluded the network,
  debounce and Home Assistant. Fast reduced the regional layer to about
  18,000 vertices and the geometry query to 1.13 s. Next: test Fast on the
  deployed map before adding a coarser level or precomputing geometry.

### Session — 2026-12-20 / Compact activity list, name search and bulk selection

- Reduced accordion and activity row spacing while keeping a 44 px
  minimum for accordion headings on touch screens. Added name search
  above the calendar with flat results and a localized empty state.
- Rows can be selected in the calendar and search results. The bulk
  editor reviews those selections and uses the existing category,
  equipment, and tag actions. No dependencies or schema changes.
- **Validation:** All 63 Chromium cases passed in
  `pytest tests/test_panel_browser.py -q --tb=short`, including mixed
  calendar and search selection on phone and desktop and saving gear
  to both selected activities. Strict frontend TypeScript, JavaScript
  syntax, Ruff check/format, and `git diff --check` passed.
- Next: verify list spacing and touch selection in deployed Home Assistant.

### Session — 2026-12-20 / Select all activity search results

- Added a checkbox to select or clear all activities matching the current
  name search. Selections outside the results stay selected. The checkbox
  shows a mixed state for partial selection and explains the existing
  50-activity limit when the combined selection would exceed it.
- Six targeted Chromium tests passed, including bulk gear assignment and
  the limit. TypeScript, JavaScript syntax, Ruff, and the diff check passed.
  Refreshed the standalone synthetic preview and verified the select-all
  workflow and bulk save with Chromium offline.

### Session — 2026-12-20 / Bulk badges and counted trash button

- Removed the duplicate activity picker. Show categories, equipment, and tags
  at once as badges, and apply changes across chosen collections atomically.
- Use the activity list selection for a trash icon with a count. Keep the
  permanent-delete confirmation and server revision checks. No schema change
  or new dependencies.
- The direct SQLCipher check passed for multi-collection saves, rollback,
  revision increments and request parsing. Mypy, strict frontend TypeScript,
  JavaScript syntax, Ruff and the diff check passed. Automatic approval review
  could not launch the browser and Home Assistant regression tests because the
  workspace was out of credits. Run these tests before pushing.

### Session — 2026-12-20 / Category icons and refreshed preview

- Added the default route icon and 13 selectable activity icons to the
  category editor. Activity rows, category filter badges, and bulk category
  badges reuse the icons. Reused the encrypted category icon field without
  a schema migration or new dependencies.
- Nine storage tests and 15 targeted Chromium and Home Assistant regression
  cases passed, including icon selection, persistence, fallback, and the
  bulk edit and counted trash workflows. Mypy, Ruff, strict frontend
  TypeScript, JavaScript syntax, and the diff check passed.
- Refreshed the standalone synthetic preview at the existing output path.
  Verified offline that an icon selected in the editor appears in the
  filter, can be assigned across search results, and shows on those rows.

### Session — 2026-12-20 / Live activity filter badges

- The activity filter panel has separate rating, favorites, category,
  equipment and tag badge groups. Each choice takes effect immediately and
  the panel stays open. Use the existing name search below the panel and
  the map toolbar for date filtering. No backend or schema changes.
- All 66 Chromium browser tests passed. The updated offline preview verified
  immediate equipment filtering and clearing. Strict frontend TypeScript,
  JavaScript syntax, Ruff and the diff check passed.

### Session — 2026-12-20 / Expanding activity drawer and rating badges

- The list drawer starts at up to 658 px and slides to up to 1,974 px
  within the available panel width. The expanded desktop view gives one
  third to the list and two thirds to details. Narrow layouts use one pane
  at a time, and reduced-motion preferences disable the animation.
- Activity cards show the display name and metrics. The original filename
  remains in activity details. Clearing the selected rating badge shows all
  ratings, so the redundant all-ratings badge is gone.
- Ten targeted Chromium tests passed. The refreshed standalone preview
  verified the actual width transition, pane proportions, compact rows, and
  rating toggle. TypeScript, JavaScript syntax, Ruff and the diff check passed.

### Session — 2026-12-20 / Collapsible activity filters

- Moved the activity filter badges into a native accordion. Collapsing it
  preserves active filters, and Clear filters sits at the bottom.
- Six targeted Chromium tests passed, including keyboard collapse with an
  active selection and clearing filters. Verified the same workflow in the
  refreshed offline preview. Frontend TypeScript, JavaScript syntax, Ruff
  and the diff check passed.

### Session — 2026-12-20 / Compact activity details and badge editing

- Clicking an open activity row closes its details on split layouts. The
  expanded drawer now caps at 1,316 px, keeping the one-third list and
  two-thirds details split and the existing reduced-motion behavior.
- Edit a rating or assign categories, equipment, and tags with badges.
  Keep label search for large collections. The borderless activity filter
  accordion now sits below the name search with space before the list.
- Replace the bulk operation dropdown with Add, Replace, and Remove radio
  badges on one row. Keep confirmation for Replace and Remove.
- The full browser suite passed all 67 cases after the drawer and editor
  changes. Nine relevant cases passed across the final targeted run and
  rerun. The refreshed offline preview verified filter spacing, the drawer
  toggle, saved activity badges, and the bulk radio row. Frontend type checks,
  JavaScript syntax, Ruff and the diff check passed.

### Session — 2026-12-20 / Unified activity results layout

- Use a flat result list for name search, activity filters, or both. The
  calendar returns when neither is active. Select all applies to the
  displayed results and keeps the existing selection limit.
- Seven targeted Chromium tests passed. Verified filter-only results,
  selection, and the calendar reset in the refreshed offline preview.
  Frontend TypeScript, JavaScript syntax, Ruff and the diff check passed.

### Session — 2026-12-20 / Activity detail badges and header spacing

- Activity details display categories, equipment and tags as read-only
  badges. The list filters and editor place classifications before rating.
  The map toolbar places Date after Rating. Removed the editor's label
  counters and the equipment search field.
- Keep the activity drawer header pinned with its full padding when list
  scrolling or details focus moves the drawer's scroll position.
- All 67 browser tests passed for the badge and ordering changes. Ten
  targeted tests passed after the header fix, including selection from a
  scrolled list. The refreshed offline preview verified both changes.
  Frontend TypeScript, JavaScript syntax, Ruff and the diff check passed.

### Session — 2026-12-20 / Icons on activity category badges

- Activity details show each linked category's own icon or the default
  route symbol. The private activity response supplies the per-category
  icons from existing vault data. No schema change or dependencies.
- Four targeted Chromium and Home Assistant tests passed, including custom
  and default badges and icon persistence. Verified the details badge in
  the refreshed offline preview. Mypy, Ruff, frontend TypeScript,
  JavaScript syntax, and the diff check passed.

### Session — 2026-12-20 / Detached map filter panels

- Center map filter panels below the toolbar with a 12 px gap. Show the
  active filter name, clear and close actions, and a note that choices
  apply immediately. Close returns focus to the filter button and keeps
  the selected filters. On short screens the panel scrolls within the map.
- Nine Chromium browser tests passed, including spacing at phone and
  desktop widths, focus restoration, and continued filtering. Verified the
  Finnish gear dropdown in the refreshed offline preview. Frontend
  TypeScript, JavaScript syntax, Ruff and the diff check passed.

### Session — 2026-12-20 / Map filter counters

- Map toolbar bubbles count selected categories, equipment, and tags.
  Date and Rating each show one when their range is set. Zero counts are
  hidden; closed dropdowns retain their counts while filters are active.
- Five targeted Chromium tests passed. The refreshed offline preview
  verified circular gear counts and their alignment on phone and desktop.
  Frontend TypeScript, JavaScript syntax, Ruff and the diff check passed.

### Session — 2026-12-20 / Clear all map filters and space the counters

- Replaced per-filter trash buttons with a single toolbar broom. It appears
  only with active filters and clears all map filter choices in one action.
- Increased the toolbar gaps so corner counters clear neighboring controls
  on desktop and in wrapped layouts. Six targeted Chromium tests passed,
  and the refreshed offline preview verified both changes.

### Session — 2026-12-20 / Consistent rating stars and detail heading spacing

- Added top padding above the open activity heading and included that space
  when focusing the heading in the scrollable drawer.
- Activity details, the editor, and map and list filters share a five-star
  display. Details show the rating without a numeric fraction. Rating filters
  retain their minimum or range semantics, and controls have localized
  accessible labels. No storage or dependency changes.
- All 190 tests passed in the isolated branch from current `main`, including
  browser and Home Assistant cases. Ruff, mypy, strict frontend TypeScript,
  JavaScript syntax, and the diff check passed. The refreshed offline preview
  verified the padded heading and star display.

### Session — 2026-12-20 / Road-match coverage, saved status and Valhalla setup

- Prevent dense road shapes from using the entire geometry input budget ahead
  of other activities. Preserve recorded routes when a match is rejected or
  when full geometry does not fit the activity's share of the budget.
- Save rejected attempts by travel profile in the encrypted v5 vault. Show
  saved matches, rejected attempts, and unchecked activities after reload.
  Match only new tracks by default and offer an explicit retry. Import does
  not start matching. Browser reload can interrupt a batch between requests,
  but completed outcomes remain available.
- Added Finland, Sweden, Norway and Estonia to the downloadable app and its
  Home Assistant configuration. Existing Finland data stay in place. The
  wrapper reuses a complete graph, builds a new one for new coverage, and
  checks that country extracts come from the same snapshot before merging.
  The Osmium tool dependency lives in the optional Valhalla container.
- Added a README entry and a linked Valhalla installation guide with upgrade,
  coverage, verification and troubleshooting instructions. Supervisor app
  installation still requires copying the local app folder the first time.
- **Validation:** `pytest -q --tb=short` passed the combined workspace tests, including
  encrypted migration, loopback match rejection and reload, a constrained
  geometry budget, country selection, and retrying only unmatched tracks.
  Ruff, mypy, strict frontend TypeScript, JavaScript and shell syntax, and
  the diff check passed. The Valhalla container itself was not built here.
- Next: verify a multi-country build and an unmatched track on the
  maintainer's deployed Home Assistant OS. Local tests use synthetic
  Valhalla responses.

### Session — 2026-12-21 / Adaptive GPX top speed

- Activity details calculate horizontal speed from recorded positions and times.
  The analysis splits on invalid timestamps and recording gaps, rejects locally
  unsupported speed spikes and short location jumps, and reports the fastest
  sustained short window. Optional GPX quality fields adjust the spike threshold.
- Existing activities use their encrypted original GPX on demand. No database
  migration or reimport is needed. The map speed filter retains its per-leg
  behavior.
- All 211 tests passed, including synthetic GPS spikes, high-speed travel,
  short sprints, recording gaps, and mixed speeds. Ruff, mypy, frontend
  TypeScript checks, and the frontend build passed.

### Session — 2026-12-21 / Speed filter increments and route color

- Both Speed slider handles move in 5 km/h increments. The slider rounds
  the fastest available interval up to include it at the top of the range.
- Tracks mode draws matching segments in red while a speed range is active.
  Clearing the speed range restores the category colors. The heatmap keeps
  its density palette.
- Chromium checks at phone and desktop widths verified both slider handles,
  the rounded limit, the red track strokes and the colors after clearing.

### Session — 2026-12-21 / Encrypted map pipeline

- Vault v6 adds bounds, overview geometry, and versioned speed caches while
  retaining original files, normalized samples, and metadata. Exact duplicates
  skip XML parsing. The buffered recorded-track query uses an in-memory
  R*Tree when SQLCipher supports it and indexed encrypted bounds otherwise.
- On macOS ARM64, Python 3.14.2 and SQLCipher 4.20, a 400,000-point synthetic
  vault went from about 456 ms to 3 ms for a repeated overview and from
  288 ms to 25 ms for a buffered viewport. The first legacy overview still
  took about 453 ms, while import preprocessing reduced the first overview
  of new tracks to 5 ms. Median import took 60 ms/file versus 52 ms/file.
- On an 800,000-point synthetic vault, a first legacy overview took 863 ms
  and repeats took 6 ms. Speed bounds went from 538 ms cold to under 1 ms
  warm with the same scan cap. The measurements cover the backend only.
- Reproduce with `uv run --locked --group spike python -m
  experiments.map_pipeline_benchmark --tracks 50 --points 8000 --repeats 4`.
  Add `--fallback --legacy-overview` to exercise the other SQLCipher query
  path and a vault without prebuilt overviews.
- All 217 tests passed in the isolated checkout from current main, including
  SQLCipher migrations, both spatial query paths, cache invalidation and
  Chromium coverage. Fourteen targeted tests also passed in the primary
  workspace. Ruff, mypy, frontend checks and the diff check passed.

### Session — 2026-12-21 / Corroborated speed cards and slider ceiling

- Detect isolated speed spikes at recording boundaries and require a rolling
  peak to be supported by multiple consistent timed intervals. Adjust the
  window to each recording's cadence so sparse, valid high-speed data remains
  eligible. Fragments left by spike removal cannot set the fallback peak.
- The slider uses the same filtered peak calculation on normalized points.
  Both speed caches refresh through the algorithm version. Existing source
  data and the 5 km/h slider increments carry forward.
- A 400,000-point synthetic benchmark measured 1.8 s for the first filtered
  speed bounds scan and under 1 ms for repeated bounds. The ordinary cached
  map overview remained about 3 ms.
- All 221 tests passed in the isolated checkout. Eighteen targeted cases
  passed in the primary workspace. Ruff, mypy and frontend checks passed.

### Session — 2026-12-21 / GPS noise around short peaks

- Corroboration now checks for repeated relative speed reversals in the wider
  neighborhood of a candidate peak. A few similar intervals inside a noisy
  recording patch cannot set either the activity peak or slider ceiling.
- Bumped the speed algorithm version and added a synthetic regression with a
  stable high-speed window inside an erratic recording patch.

### Session — 2026-12-21 / Valhalla matching throughput

- Thin dense Valhalla requests using distance anchors and a small bend tolerance.
  The earlier switch to sending every distinct point increased the work in each
  request. Recorded GPX, speed analysis, and saved matches are retained.
- A synthetic 600-point track with a sharp turn sent 47 samples instead of 601
  across two overlapping requests. Preparation averaged about 0.4 ms on the
  development Mac. The loopback test verified the turn, overlap and recorded
  fallback after rejection. Deployed Valhalla timing remains unverified.
- All 224 tests passed, including the loopback and browser suites. Ruff,
  mypy, and the diff check passed.

### Session — 2026-12-21 / Top-speed card reveal

- Center the pig over the full top-speed grid cell and flip the cell to
  show the regular card. Keep the grid size and respect reduced motion.
- The Chromium reveal test passed. The offline preview verified both
  animation stages and the display-limit control at 390 and 1440 pixels.

### Session — 2026-12-21 / Settings and activity summaries

- Flip high-speed cards in both directions. The active face remains a keyboard
  control, and reduced-motion mode switches faces immediately.
- Save integration settings when a change is committed. Serialize vault writes
  and keep the latest queued value per setting. Save the Valhalla profile even
  before a match is requested. Place the heatmap endpoint controls on one row.
- Show yearly distance in the same lighter style as the monthly totals. Include
  all months in the year, mark partial distance coverage, and omit the extra
  label if the year contains no measured distance.
- The offline preview verified these interactions at 390 and 1440 pixels.

### Session — 2026-12-21 / Activity launcher and calendar styling

- Show a localized full-library count in the activity launcher at the same
  height as its neighboring controls. The map query derives the count in the
  existing date-range aggregate so map filters and render limits do not change it.
- Style years as rounded header panels and separate months with dividers.
  Right-aligned accordion chevrons retain their open and closed directions.
  Keep the existing year and month totals and the activity row arrows.
- Verified the launcher height, accordion behavior, totals, and filtered map
  counts in browser and vault tests. Checked the offline preview at 390 and
  1440 pixels.

### Session — 2026-12-21 / Date controls, year tags and settings layout

- The Date slider uses occupied effective months only. An authenticated
  metadata query applies the other activity filters without the date interval
  or the map geometry cap. The two endpoints also accept typed month/year values.
- Remove Automatic tags from Classifications. The GPX import year-tag option
  and the existing API remain available.
- Put the six settings groups in native accordions, with just inactivity
  locking open by default. Keep automatic saving and the local access warning.
- Checked the updated offline preview at 390 and 1440 pixels.
- All 226 tests passed. Frontend type checks, the build, mypy, Ruff, and the
  diff check passed.

### Session — 2026-12-21 / Grouped map settings

- Put Starting map view, Heatmap colors, and Selected track inside one collapsed
  Map settings accordion with a map icon. Each section keeps its own heading and
  saves its controls automatically.
- Nine targeted Chromium tests passed. Verified the preview at 390 and 1440
  pixels, including the shared accordion, map icon, and heatmap autosave.

### Session — 2026-12-21 / Numeric date inputs

- Split each Date filter endpoint into a month and year field. Reject letters
  and symbols during typing and paste. Apply the pair on Enter or when focus
  leaves it, using the same months as the slider.
- Six targeted Chromium tests passed. Verified the offline preview at 390 and
  1440 pixels.

### Session — 2026-12-21 / Date input fit

- Reserve room for every month and year digit after accounting for input padding.
  Allow the endpoint pairs to wrap on narrow screens while retaining field height.
- Five targeted Chromium tests passed, including measured text fit at 320 and
  1440 pixels. Verified the offline preview at 390 and 1440 pixels.

### Session — 2026-12-21 / Lock screen layout

- Center the locked vault card on a sage-toned background and style its icon,
  connection control, passphrase field, and unlock action. Keep the local HTTP
  consent checks and Home Assistant navigation available.
- The offline preview starts locked so the layout is visible on open. Its
  fixture shows the connection switch and accepts a synthetic passphrase.
- Seven targeted Chromium tests passed, including light and dark vault layout
  and local HTTP consent. Verified the preview at 390 and 1440 pixels.

### Session — 2026-12-21 / Activity and map presentation

- Show the effective activity date above classifications in day.month.year
  format. Put the original filename last and keep the recorded date in the
  date-override editor.
- Match the activity filter to the calendar accordion styling. In Integration
  settings, remove the extra card border and allow one open section at a time.
- Show the intermediate-step count alongside the actual overlap range in the
  heatmap legend. Use a pointer cursor on clickable controls and track strokes.
  Route hover uses the existing stroke hit test with bounds and frame throttling.
- Sixteen targeted Chromium tests passed.
- Verified the filter chevron points down when closed and up when open
  in Chromium and in the offline preview at phone and desktop widths.
