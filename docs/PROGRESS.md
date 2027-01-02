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

### Session — 2026-12-29 / Route planning direction

- Documented the agreed route-planning vision and requirements in
  [ROUTE_PLANNING.md](ROUTE_PLANNING.md), including a local vector map,
  drag-to-insert waypoints, surface preferences, independent gate and passive
  history toggles, encrypted planned-route storage and GPX export.
- Linked the post-MVP roadmap/specification and recorded the product
  direction separately from candidate technology choices. Finland's 20 GB
  storage allowance is accepted for planning, not yet benchmarked.
- No implementation, dependencies, migrations or runtime changes in this
  documentation-only task. Existing feature work is unchanged.
- **Next:** RP01: prototype a small Finnish public OSM vector dataset with
  surface/track/barrier attributes and probe local Valhalla routing, then
  measure local map delivery, resource usage and desktop/mobile behavior.

### Session — 2026-12-29 / Map backup planning

- Added the requirement to exclude reproducible public map and routing assets
  from full HA OS backups while retaining the encrypted vault and recovery
  settings. The documented Supervisor `backup_exclude` mechanism is the
  preferred candidate; existing country directories require migration.
- Added real archive inspection and fresh restore/rebuild to the RP02 gate.
  No runtime changes or HA OS backup tests in this documentation-only task.

### Session — 2026-12-29 / Planner entry point

- Specified Route planner as the third map ribbon option after Routes and
  Heatmap. Routes stays the default; both route buttons initially share the
  current Routes icon. A replacement icon for Routes is deferred.
- Updated the route planning plan, RP03 acceptance gate and UI guidelines.
  Documentation only; no frontend changes.

### Session — 2026-12-29 / RP01 local vector map spike (partial)

- Added an isolated, development-only prototype under
  [experiments/route_planning](../experiments/route_planning/README.md).
  The candidate Planetiler schema preserves public OSM surface, road type,
  track grade, access and barrier attributes. MapLibre styling separates
  surface color from road-purpose patterns, with light/dark styles, gate
  visibility and public attribute inspection.
- Added a loopback-only, fixed-asset PMTiles range server, synthetic OSM
  network, Valhalla route/trace-attribute comparison probe and live browser
  smoke check. No real user data, vault integration, runtime dependency,
  migration or production UI changes. Generated public artifacts stay out
  of Git and the private vault.
- Executed five Node tests (range parsing, actual handler byte streaming,
  local URL guard, styles and gate visibility), three Python unittest
  probe-contract tests, Ruff, JavaScript syntax, YAML attribute and
  synthetic XML consistency checks, and git diff --check; all passed.
  The handler tests do not bind a socket; probe tests do not run Valhalla.
- **Blocked:** the macOS ARM64 tool environment has Node 26.15.1/Python
  3.9.6, no Java runtime, Docker or Osmium, no installed MapLibre/PMTiles
  packages, and no permitted loopback bind/connect. Geofabrik download
  failed DNS resolution and the real Valhalla probe returned PermissionError.
  No public PBF or PMTiles archive could be built, no live browser test or
  resource benchmark was executed, and no HA OS compatibility was verified.
- **Next:** run the documented synthetic and small Finnish public-data
  builds in an Internet/loopback-enabled environment with the required
  tools; execute browser and Valhalla checks, measure resource usage,
  inspect source-tag preservation and record findings before choosing
  the production pipeline. RP01 exit gate remains open; do not start RP02
  based on these limited tests.

### Session — 2026-12-29 / RP01 Docker development environment

- Maintainer installed Docker Desktop on the ARM64 Mac and confirmed a
  downloaded ARM64 Alpine container prints aarch64, a loopback Nginx
  server renders correctly, Geofabrik HEAD redirects to 200 OK
  (782,241,041-byte Finland PBF), and npm resolves MapLibre/PMTiles.
- The restricted coding environment can now locate Docker CLI 29.10.2,
  but socket access still returns permission denied; DNS and loopback
  bind also remain denied. Host tests do not establish sandbox access.
- Added the small Terminal-run synthetic build script and quick-start
  instructions under experiments/route_planning. Bash syntax and diff
  check passed; the script has not run yet. No runtime changes.
- Next: maintainer executes the synthetic build and opens the local map;
  review output before real Finnish data and Valhalla tests.

### Session — 2026-12-29 / RP01 synthetic map success

- Maintainer ran the synthetic script on Docker Desktop (ARM64). Osmium
  1.15.0 generated a 633-byte PBF. Planetiler 0.12.0-SNAPSHOT (image
  sha256:b372fa22c37edbe49b34ed7dd01f864ed7d384d9a77f1e2004a361ae81dd74d9)
  built a 26,594-byte PMTiles archive, 57 addressed tiles, z8–16;
  reported 0.5 s build and 1.294 s Docker wall time. A nonfatal offline
  hostname logging error did not prevent successful output.
- Host npm install generated the isolated package lock and the five Node
  tests passed. Maintainer supplied a browser screenshot showing road
  surface/purpose distinctions and three barriers. Decoded the actual
  PMTiles at z16 locally and confirmed all seven road attribute sets
  and three barrier sets, including missing surface, access restrictions,
  grades 1/2/4 and locked status. Both styles validated with zero errors
  against installed MapLibre style spec.
- Added real Finnish sample launcher using the exact Planetiler image
  and existing npm lock. Its Bash syntax and diff check passed; real build
  and actual routing tests remain open. No production changes.

### Session — 2026-12-29 / RP01 real Finnish vector map

- Maintainer generated and opened a real Nuuksio map on ARM64 Docker
  Desktop: full Finland source 782,241,041 bytes, regional PBF 864,670
  bytes, PMTiles 1,365,290 bytes with 1,419 addressed tiles. Planetiler
  build 0.9 s, Docker wall 1.425 s. Browser screenshot status: 323 ms
  initial map readiness, 2,245 road and 44 barrier features in view.
- Decoded z16 MVT: 4,268 road and 49 barrier tile-feature occurrences,
  2,367/45 distinct MVT IDs. Surface, grade1–5, smoothness, access,
  one-way, barrier types, opening hours and locked status present.
  Not source-object or unique-road counts. Node tests all passed.
- Complete-way extract expanded inferred bounds; add explicit
  bounds to subsequent builds. Syntax check only for that change.
- Added disposable local Valhalla build/probe launcher, matching the
  current app image digest; syntax-checked, not deployed/executed.
  Next: run synthetic and real routing experiments, browser network
  and mobile checks, resource measurements. RP01 remains open.

### Session — 2026-12-29 / RP01 browser interaction and Valhalla startup

- Maintainer confirmed gates toggle, dark map toggle, zoom/pan and
  individual road/barrier inspection on the real Nuuksio preview.
  Mobile/automated browser and network checks remain open.
- The synthetic Valhalla graph built successfully on the pinned Docker
  image (two tiles, 10,240-byte tar archive). The container exited with
  `Not serving tiles. Exiting.` because the experiment passed
  `serve_tiles=False`; no route or trace request was executed.
- Corrected the experiment launcher and manual instructions to use
  `serve_tiles=True`. The existing production graph-build flow is
  unchanged. Live service startup and routing await the maintainer's rerun.

### Session — 2026-12-29 / RP01 synthetic routing success

- Maintainer reran the corrected launcher on ARM64 Docker Desktop.
  Valhalla 3.9.3-266e7d5da built the two-tile graph in about 2 s,
  started the service, returned HTTP 200 on /status and successfully
  answered all three motorcycle route and edge-walk trace probes.
- Baseline and avoid-unpaved both returned 2.967 km, 329.768 s and
  three paved_smooth road edges. Adventure returned 1.656 km,
  259.217 s and two gravel road edges. Individual route requests
  took 19, 2 and 1 ms respectively. These are one synthetic case,
  not representative production latency or distance-weighted surfaces.
- Retained test directory used 137 MiB (du), mainly the bundled
  time zone/admin databases, not routing graph tiles. Missing live
  traffic data did not prevent successful routing. No HA OS test.
- Next: repeat the probe on the existing public Nuuksio PBF, then
  check restricted/unknown road cases and remaining RP01 browser,
  network and resource gates. Strict gravel-only is not established.

### Session — 2026-12-29 / RP01 real routing diagnostic

- Maintainer built/started the real Nuuksio graph successfully (five
  graph tiles, 788,480-byte tar, about 2 s tile build, 140 MiB retained
  directory). /status returned HTTP 200; all three /route calls returned
  HTTP 400. The original probe discarded the error response details.
- Checked the local z16 PMTiles geometry: both requested test points
  lie on mapped asphalt roads (Nuuksiontie tertiary and Nupurintie
  secondary), but connectivity inside the extract remains unverified.
- Recorded that the container's printed hash equals SHA-256 of the
  input path string (`/custom_files/sample.osm.pbf`), not the file bytes.
  Independently verified distinct synthetic and Nuuksio content hashes
  and that the copied Nuuksio PBF matches the source. Fresh disposable
  directories and graph sizes differ; no production update or cache
  behavior was tested. Do not rely on that printed hash as a content ID.
- Improved the public-only probe to report bounded engine error code
  and message; the launcher now emits post-request logs when a probe
  fails and retains its failure exit status. Next: retry with identical
  points to identify the actual reason before changing routing settings.
- Validation: five Python unittest probe tests passed; Bash syntax and
  git diff --check passed. Live retry remains pending.

### Session — 2026-12-29 / RP01 real routing no-path result

- Maintainer reran the probe with the improved diagnostics: all three
  profiles returned Valhalla 442 (No path could be found for input),
  with reverse search exhausted. Service and graph loading succeeded.
  The failure is reproducible for Nuuksiontie to Nupurintie; an extract
  boundary disconnect is plausible but not yet established.
- Decoded Nuuksiontie geometry in the actual regional PMTiles and chose
  a second point on the same road (60.303738,24.550413), inside the crop.
  Updated the experiment instructions. Next: isolate a short local route
  using the same PBF before widening the graph sample. No production or
  executable changes in this session.

### Session — 2026-12-29 / RP01 real short-route success

- Maintainer successfully routed between the two Nuuksiontie points
  on the same small public PBF, using all three profiles and edge-walk
  traces. Each returned 0.542 km, 59.348 s and five paved_smooth road
  edges. Route latency was 17/1/1 ms, and the graph directory 140 MiB.
- Real-road routing and trace attributes now demonstrated for one
  short asphalt road. This does not resolve the original cross-network
  442 error or validate real-data gravel preference.
- Documented a wider regional PBF extract (24.35,60.15,24.85,60.45)
  from the existing Finland file, followed by the same original probe.
  No changes to the existing map, engine settings, or production code.
  Wider extract and routing remain pending execution on the host.

### Session — 2026-12-29 / RP01 wider regional routing success

- Maintainer generated the wider public extract (23,491,635 bytes) and
  built the eight-tile Valhalla graph (42,506,240-byte tar, about 3 s
  tile build, 241 MiB retained directory). All three profiles returned
  the original Nuuksiontie–Nupurintie route: 14.635 km, 1,468.641 s,
  143 paved_smooth road edges; route latency 24/3/3 ms. This confirms
  that enlarging the extract resolves the earlier 442 for these points.
- Builder warned of 172 restrictions exceeding max vias. Their exact
  impact is unverified; investigate before treating access/turn
  restriction handling as validated. No production changes.
- Decoded the small local PMTiles to select public test coordinates
  on paved Heinästie/Brobackantie near the Hankalahdentie junction
  (60.257226,24.581150) and within mapped gravel Hankalahdentie
  (60.272199,24.562175). Test the mixed surface/gravel destination
  on the existing wider PBF. This is an engine probe, not a riding
  recommendation; access and actual surface remain unverified.

### Session — 2026-12-29 / RP01 real gravel destination and restriction probes

- Maintainer tested the paved-to-gravel Hankalahdentie case on the wider
  graph. All profiles returned 2.057 km, 463.125 s, one paved_smooth
  and six gravel road edges, with route latencies 27/2/1 ms. This
  demonstrates routing to a real gravel destination, not strict exclusion
  or a real-world preference contrast between alternative routes.
- Reviewed the official Valhalla route API documentation: exclude_unpaved
  permits unpaved portions at the start/end, and use_trails is a preference.
  The observed end-on-gravel case is consistent with documented behavior;
  the pinned binary's strict surface semantics are not validated.
- Extended the public-only probe to report matched OSM way IDs and use
  a 50 m search cutoff for the controlled on-road points. The launcher
  accepts multiple independent start/end pairs per graph and reports
  failure if any probe fails without skipping subsequent pairs. No
  production changes or access settings relaxed. Next: test reversal,
  locked gate, private way and prohibited path using the synthetic PBF.

### Session — 2026-12-29 / RP01 synthetic access and unknown surface evidence

- Maintainer ran all four synthetic cases with one graph, 50 m search
  cutoff. Reverse route: baseline/avoid-unpaved chose way 102 (2.967 km,
  paved); adventure chose way 101 (1.656 km, gravel). All profiles rejected
  the destination beyond the locked motor_vehicle=no gate (442) and the
  motor_vehicle=no path destination (171).
- All profiles accepted the private destination on way 105, length
  0.848 km, two service_road edges; source OSM access=private and no
  surface tag, but engine reported paved_smooth. The destination is at
  the gate, so this is not evidence that the gate itself was crossed.
  This is concrete evidence that default routing/normalized surfaces
  cannot enforce TrackAtlas strict access/known-surface rules alone.
- Updated route plan and decisions to require authoritative, versioned
  source tags and independent leg validation with no silent relaxation;
  constrained search remains an RP04 requirement. No engine switch or
  production changes.
- Expanded browser smoke script to phone/tablet touch and desktop mouse
  controls, with explicit network/range/error results. Live browser test
  pending on maintainer host; the restricted shell lacks Playwright.

### Session — 2026-12-29 / Planner mixed-mode and free drawing requirement

- Maintainer requires changing routing modes between existing waypoints and
  freely drawing geometry where engine routing is unavailable or unsuitable.
  Refined RP03 scope, per-leg editor semantics, manual-mode UI and ownership
  of exact coordinates; RP04 preserves manual geometry and provenance in
  encrypted storage, summaries and GPX export.
- Chose point-by-point drawing for the first implementation; continuous
  freehand gestures are optional. Manual geometry is explicit and unverified,
  never an automatic fallback for failed or forbidden routing. Updated
  acceptance gates and regression cases in the route planning document,
  roadmap, UI guidelines and decisions. Documentation only; RP01 remains
  in progress and no editor implementation was started.

### Session — 2026-12-29 / RP01 CSP-compatible browser smoke check

- Maintainer installed uv and Chromium and launched the browser smoke
  script; the first wait_for_function failed because the preview's
  script-src 'self' CSP prohibits unsafe-eval. This is a smoke-test
  mechanism failure, not evidence that the map itself failed to load.
- Replaced evaluated string polling with Playwright locator assertions;
  use Chromium layout metrics for overflow and numeric zoom validation.
  Kept CSP unchanged and added actual handler test assertions for its
  script restriction. No bypass or production changes.
- Five Node tests and five Python probe tests passed, including the CSP
  header assertions; browser script syntax checked. Attempted locally
  launching installed Chromium, but macOS sandbox denied Mach port
  registration. Live smoke test requires maintainer rerun.

### Session — 2026-12-29 / RP01 browser initial map extent diagnosis

- CSP-compatible browser smoke check reached map idle on the 390×844
  viewport in 338 ms, but zero road/barrier features were visible.
- Read actual original Nuuksio PMTiles header: inferred center
  60.1497246,24.6313800 (outside the requested regional crop). At z12
  its center tile 2328/1186 is absent. The intended crop center
  60.29,24.56 has a z12 tile (2327/1182) with 974 road features.
  The initial zoomed-in viewport therefore starts outside the data.
- The current run_finland.sh already supplies explicit bounds to
  Planetiler; the original archive predates that correction. Rebuild
  from the previously downloaded public Finland PBF, stop the old
  preview and rerun browser smoke checks against the new archive.
  Bash syntax and diff check passed; no new code changes, rebuilt
  header and browser outcome pending verification on the host.

### Session — 2026-12-29 / RP01 corrected map bounds and local blob diagnostic

- Maintainer rebuilt the regional archive; independently read its PMTiles
  header: exact intended bounds 24.50,60.25,24.62,60.33, center
  24.56,60.29 at z12, 1,269,910 bytes, 945 addressed tiles.
- Phone viewport rendered 620 roads and 8 barrier features in 359 ms.
  Touch gates/dark/zoom checks reached the network assertion successfully.
  Assertion misclassified a same-origin blob worker URL as external.
- Browser smoke now distinguishes same-origin HTTP requests and browser
  blobs from all other URLs, without changing CSP or the request guard.
  Added regression tests allowing only the preview origin and its blobs,
  rejecting foreign/opaque blobs, other ports and origin lookalikes.
  Seven Python and five Node tests passed; Ruff and formatting passed.
  Full three-viewport live rerun remains pending.

### Session — 2026-12-29 / RP01 live browser checks passed

- Maintainer ran the corrected live Chromium smoke check against the
  corrected Nuuksio archive. Phone 390×844: 453 ms, 620 roads, 8 barriers,
  7 HTTP 206 responses. Tablet 820×1180: 344 ms, 1,481 roads, 25 barriers,
  13 HTTP 206 responses. Desktop 1440×900: 343 ms, 1,526 roads, 29
  barriers, 13 HTTP 206 responses. All three passed touch/mouse toggles,
  dark map, zoom and horizontal overflow checks; each observed one local
  blob, zero external requests and zero page errors. Rendered feature
  counts are not unique road IDs. Emulation, not real-device/HA support.
- Added a public-only resource-check launcher for the existing wider
  regional PBF with the same pinned Planetiler/Valhalla images; records
  Docker VM capacity, sampled CPU/RAM, allocated working-directory size,
  output bytes and elapsed time. Samples are not exact peaks, container
  image/VM storage is excluded from work-directory readings. No production
  changes; run on host to measure before final RP01 review.

### Session — 2026-12-29 / RP01 regional feasibility completed

- Maintainer ran the wider-region resource check on ARM64 Docker Desktop
  (6 vCPUs, 8,319,963,136 bytes VM RAM). Input was 23,491,635 bytes.
  Planetiler 0.12.0-SNAPSHOT: 4 s stage time, 5 s monitored wall time,
  868.7 MiB maximum sampled memory, 570.47% maximum sampled CPU;
  52,700 KiB maximum sampled working-directory allocation including input.
  PMTiles output 30,343,161 bytes, 13,621 addressed tiles. Independently
  checked archive header: exact intended bounds and center [24.60,60.30].
- Valhalla 3.9.3-266e7d5da: 3 s tile build, 14 s monitored startup,
  303.3 MiB maximum sampled memory, 122.31% maximum sampled CPU,
  320,024 KiB maximum sampled directory allocation, final 246,712 KiB;
  graph archive 42,506,240 bytes, 8 graph tiles. After routing: 159.8 MiB
  RAM, 0.06% sampled CPU. All three profiles returned the same 14.635 km
  route with 143 paved_smooth edges; 25/3/3 ms route latency. The previous
  warnings about complex turn restrictions and absent traffic persist.
- Sampling is not an exact peak measurement, includes input and retained
  work files, excludes image/VM storage. This is not a country-scale build,
  final basemap schema or HA OS benchmark; retain the 20 GB planning budget.
- Preliminary license review: installed npm candidate metadata for all
  packages lists permissive MIT/ISC/BSD or MIT OR Apache-2.0 licenses;
  upstream Planetiler Apache-2.0 and Valhalla MIT, OSM ODbL attribution and
  public data distribution obligations. Full bundled notice and container
  transitive review remains required before distribution; TrackAtlas
  PolyForm license unchanged.
- **RP01 complete (regional feasibility, not production release):** select
  MapLibre/Planetiler/PMTiles, existing Valhalla for ordinary routing,
  and extend existing app as initial shared public-data deployment target.
  No production implementation started. RP02 next: stable build artifacts,
  local authenticated tile delivery, same-source/versioned country maps,
  resource controls, public cache migration/exclusion, actual HA OS
  install/update/restore and existing history/heatmap regression tests.
  RP03/RP04 retain per-leg manual drawing, strict surface/access and raw
  source-tag validation requirements. No release/security guarantee from RP01.

### Session — 2026-12-29 / RP02 public cache foundation

- First RP02 slice implemented: app 1.2.0 adopts `/data/map_cache`,
  migrates all 15 existing supported country selections by directory
  rename, preserves options and unrelated data, and declares public
  cache backup exclusions. Startup stops on conflicts/invalid paths.
  The setup ZIP includes the migration helper; the existing slug,
  country options, and loopback routing endpoint remain unchanged.
- Local test results: 12 passed in `tests/test_map_cache.py` (all
  selections, inode/data preservation, repeated/partial migration,
  invalid paths, conflict, fresh cache, manifest and ZIP packaging).
  Targeted Ruff lint/format, mypy for helper and ZIP handler, Bash
  syntax, and tracked diff whitespace checks passed. Initial direct
  test import hit missing SQLCipher; app helper tests now execute
  independently of Core, matching the app's runtime. The HA integration
  lifecycle test could not bind a local test socket in the restricted
  development environment; its HTTP assertions are not verified here.
- No Docker build, existing graph startup, actual HA OS app upgrade,
  backup or restore verified in this slice. Follow VALHALLA_SETUP.md
  on a disposable HA OS instance before depending on exclusions.
  Previous backups may include the old directories until migration.
- Next: build and measure the Finland-wide PMTiles artifact, including
  production generator version selection and source provenance; keep
  all reproducible artifacts under the public cache. Then implement
  authenticated local tile delivery and MapLibre integration. RP02
  remains in progress.

### Session — 2026-12-29 / RP02.2 Finland build tooling

- Added `experiments/route_planning/run_country_map.py` and versioned
  country schema with road overview from z6 and detail through z16.
  Reuses the existing 782 MB Finland PBF, pins published Planetiler
  0.12.0, limits container resources (4 CPU, 6 GiB, 4 GiB JVM heap),
  mounts public source read-only and disables container networking.
  Uses fresh directories outside source tree, samples usage, retains
  logs, and checks exact content hashes. No HA or private storage changes.
- Added real PMTiles/MVT file inspector for header, metadata, layers,
  six Finnish regions at three zoom levels, surface/track/path and
  barrier observations. A failed build/inspection or changed source
  cannot publish a ready map. The JSON manifest remains outside cache.
  Added fixed public preview locations and country-mode browser checks.
- Validation: 19 Python tests and 6 subtests passed (country build
  orchestration, RP01 browser helper, RP02.1 cache); 6 Node tests passed
  including truncated archive rejection; Ruff lint/format and JS syntax
  checks passed. Verified existing RP01 archive can be decoded locally
  with the selected Node libraries; country inspector correctly rejects
  RP01 archive (minzoom 8 instead of 6). Orchestration tests use simulated
  Docker/decoder boundaries, not evidence of a valid country map.
- Docker socket access is denied in the restricted tool environment;
  full Finland build and new live browser measurements remain pending
  maintainer execution. Follow experiment README RP02.2 steps. Do not
  revise storage estimates or claim complete map coverage until measured.
  Next: record build and browser evidence, fix any issues, then RP02.3
  authenticated local tile delivery.

### Session — 2026-12-29 / RP02.2 Finland build succeeded

- Maintainer successfully built the full 782,241,041-byte Geofabrik
  Finland extract using the pinned Planetiler 0.12.0 image on ARM64
  Docker Desktop (6 vCPUs, 8,319,963,136 bytes VM RAM; container limit
  4 CPUs/6 GiB, JVM heap 4 GiB). Planetiler reported 156 s build time;
  launcher monitored 161 s, 26 samples. Max sampled CPU 406.91% and
  memory 4.75 GiB; max sampled allocated cache 4,452,932 KiB (4.25 GiB),
  final cache 1,949,724 KiB (1.86 GiB), excluding source and VM/images.
  Source plus sampled peak cache is about 4.98 GiB, not exact peak or
  a combined map/graph/update measurement. Keep the 20 GB planning
  budget pending those checks.
- Artifact 1,991,949,949 bytes (1.86 GiB), 4,816,278 addressed tiles,
  z6–16, bounds 19.02427,59.28783,31.615904,70.09959.
  Source replication timestamp 2026-12-28T21:21:02Z, sequence 5015.
  Source SHA-256 0d9f4f8d60cbeed16072495007066143732d148e338f9bb1bc0f077eb565a311;
  archive SHA-256 34b89a7440a6e55795274644f6bb9f576aac999bc0939a24066cdf98eef3ae39
  (recorded by the launcher).
- Independently reran the actual country inspector against the retained
  archive; it passed all 18 location/zoom samples, with 9,483 barrier
  tile-feature occurrences, paved/gravel surfaces, tracks and paths.
  These are sampled features, not unique OSM IDs, exhaustive coverage,
  or confirmed permissions. Keep unmapped/unrecognized/mixed surfaces
  distinct from known surfaces.
- Next: open the local preview against the Finland artifact and run
  `browser_check --country`. Country-wide rendering and HA OS tests
  remain pending. No new private data or integration changes.

### Session — 2026-12-29 / RP02.2 zoom-out correction

- Maintainer reported country-schema v1 browser checks passed on all
  three viewports: Helsinki phone 480 ms, 10,723 roads, 3,076 barriers,
  9 range reads; Nuuksio tablet 353 ms, 1,481 roads, 25 barriers, 15
  range reads; Inari desktop 337 ms, 484 roads, 12 barriers, 17 range
  reads. Each had one local blob, zero external requests/page errors.
  Manual zoom-out exposed missing land/water below z8, sparse
  major-road-only rendering and blank canvas below archive minzoom 6.
  Those behaviors were not covered by the original zoom-in smoke test.
- Country schema v2 extends the pyramid to z4, with major road links
  at matching road zoom, secondary at z6, tertiary/unclassified at
  z8, residential/service/track at z10 and paths/barriers at z12.
  Water/land from z4, using size-based rendering; lower feature-length
  floor for main/secondary road segments to reduce visual gaps.
  Generalization still reduces detail; this does not assert routing
  connectivity or exhaustive coverage. Preserve original raw tags.
- Preview constrains zoom-out to archive minimum (including old
  archives), uses archive center for Finland overview and reports
  zoom/visible land and water. Country inspector now validates schema
  v2 and 36 location/zoom samples, including overview water and land.
  Desktop smoke tests now verify road visibility at each descending
  zoom, land/water at z4, disabled zoom-out and zoom-in again.
- 19 Python tests + 6 subtests, 6 Node tests, targeted Ruff lint/format,
  JS syntax, and tracked whitespace checks passed. Docker build and
  browser v2 regression remain pending; rerun the previous builder
  with the same PBF (creates a fresh directory, retains the v1 archive).
  RP02.2 remains open until the corrected country overview is verified.

### Session — 2026-12-29 / RP02.2 context and search requirements

- Inspected the retained v2 manifest: 2,046,814,065-byte PMTiles,
  4,816,333 addressed tiles, z4–16, 168 s monitored, 27 samples,
  4,608,184 KiB maximum sampled cache allocation, 4.96 GiB maximum
  sampled RAM. All 36 inspection samples including z4 water/land
  passed on the host. Maintainer reported overview still too sparse
  and no place names; unable to verify which archive the preview was
  serving (local socket unavailable in restricted environment).
- V3 country schema adds OSM coastline lines, city names at z4,
  towns z6, villages z9, hamlets/suburbs z10 and road labels at z14.
  Style varies road width by highway type without losing surface
  colors. Uses MapLibre local system glyph rendering without a
  glyph URL, no new data source or external request. Actual sea fill
  and full cartography remain open. Preview reports archive schema
  version and launcher --preview serves the exact successful build.
- Added real decoder checks for overview coastline and named places,
  browser checks for rendered labels and archive version. 19 Python
  tests + 6 subtests, 7 Node tests, Ruff lint/format and both themes'
  MapLibre style-spec validation passed. V3 build/live rendering
  and zoom-out regression still require host execution.
- Maintainer requires address search in Route planner. Documented
  local address/place/road-name search, explicit result-to-waypoint
  confirmation, local index/version/backup and privacy requirements
  in ROUTE_PLANNING.md and ROADMAP.md. RP03 focused slice, not
  implemented in RP02.2; geocoder technology remains to be validated.

### Session — 2026-12-29 / RP02.2 v3 preview startup failure

- V3 host build completed (2,108,785,330 bytes, z4–16, 4,887,145
  addressed tiles). Independently reran the actual decoder against the
  retained archive: all 36 location/zoom samples passed, including the
  coastline and places layers. Maintainer reports blank preview and the
  generic startup error. The live HTTP/browser error is not yet isolated;
  local socket access is restricted. No map rebuild indicated by the
  decoder results.
- Preview now reports the failing startup stage and actual exception in
  its public-only status/console; server prints the exact public archive
  path at startup. Browser smoke test reports the status on failure.
  Regression test simulates a failed header read and checks the diagnostic.
  Eight Node tests, two Python browser-helper tests and JS syntax checks
  passed. Retry the existing v3 preview and capture the specific error;
  live rendering is still unverified. No production/privacy changes.

### Session — 2026-12-29 / RP02.2 browser diagnosis

- Opened the active local preview in the connected browser; confirmed
  `reading PMTiles header: Bad response code: 404`. The problem occurs
  before renderer initialization, not in place-label styling or zoom.
  The current server's archive argument could not be inspected; wrong
  or inaccessible archive path remains a likely cause, not confirmed.
- Startup now verifies the selected public archive is a readable file
  with room for a complete header before binding the loopback port;
  prints the absolute path and file size on success, fails immediately
  with a terminal error otherwise. No external resources or dependencies.
  Nine Node tests, JS syntax and tracked whitespace checks passed.
  Attempted to start the exact v3 path from the tool: preflight passed,
  but listen failed EPERM. Maintainer must restart host preview, then
  verify the browser; v3 map rendering remains unverified.

### Session — 2026-12-29 / RP02.2 v3 preview restored

- Maintainer restarted the preview successfully. Independently verified
  in the connected in-app browser at 1280×720: schema 3, z4–16. At
  Finland overview z4, ready in 563 ms, 20,343 road, 553 land, 206
  water and 11 place feature occurrences; zoomed to z5 and back to z4
  with visible roads and disabled zoom-out control at the minimum.
- Nuuksio z12 ready in 327 ms, 1,630 road, 26 barrier, 408 land,
  66 water and 3 place feature occurrences. Verified visible labels,
  surface colors and barriers; toggled barriers off (0) and back (26),
  switched dark and light style, and observed no browser console errors
  in that view. No new code changes. Counts are rendered features,
  not unique OSM objects. Full overview still lacks sea fill and can
  clip northern Finland at small viewports; label hierarchy needs polish.
- The earlier 404 disappeared after restart; original server argument
  remains unverified. Full `browser_check --country` across the three
  viewports remains pending, as does live HA OS compatibility. Do not
  close RP02.2 or assert zero external network requests on this manual
  smoke test alone.

### Session — 2026-12-29 / RP02.2 unpaved surface styling

- Combined Gravel and Other unpaved into a single Gravel / unpaved
  legend entry using the existing gravel colors in both themes. This is
  a presentation-only change; unknown surfaces, raw OSM tags, road
  purpose, width and track-grade patterns are unchanged. No archive
  rebuild, routing change or new dependencies.
- All 10 Node tests passed, including the new color grouping regression;
  JS syntax and tracked whitespace checks passed. Verified existing
  schema 3 Nuuksio preview visually in both themes at 1280×720, with
  1,630 road and 26 barrier features and no console errors. Full
  country multi-viewport browser regression remains pending.

### Session — 2026-12-29 / RP02.2 gravel stroke refinement

- At maintainer request, kept the common unpaved colors but made
  gravel/fine_gravel strokes 20% thinner than otherwise equivalent
  roads at all zoom levels. Separate same-color legend samples clarify
  the distinction. This is a visual heuristic, not actual road width;
  raw OSM tags, access, routing and other widths are unchanged.
- All 11 Node tests passed, including real MapLibre style-spec validation
  and width expression evaluation at z4, 10, 13 and 16 in both themes.
  JS syntax and tracked whitespace checks passed. Verified schema 3
  Nuuksio rendering and legend visually in both themes, no console errors.
  No new dependencies or archive rebuild; full multi-viewport test pending.

- Recorded Finnish legend terminology for the localized planner:
  Hiekkatie (Gravel) and Soratie (Other unpaved). English prototype
  labels and raw OSM classification remain unchanged.

### Session — 2026-12-29 / RP02.2 two-tone unpaved roads

- Added dark casing 1.6 CSS px wider than the existing brown/amber
  stroke for Other unpaved ordinary roads, with matching legend sample.
  Gravel remains single-color; tracks and paths retain their existing
  dashed patterns. No changes to the archive, routing or raw OSM tags.
- All 12 Node tests passed, including actual MapLibre casing filter,
  layer order, theme and stroke-width checks. JS syntax and tracked
  whitespace checks passed. Visually confirmed both themes on the
  schema 3 Nuuksio preview at 1280×720, no console errors.
  Full country multi-viewport browser regression remains pending.

### Session — 2026-12-29 / RP02.2 surface styling and coverage

- Restored the single Gravel / unpaved legend item and identical
  brown/amber strokes for recognized unpaved surfaces within each
  road class. Removed the experimental width difference and casing
  after maintainer observed mixed road sizes in both categories.
  Raw OSM attributes, unknowns, routing and tile archive are unchanged.
- Inspected the retained Finland schema 3 archive at z14, using a
  3×3 tile neighborhood around Helsinki, Tampere, Joensuu, Rovaniemi,
  Nuuksio and Inari. Excluding tracks, path types and pedestrian ways,
  10,364 of 15,984 road feature occurrences had recognized surfaces,
  5,596 lacked surface (35.0%), and 24 had unrecognized tags (0.15%).
  Nuuksio: 153 missing out of 256 (59.8%). These are tile-feature
  counts, not unique roads, road length or a nationwide estimate.
  Unknowns predominantly reflect missing source tags in this sample.
- Documented possible supplementary public Finnish data sources in
  ROUTE_PLANNING.md and DECISIONS.md. Evaluate coverage, licensing,
  matching and provenance before adopting any enrichment; do not
  present inferred surfaces as confirmed. No new data source added.
- All 10 Node tests and JS syntax checks passed, including MapLibre
  style validation and same-class stroke width regression in both
  themes. Connected browser confirmed the updated legend and schema 3
  Nuuksio preview (1,630 roads, 26 barriers), dark toggle and no
  console errors. No rebuild or dependencies; full country
  multi-viewport browser regression remains pending.

### Session — 2026-12-29 / RP02.3a road attribute and condition scope

- Maintainer approved Digiroad and public pavement-condition data.
  Updated ROUTE_PLANNING.md, ROADMAP.md and DECISIONS.md with regional
  pilot scope, independent condition layer, segment matching, provenance,
  licensing, storage and validation gates. Existing authenticated tile
  delivery retained as RP02.3b; no production gate removed.
- Fintraffic confirms Digiroad 2/2026 and CC BY 4.0; source date caveat
  and planned spring 2027 successor recorded. The public condition
  dataset catalog describes 100 m pavement classes; full vector source,
  exact license, data dates and coverage have not yet been verified.
- Documentation only: no downloaded dataset, build, code changes or
  runtime tests. Next: complete pending RP02.2 browser validation and
  obtain the regional public sources for the RP02.3a pilot.

- Pilot region corrected to Kanta-Häme, around Tervakoski and Riihimäki.
  No implementation changes or data acquisition.

### Session — 2026-12-29 / Roadworks requirement

- Documented an optional roadworks overlay and later route warnings in
  ROUTE_PLANNING.md, ROADMAP.md and DECISIONS.md. Official Digitraffic
  documentation lists a simple GeoJSON roadworks feed and CC BY 4.0
  terms; actual response/limits and routing intersection behavior not
  verified. Explicit opt-in local backend refreshes, excluded cache,
  no route-dependent outbound requests, stale/expired state handling.
- Documentation only; no code, network feed activation or runtime tests.
  RP02.3a static enrichment remains the next pilot after RP02.2 checks.

### Session — 2026-12-29 / RP02.3a initial pilot implementation

- Identified six public OGC collections for Digiroad surface/width/frost
  risk, state pavement condition, gravel class and state gravel-road
  annual frost inventory. Implemented bounded regional downloads,
  provenance/error manifests, public OSM extraction using Osmium,
  offline conservative geometric matching and length-based QA report
  in experiments/route_planning/run_enrichment_pilot.py and
  road_enrichment.py. Reuse existing Finland PBF, no new dependencies.
- Candidate GeoJSON and all raw data in a new public map_cache outside
  the repository; small manifests outside that cache. No changes to
  existing map renderer, routing, HA app, private data or licenses.
- Executed locally: 26 experiment pytest tests and 11 subtests passed,
  including 14 new pilot regressions; Ruff check passed on new files.
  DNS/network and Docker socket are restricted here. Real retrieval,
  actual API schema/CRS and pagination, Docker export, real road accuracy,
  measurements, exact dataset licenses and condition-layer UI remain
  pending. Follow experiment README RP02.3a host command; return report
  and source errors. Do not mark RP02.2/RP02.3a complete.

### Session — 2026-12-29 / RP02.3a CRS download correction

- Host run rejected all six source collections with `Unexpected coordinate
  reference system`; the original error did not expose the declaration.
  GeoServer documentation confirms that default CRS84 GeoJSON may be
  described as EPSG:4326. Accept exact known WGS84 names and validate
  coordinate ranges and intersection with the regional bounds before
  publishing each collection. Unknown/projected CRSs and reversed axes
  remain rejected; no automatic reprojection or axis swapping.
- Source manifest now records CRS names and diagnostic errors identify
  unexpected declarations or out-of-region bounds. No new dependencies,
  production changes or additional external requests.
- Ran 34 experiment pytest tests and 11 subtests successfully, including
  eight new parameterized CRS cases; Ruff check and format check passed.
  Direct public endpoint DNS lookup failed in the restricted environment.
  Actual provider CRS and full regional execution remain unverified;
  rerun the documented host command and inspect its report or errors.

### Session — 2026-12-29 / RP02.3a boundary-feature correction

- Maintainer host run got past CRS declaration checks for all six layers,
  but each collection contained a correctly ordered WGS84 geometry just
  outside the rectangle. The per-feature extent check was too strict.
  Retain valid outside features, count bbox-overlap/outside/null geometry
  in the manifest and console, and let existing local clipping limit
  matching and road-length statistics. Keep projected coordinates and
  clearly reversed Finnish axes rejected. No new dependencies or changes
  to the query area, matching algorithm or production integration.
- Regression tests cover valid features beyond the west/north boundary,
  preserved counts, unchanged matches, and reversed axes beyond the
  rectangle. Ran 36 experiment pytest tests and 11 subtests successfully;
  Ruff check, format check and git diff --check passed. Direct API DNS
  lookup still failed in the restricted environment. Actual full retrieval
  and reconciliation remain pending.

### Session — 2026-12-29 / RP02.3a acquisition succeeded, export correction

- Host verified all six downloads: surface 6,156, width 11,132, seasonal
  491, condition 3,827, gravel class 5 and frost inventory 452 features.
  Read original sources.json; all declare `urn:ogc:def:crs:EPSG::4326`.
  Public layer files total 26,725,329 bytes; all source hashes and original
  OSM checksum verified using the new reuse path in a temporary directory.
  The host also created region.osm.pbf and roads.osm.pbf successfully.
- Debian Osmium 1.15 rejected `--add-unique-id=type`; corrected to
  `type_id`. Added explicit `--reuse-sources` option to copy verified
  downloads and preserve provenance in a new pilot directory, without
  another API retrieval. Regional OSM extraction/export is rebuilt.
  No new dependencies or production changes.
- 38 experiment tests and 11 subtests passed; Ruff check and format
  check passed. Docker socket remains inaccessible in this environment;
  corrected export and actual offline reconciliation await host run.
  Use the reuse command in the experiment README, then assess coverage
  and matching accuracy before implementing the condition overlay.

### Session — 2026-12-29 / RP02.3a successful regional reconciliation

- Host run completed: 12,211 OSM features, 2,020.167 km of eligible road
  geometry, 119,531 candidate fragments, 16.3 s elapsed (reused sources),
  124,563,334 bytes of public cache. All six layers available. Source
  code distribution revealed current Digiroad surface scheme (1/3/4/99),
  superseding the historical mapping. Confirmed newer codes in reports
  272 and 278; corrected interpretation and added regression cases.
- Re-executed offline reconciliation on the host's exported public
  roads.geojson and six checksum-verified sources, without Docker/network
  or changes to original artifacts. 9.3 s reconciliation; corrected
  OSM unknown 896.580 km -> candidate unknown 848.260 km (net -48.320 km),
  6.002 km conflicts, candidate paved 566.348 km and unpaved 605.560 km.
  Surface matched 385.030 km, width 1,037.124 km, pavement condition
  154.668 km, seasonal 77.472 km, gravel class 6.530 km, frost 0.219 km.
  These are candidate lengths, not validated accuracy or completeness.
  Existing host report/candidate files still contain the prior mapping.
- 46 experiment tests and 11 subtests passed; Ruff check passed. Next:
  visually inspect candidate matches/conflicts/missing roads in the
  Tervakoski pilot, then implement the default-off Road condition preview
  and assess official unpaved/private-road coverage. RP02.3a is not closed;
  licenses, real-world accuracy, display validation and scale remain open.

### Session — 2026-12-29 / RP02.3a visual QA preview

- Added `preview_enrichment.py`, `enrichment.html`, `enrichment.mjs` and
  `enrichment-style.mjs` plus an optional allow-listed QA serving mode in
  the existing preview server. Baseline/candidate/match quality modes,
  raw surface toggle, default-off four-class condition overlay, road
  details with width/source/status, gates, dark theme and fit controls.
  No new dependencies, original artifacts unchanged; no production UI,
  routing, private data or HA OS changes. English prototype labels.
- Verified actual schema-v3 PMTiles archive hash and same OSM source
  checksum as the completed pilot. Rebuilt QA from checksum-verified
  regional sources and existing OSM export in 11.4 s including archive
  verification: 78,721 merged diagnostic lines, 35,979,264-byte QA file
  and 6,019,976-byte raw surface file; unchanged road-length statistics
  versus corrected reconciliation. Files were produced in temporary
  public working storage, not the repository.
- Added geometry/status, source/PMTiles checksum, style and server
  allow-list regressions and `browser_check --enrichment` for desktop,
  tablet and phone viewports. Local loopback bind failed with EPERM,
  Chromium launch failed in the restricted environment. Live rendering,
  touch/click behavior, external-request check and manual sample-road
  accuracy await maintainer run; see experiment README. No claim of
  production or HA compatibility.
- Final validation: 50 experiment tests and 11 subtests passed using the
  existing virtual environment; all 11 Node tests passed. Ruff lint and
  formatting passed for the four changed Python files. Directory-wide
  lint reports an unrelated existing E501 in `test_probe.py:46`; left
  unchanged. `uv run --locked` could not write its external cache in
  this environment, so validation used the existing `.venv` executables.
  `git diff --check` passed.

### Session — 2026-12-29 / RP02.3a maintainer visual feedback

- Maintainer reviewed the Tervakoski test map and considered the data
  quality acceptable. Map colors, road markings and other cartographic
  refinements can be substantially improved later; defer cosmetic work
  in favor of the production map foundation and planner workflows.
- Qualitative regional approval is not quantitative matching validation,
  nationwide coverage evidence, or browser-test output. The remaining
  RP02.3a exit checks (source licenses, coverage/accuracy and scale) and
  RP02.3b authenticated delivery/update/rollback and HA OS backup/restore
  gates still apply. Next: settle the nationwide enrichment packaging
  and remaining pilot checks, then proceed with RP02.3b.
- Documentation-only update; no runtime behavior or dependencies changed.

### Session — 2026-12-29 / RP02.3a host browser validation

- Maintainer successfully launched the local enrichment preview from the
  verified 2,108,785,330-byte Finland archive and 78,721 diagnostic lines.
  The server remains running until interrupted; launch the browser check
  in a separate terminal.
- Maintainer-reported `browser_check --enrichment`: all three Chromium
  viewports passed (390x844: 7,617 visible diagnostic lines; 820x1180:
  19,445; 1440x900: 36,218). The executed checks cover QA modes, road
  condition, raw source toggle, dark theme, gates, stable map center/zoom,
  horizontal overflow, no external requests and no page errors.
- This resolves the pending regional browser smoke check. Real mobile
  devices, individual road accuracy, national scaling and production/HA
  OS validation remain separate gates. Next: nationwide enrichment
  feasibility and packaging, then RP02.3b. No runtime changes.

### Session — 2026-12-29 / RP02.3a nationwide candidate and map refinements

- Implemented `run_country_enrichment.py` and synthetic regression tests.
  Fixed 1,170-cell geographic grid covers the known Finland archive extent;
  initial three-location sample, single nationwide Osmium export, SQLite R-tree,
  per-region projection, seam halo and boundary ownership, explicit capacity
  subdivision, sequential source acquisition and checksummed restart checkpoints.
  Output gzip candidate shards and aggregate coverage/resource reports. Work
  directory outside repository; no changes to production integration, OSM
  baseline archive or routing. No new Python or JS dependencies (standard
  sqlite3/rtree and existing Osmium). Existing source API terms/coverage and
  throughput for bulk use need assessment, no claim of country-wide accuracy.
- Actual offline Tervakoski source benchmark: indexed 12,211 public OSM lines
  in 0.33 s, 6,938,624-byte index; R-tree query plan verified. Compacted
  candidates 34,573 features, 2,376,233-byte gzip, 10.76 s for reconciliation
  and compression; identical reported road lengths to earlier corrected
  pilot (2,020.167 km total; unknown 896.580 -> 848.260 km; conflicts 6.002 km).
  This is not a national-size performance benchmark. Full sample and nationwide
  export/API download remain unverified due to Docker socket restrictions.
- Maintainer also requested country border emphasis and widened condition
  line. Schema v4 includes OSM level-2 boundary ways; conditional styling in
  both themes, v3 archive remains readable. QA condition line width increases
  to 5 px at z10, 8 px at z14 and 12 px at z17. New archive requires host
  regeneration from the existing PBF; border continuity and visual result
  unverified. README includes the commands for both experiments.
- Validation: 57 experiment Python tests and 11 subtests, 13 Node tests
  passed; Ruff lint/format passed for all seven changed Python files and
  `git diff --check` passed. Actual existing schema-v3 Finland archive
  decoded successfully with updated inspector. No full v4 build, national
  API run or new live browser validation in this environment. Next host
  steps: three-region `--sample`, then full run after reviewing resource
  report; independently build v4 and inspect boundary visibility. Remain
  in RP02.3a until evidence is available.

### Session — 2026-12-29 / RP02.3a national sample empty CRS correction

- Host successfully exported and indexed the entire Finland PBF:
  verified index 2,272,466 OSM lines, 1,320,349,696 bytes. First Helsinki
  batch selected 178,096 OSM lines. Verified original PBF, index and
  already downloaded surface (37,460 features), width (31,036), seasonal
  (155), condition (5,569) checksums and source bounds. Acquisition stopped
  at gravel_class with `Unexpected coordinate reference system: None`.
- Accept explicit null CRS only for empty feature arrays; reject nonempty
  null CRS, inconsistent counts and incomplete pagination. A valid zero-
  feature layer means unknown, not an inferred gravel class. Direct API
  request from the restricted environment could not resolve the host;
  the original failing response is not available for inspection.
- Added narrow manifest compatibility transition from the exact previous
  three code hashes; all other plan fields and reconciliation hash must
  match. Existing index/source integrity checks remain mandatory. Verified
  migration on a temporary copy of the maintainer plan, original unchanged.
  Log reuse explicitly. No production changes or new dependencies.
- 63 Python tests and 11 subtests passed; changed files pass Ruff lint and
  formatting. Resume identical `--sample` command on host, then examine
  empty-layer handling and dense Helsinki subdivision before national run.

### Session — 2026-12-29 / RP02.3a national three-region sample succeeded

- Maintainer host run completed all three sampled root regions: Helsinki
  (automatically split into four leaves), Tervakoski area and Inari.
  All six source collections acquired for each of the six leaves; the
  previous empty-CRS failure and resume migration are resolved in practice.
- Sample totals: 7,383.577 km eligible OSM roads, unknown surface
  2,445.630 -> 2,356.339 km (net -89.291 km), 11.385 km conflict;
  matched surface 1,388.363 km, width 2,648.295 km, condition 268.358 km,
  seasonal 111.890 km, gravel class 22.428 km, frost inventory 2.221 km.
  Track-class unknown reduction is only 0.647 km; sources do not solve
  sparse minor-road surface coverage. Matching is not a ground-truth check.
- Reported resumed-run elapsed 194 s, peak Python RSS 2,210,791,424 bytes,
  six gzip candidate shards 7,314,660 bytes, total cache 1,490,842,096 bytes
  (including 1,320,349,696-byte national index and raw sources). These are
  sample measurements, not full-country totals. Host free space about 127 GB
  when checked. All three code hashes still match the active plan.
- Next: run the same command without --sample, preserving the work directory;
  monitor disk space and provider throughput. Country result is needed before
  nationwide tile packaging, production license/distribution review and
  RP02.3b. No runtime changes in this session.
- Independently verified all six candidate and 36 leaf source file hashes;
  aggregate recomputation equals saved report. 96,710 merged features,
  14 complete zero-feature collections. `git diff --check` passed.

### Session — 2026-12-29 / Long-term desktop and commercial direction

- Maintainer approved future standalone macOS and Windows editions, a
  one-time purchase, and one personal license covering both operating
  systems while deterring casual sharing. Documented shared architecture,
  staged desktop feasibility and security gates, candidate device-bound
  activation service, offline/renewal trade-offs and commercial licensing
  review in ARCHITECTURE.md section 13, ROADMAP.md and ADR-059. Route-planning
  design should preserve practical host-independent boundaries.
- Documentation only. No desktop framework selected, pricing or device
  count fixed, licensing dependency added, code or data migration changed,
  or current integration license altered. RP02.3a remains in progress;
  the nationwide enrichment run and its checkpoint code are unaffected.


### Session — 2026-12-29 / Terrain and map-layer direction

- Maintainer approved topographic elevation contours and shared independent
  map-layer controls. Documented optional local terrain data, regional
  pilot, map styling, backup exclusion and later elevation analysis in
  ROUTE_PLANNING.md, ROADMAP.md, UI_GUIDELINES.md and ADR-060.
- Documentation only. No terrain assets downloaded, code/dependencies
  changed, or active national enrichment checkpoints touched. The
  nationwide RP02.3a run remains the current priority.


### Session — 2026-12-29 / National boundary, road style and map height

- Local source and v4 tile inspection confirms missing eastern boundaries:
  77 of 241 boundary member ways lack admin_level=2; Vartius and
  Raja-Jooseppi z10 samples contain zero boundary features. v5 candidate
  uses complete Finland relation 54224 via Osmium and tiled ring lines,
  with distributed border validation before publication.
- Applied maintainer-approved road/track palette in both previews,
  stronger solid violet borders, warmer background, greener land and
  clearer water. Desktop grid uses remaining viewport height and scrollable
  legend; mobile layout remains scrollable.
- Added relation-ring, style-expression and browser-resizing checks.
  Docker socket and local server binding are denied in the agent sandbox,
  so new v5 host build and browser check remain pending. Existing archive
  and active Digiroad nationwide processing untouched. No new dependencies.
- Validation: 67 experiment Python tests and 11 subtests, 13 Node
  tests passed; Ruff lint/format and git diff --check passed.

### Session — 2026-12-29 / KM10 terrain pilot implementation

- Added bounded regional KM10 GeoTIFF-to-contour build in disposable GDAL
  container, with input checksums, delivery-date attribution, raster
  coverage check, and contour geometry validation. No new application
  runtime dependencies; manual public-data acquisition is required.
- Optional independent local contour layer in both map previews:
  50/10/5 m zoom-dependent detail, index labels, light/dark colors,
  under roads and water. Existing country archive and Digiroad checkpoints
  are unchanged. Combined QA preview on 8766 exposes road condition and
  terrain simultaneously when the public terrain cache is provided.
- Regional GeoJSON is limited to 64 MiB pending national PMTiles design.
  71 Python experiment tests, 11 subtests and 14 Node tests passed.
  Added host browser check for terrain and road-condition independence.
  No real KM10 data available in this session; Docker and live browser
  validation pending. Next: download Tervakoski KM10 sheets and visually
  validate combined QA map, then benchmark national packaging.

### Session — 2026-12-29 / Nationwide terrain acquisition and packaging

- Implemented `run_country_terrain`: fixed public CSC/Paituli KM10 2019
  snapshot via provider-documented rsync, partial transfer reuse, SHA-256
  source and completed-stage checkpoints, independent published map-sheet
  index check, dedicated cache and exclusive build lock.
- `km10_country_gdal.py` generates 5 m contour lines from a lazy nationwide
  mosaic with bounded Docker resources. A separate GeoPackage feeds the
  existing pinned Planetiler custom schema; national PMTiles decoder
  checks sampled geography, elevations and zoom differentiation before
  publication. Entire national contour/tile stages are independently
  restartable, not checkpointed within a stage.
- Both previews optionally consume the national vector archive through
  fixed local range URLs. Regional GeoJSON remains supported. Explicit
  2019 snapshot attribution and retrieval date; current MML product not
  automatically acquired. No new application runtime dependencies.
- National Digiroad processing unchanged (695/1170 regions at the
  observed checkpoint). Host had about 100 GiB free before terrain build;
  actual nationwide storage and run time remain unmeasured.
- Validation: 75 Python experiment tests, 11 subtests, 15 Node tests;
  Ruff and git diff --check passed. Sandbox DNS prohibits live CSC
  transfer and Docker is unavailable to the agent; host acquisition,
  real raster conversion, tile generation and browser tests are pending.
  Next: run the documented host command and inspect actual build report.

### Session — 2026-12-29 / KM10 rsync module correction

- Host download failed before transferring data: the FUNET rsync URL
  omitted the `ftp` module. Corrected it to the CSC-documented
  `rsync://rsync.nic.funet.fi/ftp/index/geodata/mml/dem10m/2019/`.
- An otherwise empty work directory with the exact previous plan is
  safely migrated under the build lock; existing source/build data
  prevents automatic migration. The maintainer can rerun the same command.
- Validation: 77 Python experiment tests and 11 subtests passed; Ruff
  lint/format and git diff --check passed. Live acquisition remains
  pending on the host; no terrain data or enrichment checkpoints changed.

### Session — 2026-12-30 / National terrain host validation

- Host acquisition succeeded: 1,523 indexed KM10 sheets and 8,158,158
  contour lines (GDAL stage 683.4 s). Planetiler produced a 1,775,074,866
  byte candidate with 423,286 tiles in 3m37s.
- Initial publication failed on a -100 m contour. Read-only inspection of
  the GeoPackage found a range of -160 to 1,320 m, all multiples of 5 m;
  247 contours below -10 m, with deepest values concentrated in three
  small areas consistent with open pits (e.g. Parainen). The previous
  lower bound incorrectly excluded legitimate below-sea-level terrain.
- National validation now permits -200 to 1,500 m for this snapshot,
  retains integer/interval checks and handles negative zero in JS modulo.
  Regression tests cover negative elevations and reject out-of-range,
  missing, noninteger and wrong-interval values.
- The corrected inspector passed on the actual unpublished candidate
  at eight locations and three zoom levels (21,617 sampled features);
  all 17 Node tests passed. No source or contour data was changed.
  Rerun the host builder to reuse source and contour checkpoints and
  rebuild/publish the archive; live visual QA still pending.
- The national Digiroad report independently confirms completion of
  all 1,170 root regions (550,483 km; 11,662 km net reduction in unknown
  surface; 34,714 km matched condition). Country-scale packaging
  remains a separate next task.

### Session — 2026-12-30 / Modular public map packages

- Maintainer approved user-selectable downloads. Recorded ADR-061,
  package/dependency and lifecycle requirements in ROUTE_PLANNING.md,
  shared architecture direction, ROADMAP.md and UI_GUIDELINES.md.
- Optional contours off by default at install time, distinct from layer
  visibility. Preserve base-only/offline/no-map use and private data;
  prefer ready-to-use verified packages without HAOS build intermediates.
- Documentation only; no new dependencies, runtime code or data changes.
  Digiroad nationwide packaging remains the next implementation task.
  Compact terrain variants and package delivery/storage/backup validation
  remain follow-ups before production use.

### Session — 2026-12-30 / RP02.3a national Digiroad packaging

- Implemented independent candidate digest/coverage verification,
  compact matched-fragment export, GDAL conversion, and separate
  Planetiler PMTiles packaging, with resumable verified stages.
  Tile zoom range z10–14, ordinary minor roads from z12. No changes
  to the existing OSM base archive, terrain archive or routing graph.
- Verified the actual completed nationwide source: 1,170 root cells,
  1,182 leaves, all candidate gzip checksums and aggregate coverage.
  Checked flattening on 443,459 real features across sampled regions
  including the five densest shards; no errors.
- Ten new unit tests passed (including simulated archive publication
  failure and checksum/resume). Real GDAL/Planetiler build and tile
  inspection are pending: Docker socket access denied in agent
  environment. Final archive size is unknown. Host reproduction
  command in experiment README.
- National overlay preview binding and production module installation
  remain separate tasks; this candidate is not yet a production map.

### Session — 2026-12-30 / Digiroad GDAL compatibility fix

- Host run produced 9,449,822 compact fragments (584,803,971-byte
  compressed sequence). GDAL 3.6.2 rejected the newer ogr2ogr `-if`
  option before conversion. Replaced that invocation with GDAL Python
  OpenEx/VectorTranslate, including a compressed two-feature smoke
  test in the container before national conversion.
- Exact prior recipe migration verifies the saved sequence and refuses
  changed inputs or completed downstream checkpoints. Verified the
  actual host sequence checksum without changing the existing cache.
- 91 experiment Python tests and 11 subtests passed. The container
  smoke test and national conversion still require the host run.

### Session — 2026-12-30 / Combined national map preview

- Maintainer confirmed national packaging succeeded. Independently
  verified actual OSM and Digiroad archive SHA-256 values, matching
  OSM snapshot, and decoded samples across six Finnish locations
  at z10, z12 and z14. Digiroad: 558,223,666 bytes, 292,378 tiles.
- Combined local preview on port 8765 now accepts `--digiroad CACHE`
  and `--terrain CACHE` together. Independent surface and condition
  toggles, conflict legend, wide condition overlay and candidate
  attribute popup; preserves base road/track styling and KM10.
- Current base + Digiroad + contours total 4,445,421,227 bytes
  (4.45 GB), excluding routing and search. No new downloads.
- 91 Python tests, 11 subtests and 20 Node tests passed. Actual
  browser interaction needs host verification using the combined
  preview command; old server must be restarted on port 8765.


### Session — 2026-12-30 / Mandatory independent map update lifecycle

- Maintainer approved zero map artifact downloads on ordinary software
  upgrades as a blocking acceptance requirement. Added RP02-A01 and
  RP02-A02, ADR-061 addendum, architecture and roadmap requirements,
  and real HAOS online/offline upgrade and independent package update
  test procedure. Automatic data updates default off; explicit per-package
  updates and compatible dependency approval; preserve installed data
  and retain verified old packages on failure.
- Documentation only. Package manager implementation and HAOS release
  evidence remain pending; neither acceptance criterion is marked passed.

### Session — 2026-12-30 / Digiroad surface coverage preview

- Added independent, default-off Digiroad coverage toggle in the combined
  preview. Highlights matched source surface observations including roads
  with unchanged OSM information, additions and conflicts. Raw surface
  codes distinguish paved, unpaved and unclear observations in both themes.
  No new data, packaging, routing or integration runtime changes.
- Decoded nine existing z12 tiles around Tervakoski: 5,039 matched
  surface fragments (4,878 paved, 60 unpaved, 101 unclear); 4,285 are
  unchanged, 650 additions and 104 conflicts. Tile fragment counts
  are not road counts or length coverage percentages.
- 91 Python tests, 11 subtests and 21 Node tests passed.
  Extended browser checks for coverage toggling and theme persistence;
  live host browser verification remains pending.

### Session — 2026-12-30 / Regional planning overview

- Replaced tiny gate circles with high-contrast, locally drawn pictograms.
  Added z8–12 clustered barrier overview from existing z12 points,
  returning to original detailed points at z12. Gate/condition displays
  remain independent of other layers, with barrier popups and cluster zoom.
- Extended pavement condition from z10 down to z8 with on-demand local
  vector tiles assembled from the installed Digiroad z10 line data.
  Classes and geometry are preserved; the overview is not a new
  measurement or a route-access statement. No archive rebuild, extra
  downloads or permanent map package storage.
- Actual nationwide base: 45,366 non-buffer-duplicate barrier points
  (1,089,757-byte gzip overview); Tervakoski-area z8 condition tile
  372,554 bytes, z9 92,267 bytes; decoded all five classes. Endpoint
  smoke check returned HTTP 200 for both overviews and 404 for invalid
  zoom. 91 Python tests, 11 subtests and 25 Node tests passed.
- Browser launch blocked by macOS sandbox Mach-port permissions;
  actual visual and performance verification on host is pending.
  Updated browser test to cover overview zoom and toggles. Restart
  preview on port 8765 to enable new endpoints.

### Session — 2026-12-30 / Draft HAOS hardware profiles

- Added HARDWARE_REQUIREMENTS.md with proposed lightweight, local-map,
  full Finland planner and heavy-use profiles; precise current map package
  sizes, distinction between map preparation and normal serving, and a
  representative HAOS benchmark matrix. Linked from README, roadmap,
  route planning and testing guidance.
- No compatibility or performance guarantee. 4–16 GB RAM and 12/20/32 GB
  free-space recommendations are provisional planning targets; actual HAOS
  benchmarks, routing/search sizes and numeric pass limits remain pending.
  No runtime changes for this document update.

### Session — 2026-12-30 / Finland-only planner geographic scope

- Maintainer approved focusing Route Planner and supporting map features
  on Finland, while retaining Finland/Sweden/Norway/Estonia Valhalla
  historical matching and geography-independent activity history.
- Recorded ADR-062 and aligned README, planner scope, roadmap and
  hardware profiles. Foreign planner expansion is not committed; any
  future decision requires data quality, licensing and resource review.
- Documentation only; no runtime geographic restrictions, existing
  country selections, API behavior, packages or user data changed.


### Session — 2026-12-30 / RP02.3b.1 HAOS experimental Finland basemap

- Implemented an independent local-map test dialog (lazy MapLibre GL JS
  5.24.0 and PMTiles 4.5.0, locally bundled); no change to default Routes
  or Heatmap, historical matching or vault storage. View closes on lock,
  account change or disconnect. Test location is Tervakoski.
- Valhalla app 1.3.0 introduces a loopback-only public archive range
  service on 8003, with fixed paths, bounded reads, and authentication
  via the integration HTTP proxy. Public schema 5 base archive is imported
  once from a manually copied read-only share; size and SHA-256 verified
  before atomic publication under the existing backup-excluded map cache.
  No download or automatic replacement logic added.
- Base map only: Digiroad, terrain, barrier overview, package manager
  and package update/rollback are separate follow-ups. See VALHALLA_SETUP.md
  for staging, backup caution, installation and live measurement guidance.
- 24 targeted public-map/cache tests passed, including a real loopback
  proxy request with a synthetic authenticated user and no credential forwarding. Real 2.11 GB PMTiles archive
  header, metadata and sampled tile reads succeeded using eight ranges
  (380,880 bytes total, largest 302,233 bytes). Ruff, strict mypy for the
  two new service files, JS and shell syntax checks passed. Full HA
  integration lifecycle tests are blocked in the current Mac environment
  because sqlcipher3 is missing (two translation tests passed). Frontend
  strict type-check could not run because tsc is not installed. Real authenticated browser delivery, HAOS
  resource measurements, restart/reuse and actual Supervisor backup
  exclusion remain pending. RP02-A01/A02 not marked passed.

### Session — 2026-12-30 / Valhalla app Python compatibility fix

- HAOS 1.3.0 built and started, but the public map process failed with a
  SyntaxError because Python 3.14 exception syntax was used in the app.
- Restored parenthesized exception tuples, pinned the app files to Python
  3.10 syntax in Ruff, added a grammar test and compile checks at Docker
  build time. Bumped the app to 1.3.1; no changes to cache paths or data.
- Both scripts parsed and imported on the local Python 3.9 runtime;
  25 focused tests and targeted Ruff checks passed. Docker socket access
  unavailable; actual HAOS upgrade and map display remain to be verified.

### Session — 2026-12-30 / First successful real HAOS map preview

- Maintainer confirmed app 1.3.1 map preview renders and responds without
  perceptible lag when panning and zooming across Finland. Screenshots
  show 444 ms at z12.0 (6,619 road features) and 448 ms at z8.6
  (61,043 road features). These are UI readiness indicators, not
  controlled benchmark measurements.
- Maintainer confirmed map data remained available after HAOS restart.
  This is a real-use restart/reuse check; backup/restore, software-update
  download behavior and resource measurements are still pending.
- Detailed barriers visible at z12; no barriers at z8.6 despite the
  checkbox being enabled. Confirmed the HA integration deliberately omits
  the prototype's separate clustered barrier overview source. Bring the
  z8–12 overview to HAOS as a follow-up, using authenticated local data
  and retaining the existing detailed points at z12+.
- The 1.3.1 fix is verified on the maintainer's HAOS, but its CI/main
  publication and the remaining RP02 acceptance criteria are pending.

### Session — 2026-12-30 / RP02.3b.2 independent Digiroad preview

- PR #113: all four CI jobs succeeded; merge verified at main a89b81d.
  Parent 1.3.1 repair and the actual HAOS test remain intact.
- Started isolated branch from that commit; existing dirty worktree and
  unrelated prototype color edits remain unchanged. Candidate app 1.4.0
  imports an optional Digiroad package separately under
  /data/map_cache/planner-digiroad, with the same size, checksum and atomic
  publication constraints as the existing basemap; verifies the OSM
  snapshot identity against installed base before import and delivery.
- Added fixed authenticated range/status resources and three independently
  controlled, initially hidden overlays: candidate surfaces, source
  coverage and measured condition. No routing changes, no external
  requests, no automatic downloads, no base replacement. Old app/absent
  Digiroad continues showing the base alone. Candidate-only; dataset
  license review and production acceptance gates remain pending.
- Actual 558,223,666-byte nationwide archive copied to a temporary cache
  and verified, with subsequent import reusing it. 30 focused Python
  tests, 13 Node tests, targeted Ruff/mypy, panel TypeScript and MapLibre
  style validation (both themes) passed. Local real-browser/HAOS checks
  and full CI pending.
- Added separate derived overview ZIP with z8–9 measured condition tiles
  and z8–12 clustered barrier points; transition to detailed sources at
  z10 and z12 respectively. The base and Digiroad checksums identify
  compatible source archives. No additional downloads or dependencies;
  fixed authenticated endpoints and bounded ZIP members. Real HAOS
  verification still pending.
- Verified real nationwide archive preparation and independent installation
  and reuse; overview ZIP is 7,743,547 bytes, includes 45,366 mapped barrier
  points, and is built only from the installed base and Digiroad archives.
  Bounds are taken from the base, not Digiroad's world-wide header bounds.
  Focused public-map tests (21), Node tests (14), Ruff, targeted strict
  mypy, panel TypeScript, and both MapLibre style validations passed.
  Full CI and actual Home Assistant deployment remain pending.

### Session — 2026-12-30 / RP02.3b.3 terrain and condition freshness candidate

- Based on main ac1a39c in an isolated development checkout; original dirty
  working tree and installed HAOS caches untouched. Light gray background,
  existing green retained. Added independent optional sea/relief/contour
  manifests, verified atomic installation and authenticated range delivery.
- Added separate elevation-color and contour controls, default off, water
  above terrain and roads above water; sea fill uses an actual polygon
  package, never an administrative boundary. Existing KM10 contour archive
  (1,775,074,866 bytes) matches the accepted manifest structure and header.
- Added preparation recipes for generalized 250 m KM10 seven-band polygons
  and locally supplied OSM coastline-derived sea polygons. Docker socket
  access denied in the development session; no new archives built, no
  visual or size verification, sea source acquisition still pending.
- Added road-condition last retrieval date from the package manifest,
  localized and clearly distinguished from measurement freshness. Actual
  manifest timestamp is 2026-12-29T22:01:21.689470+00:00 (30 December in
  Finland). Missing/invalid dates are explicitly unknown. No data re-fetch.
- Focused Python tests (25), Node tests (17), Ruff, panel TypeScript,
  targeted strict mypy and combined light/dark MapLibre style validation
  passed. Browser, full CI, packaging and actual HAOS tests remain pending.
  HAOS share had only 2.8 GiB free; contour staging plus cached copy and
  reserve require more space. No files copied or deleted on HAOS.


### RP02.3b.3 — host package checks and renderer security update

- Maintainer successfully built sea (58,589,422 bytes, 687,894 addressed
  tiles) and relief (3,495,659 bytes, 2,091 tiles) on the Mac. Verified
  their manifest SHA-256 values and the existing contour archive.
- Added geographic sample checks to the inspector. Baltic Sea and Gulf
  of Bothnia are water; Tervakoski and Lake Päijänne are not sea.
  Relief samples match Tervakoski, Halti, Rovaniemi and outside Finland.
  Offline z6 overview rendering from the actual tiles shows the expected
  coastlines and elevation bands; HAOS browser and performance checks
  still pending.
- Updated the exact MapLibre GL JS pin and bundled browser distribution
  to 5.24.1 to fix GHSA-jrc7-96c5-q579. Prototype npm audit reports zero
  vulnerabilities; no forced dependency changes.


### RP02.3b.3 — permanent elevation coloring

- Maintainer approved the real HAOS elevation colors and requested them
  as part of the default basemap. When the optional public relief package
  is installed, display it automatically in both themes; remove its toggle.
  Contours remain separately selectable and off initially.
- Base remains usable without the relief package. No map data, service,
  add-on version or cache changes.


### Session — 2026-12-30 / RP02.4.1 independent package inventory

- Started isolated branch from main b5e27a0 (PR #116 merged; all four CI
  checks passed). Existing dirty maintainer checkout and HAOS caches untouched.
- Introduced stable Finland package identities and a versioned read-only
  inventory function with injected cache root. It reports manifest/archive
  size and checksum version, schema, free filesystem space, missing,
  invalid and incompatible packages, known condition and KM10 source dates,
  and independently available overview components. No new dependencies,
  downloads, full archive rehash, cache mutations or private-data access.
- Added fixed loopback endpoint and bounded authenticated HA administrator
  proxy. Ordinary public tile access and app startup import unchanged.
- 42 focused public-map/cache Python tests passed, including absence without
  directory creation, incompatible dependencies, symlink rejection, cache
  preservation and admin-only bounded HTTP proxy. Full Ruff lint/format
  and targeted strict mypy passed. Python 3.10 syntax, panel TypeScript,
  17 Node tests and frontend build also passed.
- Documented RP02.4.1–5, stable package contracts and the desktop adapter
  boundary. Next: administration UI and explicitly authorized local
  install/update/remove; trusted catalog and resumable download after
  distribution/license review. Existing routing graph selection behavior
  remains independent. CI and real HAOS verification pending; no released
  app version or package lifecycle acceptance change yet.


### Session — 2026-12-30 / RP02.4.2a administration and local preflight

- Continued on the isolated RP02.4 branch. Added a lazy, responsive, localized
  administrator-only Map packages dialog under Map settings; no automatic
  fetch during ordinary panel loading. Displays six package identities,
  versions, sizes, states, dependencies, free space and available source dates.
  A refresh is explicit; account change, lock, role revocation or close
  cancels the request and clears its contents. Older app reports unavailable.
- Extended the inventory with previews of fixed local staged files, size,
  minimum free space, same-version detection, compatibility and affected
  installed dependents. Bounded manifest/header inspection uses directory
  descriptors, no-follow/nonblocking opens and regular-file checks, including
  for the writable-by-host share. No preview claims full integrity verification.
- No new dependencies, data operations, private data, automatic downloads,
  version bump or changes to the existing manual startup import. RP02.4.2b
  remains pending: authenticated command boundary, approved package-specific
  mutations, generation-safe readers, persistence/rollback and no automatic
  resurrection on restart. Do not mark RP02.4.2 or RP02-A01/A02 complete.
- 47 focused Python/package tests and 20 Node tests passed; Ruff, targeted
  mypy, TypeScript, JS syntax/build passed. Added 390/1440 px and old-app/
  non-admin browser tests; local Chromium launch failed before execution
  with macOS Mach-port permission denial (three setup errors). CI and real
  HAOS/desktop visual validation remain pending.


### Session — 2026-12-30 / RP02.4.2b local package management

- Implemented fixed, approved SHA-256 install/update/remove commands for the
  six independent Finland archive packages. Staging is read-only and no
  external download or graph migration is performed. Verify free space,
  dependencies and the entire candidate checksum before publication.
- HA administrator authorization is checked server-side for each command;
  a separate random 256-bit management key is required at the loopback app.
  The development UI shows commands only when both sides agree on the key;
  no service credentials are sent to the browser. The opt-in pairing uses
  HA secrets and the app configuration, not the vault.
- Parallel readers continue during copying, publication waits for active
  reads, and managed archive reads are pinned to their SHA-256 generation.
  Managed markers survive restart and normal backups; a failed verification
  leaves the old package intact. A replacement interrupted before the new
  directory exists is recovered on app startup. Full rollback history and
  restored-package workflows remain RP02.4.4 work.
- RP03 will occupy the full application viewport with its own planner-specific
  tools; the existing history and heatmap controls are not all appropriate
  for planning. Detailed layout is deferred per owner.
- No commit, merge, app version bump or deployment performed. Local focused
  tests and frontend checks are recorded below; HAOS and CI remain pending.
  The full local Python suite could not be collected because sqlcipher3 was
  unavailable in the test environment.
- Final local validation: 54 targeted Python tests, 21 Node tests,
  TypeScript check, build, Ruff, targeted mypy and Valhalla Python 3.10 syntax
  check passed. The four selected Playwright tests could not start Chromium
  due to a macOS Mach-port permission denial (not a browser assertion failure).


### Session — 2026-12-30 / RP02.4.3 approved catalog and attribution

- Added local schema-1 catalog with administrator-pinned SHA-256 and
  explicitly configured HTTPS origin. No default endpoint, network
  catalog fetch, auto-download, production artifact publication or
  distribution/license approval. Strict fixed IDs, manifests, paths,
  provenance and compatibility; no browser-supplied URLs.
- Implemented explicit package download/install, byte progress, pause and
  explicit resume keyed by package/version, bounded streaming, exact
  Content-Range and full archive SHA-256 verification. Reuses local
  publication and leaves other packages untouched. Requires additional
  staging copy space; stale partial cleanup is deferred to RP02.4.4.
- Added user-requested circled information icon beside Settings and
  Data and licenses dialog, with local embedded library notices and
  links to upstream data/other library licenses. Finnish and English
  detail text provided; other locales have localized headings, English
  detail fallback. Added RP02-A03 release criterion for full dataset
  and transitive software notice review; no claim of license clearance.
- 58 targeted Python tests including synthetic catalog selection,
  wrong pin/path, no-write preview, paused/resumed download, corruption
  and complete selected package publication passed. Node tests (21),
  TypeScript, build, Ruff, targeted mypy and Python 3.10 syntax checked.
  Browser tests added; actual HAOS and external HTTPS validation pending.
  No commit, merge, app version bump or deployment.

### Session — 2026-12-30 / RP02.4.4 recovery and independent graph lifecycle

- Retain one prior map package generation; allow explicit, version-guarded
  restoration, previous-generation deletion and retained-download cleanup
  through the existing authenticated administrative command boundary.
  Restoration uses the full verified staging path (extra copy space).
- Persist selected hashes or explicit removal outside the backup-excluded
  cache; report missing selections after restore without automatic downloads.
  Recovery rehashes interrupted archive publication, quarantines invalid
  candidates and restores the verified old archive where possible.
- Add an experimental independent Valhalla graph maintenance path: local
  checksum-approved PBF, country-scoped, one-time request, isolated build,
  recovery journal and previous graph. Keep ordinary restart and unrelated
  map package lifecycle separate. Managed missing graph starts map-only,
  not an automatic download. Operator instructions in VALHALLA_SETUP.md.
- Local tests: 62 targeted Python, 21 Node, TypeScript, build, Ruff,
  targeted mypy and Python 3.10 syntax passed; Bash syntax checked.
  The graph tests use synthetic graph files, not a real Valhalla build.
  Real image compatibility, HAOS, full backup/restore, desktop platforms,
  and CI remain pending; RP02-A01/A02/A03 not marked accepted.
- Finnish and English control texts; other locales use English fallback
  for new controls. No commit, merge, app version bump or deployment.

### Session — 2026-12-30 / RP02.4.5 acceptance preflight

- Fixed a release-blocking omission: the app download ZIP now includes
  graph_lifecycle.py, with a regression verifying every Dockerfile COPY
  input appears byte-identically in the ZIP. Existing integration test
  updated accordingly.
- Restricted implicit local staging import to an unused map installation;
  ordinary restart/update never acquires an optional package merely because
  it exists in the share. Existing archives are adopted without copying.
  Avoid rewriting an already configured Valhalla configuration on restart.
- Added real shell-entrypoint execution in isolated temporary directories
  with synthetic builder/network/service commands and startup-recovery
  tests. Verified no acquisition on restart, exact file identity reuse,
  failed/approved graph builds, consumed requests, graph rollback,
  simulated cache-excluded backup restore, independent Digiroad update,
  insufficient space and rollback, and no implicit stale-share import.
- Added explicitly invoked read-only `public_map.py --evidence <selection>`
  with hashes, identity and allocated bytes of fixed public package/graph
  files plus inventory and free bytes. No network or private vault access.
  TESTING.md records the real disposable-HAOS acceptance sequence and
  independent observations needed beyond file snapshots.
- Local validation: 68 focused Python tests, 21 Node tests, TypeScript,
  frontend build, Ruff lint/format (102 files), full mypy (32 files),
  and Python 3.10 syntax passed. Full suite collection attempted: 614
  collected before four SQLCipher-dependent module import errors
  (sqlcipher3 not installed in this runtime). Relevant browser tests could
  not start Chromium due to macOS Mach-port permission denial.
  Docker socket access denied; no actual graph container, real HAOS
  update, backup/restore, performance measurement or GitHub CI executed.
  RP02-A01/A02/A03 remain blocking and unchecked. No commit, merge,
  version bump, production HAOS changes or release.

### Session — 2026-12-31 / RP02.4.5 real HAOS functional acceptance

- Maintainer tested the RP02.4 implementation merged in PR #117
  (`b54cee418586986926aa49b2e743fdbfecae1b93`) with Valhalla app 1.6.0
  on HAOS, starting without the companion app. Management pairing,
  local package discovery and explicit installation via the UI succeeded.
- All six Finland packages installed, approximately 4.52 GB total:
  OSM basemap `45fe5ba856b3` (2.11 GB), Digiroad `91ff234a0a13`
  (558.22 MB), overview `d60c082842b5` (7.74 MB), sea `a86c59e9ebb1`
  (58.59 MB), relief `df8a4a7c66f9` (3.5 MB), and contours
  `20fc7f87e657` (1.78 GB). Inventory showed 7.77 GB free after
  installation, including remaining local staging copies.
- Maintainer confirmed sea coloring, automatic relief, selectable contours,
  Digiroad surfaces and coverage, broad-area condition and barrier clusters,
  light/dark themes, and responsive panning/zooming.
- Explicit contour removal hid its layer control and left other layers
  working. Reinstallation restored contour rendering. After a full HAOS
  restart, all six packages remained installed, the map and all layers
  worked, and no user-initiated package reinstallation/download was needed.
- **Functional local-install, modularity and restart smoke tests accepted.**
  Evidence is maintainer confirmation and inventory screenshots, not
  instrumented artifact/network/build counters or file identity snapshots.
  No measured resource qualification or route smoke result is asserted.
- The full RP02.4.5 production acceptance matrix in TESTING.md remains
  open: separate online/offline software-only updates, independent update,
  controlled transfer failure/resume and rollback, actual Supervisor
  backup/restore, graph lifecycle and hardware qualification. RP02-A01/A02
  remain unchecked until this evidence exists. RP02-A03 and public catalog
  distribution remain subject to the separate license review.

### Session — 2026-12-31 / RP02.4 package administration UI follow-up

- Responded to maintainer feedback with a full-width, themed Map packages
  launcher aligned with the other map settings cards, with an accessible
  dialog relationship and keyboard operation.
- Added expandable read-only pairing instructions with placeholder-only
  YAML examples, and a visible enabled status. Show local import steps,
  exact expected filenames for missing packages, and an honest notice when
  no approved public catalog is available. Existing authorization,
  package lifecycle and graph behavior remain unchanged.
- Finnish and English instructions; other locales retain existing localized
  strings and use English for newly introduced guidance.
- Local lint, format, mypy, TypeScript, 21 Node tests and build passed.
  Added narrow/wide browser regression coverage; local Chromium launch
  was blocked by macOS Mach-port permissions, so real browser results
  depend on CI. The earlier real HAOS functional test evidence above
  applies to the merged RP02.4 version, not this new UI follow-up.

### Session — 2026-12-31 / RP02.4 review hardening

- Implemented fixes for the ten Copilot findings. Bounded graph extract
  staging to its inspected size; preserve incomplete graph generations in
  a separate quarantine without rotating out a valid predecessor. Ordinary
  restart preserves saved map and graph selections and reports mismatches.
- Isolate optional-package journal failures, keep unresolved packages
  unavailable, and provide an explicitly confirmed quarantine command with
  a fixed-file identity token. Retain damaged files separately; do not
  silently delete them or overwrite the previous verified generation.
- Report bounded failure codes for checksum, space, dependency, transfer,
  stale approval, storage, recovery and invalid data, with FI/EN guidance.
  Log invalid catalog configuration without echoing its values. Expose
  local manifest license/retrieval metadata separately from snapshot dates.
- Preserve package dialog scroll, setup expansion and control focus during
  refresh, and let Escape close the two modals before background drawers.
- Focused Python tests (75), Node (21), TypeScript, build, Ruff and mypy
  passed locally. Chromium still cannot start under macOS Mach-port
  restrictions; browser regressions await CI. Real interrupted-operation
  and appliance upgrade acceptance remain open. No app version bump,
  commit, push, merge or HAOS deployment. A future release needs a
  coordinated integration and companion app update for the new command.

### Session — 2026-12-31 / RP02.4 review release candidate 1.6.1

- Bumped the companion app to 1.6.1 for the graph/map lifecycle and UI
  review fixes; update the integration and app together. No map schema or
  archive version change, and no new map download is required by design.
- Addressed the PR #118 push-only TCX browser failure: calculate the
  sensor chart bounds and dispatch the pointer event on the same live SVG
  in one browser evaluation. Keep the existing visibility, cursor, marker
  and plaintext-download assertions; no retries or skipped assertions.
- Local lint/format (102 files), mypy (32 sources), TypeScript, build,
  21 Node tests and 75 focused Python tests passed. The TCX browser test
  could not launch locally due to the existing macOS Mach-port restriction;
  its regression and new dialog tests must pass in both CI workflows.
  Real HAOS update and production acceptance gates remain pending.

### Session — 2026-12-31 / RP02.5 app distribution foundation

- Started from main after merged PR #118 (`a34055d`), preserving local
  working changes outside the isolated development checkout.
- Added a deterministic store repository generator for the existing 1.6.1
  canonical app sources, retaining all options, backup exclusions, app slug
  and runtime files. Generated distribution contains software notices and no
  map/routing data. Local development ZIP is unchanged.
- Added explicit-dispatch native amd64/arm64 image build workflow, reusable
  full validation gate, optional maintainer-authorized version publication
  on main only, and separate store metadata publication instructions.
- Added packaging tests checking exact runtime/config compatibility and
  refusal to overwrite an existing destination. No repository creation,
  image publication, app version bump, host changes or migration performed.
- RP02.5 follow-up: validate both native image builds and redistribution
  obligations, publish store after public image verification, test distinct
  Supervisor slug migration with no artifact transfer or graph rebuild,
  implement admin-facing update controls, and run RP02.4.5 acceptance.
- Local validation: Ruff lint/format (104 files), mypy (32 sources),
  TypeScript, 19 focused Python tests and workflow YAML parsing passed.
  Docker daemon access was denied by the execution environment; actual
  image builds and CI are unverified.

### Session — 2026-12-31 / RP02.5.2 native builds and distribution notices

- Main `a192026` unpublished workflow 52922108040 completed successfully:
  source CI, hassfest, native amd64/arm64 builds, architecture checks,
  Python compilation and Bash syntax. No image was published.
- Downloaded and verified the pinned base index, both architecture manifests
  and all layer digests. Both contained Valhalla `266e7d5da` and identical
  package identities (188 Ubuntu packages). Build logs show exact versions
  for the two added packages, Osmium and Boost. The 190 binary packages
  map to 134 exact Ubuntu source publication pages; all advertise source
  archive links. All 385 distinct source-file URLs returned HTTP 200 after
  redirects; the dated evidence is included. Full archives were not downloaded
  or checksum-verified.
- Collected pinned upstream notices (Valhalla, prime_server, submodules,
  nanobind robin-map) and source references. The store bundle and Docker
  image now include the review records, and native build verification
  rejects any binary package version drift. No local ZIP or runtime change.
  Local Ruff, format and 20 targeted Python tests passed. The updated
  distribution build needs fresh CI and native verification before release.
- The maintainer approved the follow-up publication subject to passing CI,
  both native builds and public image verification. Publication remains
  pending these gates. No HAOS changes.

### Session — 2026-12-31 / RP02.5.3 offline migration

- PR #120 was merged at `7c71202`. Publication workflow 52927266689 attempt
  2 passed both native builds and GHCR publication; public image index
  `sha256:6b5b9dc2470dbfaa0473cdebd2010be6ecccd39451b4d048e82eb27afc6a773a`.
  TrackAtlas-Apps main published 1.6.1 at `f56d953`.
- Maintainer installed store 1.6.1 beside local 1.6.0 and updated integration.
  Screenshot showed six previously installed packages (about 4.52 GB) and
  6.38 GB free. Historical log showed 1422 graph tiles loaded, but no
  post-migration test or graph archive hash yet.
- Implemented standalone offline copy candidate with explicit Supervisor
  identity/configuration/stopped-state checks, source read-only mount guard,
  all-file hashes, active package manifest/selection checks, graph checks,
  space preflight, verified staging and no source mutation. Old app retained
  for rollback. Low space blocks copy. No new runtime or image required.
- Local tests cover synthetic success, all six packages and retained files,
  low disk, mismatched settings and checksum, symlinks, unresolved operations,
  interruption and offline Supervisor identity validation. Ruff lint/format
  (112 files), mypy (32 sources) and 38 focused Python tests passed (18 new).
  Real HAOS paths,
  command responses, image invocation and migration/rollback remain pending.
- Maintainer supplied the preferred settings-card design for software versions
  and data retention; preserve this visual reference for RP02.5.4. No UI
  changes in this migration slice. Public map data distribution remains
  separate. No HAOS changes or release authorized for this new slice.
- HAOS 18.4/Proxmox preflight succeeded on 2026-12-31 using
  `/mnt/data/supervisor/apps/data` and `ha apps info`. Local 1.6.0 retained
  Supervisor error state after successful stop; both Docker containers were
  absent, no running container directly mounted either app data directory,
  both apps had manual boot/watchdog disabled and their options matched.
  The store's already-generated 1.3 GiB cache was preserved separately
  by the maintainer. Preflight verified all six packages and 1,448 files,
  graph SHA-256 `30b83f5b851d230e7dde2116e781c4766a1653b829785b91e2efafce954939b3`,
  required 7,421,698,795 bytes and free 22,606,266,368 bytes (fits: true).
  Original cache remains intact. Copy, store startup, routing/map smoke
  tests, rollback and restart validation remain pending.
- Maintainer then completed the real offline copy (report `copied: true`).
  All 1,448 source and published target files matched, including all six
  packages and the same preflight graph SHA-256. No source was modified.
  Reported free bytes before copy were 22,606,188,544. Store startup,
  post-start checksums, routing smoke tests, rollback and restart remain
  pending.
- Store Valhalla 1.6.1 startup observed: the log reports loading all 1,422
  graph tiles. Supplied excerpt contains no graph rebuild or missing
  Digiroad/overview messages; missing traffic.tar warnings remain.
  Inventory screenshot confirms all six original version prefixes and
  enabled management, with 15.46 GB free. Post-start archive checksums,
  actual map/routing tests, rollback and HAOS restart remain pending.
- Maintainer confirmed all migrated map layers (sea, automatic relief,
  contours toggle, Digiroad surfaces/condition, gates/clusters) and
  Valhalla-backed road matching operate normally on store 1.6.1.
  Post-start host checksum comparison passed all six map archives and
  the original routing graph against local 1.6.0; graph also matched
  the preflight digest. Host filesystem reports 46.5 GiB capacity,
  30.2 GiB used and 14.4 GiB available. Rollback and HAOS restart remain
  pending; original app is retained.
- Real rollback test passed: maintainer restarted local Valhalla 1.6.0,
  confirmed all map packages and road matching work, and supplied a log
  showing the 1,422 routing tiles loaded. Only existing traffic.tar
  warnings were reported in the supplied excerpt. Repeat store startup
  and HAOS restart with only the store app enabled remain pending.
- Subsequent host checksum report again passed all six map archives and
  original routing graph, with 14.4 GiB available. The screenshot alone
  does not establish that the full HAOS reboot occurred, only store 1.6.1
  automatically started, or post-reboot map and matching tests passed;
  awaiting maintainer confirmation before accepting reboot/cleanup.
- Maintainer confirmed full HAOS reboot: only store 1.6.1 started
  automatically, local 1.6.0 stayed stopped, all map layers and road
  matching worked and no data download/graph build occurred. The post-reboot
  checksum report matches the original archives. The maintainer explicitly
  approved removal of local 1.6.0 and the separate 1.3 GiB quarantined
  store cache. Cleanup execution and final smoke test remain pending.
- Cleanup succeeded on the reference HAOS host. Supervisor removed
  `local_valhalla_finland` (1.6.0); the separately preserved 1.3 GiB
  quarantine was removed. Store `b14f2bd8_valhalla_finland` (1.6.1)
  remained started with auto boot and watchdog on. All six map archive
  SHA-256 values and the original graph SHA-256 matched before old app
  removal, after old app removal and after quarantine removal. Available
  space increased from 14.4 to 22.8 GiB (+8.4 GiB); capacity 46.5 GiB,
  used 21.8 GiB, utilization 49%. Maintainer confirmed the acceptance
  checks are in order. RP02.5.3 reference HAOS migration/rollback/reboot/
  cleanup acceptance is complete (8/8). No further cleanup is required.
- Remaining: review and CI of this development branch; RP02.5.4 software
  version and map package management UI; broader RP02.4.5 and production
  gates including measured provider requests/resource usage and physical
  failure-injection tests. No commit, push or release performed in this
  session.

### Session — 2026-12-31 / RP02.5.4 software version discovery

- PR #121 merged at `cf968de8f2e1be993cd60cef36e433d8d4dd7fec` after
  both Validate TrackAtlas workflows (52965325882 push and 52965352334
  pull_request), both checks and hassfest jobs, all steps and additional
  commit checks succeeded. Reference migration acceptance is now on main.
- Started separate branch `codex/rp02-5-4-software-versions`. Implemented
  read-only administrator-only version status endpoint and responsive
  settings accordion with independently displayed installed/latest versions,
  update/unknown/progress/ambiguous states and a manual refresh. All 12
  panel locales updated. No update service invoked or exposed.
- HACS identity is the immutable repository ID 1499202876 (verified with
  GitHub API and HACS native update entity source); Supervisor identity
  uses the exact official store slug and native version_latest entity
  key, verified against the pinned Home Assistant implementation and
  the reference HAOS migration. Never resolve by friendly name.
  Missing or disabled entity remains unknown; both visible local/store
  identities are ambiguous. Running manifest version is kept distinct
  from HACS's downloaded commit/tag. No external API call at runtime.
- Next: verified package retention summary, explicit native update action
  with freshness/authorization checks, redesign of map package dialog,
  real HAOS update preservation acceptance. No release or HAOS changes.
- Local checks: Ruff lint/format (114 files), mypy (33 sources),
  48 focused Python tests (10 new version-discovery cases), npm TypeScript,
  21 Node tests and build passed. Two new browser cases are present, but
  local Chromium failed to start (MachPortRendezvousServer permission
  denied) before either ran. Full local HA integration collection lacks
  SQLCipher; actual UI/browser and HAOS verification remain pending.
  The branch changes are uncommitted and not pushed.

### Session — 2026-12-31 / RP02.5.4 settings card and native update

- Completed the software versions card in the isolated development
  branch: two independently versioned software rows, green current/update
  treatment, explicit confirmation and a separate map-data retention
  summary (verified installed package count and archive bytes only).
  Unknown inventory is not fabricated. Updated all 12 locales.
- Added administrator-only native update dispatch, exact allowlisted
  registry identities, capability/idle and expected-version checks,
  final authorization and version recheck, bounded local package job
  verification, serialized TrackAtlas package/upgrade mutations, and
  sanitized job status. HACS receives the approved specific version;
  Supervisor is latest-only and the confirmation discloses that race.
  No software update, app installation, HA restart or map/graph change
  was performed on the actual HAOS host.
- Local validation: Ruff lint/format (114 files), mypy (33 sources),
  110 focused Python tests (18 software version cases), TypeScript,
  21 Node tests, and build passed. Four browser cases (admin visibility,
  cancellation and confirmed payload on narrow/wide layouts) were
  attempted, but Chromium failed at startup due to the local Mac
  MachPortRendezvousServer permission denial before any test ran.
  Full CI, responsive visual validation and real HAOS update preservation
  remain pending. No commit/push/release performed.
- Next: review and CI of this slice, then finish the separate map
  package management dialog layout and the measured HAOS software
  update acceptance. For real tests, avoid simultaneous external
  Supervisor/host changes or pending graph requests, and verify all
  six archive checksums and routing graph identity before and after.

### Session — 2026-12-31 / PR #122 browser regression correction

- PR #122's original push and pull-request validation runs (52969132226
  and 52969165312) passed hassfest and pre-pytest checks, but failed the
  existing map-framing browser case. Its closed-card selector included
  the new hidden administrator-only software card. Kept the expected
  visible card list unchanged, restricted the selector to visible cards,
  and explicitly asserted that the software card remains hidden in
  this non-administrator harness. No application behavior changed.
- Both CI workflows must be rerun and pass before merging; the original
  failure skipped the SQLCipher probe. Production HAOS remains unchanged.

### Session — 2026-12-31 / approved map and routing follow-ups

- PR #122 merged into main at 38fd52e65ce49a96d07c7a290efc624eab067d19
  after both Validate TrackAtlas runs 52971744214 (push) and
  52971751180 (pull request), all four jobs and all steps passed.
  Production HAOS software-update preservation acceptance remains open.
- Maintainer approved automatic Digiroad surface priority with OSM
  fallback, coverage moved to diagnostics, MML road barrier/gate
  enrichment and optional raster hillshade, and RP03–RP04 route
  avoidance preferences/verified exclusions. Requirements, official
  source references and validation boundaries recorded in DECISIONS.md,
  ROADMAP.md and ROUTE_PLANNING.md.
- Maintainer also approved optional MML aerial imagery (orthophoto)
  as an RP02 follow-up: regional resolution/storage pilot, independent
  offline package and selectable basemap. Do not use Esri World Imagery
  for offline redistribution under its standard terms.
- Resume with RP02.5.4 inventory layout, then plan the RP02 map
  follow-ups separately; no new dataset download, runtime change,
  build, release or HAOS action performed. Documentation-only
  changes prepared for a separate pull request with maintainer approval.

### Session — 2026-12-31 / repository-first Valhalla installation guidance

- Corrected VALHALLA_SETUP.md and the Local road matching setup UI to
  use TrackAtlas-Apps as the normal installation path. Removed ZIP
  download and country selection from that UI; country configuration
  belongs to the installed app. Retained the existing developer ZIP
  endpoint, store distribution pipeline and all runtime behavior.
- All 12 locales updated; existing local installations are explicitly
  warned not to uninstall or start both apps together. The verified
  offline migration covers 1.6.0/1.6.1 only; older local 1.0.0 upgrade
  path and production preservation acceptance remain unverified.
- Added browser coverage for the repository link, migration warning
  and absence of the download control in Finnish/English.
- Local checks: Ruff lint/format (114 files), mypy (33 sources),
  TypeScript, 21 Node tests, build and 38 focused Python tests passed.
  The two updated browser cases were attempted, but Chromium's local
  Mach-port permission denial prevented startup. CI verification
  remains required; no HAOS changes.

- PR #124's first push validation failed a legacy locale contract
  assertion referencing the removed roadSetupCopy key. Replaced that
  assertion with checks for the current app/repository names and absence
  of obsolete local-install guidance in every locale. Matching keys
  and placeholders are still checked. No runtime changes.

### Session — 2027-01-01 / RP02.5.4 map package inventory presentation

- Based the changes on `origin/main` at `a6ae54d` (PR #124 merged).
  The original local working tree contains unrelated uncommitted changes;
  used its own isolated checkout rather than switching/resetting it.
- Refined the existing administrator-only Map packages dialog, with sticky
  heading and refresh/close controls, free-space and verified installed
  archive summary, country grouping, responsive package cards, differentiated
  status/action treatments and bounded download progress. Kept all package,
  source, candidate, dependency and recovery information, existing setup
  instructions, operation confirmations and exact-version command guards.
  Reused theme tokens and translations; localized Finland using Intl region
  names. No package API, acquisition, graph, authorization or storage change;
  no new dependencies.
- Local validation: Ruff lint/format (114 files), TypeScript with cached
  compiler, 21 Node tests, frontend build and 2 package/locale Python tests
  passed. Browser checks cover 320/390/768/1440 widths, Finnish dark theme
  with text enlargement, sticky controls, refresh focus/scroll and progress;
  local Chromium cannot launch due to MachPortRendezvousServer permission
  denial. Responsive appearance and CI remain unverified. No HAOS change,
  commit or push was made.
- Next: verify the layout in CI and real HAOS, then proceed with the already
  approved RP02 map follow-ups separately. Production RP02.4.5 acceptance
  and measured software-update preservation remain open.
- Maintainer approved archiving the old local worktree and opening a separate
  PR from the verified main commit. The old worktree and its prior reconciliation
  files were archived locally with a verified Git bundle and file checksums;
  its original Git metadata was not writable in the execution environment.
- Repeated checks: mypy (33 sources), Ruff lint/format (114 files), TypeScript,
  21 Node tests and build passed. Package/public-map Python suite: 50 passed,
  6 could not bind their loopback test servers (PermissionError). No tests
  were modified to bypass the environment; full CI remains required.

### Session — 2027-01-01 / RP02 Digiroad surface display follow-up

- PR #125 (RP02.5.4) passed both CI validation runs and was merged into main
  at `a053925`. The available isolated checkout at `3ab75a7` has the same
  tracked contents as the merge, confirmed by GitHub commit comparison.
  Network and original Git metadata remain restricted; worked in a separate
  branch without modifying the archived old worktree.
- The local map preview now automatically applies recognized, accepted
  Digiroad fragment corrections to ordinary-road surface colors at zoom 10
  and above, including both directions of known OSM conflicts. No matched
  surface, mixed/unrecognized codes, matching rejection, missing package or
  mismatched/unbound base snapshot leaves OSM styling intact. Track grades,
  paths, road condition, routing and access remain independent. Existing
  schema 1 packages and their raw codes, original OSM values, conflict
  markers, matched source lists and manifest retrieval periods are unchanged.
- Replaced the surface checkbox with automatic styling and moved coverage
  to a collapsed, off-by-default map diagnostics section; closing diagnostics
  clears coverage. Updated all 12 locales and retained the surface-age
  warning and independent condition control. No package rebuild,
  download, dependency, persistent data or app update was requested.
- Added style/filter cases for both themes, recognized codes, conflicts,
  unknown/mixed codes, unmatched sources, excluded paths/tracks, and stale
  or unbound OSM snapshot. The missing-package browser regression checks
  that diagnostics stay hidden and the normal surface control is absent.
- Validation: 23 Node tests passed; TypeScript, build, JS module syntax,
  Ruff lint/format (114 files) passed; 7 targeted Python package/locale and
  Digiroad tests passed. The proxy loopback test failed to bind locally
  (PermissionError); the updated browser test could not start Chromium
  (MachPort permission denial). CI, actual map rendering at tile/fragment
  seams, real responsive UI and HAOS still need verification.
- Remaining acceptance gap: schema 1 provides accepted-match provenance
  and aggregate retrieval periods, not a verified per-observation surface
  measurement date or numerical confidence. A stale base snapshot is
  rejected, but the age of an individual surface observation cannot be
  established. No arbitrary age cutoff or claim that Digiroad is newer has
  been introduced. Confirm a freshness policy and source metadata before
  declaring this follow-up fully accepted; verify real map colors and
  diagnostic behavior in both themes. Do not start the next source pilot
  on the basis of unverified acceptance.

### Session — 2027-01-01 / RP02 MML barrier and fence-opening pilot

- PR #126 passed both CI runs (including the rerun of an intermittent
  existing browser test) and was merged into main at `b7833e7`. The
  isolated local checkout at `c89b534` has identical tracked contents,
  verified via GitHub compare (zero changed files). The direct fetch
  remains blocked by DNS. Continued on a separate local branch; no
  modification to the original archived worktree. The maintainer requested
  the next roadmap step; Digiroad real-rendering/freshness and RP02.4.5 HAOS
  gates remain open, not waived by this independent development pilot.
- Reviewed the current KMTK product description and 16.12.2026 source
  definitions. The successor uses `barrier` and `gate`; the latter can
  be a permanently open fence gap, so do not equate it with a closed road.
  Reviewed MML CC BY attribution and OSMF same-type layer share-alike
  guidance, and Fintraffic successor publication schedule. No new
  Digiroad closure dataset was verified.
- Added offline `build_barrier_pilot.py` for explicitly supplied public
  WGS84 GeoJSON exports. It bounds input and region size, retains raw
  source evidence/dates/hashes/counts and collapses only isolated
  compatible reciprocal pairs within the experimental 5 m threshold.
  Ambiguous, same-source, incompatible and boundary-near points remain
  separate. The local prototype accepts `--barriers`, shows a dashed
  regional boundary, count-based clusters, separate fence-opening and
  unspecified-obstacle icons, provenance details and the existing barrier
  visibility control. Outside the pilot boundary, no barrier markers
  are displayed in this mode. Normal preview and production integration
  unchanged. No new dependencies or combined dataset published.
- The existing public OSM overview contains 45,366 Finland barrier
  features, of which 303 are inside the existing Tervakoski/Riihimäki
  pilot rectangle (24.40, 60.68, 24.91, 60.87). This is an input count,
  not proof of real coverage. A synthetic CLI sample of six observations
  produced five markers (one candidate pair, two ambiguous and two
  single), 2,767 bytes before compression. No genuine MML observations
  were loaded, and the sample is not a coverage or precision estimate.
- Local validation: 12 pilot Python tests, 25 main Node tests, 15 existing
  experimental prototype/overview Node tests, MapLibre style-spec checks
  in both themes and both visibility states, Ruff lint/format (116 files),
  mypy (33 sources), TypeScript, build and diff checks passed. Added a
  dedicated pilot Python test step to CI. Initial root pytest import
  failed because experiment namespace modules require the repository
  on the Python path; placed the pilot tests alongside other experiments
  and ran with `python -m pytest`. Local Chromium launch still fails
  (MachPort permission denial); actual mobile/desktop rendering,
  interactive overlap details, local server operation and resource
  measurements not verified.
- Next: obtain public KMTK `barrier` and `gate` exports for the sample
  region using a supported delivery channel and record actual dates,
  schema and completeness; inspect real source points, match precision,
  coverage and visuals before a national package or subsequent pilot.
  The available API requires a key and the managed environment cannot
  fetch the sources directly. Do not invent counts or subtype codes and
  do not distribute the combined candidate pending licensing review.
  No commit, push or HAOS action performed.

### Session — 2027-01-01 / RP02 real MML regional source pilot

- Maintainer downloaded KMTK `barrier` and `gate` via the official beta
  API for (24.40, 60.68, 24.91, 60.87) on 2027-01-01. The local GeoJSON
  exports contain respectively 235 and 48 valid WGS84 points, all inside
  the rectangle, with unique feature IDs, KMTK IDs and coordinates per
  collection. The local acquisition metadata agrees with both counts;
  `numberMatched` is null for both. The downloader followed next links,
  but the retained files have no page-level evidence or authoritative
  totals; completeness cannot independently be confirmed. Keep the
  original separate exports and metadata outside Git. No API key stored.
- Observed barrier schema: `barrier_type_id`, `country_of_location_id`,
  `data_source_id`, `end_time`, `kmtk_id`, `start_time`, `version`,
  `version_end_time`, `version_start_time`. Gate has the same observed
  fields except `barrier_type_id`. Barrier subtype is null on 234 points
  and raw code 2 on one; both collections have raw data source code 1.
  No subtype or source-code meaning assumed without the verified codelist.
  Record lifecycle timestamps are in September 2026 (start and version
  start); they do not establish physical observation dates or current
  access. The API beta snapshot is not a live closure feed.
- Used the retained Finland schema-5 public base (built 2026-12-29,
  source replication 2026-12-28T21:21:02Z). The z12 overview from that
  base has 303 regional points but zero exported IDs. A z16 detail
  extraction across 6,768 tile positions found 303 points with unique
  IDs; both exports have the same regional input count. The nearest
  same-type detailed position for each overview point is within 0.83 m
  (not necessarily a one-to-one identity). Added bounded, repeatable
  `export_barrier_region.mjs` and detailed extraction in `overview-data.mjs`,
  no external downloads, dependencies or changes to the normal overview.
  The actual exporter reproduced the one-off detailed export byte for byte.
- Real z12 association: 586 observations, 516 markers, 70 candidate pairs,
  425 singles and 21 ambiguous observations. Preferred z16 association:
  586 observations, 515 markers, 71 candidate pairs (45 OSM–MML road
  barrier, 26 OSM–MML fence opening), 423 singles and 21 ambiguous
  observations (18 OSM, 3 MML gate). All 70 previously paired MML IDs
  stayed paired; one additional MML barrier was paired. There are 212
  MML-only display markers, not 212 confirmed new road obstacles; the
  candidate display count is 70.0% higher than OSM alone. Every original
  observation remains in the output, including ambiguous points. These
  are association candidates, not verified match precision or coverage.
  The 5 m threshold and generic marker policy remain unchanged.
- Detailed combined candidate is 273,856 bytes (23,386 gzip bytes, Python
  gzip default); retain only locally. No national size claim, routing
  inference or distribution. Round-trip verification confirmed all 586
  source IDs, input point coordinates and raw attributes exactly preserved.
  The real-data JavaScript schema and MapLibre styles passed in both
  themes and both barrier visibility states. Local validation: 12 pilot
  Python tests, 25 root Node tests, 26 prototype Node tests, TypeScript,
  build, Ruff lint/format (116 files), mypy (33 sources), and diff checks
  passed. Added locked prototype npm install/test steps to CI; CI itself
  has not run. The initial local TypeScript check lacked the executable;
  installed the existing lockfile offline and reran successfully.
- Preview server startup reached the loopback bind and failed with
  EPERM under the managed runtime. Actual mobile/desktop rendering,
  interaction, field validation and resource measurements still require
  a running local preview on the maintainer's computer. No production
  adoption, subsequent source pilot, Git commit/push or HAOS action.

### Session — 2027-01-01 / RP02 preview query-string fix

- Maintainer reached the local preview but the browser added
  `?utm_source=chatgpt.com` to the root URL, which previously returned
  HTTP 404. The development server now uses the literal request path
  without the query string in all allowlist checks and tile-cache keys.
  It neither decodes nor normalizes path segments and does not use query
  parameters to select files. Raw exports remain inaccessible.
- Actual handler regression checks cover the reported root URL, asset
  queries, query-based file selection and both literal/encoded traversal.
  All 26 prototype Node tests, server syntax and Git diff checks passed.
  The maintainer must restart the local preview process to load the fix;
  actual browser rendering is not yet confirmed. No commit or push.

### Session — 2027-01-01 / RP02 optional MML raster hillshade pilot

- Maintainer reported the barrier/port pilot works and its symbols look
  good, and explicitly requested the next roadmap step. Screenshot shows
  a working detailed map with barrier symbols and Digiroad status, but
  not the regional candidate notice or MML-specific provenance. Record
  the maintainer's report; do not infer independent proof of regional
  matching, completeness, dark/mobile acceptance or production approval.
- Reviewed approved RP02 scope and the current [MML Rinnevarjoste
  product](https://www.maanmittauslaitos.fi/kartat-ja-paikkatieto/aineistot-ja-rajapinnat/tuotekuvaukset/rinnevarjostus).
  The 8 and 32 m grayscale GeoTIFFs are derived from KM10, EPSG:3067,
  CC BY 4.0, not elevation measurements. Use the existing rectangle and
  source delivery date; the [file service technical description](https://www.maanmittauslaitos.fi/paikkatiedon-tiedostopalvelu/tekninen-kuvaus)
  lists sheet numbers or whole country for this product, not BBOX.
  Select covering sheets via Karttapaikka rather than downloading a
  national package or harvesting WMTS tiles. Acquisition is explicit,
  outside TrackAtlas and never required by runtime.
- Added `build_hillshade_pilot.py` and an optional development-only
  `hillshade.Dockerfile`. The builder validates bounded byte grayscale
  source sheets/CRS/resolution, mosaics with alpha, clips to the region,
  reprojects to EPSG:3857 and builds independent 256 px PNG MBTiles,
  then `pmtiles convert`/`verify`. Initial candidates: 8 m z8–13 and
  32 m z8–11 (native source resolution is distinct from rendered tile
  pixel size). Records source hashes, actual delivery date, tile counts,
  tool versions, build duration, archive size/hash, no credential.
  Existing tools only: GDAL CLI, go-pmtiles v1.29.1 pinned multiarch
  image; Debian bookworm build recipe. No runtime, HACS or HAOS changes.
- Preview `--hillshade CACHE` adds a fixed local raster layer above the
  land tint but below contours, water, roads, labels and barriers. It is
  default visible only when the package is explicitly supplied; separate
  checkbox, dark/light initial opacity, regional notice, CC BY attribution,
  checksum/header/zoom/bounds checks, only manifest and archive served.
  Two candidates are separate caches; restart preview with one or the
  other for comparison. No external tile requests, terrain-RGB or routing.
- Local runtime cannot resolve MML host and Docker socket access is denied;
  host GDAL and pmtiles commands are unavailable. The actual conversion
  pipeline/image, source nodata behavior, rendered seams, user review,
  archive sizes/CPU/RAM and nationwide estimates are unverified. Synthetic
  archive validation used the actual PMTiles reader and PNG fixture; the
  test does not substitute for MML delivery or GDAL conversion. Next:
  acquire only covering sheets for both resolutions, run the conversion
  locally, check both themes/overlays and measure resource costs before
  deciding a production package. Do not waive RP02.4.5 HAOS gates or
  prior surface/barrier limitations. No commit/push or distribution.
- Validation: 14 combined barrier/hillshade Python tests, 29 prototype
  Node tests, 25 root Node tests, TypeScript, build, Ruff lint/format
  (118 files), mypy (33 sources), and Git diff check passed. The Python
  tests validate source metadata and MBTiles PNG header/zoom contracts;
  the Node tests validate actual synthetic PMTiles reader/range handling,
  corrupt archive rejection and both themes with terrain and Digiroad.
  CI configuration includes the hillshade Python tests; CI not run yet.

### Session — 2027-01-01 / RP02 delivered hillshade inputs

- Inspected the actual L4241 (8 m, 4,301,040 bytes) and L42 (32 m,
  4,381,269 bytes) GeoTIFFs using Pillow, including decoded grayscale
  values. Both are 3000 × 1500, unsigned 8-bit single-band, LZW,
  EPSG:3067, NoData 0, decoded values 1–255. Their original extents
  in ETRS-TM35FIN are respectively (356000, 6738000, 380000, 6750000)
  and (308000, 6714000, 404000, 6762000). Both sidecars confirm
  TIFF, CRS, sheet ID and update timestamps 2025-03-03T04:59:22.382980Z
  and 2025-03-03T04:59:44.130973Z respectively; the actual delivery
  date is 2027-01-01, not a measured terrain date.
- L42 covers the agreed WGS84 pilot rectangle; L4241 covers part.
  The additional 8 m sheets for coverage are L4242, L4243, L4244,
  L4232 and L4234, based on the local sheet index. The maintainer
  asked to test with these two sheets first. Compare imagery inside
  the overlap; do not infer full-region size/cost from the two
  unequal inputs. Missing imagery is intentionally transparent.
- Builder now includes actual sheet bounds, optional sidecar file hash,
  sheet and update timestamp in the manifest, without requiring sidecars
  that were not supplied. Validates CRS, TIFF format, sheet ID and
  timezone for provided sidecars. Preview attribution now links CC BY
  4.0 and specifies modifications. Reviewed MML and Creative Commons
  terms; keep data rights separate from TrackAtlas software license.
- Real raster conversion and browser preview remain pending: Docker
  socket access is denied in this session and the required host CLIs
  are missing. The TIFFs and sidecars remain in Downloads, outside Git.
  Use the documented Docker commands on the maintainer's Mac for both
  resolutions. No additional downloads necessary for this first test.
- Validation after the metadata/attribution changes: 15 combined
  barrier/hillshade Python tests, 29 prototype Node tests, Ruff
  format/lint on the changed Python files, parsing both actual MML
  sidecars and Git diff check passed. The Docker conversion was not run.

### Session — 2027-01-01 / RP02 hillshade overview conversion fix

- Maintainer's terminal log confirms Docker image build success and
  both real TIFFs successfully passed source validation, VRT creation,
  Web Mercator warp (8 m: 2972 × 2268; 32 m: 743 × 568), PNG MBTiles
  creation and GDAL overview return status. Both then failed the
  strict complete-zoom check, before PMTiles conversion or publication.
  Neither output directory was created. Do not claim real visual success.
- The small raster extent is consistent with the GDAL MBTiles overview
  limit below a tile-sized image. Replace implicit `gdaladdo` with
  direct GDAL raster creation at each required zoom, bilinear at the
  finest level and average downsampling at coarser levels. Copy GDAL's
  encoded PNG tiles with unchanged TMS coordinates into the highest-zoom
  MBTiles database, update minzoom/maxzoom and keep full validation.
  No dependency, tile format, zoom contract or security change. Missing
  or wrong levels now report actual and expected zooms.
- Validation: 16 combined barrier/hillshade Python tests (including
  SQLite tile/metadata merge, wrong zoom and duplicate rejection),
  three hillshade Node tests, Ruff format/lint and Git diff check passed.
  Docker socket remains denied locally. The maintainer can rerun both
  commands with the existing image and mounted updated code; no rebuild
  or new downloads needed. Actual conversion, resource measurements
  and browser acceptance remain pending. No commit/push.

### Session — 2027-01-01 / RP02 real hillshade PMTiles validation

- Maintainer successfully reran both conversions. Inspected both
  delivered archives and manifests locally with the actual preview
  cache validator, PMTiles reader and Pillow PNG decoder. Archive
  SHA-256, byte sizes, PMTiles v3 PNG headers, bounds, tile counts at
  every zoom and the original source TIFF/sidecar hashes all match.
  Decoded every tile at 256 × 256; grayscale and grayscale+alpha only.
  No entirely transparent stored tile or corrupt PNG; partially
  transparent edge tiles are present at every zoom.
- 8 m L4241: 2,730,574 bytes, 2.18 s conversion (manifest, excluding
  initial container startup), z8–13 counts 1/2/4/11/23/61 (102 total).
  32 m L42: 479,431 bytes, 0.57 s, z8–11 counts 1/2/4/12 (19 total).
  GDAL 3.6.2 and go-pmtiles v1.29.1. Both use the agreed WGS84
  bounds and contain CC BY 4.0 provenance and delivery date.
- Verified raster pixels at longitude/latitude 24.65/60.78
  are fully opaque in both max-zoom candidates. At 24.85/60.72
  the 8 m candidate has no imagery while 32 m is opaque, as expected
  from incomplete sheet coverage. The sizes are not a like-for-like
  regional resource comparison; no nationwide estimate or package
  choice is justified yet.
- Attempted to start the full preview with the existing schema 5
  national OSM, contours, Digiroad, regional barriers and 8 m shade.
  OSM/Digiroad checksums and cache loading succeeded; the local
  execution sandbox denied listening on 127.0.0.1:8765 (EPERM).
  The maintainer must launch the preview from their Terminal; actual
  MapLibre rendering, theme/mobile usability, seams, toggle, visual
  contrast and user acceptance remain pending. Prototype Node tests
  29/29 and Git diff check passed. No source code change, commit or push.

- Maintainer's first browser screenshot displayed the older base preview
  (no Hillshade checkbox or MML pilot notice). Their terminal log confirms
  both new preview launches failed with EADDRINUSE on 127.0.0.1:8765.
  Local lsof independently identified Node PID 41402 listening on that
  port, with working directory in the archived original project checkout,
  which does not contain the hillshade module. Restart the old server
  from the active pilot worktree with the explicit --hillshade cache,
  then confirm /hillshade.json and the checkbox before evaluating contrast.
  This is a preview process conflict, not evidence of a raster defect.

- Maintainer supplied three subsequent screenshots demonstrating actual
  light-theme hillshade rendering at detailed, intermediate and wider
  map scales. The detailed/intermediate views show shaded relief with
  readable surface lines, contours and barrier symbols; water is not
  shaded. The wider view shows the expected abrupt edge of the regional
  raster, with the remainder of the basemap unshaded. No obvious tile
  seam is visible at screenshot scale. The screenshot crop does not
  identify the manifest resolution and the views are not a controlled
  8 m versus 32 m comparison. Record initial visual success, not final
  acceptance. Same-extent comparison, toggle, dark theme and mobile
  validation remain open. No source changes.

- Maintainer confirmed the first three screenshots were 8 m and supplied
  three 32 m screenshots (32 m attribution visible), including a close
  view, the complete regional footprint and an overview at z8.2.
  The coarser imagery visibly renders relief while contours, roads and
  barriers remain legible; no obvious corrupt tiles or seams are visible.
  At close scale the shade is smoother than the 8 m example. The
  maintainer considers the finer resolution to add no practical value.
  Prefer 32 m (z8–11) as the candidate for subsequent validation.
  The views are not pixel-aligned A/B measurements and do not establish
  performance, full-country size, dark-theme or mobile acceptance.
  Retain both conversion paths and artifacts for reproducibility;
  no production defaults, distribution, source code or git changes.

### Session — 2027-01-01 / RP02 Finland 32 m hillshade preparation

- Maintainer explicitly selected 32 m, confirmed dark theme and mobile
  views are OK. Record maintainer acceptance, not independent device QA.
- Estimated national size from measured regional 479,431-byte archive:
  projected pilot area 2,459.43 km² (Web Mercator); existing local
  Finland OSM administrative multipolygon 2,072,029.98 projected km²,
  factor 842.48 (403.91 MB); enclosing rectangle factor 1595.73
  (765.04 MB). These are compression-density scenarios, not a confidence
  interval or measured nationwide size. Provisional installed budget
  1 GB. Old 2019 KM10 source index has 122 parent 32 m sheet codes;
  source TIFF L42 4,381,269 bytes implies approximately 0.53 GB
  at equal compression. The current delivery list and size are unknown.
- Added explicit `--finland` development conversion and manifest
  status `finland-preview` only for 32 m with fixed rectangle
  (19.0,59.4,31.7,70.2), z8–11, 100–256 unique sheet names,
  2 GiB source/archive limits, 50,000 tiles, 12 GiB scratch floor.
  The broader count/size limits apply only to national mode.
  Existing regional limits and optional 8 m developer recipe retained.
  Country preview validates its manifest and complete archive hash
  separately; national shade does not force initial zoom to a region.
  Intermediates are removed after consumption. Source data, independent
  map inventory, production package installation and release gates
  remain unchanged. No new dependencies.
- National delivery is missing and Docker is not accessible from the
  local session. The actual conversion, completeness/coverage, national
  rendering, CPU/RAM, final size and HAOS acceptance remain pending.
  Next: maintainer downloads national 32 m TIFF + metadata from
  Karttapaikka and runs documented offline Docker build; validate before
  adopting a production package or starting orthophoto work.
- Validation: 18 combined barrier/hillshade Python tests, 30 Node
  prototype tests, Ruff format/lint on changed Python files and Git diff
  check passed. The new server validator also accepted both existing
  real regional archives. The local Downloads volume had 77 GiB free.
  No commit, push or production changes.

### Session — 2027-01-01 / RP02 Finland 32 m delivery inspection

- Karttapaikka allowed at most 100 sheets per order; the maintainer's
  screenshot showed 120 selected nationwide. Two delivered ZIPs contain
  30 and 90 GeoTIFFs, respectively. All 120 unique sheets are extracted
  in `Downloads/TrackAtlas-MML-hillshade/finland-32m`, byte-for-byte
  CRC/size matching the ZIP directory entries. No extra/missing or
  duplicate delivery entries; 288,187,530 bytes extracted.
- Opened and decoded all 120 GeoTIFFs with Pillow: 3000 × 1500,
  unsigned 8-bit single-band grayscale, EPSG:3067, 32 × 32 m,
  LZW, NoData 0; 120 distinct sheet extents. Aggregate bounds
  E20000–788000, N6570000–7818000. The historical 2019 KM10
  parent index also contains K23 and K24, not in this current
  120-sheet delivery; do not infer missing current sheets solely
  from that different historical product. No separate metadata
  sidecars were supplied in either national ZIP. Preserve actual
  delivery date 2027-01-01 and GeoTIFF-derived provenance without
  inventing source update dates.
- The intended national output directory does not exist and 77 GiB
  free on the Downloads volume exceeds the 12 GiB scratch floor.
  All supplied input sheets are valid; national conversion and
  rendered geographical coverage are still pending. Docker remains
  inaccessible from the session; maintainer will run the existing
  image with the updated mounted builder. No code change or commit.

### Session — 2027-01-01 / RP02 real Finland 32 m PMTiles inspection

- Maintainer successfully built national raster with GDAL 3.6.2 and
  go-pmtiles v1.29.1. Actual archive is 240,349,381 bytes
  (240.35 MB / 229.21 MiB); conversion took 160.9 s (manifest).
  The earlier 400–800 MB area-density estimate was conservative;
  use the measured result for this candidate rather than extrapolation.
- Preview's actual cache validator accepted file length, SHA-256,
  PMTiles v3 PNG header, bounds and zoom range. All 120 original
  TIFF source hashes match the manifest; actual delivery 2027-01-01.
  The actual PMTiles reader enumerated and Pillow decoded every
  addressed tile (7,686; z8:120, z9:410, z10:1,491, z11:5,665).
  Every tile is 256 × 256 grayscale PNG; 6,624 L and 1,062 LA
  (transparent edges), no entirely transparent stored tile or
  corrupt raster. Header bounds agree with the fixed Finland extent.
- Sampled opaque pixels at z8 and z11 in Helsinki, Turku, Åland,
  Tampere, Tervakoski, Joensuu, Vaasa, Oulu, Kuusamo, Rovaniemi,
  Ivalo, Utsjoki, Kilpisjärvi and Käsivarsi; test point outside the
  declared rectangle has no tile. These are representative sample
  checks, not exhaustive geographic coverage or seam validation.
- Next: maintainer launches national preview with Finland shade,
  existing contours and Digiroad. Omit the regional MML barrier
  candidate for the national coverage test; ordinary OSM barriers
  remain present. Check northern/coastal details, sheet transitions,
  dark/light and mobile. Real HAOS resource, backup/restore and
  independent package lifecycle acceptance remain mandatory.
  No commit, production package or push.

### Session — 2027-01-01 / RP02 relief regression and orthophoto preparation

- Maintainer confirmed national 32 m hillshade renders well. This is
  visual approval of the development candidate, not HAOS package lifecycle
  acceptance. The measured national archive remains 240,349,381 bytes.
- Maintainer noticed missing elevation coloring in the standalone pilot.
  The approved HAOS relief style was never wired into this separate preview.
  Restored it through an explicit `--relief CACHE` option, with the same
  always-visible palette and opacity in both themes, below hillshade and
  contours, water, roads and labels. Actual existing 3,495,659-byte relief
  PMTiles passed the new size/hash/vector-header validator; no rebuild
  or new download is needed. Browser visual retest is pending.
- Prepared the independent orthophoto experiment: bounded Tervakoski
  rectangle, native RGB JPEG2000 inputs, four nominal resolutions,
  PNG transparency, independently versioned manifests and optional local
  aerial-map toggle. No actual orthophoto sheets have been supplied or
  converted yet. Compression comparison and real resource/render tests,
  source photography dates and coverage remain open. No production changes.
- Validation: 24 focused Python tests and 33 prototype Node tests passed,
  including palette parity with the HAOS style, layer order, opt-in and
  manifest guards. Ruff lint passed for the new Python files. No commit.

### Session — 2027-01-01 / RP02 orthophoto input selection

- Maintainer confirmed the restored elevation tint and 32 m hillshade
  render well together. Standalone visual acceptance recorded; HAOS
  resource/lifecycle validation remains pending.
- Orthophoto pilot uses the existing 8 m hillshade sheet L4241's
  EPSG:3067 bounds (356000–380000 E, 6738000–6750000 N), and the
  official TM35 1:10,000 subdivision. The fixed pilot rectangle
  intersects four 6 km sheets: L4241E, L4241F, L4241G and L4241H.
  Request the latest natural-color Ortokuva JPEG2000 files and
  associated metadata through Karttapaikka. Confirm delivery and
  coverage against real source metadata before conversion.
- No new implementation or commit; awaiting source JP2 delivery.

### Session — 2027-01-01 / RP02 real orthophoto input inspection

- Four JP2 sheets delivered to `Downloads/TrackAtlas-MML-orthophoto/source`
  (2027-01-01): L4241E 107,962,291 bytes, L4241F 107,470,279 bytes,
  L4241G 107,981,769 bytes, L4241H 107,981,384 bytes. Total
  431,395,723 bytes (411.41 MiB). All four file SHA-256 values were
  computed, and JP2 box lengths agree with the actual file sizes.
- JP2 embedded GML and GeoTIFF UUID both specify EPSG:3067 and
  0.5 m pixel spacing. All four are 12,000 × 12,000 RGB images;
  Pillow/OpenJPEG decoded each at reduced 1:8 resolution successfully.
  The four adjacent sheets cover E 368000–380000, N 6738000–6750000,
  containing the whole fixed pilot rectangle. No separate metadata
  sidecars or capture dates supplied; do not infer photography dates
  from the delivery date. Full GDAL conversion remains to be tested.
- Host reports 76 GiB free disk space. Maintainer will run the existing
  Docker conversion image sequentially for 4/2/1/0.5 m PNG baselines;
  source remains read-only to the builder and outputs separate.
  No implementation change, commit, or production packaging.

### Session — 2027-01-01 / RP02 real orthophoto PNG candidates

- Maintainer built all four variants with GDAL 3.6.2 and go-pmtiles
  v1.29.1. Measured archives and recorded conversion duration:
  4 m z8–14: 2,265,426 bytes, 32 tiles, 3.21 s;
  2 m z8–15: 8,409,427 bytes, 104 tiles, 5.84 s;
  1 m z8–16: 32,608,226 bytes, 328 tiles, 12.92 s;
  0.5 m z8–17: 125,719,538 bytes, 1,165 tiles, 40.49 s.
- Actual preview cache validator accepted each archive's size, checksum,
  bounds, PNG PMTiles v3 header and zoom range. Source sizes and hashes
  match all original JP2 files in all four manifests. Enumerated all
  1,629 addressed tiles through the real PMTiles reader; Pillow decoded
  every PNG as 256 × 256 RGB/RGBA with no entirely transparent tile.
  At each variant's max zoom, 25 representative interior points had
  opaque pixels, including across source-sheet boundaries. Sample checks
  do not prove exhaustive geographic or visual seam quality.
- Next: visually compare all four archives at the same map scale and
  location using `--orthophoto`, switch between standard and aerial
  maps, verify other overlays, light/dark/mobile, render cost and
  imagery quality. PNG is a baseline; compression comparison,
  production package lifecycle, source capture dates and HAOS
  resource/acceptance remain pending. No commit.

### Session — 2027-01-01 / RP02 orthophoto experiment closed

- Maintainer reviewed all four real aerial-map variants. 4 m was coarse,
  2 m improved readability, and finer imagery provided mainly close-zoom
  detail. The 2 m PNG archive extrapolates to roughly 167 GB for Finland
  excluding seawater; this is a simple area estimate, not a measured
  national size. Maintainer explicitly rejected aerial imagery due to
  storage requirements. Do not implement even regional aerial packs or
  continue with compression experiments.
- Removed the experimental JP2 converter, aerial map style, preview
  flag/routes/controls and corresponding tests/CI step; retained the
  separate relief/hillshade layer-order test. The existing base map,
  contours, 32 m hillshade, Digiroad and barriers are unchanged.
  Local downloaded source and generated archives are preserved outside
  the repository. ROADMAP, DECISIONS, ROUTE_PLANNING and preview README
  reflect the closed experiment; historical measurements remain here.
- Validation: 18 focused Python tests and 31 prototype Node tests passed;
  Git diff whitespace check passed. No commit, push or production changes.

### Session — 2027-01-01 / RP02 PR preparation

- Reviewed the accumulated RP02 MML barrier/gate and 32 m hillshade
  experiments, relief restoration and orthophoto rejection as one
  development-only change set. Source raster/GeoJSON/PMTiles files are
  excluded; no production installer or routing change.
- GitHub comparison confirms PR #126's merged main has identical tree
  content to the local branch base c89b534 (one merge commit ahead).
- Local Ruff lint/format (118 files), mypy (33 files), frontend type check
  and build, 18 focused Python, 25 frontend Node and 31 prototype Node
  tests passed. Full pytest could not collect five SQLCipher-dependent
  test modules because the available local venv lacks `sqlcipher3`;
  full CI including encryption tests and HAOS acceptance remains required.
  Local git fetch failed due to restricted network/DNS.

### Session — 2027-01-01 / Frontend cache and inventory country label

- PR #127 was merged to main at `e913e6c`. GitHub comparison confirms
  the clean local `6840d37` checkout has identical files (one merge
  commit behind); local fetch is blocked by DNS/network permissions.
  Created `codex/frontend-cache-versioning` in that isolated checkout.
- Maintainer confirmed that cache bypass, not HAOS restart, restored the
  updated inventory on the second instance. Register an allowlisted
  content-fingerprinted asset generation at HA setup; all relative
  frontend dependencies, lazy inventory/preview, MapLibre/PMTiles,
  styles and locale resources follow that generation. No change to
  public map artifacts, API, vault or acquisition. Translate the country
  label explicitly in all twelve supported locales.
- Tests: frontend TypeScript check, build, 25 Node tests, locale key and
  placeholder parity test, Ruff lint/format (118 files) and mypy (33 files)
  passed. Added a version-fingerprint regression and extended HA asset
  lifecycle test; local execution blocked by missing SQLCipher and loopback
  bind permission. Targeted Playwright checks could not start Chromium
  (Mach port permission denied). CI and actual HAOS update confirmation
  remain required.
- Maintainer proposed settings badges for available map package updates.
  Existing inventory compares installed versions with staged local
  candidates and a locally provisioned, administrator-pinned release
  catalog. No production catalog or automatic discovery is available
  yet. Proposed separate follow-up: count distinct installed packages
  with an eligible different candidate (not uninstalled optional packages
  or rollback versions); display on settings and Map packages entry,
  respect existing admin/unlock and offline/opt-in policy, refresh from
  validated inventory and clear stale counts. Do not fetch/map-download
  automatically or claim awareness of new source releases. Confirm
  behavior for blocked updates and catalog publication before implementing.

### Session — 2027-01-01 / PR #128 CI repair and update indicator acceptance

- PR #128 at `713ecaa`: CI checks failed only in 12 browser tests
  (830 passed, one skipped); hassfest passed. Direct test imports of
  poster, route-colors and activity-map still requested unversioned paths.
  All direct test imports now use the same test generation as the
  packaged panel; no test assertions or production code weakened.
  Ruff and diff checks pass; repeat full CI before merging. Local
  Chromium remains blocked by the previously recorded host restriction.
- Maintainer approved the update indicator concept, explicitly including
  the map workspace wrench as the first entry point. The same count is
  propagated to the corresponding settings section and Map packages
  launcher; zero is hidden. Separate implementation after this PR.
  Current catalog is a local, pinned manifest; distribution, trusted
  automatic catalog refresh and offline behavior still require a
  reviewed design before claiming automatic awareness of releases.

### Session — 2027-01-01 / Reduce supported languages

- Maintainer approved Finnish, Swedish and English as the only supported
  languages, ahead of the separate map-package update notification and
  package-description work. PR #128 merged at `05392a6`; GitHub comparison
  showed no file differences from its head `64c24ca`. Local Git fetch was
  blocked by DNS, so this focused branch starts from that identical tree.
  The separate update-discovery documentation branch is preserved.
- Removed the nine other frontend and native HA translation resources,
  language choices and flag icons. Retained automatic HA language selection
  and English fallback. The existing public asset allowlist now includes
  only three language catalogs. Integration startup migrates unsupported
  explicitly saved legacy and per-user options to English without changing
  other options; the API rejects unsupported new selections. No changes
  to activity/vault data, encryption or map artifacts.
- Updated the specification, roadmap, UI/development guidance, decisions
  and test coverage. Added migration, removed-resource, fallback and
  language-picker regression checks.
- Validation: Ruff lint/format, mypy (33 files), frontend TypeScript check
  and syntax build, 25 Node tests, and six locale/native translation
  tests passed. Integration migration and asset-fingerprint tests could
  not run successfully because local Python lacks SQLCipher; Chromium
  did not launch due to Mach port permission denial. Full CI and live
  HAOS verification remain required.
- Next: merge this focused PR after CI, then continue approved compatible
  map-package update notifications and localized package descriptions.

### Session — 2027-01-01 / RP02 compatible update discovery requirements approved

- Maintainer approved independent signed catalog discovery, multiple
  releases, backend compatibility constraints including TrackAtlas and
  Valhalla versions, eligibility before notification and revalidation
  before acquisition/installation. Also approved the shared wrench,
  settings and map-package update indicators.
- Recorded the implementation boundary, requirements, test plan and new
  mandatory RP02-A04 gate in ROADMAP, DECISIONS, ROUTE_PLANNING,
  ACCEPTANCE and TESTING. Prepared this documentation on a separate
  branch based on PR #128 head; wait for PR #128's merge, sync/rebase
  to clean main, then implement the update-notification PR.
- Still unimplemented: automatic trusted catalog refresh, multi-release
  compatibility selection, backend eligibility and shared badge UI.
  No distribution host, signing credentials or map release published.
  Existing local pinned catalog remains unchanged. No production code
  or test execution required for this documentation-only step.

### Session — 2027-01-01 / RP02 map package update notifications and descriptions

- Language reduction PR merged; work continues on a separate branch
  from its identical source tree, with the approved discovery requirements
  retained. Existing dirty project worktree is not modified.
- Added localized concise descriptions of each of the six supported
  map packages (English, Finnish and Swedish), including package benefits
  and limits. No changes to map rendering datasets or imported activity data.
- Implemented opt-in signed metadata discovery in the companion source,
  compatibility and ordered-release selection, no-network local workflow,
  exact-version confirmation and publication revalidation. Both local
  verified newer releases and remote releases contribute to a single
  deduplicated actionable count. Older/unknown local candidates remain
  explicit manual replacements. The count is displayed on the map wrench,
  Map settings and Map packages launcher, and cleared on lock/session change.
- Validation: 51 public-map tests passed (including real OpenSSL signature
  checks, expiry, replay, version ordering, deduplication and local
  publication revalidation). Six public-map HTTP tests and one existing
  software-version HTTP test stopped at local socket permission denial;
  22 other package/app-distribution/software-version tests passed.
  Frontend TypeScript check, syntax build and all 25 Node tests passed.
  Browser regression tests added for 390 and 1440 widths; both stopped
  at Chromium launch due to sandbox restrictions, not a validation pass.
- No new third-party dependencies, production host, signing credentials
  or artifacts. No app release/tag or software version increment.
  RP02-A04 and actual HAOS/browser/CI acceptance remain open. Next:
  validate the PR in CI, then verify the companion build on real HAOS
  with synthetic signed releases before distributing actual datasets.

#### PR #130 CI correction (2027-01-01)

- CI run 484: 836 tests passed, one failed and one was skipped.
  The legacy downloaded app archive intentionally sets selected countries;
  the new Dockerfile COPY of config.yaml exposed an incorrect byte-equality
  expectation in the archive test. Compare the entire parsed manifest with
  the expected country override instead; retain byte equality for all other
  copied runtime files. No runtime or configuration change.
- Local targeted map-cache and app-distribution tests: 20 passed.
  Ruff lint and format checks passed for the changed test. Full CI rerun
  remains required; no release or merge performed.


### Session — 2027-01-01 / approved RP02 follow-up sequence

- Recorded remaining ordering, the accepted national 32 m hillshade
  candidate, and the 2026 pavement dataset pilot with subsequent 2027
  refresh. Source layer families, year rollover and completeness checks
  are documented; publisher declares CC BY 4.0, distribution review open.
- Maintainer requested replacing Local map (test) with the full map
  workspace early. Documented the approved dedicated RP02 UI PR after
  hillshade, before pavement pilot; actual route editing remains RP03.
- Documentation only; prepared in a separate worktree based on the
  pending notification PR, leaving that PR untouched. Synchronize from
  clean main after its merge before implementation. No production change,
  downloads, release, or publication in this session. Live WFS access
  from the execution environment failed DNS resolution; source metadata
  was checked through public web documentation.

- Maintainer approved the updated ordering. PR #130 is still open and
  CI is in progress; wait for its merge before starting production
  implementation from clean main. The national hillshade preview remains
  locally available, with PMTiles v3 header and matching archive size and
  SHA-256, 120 source sheets and 7,686 manifest tiles. The three reported
  pavement downloads could not be located in the expected Downloads
  directory; their content is not yet verified.

- Maintainer specified the initial Route planner UI exclusion list:
  activity shortcut group, filter ribbon, activity-list launcher and
  lower-left history summary. Documented mode-specific behavior and
  retained shared settings/lock/navigation. Future editor controls are
  intentionally not defined here. Documentation only; no UI implementation.

#### 2026 pavement source download verified (2027-01-01)

- Maintainer downloaded all three national annual WFS collections.
  Verified local manifest counts, sizes and SHA-256 for 4,180 road paving,
  471 walking/cycling paving and 32 paved-road-to-gravel features
  (4,683 total, 6,123,477 GeoJSON bytes). All had unique feature IDs
  within their respective datasets, nonempty LineString/MultiLineString
  geometries and finite in-range WGS84 positions (51,359 total). This is
  structural validation, not a road match or a coverage guarantee.
- All 4,683 schedule-update dates were in 2026; 11 road-paving features
  have 2027 start/paving dates despite the source collection's 2026 title.
  None of the 32 gravel-conversion features has populated start or
  completion dates. Do not infer completion or drop cross-year records.
  Retain the source collection year separately from attribute dates.
- Raw GeoJSON and download-manifest.json remain outside the repository
  under Downloads/TrackAtlas-Vaylavirasto-2026. Pilot conversion and
  production package implementation remain pending. PR #130 is still
  open; corrected CI run 486 is in progress. Hillshade production work
  remains gated on its merge and a clean main branch.

- Compared the actual GeoJSON source feature fid 369 with the maintainer's
  Suomen väylät screenshot: all shown pavement feature attributes match.
  Verified that all 32 gravel-conversion features retain road-address,
  location, lane length, work method and source update fields despite
  missing schedule dates and contract IDs. Maintainer approved showing
  available feature information without requiring dates; documented
  clickable offline details and partial-record acceptance in
  ROUTE_PLANNING.md. UI implementation remains part of the future pilot.

- Maintainer approved direct source updates for the optional pavement
  works/change package. Updated ROADMAP.md, DECISIONS.md and
  ROUTE_PLANNING.md to replace the central artifact plan for this package
  alone with owner-controlled local nationwide WFS refresh, validated
  snapshots, offline fallback, freshness and year rollover. Daily opt-in
  schedule is a proposal pending provider/resource validation. No runtime
  changes; retain the agreed hillshade/UI/pavement sequencing.

### Session — 2027-01-01 / first relief distribution pilot

- PR #130 merged; started a separate clean-main worktree at 61e4567.
  Maintainer prioritized a private relief-only distribution pilot and
  requested a new-user-focused Valhalla setup guide. Removed historic
  local-to-store migration instructions from VALHALLA_SETUP.md, preserving
  the migration implementation and historical acceptance records.
- Added a local-only publisher preparation script and regression test
  covering real P-256 signing, catalog verification, capability selection,
  archive acquisition and installation with synthetic bytes and an
  injected HTTP transport. Actual archive bytes, live HTTPS and HAOS UI
  acceptance remain unverified. No new dependencies or published artifacts.
- The original relief package was not found on the development machine.
  Recover the original matching pair from the HAOS import share and
  establish a private trusted HTTPS origin; the maintainer confirmed no
  suitable host is currently available. Companion image build and actual
  HAOS acceptance remain pending.

- Validation: 52 public-map tests passed, including the new relief pilot;
  six existing HTTP tests stopped at the sandbox's loopback socket bind
  restriction (PermissionError). Ruff lint, format and git diff --check
  passed. No live HTTPS test and no production acceptance claimed.

- Maintainer copied the original relief pair. Verified 3,495,659 bytes
  and exact manifest SHA-256 df8a4a7c66f998583d7f1203c675bd6b03faccd7b97cfd638ccd942601e72e5a.
  PMTiles v3 vector archive has 2,091 addressed tiles; existing overlay
  inspector passed Tervakoski, Halti, Rovaniemi and outside-Finland
  samples. Prepared and verified a private sequence-1 P-256 signed
  catalog and immutable archive path outside the repository. No upload.
  The signing key is stored privately outside the served directory.
  Installed the actual archive through the signed-catalog download and
  installation code into an isolated temporary cache using an injected
  transport reading the prepared files. Verified the installed SHA-256,
  license and absence of unrelated package downloads. This is not a live
  HTTPS or HAOS UI test; those remain the next acceptance steps.

- Prepared a disposable LAN HTTPS test bundle outside the repository at
  the maintainer's request: short-lived private test CA and server
  certificate with trackatlas-pilot.home.arpa DNS SAN, Nginx static
  configuration, and a distinct local Supervisor app build context.
  The latter uses the unchanged public_map.py from main, trusts the pilot
  CA via SSL_CERT_FILE only inside the test container, omits the share
  mount and starts just the map service (no routing graph build). Keep
  production Valhalla stopped while testing the conflicting loopback port;
  retain its data and disable its watchdog/autostart temporarily.
  Verified certificate chain, TLS key match, SAN and byte-identical map
  service source. Docker API is inaccessible in the execution sandbox;
  maintainer must run the host and HAOS steps. Actual HTTPS download,
  installation via UI and restart have not yet been observed.

- Maintainer verified LAN HTTPS catalog GET with the private CA, HAOS DNS
  resolution, and test-app startup after stopping store Valhalla 1.6.1
  (both use port 8003). First inventory displayed no free bytes and old
  frontend strings. Found that the test-only entrypoint skipped the
  standard map_cache.py startup; confirmed an empty cache reports
  free_bytes=None until initialized. Corrected the disposable app to
  0.1.1, running the existing map_cache.py before public_map.py. Verified
  initialization with a temporary directory. No production code change.
  Check the running integration and browser resources are from merged
  PR #130; actual signed catalog eligibility and UI install still pending.

- Real HAOS pilot: after updating the integration and disposable
  companion app, inventory reported 24.88 GB free and only the signed
  relief candidate. Maintainer explicitly selected Download and install.
  Nginx reported catalog GET 200 (1,328 bytes) and one archive GET 200
  (3,495,659 bytes, full expected digest in the immutable path).
  UI reported successful package change, installed relief version
  df8a4a7c66f9, one installed package (3.5 MB), CC BY 4.0 provenance and
  all other packages missing. No production publication. Restart
  persistence, offline behavior and rendering remain to be checked.

- Maintainer confirmed restart persistence both with HTTPS origin running
  and with it stopped. Prepared private catalog sequence 2 signed with
  the same pilot key. Release 2 is a metadata-only PMTiles repack of the
  identical 2019 source and unchanged tile bytes (3,495,707 bytes,
  SHA-256 cf36761463fcf7167ceabb8de439ab595cbd4050cd2f54c38d0627b716bfa52a).
  All four representative tile tests passed, with 2,091 addressed tiles.
  Preserved sequence 1 evidence and both immutable artifact paths; the
  private site now serves sequence 2 with both release records. Confirmed
  against an isolated cache holding release 1 that the production
  selection logic yields exactly one eligible update. Real HAOS update
  notification, explicit installation and rollback still pending.

- Maintainer verified all three notification badges show one update in
  real HAOS and the package card identifies the installed release 1
  and available release 2. Updated the remote action label to reuse the
  existing localized Update text for a confirmed installed-package update;
  first installs retain Download and install. The operation and approved
  version parameters are unchanged. Extended the inventory DOM regression
  to cover both labels and exact download commands. All four targeted
  inventory Node tests passed.

- Real HAOS update succeeded: signed sequence-2 catalog GET 200
  (2,532 bytes), followed only after confirmation by release-2 archive
  GET 200 (3,495,707 bytes). Confirmation displayed the exact old and
  new short versions, HTTPS origin, transfer and free-space requirements.
  UI reported successful package change, one installed package, active
  version cf36761463fc and retained previous version df8a4a7c66f9
  available for restoration. Other five packages remained missing.
  Verify badge disappearance and actual rollback before closing the pilot.

- Maintainer confirmed all three update badges cleared after installation.
  Restore previous version succeeded: active df8a4a7c66f9, retained
  cf36761463fc, exactly one available update on all three buttons again.
  Nginx logged no new requests during restoration. The private relief
  end-to-end install/update/restart/offline/rollback workflow is accepted
  on the reference HAOS. Actual protection/failure scenarios, map
  rendering with the base map, broader RP02 acceptance, public distribution
  and companion release approval remain separate open gates. Frontend
  label correction: all 25 Node tests, TypeScript and build checks passed.
  Next: land this focused pilot/documentation PR, then implement the
  national 32 m hillshade production package from updated main as agreed.


### Session — 2027-01-01 / RP02 national 32 m hillshade production support

- Started from updated main after merged PR #131 (4a13a63). Added the
  seventh optional package, `finland.hillshade`, with strict national
  raster manifest/header validation, independent lifecycle, authenticated
  version-pinned reads, catalog compatibility, migration recognition and
  Finnish/Swedish/English package descriptions and layer control.
- Preserve the accepted elevation tint and independently toggle the
  default-on 32 m raster in light/dark themes. Existing installations
  without hillshade continue to use their existing map style. Older
  integration clients retain the six-row inventory.
- Actual national artifact copied into an isolated temporary cache using
  the production installer, with full size and SHA-256 verification:
  240,349,381 bytes, SHA-256
  `639e972edc8b9fb46ac40b2ac3ce03a8b78f76587fdacf81fde011a0d4e646f8`.
  Inventory reported installed. Temporary copy removed after the test.
- Public distribution, companion release and real HAOS installation,
  light/dark/mobile rendering and performance acceptance remain open.
  Next approved focused task after this PR: full-screen Route planner
  workspace replacing the test dialog, before the pavement pilot.
- Validation: 80 focused public-map/migration Python tests passed,
  36 additional package/cache/software-version tests passed, and all
  26 frontend Node tests, TypeScript, build, Ruff lint/format and Git
  diff checks passed. Eight public-map HTTP tests and one software
  version HTTP test could not bind a loopback socket in the restricted
  development environment (PermissionError); these remain CI gates.

- Hillshade PR CI run 492: Hassfest, Ruff, mypy, TypeScript, Node,
  build and prototype checks passed; the main Python suite reported
  847 passed, one skipped and three failures. The software-version
  storage summary incorrectly required seven inventory rows, hiding
  valid six-package inventories on older companions; it now accepts
  both supported inventories while rejecting unknown, duplicate and
  incomplete rows. Browser regressions cover both versions at 390
  and 1440 px, including the installed hillshade size. The proxy test
  now expects JSON for the hillshade status and continues to require
  binary content for archive ranges. Local Ruff, TypeScript, Node
  (26 tests), build, diff checks and 80 focused Python tests passed.
  The targeted HTTP and Chromium tests were attempted but could not
  start due to local socket and browser process permissions. CI
  revalidation remains required.

### Session — 2027-01-01 / Valhalla 1.6.2 release candidate

- PR #132 merged to main at `644b06c`; GitHub Validate TrackAtlas
  workflow 494 succeeded for the final PR head. Store app still reports
  1.6.1. Prepared 1.6.2 on a branch from that updated main for the
  maintainer-requested hillshade HAOS test.
- Bumped canonical companion version; added generated store changelog
  and updated provenance heading. No upstream dependency, base image,
  app slug, country selection, graph format or cache layout change.
  Added the national hillshade acceptance procedure to VALHALLA_SETUP.md.
- Release candidate only: source PR validation, native AMD64/ARM64
  build and package/version/notice checks, actual software publication
  and HAOS verification remain pending. No public PMTiles upload,
  signed public catalog, or RP02 production acceptance is approved here.
- Local checks: 81 focused app-distribution, map-cache and public-map
  tests passed (eight loopback HTTP cases deselected due to the already
  documented local socket restriction); Ruff lint/format and Git diff
  check passed. Generated a temporary 1.6.2 store bundle, verified its
  image reference, changelog, shell syntax and Python compilation, and
  confirmed no PMTiles or PBF files were bundled.

### Session — 2027-01-01 / Valhalla 1.6.2 publication and national hillshade HAOS acceptance

- PR #133 merged at `2850219`. Build Valhalla app image workflow
  [#3](https://github.com/jvuotila/TrackAtlas/actions/runs/53187485809)
  passed source CI, Hassfest, both native AMD64/ARM64 builds, smoke checks
  and reviewed binary-inventory/notice checks. Published 1.6.2 manifest
  `sha256:fda66e0ec0e7e831ffe74a15fd8650e5aacf5a9fd922a5dd1e5d311dd7bd0682`.
- Maintainer ran the anonymous GHCR verification on Mac Studio: both
  platform manifests and image configuration digests/revision matched;
  all 17 layer HEAD requests succeeded for each architecture.
  TrackAtlas-Apps main published at `66d2b56`.
- Maintainer upgraded TrackAtlas and Valhalla in place on the reference
  HAOS, installed the verified national 32 m MML hillshade package
  (240,349,381 bytes), and confirmed all requested acceptance checks
  passed: national and detailed rendering, coexistence with elevation
  colors and contours, road/gate readability, layer toggle, light/dark
  and mobile display, persistence after companion and HA Core restarts,
  preservation of existing map packages and routing graph.
  These are maintainer-reported real HAOS checks, not independent
  automated browser tests or measured performance benchmarks.
- National hillshade installation/rendering acceptance on the reference
  HAOS is complete. Public map distribution, broader RP02 acceptance
  gates and the second-instance acceptance are not implied.
  Next approved focused task: full-workspace Route planner mode before
  the pavement-work pilot.

### Session — 2027-01-01 / Integrated Route planner workspace

- Replaced Local map (test) with the third full-workspace map mode,
  Route planner. Existing MapLibre/PMTiles renderer and authenticated
  same-origin public-map access are unchanged. Existing supported
  map packages, attribution, gates, dark map, terrain and diagnostics
  remain available. Layer controls are in a compact collapsible panel.
- Only in Route planner, hide recorded-activity shortcuts, filters,
  activity launcher and history summary; keep branding, map-mode
  selector, settings and map update badge, About and vault lock.
  Clear the history map and stop its requests while planning; preserve
  its filters and persisted Routes/Heatmap mode. A planner session is
  not persisted; entering it initializes the existing Tervakoski
  pilot camera. Layer selections survive mode switches during the panel
  lifetime. The existing map camera may reinitialize on mode changes.
- Missing/incompatible map data can be retried without leaving the
  workspace. Abort pending local map requests and dispose of the
  renderer/protocols when switching modes, locking or disconnecting.
  No new dependencies, backend API, storage format, routing graph,
  external service, route editor or pavement functions introduced.
- Local validation: 28 Node tests passed (including missing package
  and stale aborted response); 2 package/translation tests passed.
  Strict TypeScript check, JS syntax/build checks, Ruff lint/format
  and Git diff check passed. Four new Chromium cases (320, 390 and
  1440 px, and delayed-response/lock lifecycle) were attempted, but
  Chromium failed during fixture startup with Mach port permission
  denied. CI browser execution and real HAOS desktop/mobile rendering,
  switching, installed-layer controls and shared settings remain to
  be verified. This is not RP02 release acceptance.
- Next: validate this PR and perform maintainer HAOS acceptance before
  the three-dataset Väylävirasto pavement pilot.

- GitHub Validate TrackAtlas [run #500](https://github.com/jvuotila/TrackAtlas/actions/runs/53191127541)
  on the initial workspace commit: Hassfest, lint, type checks, Node
  tests/build and route-planning experiment checks passed. Pytest:
  853 passed, 1 skipped, 2 failed (85% coverage). All new planner browser
  cases passed; existing 320 px poster selection and repeated category
  editing timed out on intercepted clicks. Restored the compact
  icon-only planner entry in history views at widths up to 520 px
  (accessible name retained; full label in planner). This restores
  the pre-PR history toolbar footprint. Reserve the actual sticky
  activity detail heading height in its scroll padding, following
  the existing list-controls pattern. Added label visibility assertions
  without relaxing the failing tests. Local rerun: 28 Node and 2
  package tests, TypeScript, build, Ruff and diff checks passed.
  All six targeted browser cases were attempted but Chromium launch
  was denied locally; full CI revalidation remains required.

### Session — 2027-01-01 / Route planner HAOS rendering regression

- PR #134 merged at `9eb1aee` after Validate TrackAtlas
  [run #502](https://github.com/jvuotila/TrackAtlas/actions/runs/53192997186)
  passed. The maintainer's first real HAOS test showed all seven packages
  installed (4.76 GB) and map status reporting 1,558 rendered road
  features, but only the background grid was visible.
- Identified a CSS cascade defect: the asynchronously appended bundled
  MapLibre stylesheet applies `position: relative` to the same map
  container, overriding its original single-class absolute positioning
  rule. The container has no in-flow content to provide its height.
  Increased the specificity of the workspace's positioning rule without
  editing third-party assets. Added browser regression cases at 390 and
  1440 px which attach the MapLibre class and its actual bundled stylesheet
  and check the map container's position and dimensions. No package,
  renderer, API, version or companion changes.
- Local check: 28 Node tests, 2 package tests, TypeScript, build, Ruff
  and diff checks passed; both new browser cases could not launch
  Chromium due to the documented Mach port permission restriction.
  Pending CI and maintainer visual retest with real installed packages.
  Route planner acceptance and the pavement pilot remain blocked until
  the map renders correctly.

- Maintainer requested gates/barriers off by default and persistent route
  planner layer selections. Store the five non-sensitive display switches
  in existing owner-specific integration options; restore on unlock and
  preserve selections on mode changes. Diagnostic coverage is temporary.
  No coordinates, route data or browser persistence are added. Added
  API validation/owner-isolation/reload tests and browser default,
  save and restore checks.
- Layer preference validation: 28 Node tests, frontend build and strict
  TypeScript, mypy (33 files), Ruff and diff checks passed. The targeted
  vault test could not collect because the local environment lacks
  SQLCipher; all six targeted browser cases were blocked at Chromium
  startup by the Mach port permission restriction. CI and HAOS
  confirmation of persistence and rendering remain required.

### Session — 2027-01-02 / Route planner HAOS interaction regressions

- Maintainer reported missing road/gate details, reload returning to the
  previous history view and inconsistent mobile planner button labels.
  Restore local feature popups, including Digiroad details independent of
  condition visibility, and retain gate cluster expansion. Render source
  values as text, not markup. Store the selected planner mode as an
  owner-specific non-sensitive option; history filters/mode remain
  independent and are restored on returning to history. All three map
  mode labels remain visible on narrow screens with compact spacing.
- Added feature picking, owner validation/persistence and browser mode,
  lock/unlock and multilingual mobile regression tests. No changes to
  companion, packages, routing graph or private-data persistence.
- Source candidates requested by the maintainer, not approved for
  implementation yet: Tievelho speed limits (including winter/darkness
  limits, state roads), LIPAS sports sites and outdoor-interest locations,
  and OSM fuel stations classified by chain with operator verification.
  Verify coverage, source terms, closure handling and refresh contracts
  independently before developing new packages. Do not equate a station
  listing with verified real-time operational status. Candidate operator
  verification sources: [ABC](https://www.abcasemat.fi/asemat),
  [Neste](https://asemat.neste.fi/), [SEO](https://seo.fi/asemat) and
  [St1](https://st1.fi/asemahaku). Public station search pages are not
  evidence of permission for automated harvesting or redistribution.
  Prefer an explicitly permitted feed; otherwise use OSM attribution
  and label the station data as unverified. Separate chain display
  filters do not require separate physical packages.
- Local validation: 32 Node tests, frontend build, strict TypeScript,
  mypy (33 files), 2 package tests, Ruff and diff checks passed. All
  12 targeted browser cases were attempted but Chromium launch was
  denied by the local Mach port restriction. The targeted vault test
  could not collect due to the absent SQLCipher dependency. CI and
  real HAOS acceptance are required; do not mark these regressions as
  verified before those checks.


### Session — 2027-01-02 / Road readability plan and national width analysis

- Maintainer approved the updated road hierarchy, two gravel width cutoff
  values (450/600 cm), sign-like speed-limit symbols, simultaneous condition
  and speed coloring, chain-specific fuel stations, and campsites/lean-tos/
  wilderness huts. Updated ROADMAP.md, ROUTE_PLANNING.md, DECISIONS.md and
  UI_GUIDELINES.md with the approved scope and future validation gates.
- Read-only analysis of the actual nationwide Digiroad GeoPackage used for
  `91ff234a0a13`. Verified its SHA-256 against `gpkg.json`. Within ordinary
  road fragments of the explicit Digiroad unpaved code 3 group, 8,314.702 km
  (41.23%) is at least 6 m wide and 10,841.009 km (53.75%) is 4.5–under 6 m;
  only 979.109 km is narrower and 33.923 km unknown. Combined with OSM
  fallback unpaved fragments in the same enrichment input, the wide/mid
  lengths are 8,399.717 km and 10,858.777 km of 98,409.823 km total.
  This is matched-fragment coverage, not all Finnish unpaved roads, a
  current ground survey or a permission/condition inference. Use the
  approved cutoffs as starting points and iterate with visual tests.
- Current schemas omit road-number `ref`. Initial stylesheet must work
  with the existing highway classes without requiring package rebuilds;
  exact numbered-road classification may merit a future compatible data
  revision. Documentation prepared in an isolated checkout; PR #136 is
  still open when checked. No runtime/style/package changes made; wait
  until it is merged, then start the style-only implementation on clean
  updated main and include these documented requirements in its PR.

- Palette refinement requested: motorway `#FE7F01`, main/smaller numbered
  paved `#F4D03F`, gravel/unpaved `#155DFC`, one-pixel darker casing on each
  side of ordinary non-blue roads (30% lower RGB channels). Keep these
  changes in the forthcoming style PR; schematic comparison only, not a
  rendered HAOS map or verification. Existing PR remains untouched.
- Investigated the maintainer's proposed width-based styling for both
  categories of golden paved roads. Read-only length analysis of the same
  national GeoPackage used the displayed surface precedence (matched
  paved codes 1/2/99, otherwise known OSM paved where no clear code),
  excluding motorways and link/ramp classes. Highway class is a proxy:
  trunk/primary/secondary for main roads (23,530.165 km, width known 97.15%),
  tertiary for smaller numbered roads (19,988.777 km, width known 97.29%).
  Under 650 cm / 650–699 cm / at least 700 cm / unknown lengths: main
  6,728.788 / 4,248.196 / 11,881.759 / 671.422 km; smaller
  13,397.173 / 4,821.887 / 1,228.250 / 541.467 km. Values are matched
  fragment lengths, not nationwide road-number or survey coverage.
  Proposed, pending explicit approval: both gold categories use common
  measured width cutoffs of 650/700 cm and 100/125/150% of the previous
  motorway stroke, retaining the already approved road-class fallback
  for unknown/unmatched width. After the maintainer suggested emphasizing
  motorways further, the updated proposal uses a fixed orange motorway
  stroke of 200% of the previous motorway stroke (superseding 150% once
  approved). No style code changed; the pending PR remains untouched.

- PR #136 merged (`ec6cf98`); maintainer fetched main, and the isolated
  style branch was reset to that exact merge commit (identical code tree
  to the old PR head) while retaining the approved documentation edits.
  Implement final palette, 200% motorway, golden 100/150/200% width steps
  at 650/700 cm and unpaved 100/170/240% (normalized from 50/85/120%) at
  450/600 cm. Use the existing class-specific blue stroke as the floor;
  the gold base is 100% with compatible enrichment so overlays cannot
  shrink it. Without enrichment the 150/100 class fallback is retained.
  A solid blue surface correction covers any underlying non-blue casing
  where necessary. Keep all other layers, track/path styles, routing,
  package format and privacy behavior unchanged. The current schema lacks
  road ref; use tertiary as the smaller numbered-road proxy.
- Implemented the style-only change in the production local-map modules
  and added width-floor, palette, casing, source matching and zoom-level
  regression cases. Local validation: 33 Node tests, frontend build and
  strict TypeScript check, two package tests, and diff checks passed.
  The existing MapLibre style-spec engine validated four styles (with/
  without Digiroad in both themes) and 192 width evaluations passed.
  Two targeted viewport browser cases could not start Chromium due to the
  local macOS Mach port restriction. CI and real HAOS visual acceptance
  are still required; no archives or companion image need rebuilding.
- Maintainer reported another planner lifecycle regression: leaving the
  HAOS browser tab inactive for a while returns to the previous Routes or
  Heatmap view. The current code persists `planner_active` separately from
  the history mode and closes the planner on loss of vault/transport state.
  Actual background-tab reconnect and saved-mode behavior remain unverified.
  Investigate separately from the style PR; reproduce suspend/resume and
  transient status failure, check persisted mode and restore on authorized
  reconnect, and retain mandatory vault auto-lock and owner authorization.

- Maintainer approved a map legend in the same road-style PR, using the
  standard × close control. Added a planner-only square toolbar button
  with an 8 px gap; it wraps on narrow screens if necessary. The modal
  uses existing palette, casing, width ratios and dash definitions for
  all 16 ordinary road, track and path samples; samples follow the map
  theme, and labels and width limitations are localized in fi/en/sv.
  No renderer download, public data, map package, routing or persisted
  settings are needed. Popup closes on planner exit/lock and supports
  native modal keyboard behavior. Conceptual preview was generated;
  it is not an actual HAOS screenshot.
  Validation: 34 Node tests, frontend build and strict TypeScript check,
  2 package tests, 48 locale label checks and diff checks passed.
  Six targeted browser scenarios (three viewport legend cases and three
  mobile language cases) were attempted but Chromium could not start
  because macOS denied its Mach port. Real HAOS and CI visual validation
  remain outstanding. Maintainer clarified that the separate background
  tab mode regression occurs while the vault remains unlocked.

- Further visual QA: draw unknown/other ordinary road surfaces with the
  narrowest class-specific blue gravel stroke, no casing. Width-only
  matches do not enlarge those strokes; accepted clear surface evidence
  still takes precedence, with measured width applied where supported.
  The source values, popups, diagnostics, routing behavior and track/path
  strokes are unchanged. Updated the localized map legend and documented
  the explicit visual assumption. 35 Node tests, frontend build, strict
  TypeScript, two package tests, four MapLibre style validations and diff
  checks passed. Actual HAOS visual acceptance remains pending.

### RP02 — Planner resume regression (2027-01-02)

- PR #137 merged; this fix starts at main `6b6d176`. The user reports
  an unintended return to Routes/Heatmap after an inactive tab without
  a vault unlock prompt. Identified gaps: the previous polling loop
  stopped after a failed status request, restored only on a change of
  vault state rather than a change of permitted access, and discarded
  an explicit queued mode choice if the status request failed.
- Restore saved planner mode and layers after an authorized status
  response, including recovery from denied transport with an unlocked
  vault. Recheck status on visibility, online and page restoration;
  keep 30-second retries for transient status failures. Reconcile
  an outstanding explicit mode save only after successful authorized
  recovery. Do not automatically unlock or replay private mutations.
  No package, companion image or data migration is needed.
- Added five controlled browser regression scenarios for background
  failure in both history modes, transport restoration, a queued mode
  selection and reconnect, and a real vault lock on resume. Local
  Chromium launch was denied by macOS Mach port restrictions; the
  browser scenarios require CI and the actual reported HAOS lifecycle
  still requires maintainer acceptance. TypeScript, build, 35 Node
  tests, two package tests, Python lint and diff validation passed.

- Existing backend preference/idle-deadline tests could not collect in the
  local Python environment because `sqlcipher3` is missing; CI must run
  them with the normal dependency set.

- Added the approved bottom-centered layer toolbar to the same planner
  resume branch, with a grouped upward disclosure, touch targets,
  keyboard focus, sage hover and green active styling. Kept development
  details/status/refresh at upper left. The existing five layer preferences
  and API contract are unchanged. Show the toolbar only with compatible
  base data, condition only with compatible Digiroad, and terrain choices
  only with their validated archives. Hide whole empty groups (including
  heading and divider). Speed limits, service-station chains and outdoor
  accommodation are prepared as hidden controls pending their respective
  package implementations. No data downloads, dependencies or migrations.
  Added synthetic renderer-boundary browser scenarios for desktop/mobile
  layout, package presence/removal, hidden groups, hover, keyboard/outside
  dismissal, persistence and all supported languages. TypeScript, build,
  35 Node tests, two package/locale tests, Ruff and diff checks passed.
  Twelve targeted browser cases were attempted but Chromium could not
  start because macOS denied its Mach port; CI and visual HAOS QA remain.

- PR #138 CI initially reported 874 passed, two failed and one skipped.
  Both failures targeted a hidden backup passphrase input instead of the
  vault entry form in the localized mobile planner test. Scoped the
  locator to the real unlock form; no product behavior or assertions
  changed. Ruff lint/format and diff checks passed. Local Chromium
  still cannot launch due to macOS Mach port permissions; CI rerun
  required before merge.

- Maintainer approved the estimated-good display rule for completed-date
  resurfacing and its ordering between pavement direct-source refresh
  and speed-limit support. Documented match/precedence rules, measurement
  provenance, date uncertainty, localization and regression acceptance in
  ROUTE_PLANNING.md, DECISIONS.md and ROADMAP.md. This is documentation
  only: the source downloads are verified but pavement conversion,
  package/refresh and estimated-condition rendering are still pending.
  Next: after the current planner resume/layer-toolbar PR merges and
  planner HAOS acceptance is confirmed, start the pavement pilot in its
  own branch from updated clean main; continue with the approved sequence.

- Maintainer confirmed that all six ordered work items (pavement data,
  source refresh, estimated condition, speed limits, fuel stations and
  outdoor/overnight points) must be implemented and accepted in RP02,
  followed by combined HAOS acceptance on both reference instances,
  before starting RP03 route editing. Recorded the exit gate and shared
  package/UI requirements in ROADMAP.md, ROUTE_PLANNING.md and
  DECISIONS.md; this is a documentation-only decision. Keep focused PRs,
  source validation and companion release approvals. Implementation remains
  gated on merge of the current planner resume/layer-toolbar PR.

### Session — 2027-01-02 / national pavement pilot

- Maintainer reported PR #138 merged and requested the pavement pilot.
  Started from local updated origin/main (`bdeb01b`); the existing main
  workspace and its unrelated edits were left untouched. Carried forward
  the maintainer-approved RP02 sequencing and estimated-condition decisions.
- Added a reproducible local converter and optional localhost preview for
  the three 2026 nationwide exports. Validated source manifest records,
  checksums, types, feature identity, coordinates and counts; retained
  raw attributes and separate source dates/year. All 4,683 features passed;
  output 6,134,592 bytes, gzip measurement 980,708 bytes. No raw or derived
  public data committed; local pilot only. No added dependencies.
- Three independent, initially off dashed line layers distinguish work
  families, with clickable localized details (Finnish, Swedish, English),
  source attribution and original reported dates. No completion inference,
  condition override, road matching, routing change, package lifecycle,
  source refresh or external requests. See experiment README for visual
  acceptance. Production package/direct refresh and estimated condition
  remain separate later steps; PMTiles comparison and real browser/HAOS
  performance have not been measured.
- Validation: TypeScript, root Node tests (35), frontend syntax build,
  experiment Node tests (37, including six new pavement scenarios),
  and diff checks passed. Rebuilding the actual source snapshot yielded
  identical bytes. Local live server startup was attempted and refused
  by the sandbox (`listen EPERM`); interactive desktop/mobile rendering
  and timings remain for maintainer QA before pilot acceptance.


### Session — 2027-01-02 / road visual and touch regressions

- Maintainer asked to include three regression fixes in the current
  pavement pilot branch before push/PR. The installed OSM archive has
  mixed explicit asphalt and absent surface tags at the reported sites.
  Schema-1 Digiroad short-fragment automatic strokes are temporarily
  removed to avoid false gaps and repeated jagged width transitions.
  Retain source attributes/details, condition and diagnostic layers.
  Apply the approved colors/casing with stable highway-based widths;
  use a paved display fallback only for missing surfaces on numbered-class
  roads and residential streets. Explicit unpaved and other unknowns
  retain blue. Localized legend discloses the class-based approximation.
  Whole-road reconciliation is needed to restore measured width and
  authoritative matched surface rendering; no new archive, routing,
  package schema, or migration. The existing independent pilot is unchanged.
- History map now tracks two touch pointers and zooms around the moving
  midpoint, cancels drag/selection on multitouch, and clears pointer state
  on cancellation/lock. Planner explicitly enables native MapLibre pinch
  and drag and sets map canvas touch-action independent of vendor cascade.
  Real mobile planner behavior still needs HAOS verification.
- Maintainer approved road feature detail redesign and availability-checked
  external Street View link opening a new tab in RP02. Recorded in
  ROADMAP.md, DECISIONS.md and ROUTE_PLANNING.md. Metadata API requires
  a user-supplied restricted key/billing setup; no Google integration or
  requests implemented yet.
- Validation: TypeScript, root Node tests (35), frontend syntax build,
  experiment Node tests (37), Ruff, diff checks and MapLibre style-spec
  validation in both themes passed. Added synthetic
  road regressions and browser pinch/canvas tests. Playwright launch failed
  before tests due to macOS Mach port permission denial; browser/real HAOS
  verification remains mandatory. No new dependencies.


- Maintainer superseded the earlier Street View plan: defer the feature
  rather than require Google credentials/billing or guess coverage from
  main-road classification and gravel width. Road details redesign remains
  an RP02 item. Street View is not an RP02 acceptance gate; revisit only with
  explicit approval and a documented reliable availability mechanism.
  Updated ROADMAP.md, DECISIONS.md and ROUTE_PLANNING.md; documentation
  only, no runtime changes or Google integration.


- Maintainer approved the three larger RP02 implementation bundles:
  (1) pavement works/direct refresh, estimated condition, details card
  and whole-road measurement styling; (2) seasonal speed-limit package
  and simultaneous speed/condition UI; (3) fuel, outdoor and overnight
  POI packages and controls. Updated ROADMAP.md, ROUTE_PLANNING.md and
  DECISIONS.md, superseding the earlier one-dataset-per-PR split.
  Documentation only. Start bundle 1 in its own branch from updated
  clean main after the current pavement pilot/cartography regression
  PR is merged and required QA is confirmed. No new implementation,
  companion release or public distribution authorized by this change.

- PR #139 first CI run (53276923228) stopped at Ruff formatting of the
  new touch browser test; Hassfest and Ruff lint passed. Applied Ruff's
  formatter without changing test behavior. Local full Ruff lint/format,
  mypy (33 files), TypeScript, root Node tests (35), frontend build,
  map pilot Node tests (37), and barrier/hillshade Python tests (18)
  passed. Browser and remaining CI results are still pending after push.

- PR #139 second CI run (53277183320): all earlier checks passed;
  pytest reported 878 passed, one skipped and one failure in the Heatmap
  variant of the new pinch-zoom regression (viewport detail did not change
  before timeout). Routes variant passed. Wait for the selected mode and
  map result before recording the baseline, and verify touch coordinates
  hit unobstructed canvas rather than the taller heatmap summary or
  consent controls. Preserve the actual two-pointer gesture and required
  reduction in requested map radius. Ruff lint/format and diff checks
  passed; local Playwright launch again blocked by Mach port permissions.
  Updated browser test still needs execution on the maintainer's machine
  or CI; no production code changed in this follow-up.

### Session — 2027-01-02 / RP02 pavement production bundle (in progress)

- Maintainer reported PR #139 merged and confirmed fetch. Started the
  approved first larger RP02 bundle from clean main
  `03e0a35070ccb290a7e9a8fd6ef3567a9b8a6227` on
  `codex/rp02-pavement-production`.
- Implemented the first internal companion source-acquisition component
  (`pavement_source.py`): fixed HTTPS WFS, no credentials or viewport data,
  metadata-based year discovery, bounded stable-fid paging, before/after
  count and identity checks, Finnish WGS84 geometry and typed attribute
  validation, explicit cancellation, checksummed snapshots, atomic writes,
  and retained previous same-year and separate historical-year files.
  No network operation is scheduled or invoked by existing app startup.
- Verified the public data catalog's CC BY 4.0 license and its warning
  about empty current-year collections. The data includes plans as well
  as performed work. No public redistribution or release was performed.
- Local synthetic source tests: 16 passed; Ruff lint/format and mypy for
  the new module passed. Replayed all three maintainer-provided 2026
  downloads through synthetic WFS responses, verifying their original
  manifest hashes and the resulting local snapshot contents:
  roads 4,180 (5,162,990 bytes), cycling 471 (506,934 bytes), gravel
  conversion 32 (43,146 bytes). No raw data committed. This validates the
  known snapshot schema, not a live WFS request on the current date.
- **Not yet runtime-integrated or ready for PR:** companion operation
  endpoints and image packaging, authenticated HA proxy, package
  inventory/actions/cancellation, planner layer controls and details,
  and HAOS validation remain pending. The existing app behavior is
  unchanged. Keep this work on the same branch until bundle acceptance.
- Existing schema-1 Digiroad encoder retains candidate OSM ID, highway,
  surface, width, condition class and matched source names, but not the
  condition measurement observation date or road address/carriageway/lane.
  Existing OSM tile schema lacks road-number `ref`. Investigate a compatible
  reconciled road-data revision before enabling estimated green or actual
  whole-road width/surface styling. Do not equate spatial proximity with
  reliable road-address matching or dataset retrieval with observation
  time. Road details redesign remains in scope; Street View remains
  deferred. No speed limits or POI work started.
- Continued the same uncommitted branch: connected direct-source refresh,
  version-pinned public snapshot delivery through authenticated HA, manual
  install/refresh/remove/restore and cancellation, source/year inventory,
  and three independently selectable installed-only map overlays. Added
  localized source/work details and revised local road detail cards with
  source observations and a collapsed diagnostic section. Persist terrain,
  condition and pavement layer choices in owner preferences, preserving
  the new settings when an older client submits the legacy key set. The
  older companion remains usable without the optional pavement capability.
- Found the original national enrichment cache, including raw condition
  road number, carriageway, lane and road address observations and the
  complete OSM way index. The installed Digiroad archive does not retain
  these fields. A compatible new data revision and validated direction,
  lane, geometry and whole-way matching are still needed before estimated
  condition or measured-width/surface reconciliation can be enabled.
  No estimated-green layer or new road-surface claim has been introduced.
- Maintainer reported recurring generic map-service failure on installed
  `03e0a35` while the map remained visible. Browser console showed HTTP
  503; Network showed an unsuccessful hillshade byte-range request but
  not its response status/headers. Root cause is not confirmed. Previously
  any map renderer error left the entire map marked failed until reload.
  Treat explicit cancellation as normal, name affected sources on partial
  failure, retry an archive range once after a short 503 delay (same
  Range/If-Match, no retry after cancellation), and allow a bounded short
  wait for one of the existing four companion read slots. Do not mask
  persistent failures or loosen byte-range/ETag rules. The queue correction
  requires a new companion image; neither change is deployed yet. HAOS
  retest with pan, zoom and hillshade enabled remains required.
- Local validation: 39 Node tests passed; the TypeScript check, frontend
  syntax build, Ruff lint/format (122 files), mypy (34 source files) and
  diff check passed. The focused Python companion/source/distribution/cache
  selection passed 103 tests; eight socket-based proxy tests were excluded
  after earlier loopback binding failures in the execution sandbox. The
  wider integration/vault selection could not be validated here because
  the local environment lacks SQLCipher and restricts loopback binding.
  CI and both HAOS installations remain unverified. No commit/push/release.
- Completed the conservative schema-2 sequence and overview reference
  implementation on the same branch. The national prepare-only run verified
  all 1,170 root regions (1,182 leaves), produced 9,455,543 output lines
  including 5,720 accepted whole-way display features, and saved the verified
  641,029,865-byte sequence (SHA-256
  a19dca48bb93319e32ecc0a2e5cc96baf33312f65c10d2855220c146540a5249)
  with resumable recipe/checkpoint in the local test work directory. No raw
  public data committed. The sparse accepted coverage justifies keeping the
  class-based stroke as a minimum, rather than reducing the fallback map.
- Maintainer confirmed the previous stable class-based road style resolved
  the jagged alternating widths. Added an equally darkened one-pixel casing
  on each side of the widest blue gravel class only (#0F41B0), including the
  legend; no width or other palette changes. Both legacy class-based and
  schema-2 measured-width styles retain the agreed visible floor. New
  casing still needs HAOS visual verification.
- Built and validated all 508,761 eligible nationwide condition references
  in 128 members: 137,162,009 bytes uncompressed, largest 3,232,969 bytes;
  reference-only ZIP 26,486,789 bytes passed overview validation. Replayed
  the verified 2026 road/gravel work snapshot as of 2027-01-02: 112,899
  references on roads with work, 28,038 estimated fragments, 10,537,478
  serialized feature bytes, 5.6 s on the development Mac (not HAOS).
  These are fragment counts, not unique roads or evidence that work was
  completed. End-to-end PMTiles/overview generation remains pending.
- Added separate bounded estimate request handling, generation recheck,
  lazy loading and source replacement without recreating the map style.
  Clear stale estimates when source operations start; retain measured
  condition on incompatibility or failed estimate. Local endpoint tests
  cover schema/version mismatch, missing conversion-year evidence and
  concurrent changes. No change to Valhalla routing.
- Final local round: 148 focused Python tests passed, eight socket-based
  proxy tests deselected (sandbox loopback restriction); 42 Node tests,
  TypeScript, frontend build, Ruff lint/format (126 files), mypy (35 source
  files) and diff check passed. Docker socket inaccessible in this session;
  maintainer must resume GDAL/Planetiler from the checkpoint and build the
  matching overview before final package and HAOS acceptance. Full
  SQLCipher/lifecycle and physical-device validation still outstanding.
  No commit, push, PR, publication or installation attempted.
- Maintainer reported the centered layer toolbar overlapped the map's
  expanded attribution strip. Raised its minimum bottom inset from 28 to
  44 CSS pixels and reserve the actual attribution height plus a 12-pixel
  gap with a resize observer. The popup uses the remaining viewport height;
  on mobile only navigation is raised, not attribution. Preserve the
  renderer's attribution toggle, full source credits and links, and
  existing default attribution behavior. Do not hide or shorten required
  credit text without a source-by-source review. No new dependencies.
  Added browser regressions for collapsed/expanded attribution at 320,
  390 and 1440 pixels. All 42 Node tests, TypeScript, frontend build and
  Ruff checks of the changed browser tests passed. Local browser test
  launch failed before executing assertions (Mac Mach port permission
  denied); visual verification and CI remain pending. Same branch, no push.
- Maintainer completed the GDAL/Planetiler build on Mac Studio (arm64).
  Reviewed the supplied log: GDAL compressed sequence smoke test passed;
  Planetiler's container-local hostname resolution error was nonfatal and
  archive generation completed in 2m29s. Independently decoded six
  locations at zooms 10/12/14 with the schema-2 inspector: 292,378 tiles,
  1,683 sampled reconciled feature occurrences (not unique ways), and both
  expected source layers. The final Digiroad archive is 559,385,692 bytes,
  SHA-256 756f3abccf383ddd1a51889ff0df32169fe93a5cd6ed454b6b81406bded90183.
- Built the matching schema-2 overview using the verified original OSM base,
  new Digiroad and line sequence. 45,366 barriers, condition z8/z9 and
  508,761 eligible condition references. Final archive 34,230,086 bytes,
  SHA-256 bc6178bb92a18355c9f2dc8af446513bf017c30e2e36aaffd913e45a9a77f65b.
  Archive members, checksums and manifest dependency pins verified.
- Exercised the actual production local package installation/change
  functions with real archives in an isolated temporary cache: install
  original base, Digiroad and overview; update Digiroad then overview;
  restore the old overview and Digiroad; restore the new pair again.
  All passed, previous versions retained, and mismatched overview condition
  availability correctly disabled while barriers remained available.
  No HAOS installation or share changes; isolated test cache removed.
- Replayed the three original 2026 source files, checking original SHA-256
  and validating all pages via production snapshot functions. The actual
  built overview and validated snapshots produce 28,038 estimated
  fragments, retaining original measured classes 1–3, in 10,565,662
  bytes and 5.97 s on Mac Studio (cache reuse also verified).
  No live WFS, HAOS performance or actual pavement completion asserted.
  Both local data packages are ready for a subsequent HAOS test after
  compatible TrackAtlas and companion software updates. The combined
  branch has not been committed or pushed; CI and HAOS acceptance pending.
- PR CI run 53308876761 (head 4da91b0): Hassfest, Ruff, mypy,
  TypeScript, Node tests/build, experiment Node tests and barrier/hillshade
  tests passed. Main pytest collection stopped because the console-script
  entry point did not include the repository root in sys.path; the new
  road reconciliation test imports the offline experiments module. Reproduced
  with the local pytest executable, then configured pytest's repository-relative
  pythonpath in pyproject.toml (test environment only, no runtime or builder
  changes). The four previously uncollectable tests and all 148 focused
  tests passed via the same console entry point; eight socket tests remain
  excluded locally. Ruff lint/format (126 files), mypy (35 files) and diff
  check passed. Full local collection separately remains blocked by absent
  fitdecode and SQLCipher dependencies; the experiments import error is
  gone. Full CI rerun required; no checks removed or weakened.
