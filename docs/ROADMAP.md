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
- English and Finnish translations with an extensible localization structure.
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

- Plan routes using explored and unexplored network data.
- Prefer new segments, optionally include favorite or highly rated routes.
- Export planned routes as GPX for external navigation.
- Keep planned routes distinct from immutable recorded activities.
- Explore additional activity formats, richer metrics, and optional map sources.

Routing must respect known access restrictions and disclose uncertainty. It must not claim that mapped routes are necessarily legal, safe, or physically suitable.

## Ongoing requirements

Every milestone inherits mandatory encryption, local-first processing, no telemetry, data ownership, responsive and accessible UI, readable code, and meaningful testing. Keep architecture decisions and progress in the repository. Do not promote unimplemented or unverified features to completed status.

Version numbers and the sequence after the MVP are provisional. Reprioritize based on actual user feedback, technical findings, and security considerations.
