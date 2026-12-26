# TrackAtlas — security architecture

**Status:** Required security design and verification gates for `0.1.0-alpha.1`. No encryption backend, implementation, compatibility result or security audit is claimed by this document. Read with [SECURITY.md](../SECURITY.md), [SPECIFICATION.md](SPECIFICATION.md), [ARCHITECTURE.md](ARCHITECTURE.md) and [TESTING.md](TESTING.md). The requirements below take precedence over provisional security choices in other project documents. Resolve conflicts with the maintainer, never by weakening protection.

## 1. Threat model and boundaries

Private route history can expose home locations, routines, destinations and periods of absence. Treat original files, points, timestamps, import filenames, metadata, fingerprints, statistics, heatmaps, spatial indexes, logs containing private context and provider secrets as sensitive. A derived record is not public merely because it lacks raw GPS points.

| Threat | Required protection / limitation |
| --- | --- |
| Copied database, stolen storage or backup | Encrypt all private persisted data; do not persist a usable unlocking secret. Strength depends on passphrase and cryptographic configuration. |
| Unauthorized HA user or forged API request | Server-side authentication, explicit owner authorization and vault-state checks on every private operation. |
| Malformed uploads and hostile metadata | Bounded parsing, safe XML handling, input validation, safe text rendering and resource limits. |
| Unintended disclosure via HA, browsers or external services | No sensitive Recorder/entity/event/diagnostic data, plaintext staging, persistent frontend cache or default external network calls. |
| Interrupted operations or damaged vault | Atomic writes, safe locking, validated migrations and tested encrypted recovery; do not overwrite a vault on failure. |
| Fully compromised host or unlocked browser | Outside the protection of encryption at rest. Privileged HA administrators/host processes can modify software or inspect runtime memory. No claim of independent isolation from host administrators, malware, screen capture or browser extensions. |

Use authenticated HA transport; remote access requires a securely configured HA environment and encrypted transport (HTTPS/WSS). Do not advertise safe remote use over unprotected HTTP. Explain that HA authentication alone does not encrypt data at rest.

## 2. Vault and persistence boundary

- One admin-installed config entry. Each active, non-system-generated HA user may create a separate local encrypted vault and own it. Store only non-sensitive installation settings, stable owner identity and necessary non-secret vault parameters outside the vault. Do not store activity-derived settings, filenames or location history outside it.
- All private data persisted by TrackAtlas must be encrypted: original GPX, normalized geometry, editable metadata, hashes/fingerprints, derived metrics, indexes, caches, temporary files, transaction journals/WAL, migration and backup artifacts. Avoid private disk staging entirely if possible. Verify actual library behavior rather than relying on documentation alone.
- Candidate: SQLCipher or equivalent maintained, reviewed encrypted storage. Choose only after demonstrating real encrypted read/write and reopen, wrong-key rejection, integrity protection appropriate to the design, safe journaling, migrations and restore, and availability on declared HA versions and architectures. No ordinary SQLite fallback, ad hoc encryption, fake encrypted repository or temporary plaintext storage for private data.
- Use supported cryptographic APIs and library-recommended authenticated/integrity-protected storage settings, secure randomness and parameterized queries. Record selected versions, configuration, threat properties and dependency/license constraints in DECISIONS.md. Do not invent cipher modes or key derivation algorithms.
- Run blocking storage, cryptographic and parsing work off the HA event loop; serialize or otherwise coordinate writes and locking according to documented driver/threading constraints. Use transactions, referential integrity and bounded operations.

## 3. Passphrase and key lifecycle

- First setup is for the authenticated active HA account's own vault. Resolve vaults server-side from the live HA identity. Require passphrase confirmation and at least 8 characters before initializing a vault. Recommend a longer, unique passphrase. Never replace or reset an existing vault implicitly, even on config flow retry or an incorrect passphrase.
- Select a reviewed password-based key derivation mechanism (or the chosen storage library's documented passphrase interface). Validate work factor, salt/randomness, encoding and compatibility using actual supported hardware. Persist non-secret parameters only as required. Do not pre-hash or combine mechanisms without a reviewed reason.
- No persisted passphrase, raw key, decryptable key wrapper with a locally persisted unlocking secret, or automatic unlocking in alpha. Do not let HA config flow data, tracing, error reporting or ordinary config entry storage capture secrets. Do not put credentials in URLs or include them in logs.
- Unlock only after authenticated owner authorization and successful cryptographic verification. Bound and throttle failed attempts without making recovery impossible or leaking sensitive details. An invalid password, missing dependency, corrupt file or unsupported version must not result in plaintext fallback or vault recreation.
- Changing a passphrase requires an unlocked vault, the current passphrase and
  confirmation of the new one. Serialize the SQLCipher rekey or slot replacement against vault
  operations and verify a new independent connection before reporting success.
  If rekey or verification fails, lock the vault and report an uncertain result;
  never automatically retry. Existing backups remain encrypted with their
  original passphrase. Take a closed-vault backup before changing it.
- Default idle lock 15 minutes; allowed settings are 5, 15 or 30 minutes, 1 day, 1 week, 30 days, or no idle lock. Count deliberate owner interactions with private operations, not status polling or background refresh. Explicit lock and restart/unload locking remain mandatory regardless of idle setting.
- Keep usable keys and decrypted data only as long as needed. Clear application
  references and close connections on lock; Python/JS cannot promise forensic
  memory erasure. Never automatically unlock a vault. An explicitly configured
  recovery key may reset its passphrase after owner authorization and key
  verification. This experimental workflow is for disposable synthetic data
  only until independent security review and supported HAOS validation are
  complete; it is not approved for release or private data. An explicit
  portable-backup restore may rebind the restored copy to an authorized
  destination owner under section 6; it does not permit sharing or transfer of
  a live vault. Without a configured recovery key or a usable backup, loss of
  the passphrase prevents recovery.
- A recovery key grants full vault access and must not be logged, persist in
  plaintext, or appear in status responses. Setup requires an unlocked vault,
  the current passphrase and explicit confirmation that the displayed key was
  saved; cancel, timeout, lock and account changes clear the pending display.
  Inform the owner that migration retains an encrypted archive accessible
  with the old passphrase and that older backups retain their credentials.
  Reset must validate the key before replacing the passphrase slot and must
  fail closed on uncertain publication.
- An authenticated active owner may explicitly set aside their own locked vault
  without its passphrase and start a new one. Explain that this does not recover
  the old data or passphrase, and require a separate confirmation. Atomically
  retain the complete old encrypted vault, including its owner binding, outside
  the active vault path. Do not silently overwrite it, affect other users'
  vaults, or activate previous external-service consent in the new vault.
  Serialize the operation against other vault operations and fail closed on an
  uncertain result. Access to the owner's HA account is sufficient to set the
  vault aside, so that account must be protected against unauthorized use.
- Permit an authenticated owner to list and restore only their own retained
  archives. Verify the archive's original passphrase and encrypted owner on a
  separate encrypted candidate before replacement. Preserve the archive and
  current vault, require explicit confirmation, and clear external-service
  consent. An unlocked owner may explicitly delete a selected archive; do not
  delete other users' data, claim physical erasure or alter independent backups.

## 4. Authorization and locked-state behavior

Use supported HA authentication mechanisms and check the actual authenticated identity for every operation. Each request selects only the authenticated caller's own vault. Access requires an active HA user account and a matching owner binding. Never rely on UI visibility, client-provided user IDs, guessed resource identifiers or cached authorization alone. No anonymous private endpoints.

| Operation | Locked | Unlocked |
| --- | --- | --- |
| Owner-visible vault status, unlock, non-sensitive setup/help | Owner only (each eligible user can create their own vault) | Owner only |
| Lock | Owner only; idempotent | Owner only |
| List/read/search/map/stats/import/edit/export/delete | Denied | Active owner only |
| Any private operation by other user | Denied | Denied |

A static panel shell or brand images may contain no private information. No private payload in panel registration, static assets or preloaded page state. Authentication/authorization failures must not disclose whether a guessed activity exists.

Conceptual runtime states: uninitialized, locked, unlocking, unlocked, locking and failed/locked. Make transitions explicit and test races. On locking, deny new private operations, coordinate or cancel in-flight operations at safe transaction boundaries, invalidate pending request/session generations, prevent late private responses, close encrypted connections, clear application caches and notify open private views to clear data. Clients must clear the route layer, metadata, selected activity, results, previews and private transient state, including stale asynchronous results. Do not leave a private map visible behind a lock dialog. Reconnect and page restoration must check current authorization and vault state before showing private data. If a browser already received data while authorized, the server cannot guarantee remote erasure of copies.

## 5. Imports, APIs and frontend

- Treat uploaded files and all metadata as untrusted. Enforce documented byte/point/batch/request limits before costly work; reject unsafe XML, DTDs, external entities, external resource resolution and nonfinite/invalid coordinates. Never use client filenames as filesystem paths. Verify actual upload transport does not spool private data to plaintext disk. Use bounded in-memory parsing or verified encrypted staging only.
- Validate DTOs and IDs at trust boundaries, parameterize database access, return minimal required private fields and sanitized errors. Restrict resource-intensive queries, avoid sensitive query-string parameters and prevent persistent caching of private responses. Verify HTTP cache headers and relevant WebSocket behavior. Use safe rendering; no executable user content.
- Never put private data into HA Recorder, entity state/attributes, event payloads, logs at any level, diagnostics, public static paths, crash-report payloads, or browser localStorage/sessionStorage/IndexedDB/service-worker caches. Disable private response caching and clear UI memory on lock as far as runtime permits. An optional safe lock state entity is the only candidate for alpha; no activity aggregates or locations in HA entities.
- Bundle frontend dependencies locally. No telemetry, third-party scripts/fonts, tracking pixels or external map requests by default. Default map is a local neutral canvas. External basemap is explicit opt-in with disclosure of tile-area/IP exposure and attribution; never send private geometry or metadata to map providers. Verify network requests, including style/glyph/sprite dependencies. Core functionality works without external accounts.

## 6. Backup, migration, deletion and export

- Define a consistent encrypted backup method using supported storage facilities. Verify that HA backup inclusion and restore behavior preserve encryption and do not include a usable unlocking key. Document passphrase retention separately from backups. Do not claim recovery until tested on the actual backend.
- A portable encrypted backup may be restored to an authenticated, authorized
  destination owner on another HA installation, including when HA user IDs
  differ. The backup passphrase is required; access to the original HA account
  is not. Verify the backup and passphrase before binding the restored copy to
  the destination owner. The backup must not contain a persisted usable key.
- The exported backup file must encrypt all sensitive content, including
  original tracks, metadata and derived data. No plaintext fallback or
  plaintext backup artifacts are permitted during export, transfer or restore.
  Verify the actual backup artifact and temporary files with synthetic markers;
  test wrong-passphrase rejection against the implemented storage backend.
- Treat restore uploads as untrusted; bound memory and concurrent work without
  imposing a fixed total file-size limit, and validate without plaintext disk
  staging. Keep source and destination data encrypted throughout.
  Never silently merge with or replace an existing vault. Require explicit
  replacement confirmation and recommend a separate closed-vault backup first.
  Design and test interruption and failure recovery before enabling
  replacement; a failed restore must not silently discard the existing vault.
  Do not activate external-service consent from the imported backup.
- Check the backup schema version before publishing a restore. Migrate
  supported older schemas only in an encrypted candidate, verify the result,
  and preserve both the uploaded backup and any existing destination on
  failure or interruption. Reject newer or unsupported versions without
  modifying either. Test each supported migration and failed migrations as
  part of portable restore, including backups from before an upgrade.
- Version the schema and test upgrades, interruption, wrong passphrase, corruption and restoration. Preserve original bytes and metadata. No plaintext migration exports, implicit reset, or destructive recovery fallback.
- Confirm deletion and remove activity source, normalized and derived records, links and cached results transactionally where possible. Explain old backups and limits of physical/forensic deletion. Integration unload/removal must not silently erase the vault; removal policy must be explicit.
- Original GPX export is an explicit owner action, with clear warning that the downloaded file is plaintext and may contain private history. Stream without persistent server staging, require unlocked state, and prevent private response caching. The user's external copies are outside the vault's protection.

## 7. Validation and release blockers

Before real private data is used, demonstrate real encrypted persistence, owner authorization, lock/restart/fail-closed behavior, no plaintext staging or leakage, and encrypted backup/restore. Use exclusively synthetic data until these controls are verified. Test the actual selected storage backend and inspect DB/WAL/journal/temp artifacts for synthetic markers; such checks complement, not replace, review of cryptographic design. Validate supported HA installation environments separately from local/CI tests.

Record commands, versions, architecture, expected/actual results and remaining gaps. No release with failing security requirements, known critical/high security flaws or unapproved security deviations. Maintainer review is required; automated tests and AI review are not an independent security audit. If a platform or dependency cannot satisfy these requirements, stop, record the blocker and propose alternatives; do not relax security.

See [TESTING.md](TESTING.md) and [ACCEPTANCE.md](ACCEPTANCE.md) for evidence gates and [SECURITY.md](../SECURITY.md) for private vulnerability reporting.

## 8. M01 feasibility evidence

M01 installs an empty config entry and serves a local, non-sensitive sidebar
shell. HA authenticates the status command and the backend requires an
administrator and a loaded entry. No owner or vault exists in M01. The
process-wide static asset and command cannot read, accept, or persist activity
data. M02 must enforce the explicit active-owner and lock requirements before
any private operation is added.

The [SQLCipher probe](../experiments/sqlcipher_probe.py) used synthetic data on
macOS ARM64 with Python 3.14.2, `sqlcipher3` 0.6.5 and SQLCipher 4.20.0.
It checked wrong-passphrase and ordinary SQLite rejection, read/reopen,
rollback, integrity, and marker absence in observed DB, WAL, SHM and
rollback-journal files. It checked the configured memory temp policy but
did not verify all temp paths. HA OS installation, storage configuration,
encrypted recovery, owner checks and key lifecycle remain unverified. These
results do not satisfy the private-data gate. See ADR-012 in
[DECISIONS.md](DECISIONS.md).

## 9. M02 vault slice

The TrackAtlas sidebar uses an authenticated Home Assistant HTTP endpoint for
vault setup, status, lock and unlock. An active user explicitly creates a
vault for their own HA account and confirms a passphrase. The endpoint
never accepts a caller-supplied owner ID. Later calls look up the live HA
user and require the bound owner to remain active. HA user-removal and
user-update events also trigger a lock when access is revoked. The original M01 config entry can remain in place.

Passphrases travel in a bounded JSON request body. HTTPS is the default,
and direct loopback is allowed for development. The owner can explicitly
opt into HTTP on a direct private-LAN connection after reading the UI
warning. This is a transport exception only. It leaves SQLCipher and the
owner checks in place. HTTP exposes the passphrase, session token and
anything sent over the connection to someone who can observe or alter
that traffic. A private IP does not establish that the network is trusted.

TrackAtlas requires the effective HA client address to match the socket
peer, with an RFC 1918 IPv4 or IPv6 unique-local address, and a private
IP literal or a `.local` or `.home.arpa` hostname. It rejects HTTP proxy
headers and cannot detect a proxy that conceals the source and strips
the headers. Do not expose this mode through port forwarding or a
plain HTTP proxy. Any future private data endpoint must apply the same
transport policy under the vault lock.

The opt-in is off for new and existing config entries until explicitly
selected. During first setup it is saved only with successful vault
creation. After initialization only the active owner can alter it,
and a policy change closes the vault. Passphrases are excluded from HA
config flow data, config entries, TrackAtlas logs, query strings, and
browser persistence. The browser clears its password fields on submit. Runtime sessions close on explicit lock, idle
lock, unload, shutdown or detected revocation. No Python or browser memory
erasure is promised.

SQLCipher is keyed through its native library API with the version 4
compatibility settings, HMAC enabled and zero plaintext header. Temporary
storage is set to memory and checked. The public owner binding and the
encrypted vault are published together in an atomic directory rename.
New vaults use separate directories keyed by the authenticated HA user ID.
An existing single-owner vault and its settings are retained in place and
routed only to the same owner. If its public binding cannot be read safely,
vault requests fail closed. Idle and local HTTP settings are separate for
each vault.

The authenticated database contains its own owner binding and schema
version. Opening an existing vault must verify both; errors never create
a replacement. Unload and removal leave the vault and owner binding intact.

A synthetic recovery test used Home Assistant Core’s password-protected
configuration backup and startup restore with a closed vault. The restore
preserved the database ciphertext and both owner bindings. The original
vault passphrase was still required. Use a closed vault for recovery testing,
keep the database and owner binding together, and retain the vault
passphrase separately from the backup. The maintainer verified that TrackAtlas
worked and retained its saved setting after a synthetic HA OS Supervisor restore
on Proxmox. A subsequent Supervisor backup taken with both synthetic per-user
vaults unlocked restored both vaults in a locked state, with their original
passphrases and settings intact. Backup consistency during activity writes
and HA OS archive contents remain unverified. At the M02 milestone, real
activity data, GPX import and owner transfer were not supported. At that
milestone, loss of the passphrase had no recovery path in TrackAtlas. See [DECISIONS.md](DECISIONS.md) and [PROGRESS.md](PROGRESS.md)
for the remaining gates.
