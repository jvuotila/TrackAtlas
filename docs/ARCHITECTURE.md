# TrackAtlas Architecture

**Status:** Proposed architecture, pending technical validation and maintainer approval.

This document describes the intended architecture, not an implemented or audited system. Mandatory requirements are defined in [AGENTS.md](../AGENTS.md) and [SECURITY.md](../SECURITY.md). Product behavior belongs in SPECIFICATION.md; implementation milestones are defined in [ROADMAP.md](ROADMAP.md). Record significant decisions and their rationale in the repository as they are made.

## 1. Goals and constraints

TrackAtlas is a Home Assistant custom integration for importing, storing, visualizing, and exploring personal activity history. It must remain activity-agnostic, local-first, encrypted at rest, responsive, accessible, and understandable to human maintainers.

The initial version focuses on GPX import, editable activity metadata, user-defined categories and equipment, map and heatmap views, filters, and basic statistics. Advanced road matching, routing, and external synchronization are explicitly outside the MVP implementation scope.

No sensitive real user data may be persisted until a verified encrypted storage mechanism is available. If encryption is unavailable, the integration must fail closed. No plaintext fallback is permitted.

## 2. System overview

```mermaid
flowchart TD
    UI[Home Assistant custom panel] --> API[Authenticated TrackAtlas API]
    API --> AUTH[Authorization and vault state checks]
    AUTH --> APP[Activity and query logic]
    APP --> IMPORT[Import and validation]
    APP --> QUERY[Statistics and map data preparation]
    APP --> STORE[Encrypted persistence]
    IMPORT --> STORE
    QUERY --> STORE
    STORE --> DB[(Encrypted database)]
    KEY[Key management and lock lifecycle] --> STORE
    UI --> MAP[Configured base map source]
    APP --> HA[Optional privacy-reviewed HA entities and events]
```

The diagram shows logical responsibilities, not a requirement for a separate class, service, or module for every box. The default deployment should be a single custom integration inside Home Assistant, provided the selected encryption and frontend dependencies can be distributed reliably. Additional services require a documented technical reason and maintainer approval. Preserve the boundaries needed for the future standalone desktop editions described in [section 13](#13-future-desktop-editions-and-licensing).

## 3. Technology choices and validation gates

| Area | Proposed choice | Status / verification |
| --- | --- | --- |
| Backend | Python and Home Assistant public APIs | Baseline; verify target Core versions and Python runtime |
| Frontend | TypeScript or modern JavaScript; Lit where justified | Candidate; verify panel registration and build/distribution |
| Map | MapLibre GL JS or supported Home Assistant map component | Candidate; compare heatmap support, stability, bundle size and mobile performance |
| Persistence | Encrypted SQLite-compatible database (SQLCipher candidate) | Mandatory encryption; actual driver not selected until compatibility, security and migration tests pass |
| GPX | Maintained parser with hardened XML handling | Candidate; verify parser settings, resource limits and segment behavior |
| Transport | Authenticated HA WebSocket and/or HTTP APIs | Select per operation; verify supported authorization and bounded file upload |
| Testing | pytest / HA test utilities; frontend tests and browser E2E tooling | Select and document supported versions and commands |
| Distribution | Custom integration; HACS-compatible layout | Validate installation, dependency availability, and distribution/licensing before release |

Do not assume native Python dependencies are available on Home Assistant OS. Test installation and actual encryption behavior on each supported architecture (including amd64 and arm64 if declared supported). If the in-process approach is infeasible, document alternatives and trade-offs before choosing an architecture; never weaken encryption to avoid a packaging problem.

## 4. Proposed repository structure

```text
TrackAtlas/
  AGENTS.md
  LICENSE
  README.md
  SECURITY.md
  CONTRIBUTING.md
  hacs.json
  custom_components/
    trackatlas/
      __init__.py
      manifest.json
      config_flow.py
      const.py
      api.py
      activity.py
      imports/
      storage/
      security/
      translations/
      frontend/           # Packaged frontend assets, not sensitive user data
  frontend/               # Frontend source and build configuration
  tests/                  # Backend, HA integration and synthetic fixtures
  docs/
    ARCHITECTURE.md
    SPECIFICATION.md
    TESTING.md
    UI_GUIDELINES.md
    ROADMAP.md
    SECURITY_ARCHITECTURE.md
```

This is illustrative. Create modules only when they have a clear responsibility; do not generate empty framework layers. Keep generated frontend assets and source/build conventions documented. Do not place activity data in a web-accessible static directory or in the source repository.

## 5. Domain model

Use stable identifiers that do not encode personal information. The following is a conceptual relational model; finalize field types, indexes, constraints and migration format before implementation.

| Record | Responsibility |
| --- | --- |
| Activity | Stable ID, user-editable name, notes, nullable rating (1–5), favorite status, user-managed date override if later specified |
| Source record | Original imported bytes, format, import provenance, digest and source identifier where available |
| Track / segment / point | Normalized representation of original recorded geometry, timestamps and measurements; preserves track and segment boundaries |
| Category | User-defined name, optional description, icon, color, archive state |
| Equipment | User-defined name, optional description, icon and archive state |
| Tag | User-defined reusable label |
| Activity-category / equipment / tag association | Many-to-many relationships with uniqueness constraints |
| Derived metrics | Recomputable distance, duration and other available measures, with algorithm version where useful |
| Spatial representation | Recomputable simplified geometry, heatmap data or indexes when justified by measured performance |

Source records must remain immutable. Normalized and derived representations may be rebuilt from original data without altering it. User-managed metadata must remain editable independently, including after automatic imports in future versions. Deletion is an explicit exception to source retention, not a track editing feature.

Preserve original bytes for export and reproducibility. Do not use the HA Recorder for the activity repository. Avoid unnecessary duplication and store only derived representations with a clear benefit. Enforce referential integrity and atomic changes. All sensitive records and indexes must be protected by the same encrypted storage boundary.

Activities may have no categories, equipment, tags, or rating. Multiple associations must not multiply activity totals. Missing measurements remain unknown, not zero. Preserve source timestamps and store parsed instants consistently; never invent timestamps. Define an explicit undated-activity policy and a user-managed date policy in the specification before implementing them.

## 6. Storage, encryption and key lifecycle

Detailed cryptographic decisions belong in SECURITY_ARCHITECTURE.md and must be validated before production use.

- Encrypt original files, normalized geometry, editable metadata, derived data, and credentials at rest. Protect journals, temporary data, indexes, caches, migration artifacts and backups.
- Use maintained, reviewed cryptographic components; do not design custom encryption or key derivation algorithms.
- Manual unlock after Home Assistant restart is the default. Do not persist the passphrase or a raw unlocking key in a normal config entry or alongside the database.
- Any later automatic unlock mechanism requires explicit opt-in and a documented threat model, secure key-storage design, and recovery behavior. It is not equivalent to manual unlock against whole-host theft.
- Close database access and invalidate outstanding access sessions and sensitive caches on lock. Coordinate with in-flight operations so writes are atomic and late responses cannot reveal data after locking. Clear frontend views and cancel pending sensitive requests where practical.
- Require authenticated and authorized callers for unlocking and accessing data. Apply reasonable attempt throttling without logging secrets.
- Use explicit migrations, transactional writes and tested encrypted backup/restore procedures. Do not silently recreate an inaccessible database or discard data if a key is incorrect.
- Document password loss, recovery options, and limits of deletion including old backups. Do not promise guaranteed memory erasure or forensic deletion without evidence.

Threat boundaries: encryption at rest protects stolen storage or copied databases only if unlocking material is not available to the attacker. It does not protect against full control of an unlocked runtime. Home Assistant administrators and other privileged host processes are part of the trust model. The first release must define and enforce its access policy, including treatment of non-admin users; it must not imply independent multi-user vault isolation unless implemented and tested.

## 7. Import pipeline

```text
Authenticated upload
  -> authorization and unlocked-state checks
  -> bounded input and hardened parsing
  -> validation and normalization
  -> duplicate check
  -> transactional encrypted storage
  -> statistics and map refresh
  -> sanitized import result
```

Single and bulk imports use the same path. Preserve track/segment boundaries, handle missing timestamps and elevations, validate coordinate ranges and reject unsafe XML constructs. Apply input size, point-count and processing limits. Do not trust filenames, MIME types or extensions. Use bounded in-memory handling or an explicitly verified encrypted staging design. Never write plaintext temporary GPX files, including through framework upload spooling; verify the transport's actual behavior.

Exact byte-level duplicates can be detected with a digest stored in the encrypted repository. Similarity detection and cross-provider matching are separate future concerns; ambiguous activities must not be silently discarded. Bulk import results should identify successful, duplicate, and rejected files without leaking personal data to logs. Each activity should be committed atomically. User edits must never be overwritten by reimport or provider sync without an explicit user choice.

Future sources should reuse the validated import and persistence pipeline. Extract provider interfaces when a concrete second source justifies them. Sync cursors and tokens must be protected, and sync must pause if storage is locked. Verify current provider terms before implementing any external source. Do not implement speculative providers in the MVP.

## 8. Backend API and Home Assistant lifecycle

Expose narrowly scoped operations for setup/status, unlock/lock, import, activity queries and details, metadata editing, category/equipment/tag management, map data, aggregate statistics, export, and deletion. The API contract is to be specified separately; these are capabilities, not fixed URL names.

- Authenticate all sensitive operations using supported Home Assistant mechanisms and enforce the documented TrackAtlas access policy server-side, including per-resource authorization where applicable.
- Check the vault state for all sensitive operations and prevent unauthorized or locked access through both HTTP and WebSocket paths.
- Validate input, limit pagination and expensive requests, and use safe errors. Do not put secrets or coordinates in URLs. Prevent persistent caching of decrypted responses.
- Keep API DTOs separate from database row serialization where this improves safety; return only required fields.
- Run blocking database, crypto, GPX parsing and expensive spatial work off the HA event loop. Ensure database connection ownership and concurrency are consistent with the chosen driver's guarantees.
- Manage resources through config entry setup, reload, unload and shutdown. Avoid orphan tasks and close database connections safely. Disabling the integration must not delete user data.
- Expose no sensitive entity state, event, or diagnostic by default. Future aggregate sensors are opt-in and must document Recorder and visibility consequences. Avoid exposing per-user location history in HA entity attributes even if the vault is unlocked.

## 9. Frontend and map architecture

The proposed primary UI is a dedicated sidebar panel using supported Home Assistant APIs. Prefer native components and theme variables where stable. Do not monkey-patch the existing Map dashboard. Evaluate reuse of native map components, but choose an independently controlled map if heatmap layers cannot be added through supported extension points.

Keep base map data separate from private activity overlays. Bundle required frontend code locally where feasible; avoid third-party analytics, scripts, fonts or external asset loading that is not necessary. Document base-map providers, tile request privacy and attribution. Provide a clear external-map configuration and a path to local tiles. Core activity management and private route processing must work without external accounts. If a basemap cannot be loaded, show a clear degraded state rather than lose imported tracks or statistics.

The map should fetch only the necessary authorized data for the current filters and viewport as justified by performance. Define a coherent filter state shared by map and statistics; prevent stale async responses after filter changes or locking. Never persist decrypted route data in browser storage.

### Filter and heatmap semantics (proposed defaults)

- AND across filter groups; OR within category, equipment and tag multi-selects. An empty selection means no restriction. Make unrated and unclassified activities explicitly selectable.
- Calendar periods use the configured Home Assistant/display time zone; use inclusive start and exclusive end instants to avoid boundary and daylight-saving errors. The activity inclusion date and behavior for missing timestamps must be documented and tested.
- Use the selected activity set consistently for map and statistics; do not count a track twice because of multiple associations.
- Normalize GPS sampling by distance or another justified technique to avoid slow travel, pauses, and different sampling rates dominating the heatmap. Preserve gaps and segment boundaries. Define the intensity metric clearly; a GPS heatmap is not a verified road-traversal count.
- Keep original track geometry untouched. Rendering simplification must be recomputable and must not alter underlying measurements.

### Responsive behavior

Design mobile and desktop flows together. Use a map-centered layout with collapsible filters on small screens and effective use of available space on desktop. All core workflows, including file import, metadata editing, category/equipment management and locking, must be usable by touch and keyboard as appropriate. Support light/dark themes, localized text, clear empty/loading/error states, and appropriate accessible control sizes. Follow UI_GUIDELINES.md and verify actual Companion App behavior separately from browser viewport emulation.

## 10. Testing and quality gates

Tests must be risk-driven, readable, and based on observable behavior. See TESTING.md when available. Use synthetic data exclusively in source-controlled fixtures, screenshots, and CI artifacts.

- Unit: parsing, validation, time-zone boundaries, missing measurements, distances, filter semantics, duplicate rules, and statistics without double counting.
- Integration: actual encrypted database, migrations, wrong password, interrupted writes, lock/unlock lifecycle, unauthorized access, API validation, config entry lifecycle and task cancellation.
- Security: no plaintext leakage in on-disk database artifacts or temporary upload files; malicious XML, oversized uploads, authorization bypass, sensitive cache/log/diagnostic leakage, lock during active requests, backups and recovery.
- Frontend/E2E: import → edit metadata → filter → map/statistics → export/delete; mobile and desktop, both themes, keyboard and touch-relevant interactions, locked-state transitions, failure states.
- Performance: representative large synthetic histories and bulk imports; measure event-loop responsiveness, memory and map interaction. Document actual environment, dataset and results before setting optimization targets.

CI should run meaningful backend tests, frontend checks/build, integration validation and relevant security checks. A coverage report is useful for identifying gaps but not proof of quality or security. Record unexecuted tests and limitations. Security-critical changes and pre-release validation require maintainer review; an AI-generated review alone is not a security audit.

## 11. Future exploration architecture

Road coverage is distinct from a heatmap. It requires a reference network, map matching, segment-level traversal information, and a defined query area. A future implementation may use OpenStreetMap data and a local routing engine such as Valhalla, subject to resource, licensing, accuracy and privacy validation. Map matching must be optional and must not make core functionality dependent on a heavy external service.

Record coverage by activity and matched segment or partial segment with a network version and appropriate uncertainty. Support category, equipment and date filtering, distinguish unknown or unmatched segments from unvisited ones, and handle changes in map data. Coverage is relative to the imported history and chosen network, not proof the user has never visited a place. A future planned route is a separate entity from recorded tracks. Routing must consider known access restrictions and disclose uncertainty. Do not send private routes to a matching service without explicit authorization.

## 12. Open decisions before implementation

| Decision | Required evidence |
| --- | --- |
| Encryption driver and deployment | Real HA installation and encrypted read/write/lock tests on supported platforms |
| Key derivation, database creation and recovery | Reviewed threat model, library guidance and end-to-end tests |
| Upload transport | Authenticated upload limits and verification that no plaintext staging occurs |
| Access policy | Explicit maintainer-approved user/owner/admin boundaries and backend tests |
| Panel and map library | Working mobile/desktop proof of concept and supported HA integration mechanism |
| Base map provider | Attribution, terms, privacy, connectivity and offline/degraded behavior |
| Dates, GPX multi-track imports and derived calculations | Written specification and edge-case fixtures |
| Supported HA versions and installation | Reproducible install and validation matrix |
| Backup, migration and removal policy | Tested restore and failure handling, documented user choices |

Do not mark these decisions as settled before their evidence is available. Update the roadmap and relevant documents as decisions are approved. Prefer small, reviewable implementation steps that preserve the architecture's security and maintainability properties.

## 13. Future desktop editions and licensing

**Status:** Product direction approved 2026-12-29; technical design proposed,
not implemented or validated. Home Assistant remains the current deployment
target. The desktop editions and commercial distribution are deferred.

### Shared code and platform boundaries

The target is one product with shared application behavior, not independent
macOS, Windows and Home Assistant forks:

```mermaid
flowchart TD
    HA[Home Assistant panel] --> UI[Shared TrackAtlas frontend]
    MAC[macOS desktop shell] --> UI
    WIN[Windows desktop shell] --> UI
    UI --> HOST[Platform-specific authorized transport]
    HOST --> CORE[Shared Python application logic]
    CORE --> VAULT[Local encrypted vault]
    CORE --> MAP[Local public map assets]
    CORE --> ROUTE[Local routing engine]
```

During current development:

- Keep GPX parsing, domain rules, statistics, spatial processing, routing
  requests and route editing logic independent of Home Assistant where
  practical. Pass explicit inputs such as timezone, paths and identity
  instead of introducing new dependencies on HA globals in domain logic.
- Keep HA authentication, config entries, lifecycle, executor integration,
  transport and navigation at the platform boundary. Do not weaken existing
  owner checks or vault locking to make later reuse easier.
- Keep frontend map styles, route editing, history filtering, localization
  and UI behavior reusable. Keep host-specific navigation, authentication,
  file handling and theme integration separate when changing related code.
- Use the same versioned encrypted data model and migration semantics.
  Future cross-platform backup/import requires explicit compatibility and
  owner-binding validation; never open one writable vault concurrently
  from multiple hosts or share a live database over a network.
- Keep reproducible public OSM/Digiroad, PMTiles and Valhalla assets separate
  from private vault data, with platform-appropriate data locations and
  exclusion from normal backups. Preserve route-planning privacy and
  attribution requirements regardless of deployment.
- Software and public map-package lifecycles are separate. Store each
  package persistently outside integration/app installation artifacts,
  version it independently and retain compatible installed data through
  software upgrades, restarts and reloads without any artifact transfer
  or rebuild. Use explicit package-level updates and dependency approval;
  default automatic data updates off. Missing/incompatible packages do
  not trigger implicit downloads. RP02-A01/A02 are blocking acceptance
  gates, shared with future desktop editions.
- Use user-selectable public map packages with shared versioned package
  identity, compatibility and install/update/remove semantics across hosts.
  Keep the package manager separate from private storage and map-layer
  visibility. HAOS should consume validated ready-to-use artifacts rather
  than require nationwide build intermediates; deployment and distribution
  details remain subject to RP02 validation. See ROUTE_PLANNING.md.
- RP02.4 starts with an explicit cache-root inventory and versioned public
  package contract shared across hosts. Keep host authentication, storage
  location and safe filesystem operations separate from package identities
  and compatibility. See [RP02.4](ROUTE_PLANNING.md#rp024--independent-map-package-management).
- Extract shared logic incrementally when there is a concrete benefit.
  Do not move the existing integration, introduce speculative interfaces,
  select a desktop framework or add licensing dependencies during RP02
  solely for hypothetical reuse.

The current frontend test harness demonstrates the panel in a controlled
host with synthetic data; it is not a working standalone backend. The
current vault and API still depend on HA lifecycle and authorization. A
future desktop spike must verify real reuse rather than assume compatibility.
Electron and Tauri are candidates, not selected dependencies. Evaluate their
map rendering, secure process boundaries and Python/SQLCipher/Valhalla
packaging on macOS and Windows before choosing.

### Deployment modes

- **Standalone (primary):** local backend, encrypted vault, downloaded
  public maps and local routing. No HA or continuous internet connection
  is required for normal use with installed maps and valid activation.
  A licensing-only activation service is a candidate described below;
  no hosted application backend or private-data processing is required.
- **Connected (optional future candidate):** access the user's existing HA
  vault through the authorized HA API, using its current owner and lock
  policy and secure transport. Do not copy the vault or silently synchronize
  private data. Authentication, session lifetime and cache clearing must be
  separately validated before implementation.

Desktop installers should eventually bundle required runtime components
and offer reproducible map acquisition. Exact supported OS versions and
CPU architectures, installation format, code signing, notarization and
trusted update mechanism are pending platform validation.

### Commercial desktop license

The approved business direction is a one-time purchase with a perpetual
entitlement to the purchased desktop version, not a subscription. One
personal license must work across both macOS and Windows and allow the
holder to use both. Deter casual sharing with other people without intrusive
DRM or a continuous internet connection. Prefer optional paid major-version
upgrades; exact version entitlement, price, device allowance, refund and
update policies require later approval.

Proposed implementation:

- A purchase creates one platform-independent entitlement. A small
  HTTPS activation API registers a limited number of devices per entitlement
  (two concurrent registered devices is the initial candidate, not a final
  limit). Registration must be atomic, rate-limited and idempotent.
  Purchasing once must not require separate Windows and macOS entitlements.
- Each installation generates a device key pair; prefer non-exportable
  OS-protected keys where supported and verified. Do not collect hardware
  serial numbers or build a hardware fingerprint. Bind the signed,
  versioned activation grant to the device public key and verify possession
  locally. Copying an activation file alone should not activate another
  device. The device key is separate from the vault encryption key.
- A maintained signature library (Ed25519 candidate for signing grants)
  verifies grants locally against a bundled public verification key.
  The service signing private key stays outside every shipped application
  and repository; do not implement custom cryptography.
- Allow the owner to inspect registered devices, deactivate an old device
  and replace a lost or reinstalled computer using a securely authenticated
  recovery mechanism. Do not disclose purchase credentials in URLs or logs.
- Keep payment/issuance and entitlement verification separate from the
  application core, vault encryption and authorization. The service only
  needs minimal entitlement and device-registration information, not
  private routes, coordinates, vault keys or payment card data. Minimize
  IP/log retention; no usage analytics, route-dependent calls or tracking.
- Evaluate a permanent device-bound grant versus a periodically renewed
  grant (for example 90-day offline validity with a grace period). A
  permanent grant cannot be remotely revoked on an offline device; renewal
  bounds that risk but introduces service availability and offline-duration
  trade-offs. Do not promise simultaneous-use detection while devices are
  offline. No per-launch or continuous connection requirement. The exact
  renewal, grace, offline activation, service outage and service retirement
  policies must be agreed before implementation. Provide a lasting
  activation/recovery path if the service is discontinued; a licensing-only
  network dependency is a proposed exception requiring explicit approval,
  not a relaxation of the current HA local-first requirements.
- Missing, invalid or version-ineligible licenses must not grant paid
  functionality, bypass authentication, prevent authorized recovery or
  export of existing private data, or alter/delete the vault. A license is
  not an encryption key or proof of vault ownership. Define a safe recovery
  path and license reissue procedure before release.
- Avoid intrusive DRM. Local verification cannot guarantee that a
  modified desktop binary will enforce entitlement; do not claim otherwise.
  If a license includes personal information, treat it under the applicable
  privacy and sensitive-data storage requirements.

The current repository retains PolyForm Noncommercial 1.0.0. No commercial
grant, relicensing or change to the HA edition follows from this plan.
Before selling an official desktop build, confirm rights to all included
code and contributions, review native/software dependency licenses,
commercial desktop terms, and the OSM/ODbL and supplemental public
road-data obligations (including attribution, derived-data distribution
and share-alike where applicable). Keep software entitlement distinct
from public-data licensing. Review purchase, tax and consumer obligations
with appropriate expertise before commercial release.

### Desktop acceptance gates

Require actual installed-build tests on each supported OS/architecture:
real SQLCipher encryption, locked restart, owner authorization, stale
request rejection, encrypted backup/restore and migration, no plaintext
staging or persistent private frontend cache, trusted installation and
updates, local map/routing operation and resource cleanup. For local backend
IPC, isolate processes, restrict access to the authorized app session, and
verify that other local or browser callers cannot bypass authorization.
Test license tampering, cloned grants, concurrent activation requests,
device limits and replacement, unsupported versions, offline operation,
service outage, license loss/reissue and data recovery independently of
entitlement. Connected mode
requires additional HA API and transport tests. Synthetic browser previews
and local Python tests alone do not establish desktop support.
