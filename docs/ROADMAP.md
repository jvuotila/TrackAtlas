# TrackAtlas Roadmap

## Purpose and status

TrackAtlas is a privacy-first, activity-agnostic Home Assistant integration for personal route history, interactive maps, heatmaps, and exploration. This roadmap is a proposed sequence, not a release promise or a claim that features are implemented. The maintainer approves scope changes and releases. AGENTS.md defines mandatory quality and security requirements for every milestone.

## 0.0.x - Foundation and technical validation

- Establish the custom integration structure, config flow, frontend build, CI, and test environment.
- Define the supported Home Assistant versions and deployment architectures.
- Validate an encrypted database implementation on supported Home Assistant environments; evaluate SQLCipher or an equivalent reviewed solution.
- Document the threat model, key management, lock/unlock lifecycle, migration and backup strategy.
- Prototype a Home Assistant custom panel and mapping library; evaluate supported native map extension points.
- Verify map source privacy, licensing, attribution, and frontend distribution requirements.
- Record architecture decisions and establish synthetic GPX fixtures.

Exit gate: encryption, authentication, and deployment feasibility are demonstrated; no real user activity is persisted before these controls are in place. Unresolved blockers are recorded rather than bypassed.

## 0.1.0 - First usable release (MVP)

### Activities and storage

- Mandatory encrypted local storage for source files, metadata, and derived personal data.
- Manual database unlock after restart, explicit lock, and safe locked-state behavior.
- Single and bulk GPX import, validation, progress, per-file failures, and deterministic duplicate detection.
- Activity list and details, editable names, notes, one-to-five-star ratings plus unrated state, favorites, tags, categories, and equipment.
- User-defined categories and equipment, with multiple associations per activity and archival without loss of history.
- Immutable original track data, original GPX export, and confirmed deletion.
- Basic distance, duration (when timestamps permit), and activity/equipment statistics.

### Maps and user experience

- Home Assistant sidebar panel, individual tracks, and heatmap.
- Calendar day, week, month, year, all-time, and custom date range filters.
- Combinable category, equipment, tag, rating, and favorite filters; clear empty and error states.
- Responsive mobile, tablet, and desktop layouts; light and dark themes; accessible controls.
- English, Finnish and Swedish translations with an extensible localization structure.
- Home Assistant UI-based setup and HACS-compatible repository structure.

### Release gate

- End-to-end import, edit, filter, visualize, export, delete, lock, and unlock workflows validated.
- Encrypted persistence and locked/unauthorized access tested against the actual implementation.
- Tests cover malformed GPX, missing timestamps, segment gaps, duplicates, date boundaries, and multi-association statistics.
- Backup/restore and migration behavior tested for the supported environment.
- Mobile and desktop browser tests run; any unverified Companion App or device compatibility explicitly identified.
- Installation, privacy limitations, supported environments, and recovery instructions documented.
- Maintainer reviews the result and explicitly authorizes release. Use synthetic data for early alpha testing until security validation is complete.

Implement the MVP in small vertical slices, not as one large coding task. A slice includes its tests, documentation, and validation before the next slice starts.

## 0.2.x - Insights and Home Assistant integration

- Expanded statistics, period comparisons, and saved filter presets.
- Privacy-conscious opt-in aggregate sensors and events, with documented Recorder implications.
- Equipment distance and usage thresholds, maintenance tracking where useful.
- Improved large-history performance based on measurement.
- Metadata-aware export and import, subject to secure export handling.
- Optional geographic markers and personal location notes.

## 0.3.x - Additional import sources

- FIT and TCX support using the same normalized activity pipeline. See the
  [activity import plan](ACTIVITY_IMPORT_PLAN.md) for implementation and acceptance criteria.
- Authenticated import API and optional automated file ingestion with no plaintext staging owned by TrackAtlas.
- Import rules for default categories, equipment, and tags.
- Activity inbox for optional review and enrichment of automatic imports.
- Garmin Connect and other provider integrations where API access, terms, and data retention rules permit.
- Strava only after confirming that its current terms permit the intended use; no circumvention of provider restrictions.
- Idempotent synchronization, secure credential storage, and cross-source duplicate handling.

External providers are optional. The core product must not depend on them.

## 0.4.x - Exploration and road coverage

- Local or explicitly authorized map matching.
- Highlight visited and unvisited roads relative to selected activity history.
- Surface, road/path type, and access filters with clear unknown-data handling.
- Unique covered distance and newly explored segments.
- Area-based coverage statistics and geographic grid exploration.
- Handle partial traversal, matching uncertainty, and road network updates.

Technical gate: validate map matching quality, resource requirements, licensing, and privacy before choosing an engine. An optional service may be justified. Support other activity types without assuming that all movements follow roads.

## 0.5.x and later - Route planning and expansion

See [ROUTE_PLANNING.md](ROUTE_PLANNING.md) for the agreed product direction,
technical candidates, storage budget, requirements and incremental validation
gates. The first planner combines route editing with passive activity history;
automatic network-coverage optimization is not a prerequisite.

- RP01: regional local vector-map feasibility completed (2026-12-29).
- **Geographic scope:** Route Planner and its detailed map, enrichment,
  terrain, search and roadworks packages are Finland-only. Preserve existing
  Finland/Sweden/Norway/Estonia Valhalla historical matching and worldwide
  activity history. Foreign planner expansion is not on the current roadmap.
- RP02 (in progress): introduce production OSM vector maps with surface, road type
  and barrier layers, country installation/update/rollback and backup
  exclusion; preserve existing history and heatmap behavior. RP02.3a pilots
  Digiroad and public road-condition enrichment before RP02.3b authenticated
  tile delivery. Introduce a separate Road condition layer only after
  validation; condition-aware routing remains an RP04 candidate.
- **Mandatory RP02 and later release gates (RP02-A01/A02):** ordinary
  integration/HACS and companion app software updates trigger zero map
  artifact downloads or rebuilds; retain installed compatible packages
  through updates and restarts. Independent per-package version/update
  management with explicit dependency approval, offline reuse and
  automatic package updates off by default. Verify on real HAOS before
  production release; see ACCEPTANCE.md and TESTING.md.
- RP02 public map delivery: user-selectable Finland planner/purpose packages,
  independent installation and layer visibility, verified local package
  lifecycle, measured storage/update budgets and HAOS backup/restore.
  Keep optional contours default-uninstalled and compare compact variants.
  Complete national Digiroad packaging first; production distribution and
  package management remain subject to RP02 validation.
- RP02.4: implement independent map package management in slices (inventory,
  administration UI, trusted acquisition, update/rollback, real HAOS gates).
  Share package identity and lifecycle contracts with future desktop hosts;
  see [RP02.4](ROUTE_PLANNING.md#rp024--independent-map-package-management).
- RP02.5: app store and GHCR software distribution before the remaining
  RP02.4.5 acceptance tests; native app update controls and a verified
  local-to-store migration without map or graph downloads.
- RP02 map/UI follow-ups (approved 2026-12-31): finish RP02.5.4 map
  inventory layout; automatically prefer validated Digiroad surface
  data with OSM fallback, move coverage to diagnostics; pilot MML road
  barriers/gates and optional MML raster hillshade. Validate before
  adopting new sources or packaging; see DECISIONS.md for requirements.
  Orthophoto pilot concluded 2027-01-01: aerial imagery is excluded
  from TrackAtlas due to storage requirements; no follow-up implementation.
  RP02.4.5 real HAOS acceptance remains mandatory.
- RP02 map package update notifications (approved 2027-01-01): after
  PR #128 is merged, implement a separately released, authenticated map
  catalog, opt-in metadata checks independent of software updates, backend
  compatibility and newest-compatible-release selection, and a shared
  available-update count on the map workspace wrench, settings section
  and Map packages launcher. The catalog must support multiple releases
  for the same package and must not advertise unsupported updates.
  Follow RP02-A04 and the matching ROUTE_PLANNING.md requirements.
  Production hosting and public distribution still require approval
  and RP02-A03 license review.
- RP02 remaining implementation order (updated and approved 2027-01-02):
  1. PR #130 merged. Private end-to-end relief distribution pilot
     accepted on reference HAOS (install, update notifications, update,
     restart/offline and rollback); see PROGRESS.md. Pilot PR #131 merged
     before starting hillshade. Public distribution remains gated by
     RP02-A03 and RP02-A04; remaining acceptance checks are open.
  2. National 32 m MML hillshade production lifecycle support merged
     (PR #132), Valhalla 1.6.2 released (PR #133 and Apps commit
     `66d2b56`), and installation/render/restart acceptance confirmed
     by the maintainer on reference HAOS. See PROGRESS.md.
  3. Full-workspace Route planner mode implemented in this focused PR,
     replacing the test dialog. CI and real HAOS acceptance pending
     before the pavement pilot.
     Hide the recorded-activity shortcuts, filter ribbon, library launcher
     and history summary only in Route planner. Retain shared map settings,
     update badge, mode navigation and vault controls. Design new planning
     controls separately; do not wait for the full RP03 route editor.
  4. Once PR #136 is merged and planner acceptance is confirmed, implement
     the approved road-readability style refinement in a separate PR from
     clean main: wider paved road hierarchy, unified gold on main/smaller
     numbered roads, and matched gravel width classes. Iterate after HAOS
     visual QA; retain current archives, routing and layer behavior.
  5. PR #138 merged; maintainer requested the next focused PR from updated
     main. Pilot the three nationwide 2026 Väylävirasto pavement-work/change
     datasets; repeat with validated 2027 data when available. Real planner
     background/resume acceptance and pavement preview QA remain pending.
  6. **Combined PR 1 — Pavement works and road condition.** Start from
     updated clean main only after the current pavement pilot PR is merged
     and its pilot/HAOS regression acceptance is recorded. Add all three
     optional Väylävirasto pavement-work/surface-change datasets, with
     direct nationwide source acquisition, local validation, independent
     installation/update/removal, owner-controlled refresh and package-aware
     layer controls. No TrackAtlas artifact hosting is required for these
     datasets. Keep planned and completed work distinct; show available
     localized, clickable work details. After verifying the work matching
     and refresh lifecycle, implement the display-only estimated-good
     condition with completion-date and newer-measurement precedence.
     Redesign the localized road feature details with meaningful attributes
     and source provenance; restore measurement-based width/surface styling
     through whole-road reconciliation, not fragment overpainting. Validate
     each of these steps within the same PR, and preserve the original
     condition values, explicit unknowns/conflicts, existing map archives'
     compatibility and routing behavior. See
     [estimated pavement condition](ROUTE_PLANNING.md#estimated-pavement-condition-after-resurfacing-approved-2027-01-02)
     and [road details](ROUTE_PLANNING.md#rp02--road-feature-details-and-deferred-street-view-2027-01-02).
     Street View remains deferred.
  7. **Combined PR 2 — Speed limits.** After PR 1 is merged and accepted,
     add the nationwide optional speed-limit package with direct, easy
     user-controlled refresh for regular/winter limits and source validity.
     Render sign-like labels without hiding condition colors, show speed
     limits in road details and extend the map legend. Verify simultaneous
     condition/speed display and lifecycle.
  8. **Combined PR 3 — Fuel stations, outdoor and overnight points.**
     After PR 2 is merged and accepted, add the independently managed
     optional POI packages and source/license/freshness checks. Provide
     fuel-station chain filters (ABC, Neste, SEO, St1, other) and independent
     campsite, lean-to and wilderness-hut layers, local symbols, clickable
     details, and package-aware controls. Verify installation, update,
     removal, independent visibility, and offline behavior for each package.
  9. Validate companion builds and obtain separate approval for any required
     companion release (including planned Valhalla 1.7.0) before real
     HAOS tests that depend on the released software. Software publication
     is not authorized by bundling implementation work in these PRs.
  10. Perform combined RP02 HAOS acceptance on both reference instances
      with all supported layers installed, including concurrent road
      condition/speed-limit display and independent layer toggles,
      source refresh and failure recovery, saved selections,
      install/update/remove, local/offline use and desktop/mobile
      performance. Retain all source-specific acceptance checks.
  11. Approve production distribution, licenses, hosting and signed catalog
      publication only after the remaining mandatory RP02 gates.

  Maintainer-approved RP02 completion gate (2027-01-02): finish and accept
  the three combined functional PRs before starting RP03 route editing.
  Each PR starts from updated clean main after its predecessor is merged;
  use focused commits within a PR rather than splitting tightly related
  implementation into separate PRs. CI, dataset-specific validation,
  license, privacy, compatibility, companion release and distribution
  gates remain mandatory; no source or release is approved by scheduling
  alone.
  See [pavement pilot](ROUTE_PLANNING.md#rp02--pavement-works-and-surface-change-pilot)
  and [road readability and additional layers](ROUTE_PLANNING.md#rp02--road-readability-and-additional-optional-map-layers-approved-2027-01-02).
  The integrated workspace does not waive any release gate.
- RP03–RP04 routing preferences: evaluate avoid highways, tolls, ferries,
  unpaved/poor-condition roads, gates and private roads. Distinguish
  preferences from verified strict exclusion; no silent relaxation.
  See DECISIONS.md for source and access constraints.
- Establish and validate [HAOS hardware profiles](HARDWARE_REQUIREMENTS.md)
  on representative real systems before declaring minimum/recommended
  full-planner support; prefer prepared packages over mandatory HAOS builds.
- RP03–RP04: point-and-click planner with drag-to-insert waypoints, per-leg
  independently selectable surface-aware routing and explicit manual free
  drawing without snapping, passive filtered history and gates toggles,
  local address/place search,
  planned route storage, GPX export and route summaries. Optional follow-up:
  local Roadworks layer from opt-in Digitraffic refreshes, route warnings
  and validated closure avoidance; no dependency for basic planning.
- Optional terrain follow-up: regional contour pilot, local independently
  installable terrain layers, zoom-aware cartography and a shared Map layers
  control with independent switches. Later evaluate elevation profiles,
  ascent/descent, gradients and climb-aware cycling routing. Do not block
  RP02.3b or basic route editing; see ROUTE_PLANNING.md.
- RP05–RP06: versioned road coverage, prefer new segments and optionally
  favorite/highly rated routes, then history-aware round-trip generation.
- Explore additional activity formats, richer metrics and optional map sources.

Routing must respect known access restrictions and disclose uncertainty. It must not claim that mapped routes are necessarily legal, safe, or physically suitable.

## Long-term - Standalone desktop applications and commercial licensing

Approved product direction (2026-12-29); no release version or date assigned.
Continue the existing Home Assistant and route-planning milestones first.

- Provide independently installable macOS and Windows editions of TrackAtlas,
  without requiring Home Assistant, Docker, or a separately installed Python
  runtime for normal desktop use.
- Reuse the same application logic, frontend, encrypted vault format, local
  maps, routing and future exploration features across all editions. Keep
  Home Assistant integration and platform-specific packaging at their
  respective boundaries. See [desktop architecture](ARCHITECTURE.md#13-future-desktop-editions-and-licensing).
- Prioritize fully local standalone use. Evaluate an optional connected mode
  that accesses an existing Home Assistant TrackAtlas vault via its authorized
  API; independent desktop use must not depend on this mode.
- Offer an official desktop edition under a one-time purchase model, with
  permanent entitlement to the purchased version and local license
  verification. One personal license must cover both macOS and Windows.
  Deter casual license sharing through a limited number of registered devices
  and a possible activation API, while preserving offline use between
  activation checks. Device limit, renewal policy, major-version upgrades,
  pricing and distribution channels remain open.
  Preserve the existing Home Assistant distribution and licensing during
  current development; no paid-license requirement for the integration.

Future implementation gates, in order:

1. Validate reuse of the real backend and frontend outside Home Assistant,
   initially with synthetic data. Select the desktop shell and packaging
   approach only after testing both target operating systems.
2. Verify secure vault operation, local maps, routing, native dependencies,
   storage/backup/recovery, installer and update behavior on supported targets.
3. Validate a minimal device activation service, signed device-bound
   entitlements, device replacement, offline behavior and recovery, with no
   impact on ownership, access to private data or export. Approve any
   licensing-network dependency and service retirement policy explicitly.
4. Review software and map-data distribution rights, commercial terms,
   payment/tax obligations, installer signing and release readiness before
   any paid distribution.

These are future milestones, not prerequisites for RP02 or the Home Assistant
release. Do not start a parallel implementation or add desktop dependencies
until the maintainer approves that milestone.

## Ongoing requirements

Every milestone inherits mandatory encryption, local-first processing, no telemetry, data ownership, responsive and accessible UI, readable code, and meaningful testing. Keep architecture decisions and progress in the repository. Do not promote unimplemented or unverified features to completed status.

Version numbers and the sequence after the MVP are provisional. Reprioritize based on actual user feedback, technical findings, and security considerations.
