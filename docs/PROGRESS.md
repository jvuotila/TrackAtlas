# TrackAtlas development status

**Baseline:** `main` through [PR #31](https://github.com/jvuotila/TrackAtlas/pull/31)
(`efb20b8`, 2026-12-19). **Current milestone:** M07, validation and follow-up.
**Target:** `0.1.0-alpha.1`, synthetic testing only.

This is the current handoff. [DECISIONS.md](DECISIONS.md) records rationale,
[ROADMAP.md](ROADMAP.md) tracks future scope, and Git and PRs retain change
history. Update this page when implementation, verification, or priorities change.

## Implemented

| Area | Current behavior |
| --- | --- |
| M01–M03 · Installation and vault | Admin-installed HA config entry and packaged HACS sidebar. Separate owner-bound SQLCipher vaults for active non-system HA accounts, legacy owner compatibility, manual unlock, manual/idle/restart locking, and explicit direct-LAN HTTP opt-in. The current schema is v4. |
| M04 · Import and export | Picker or drag/drop starts read-only preview. Up to 100 files per batch, 16 MiB and 150,000 points per file. Preview includes per-file results, live filename-prefix removal and optional GPX-year tags. Confirmation imports each valid file independently. Exact and supported normalized duplicate checks, distance and elapsed duration, and explicit byte-identical GPX export are implemented. |
| M05 · Library and metadata | Editable activity names, notes, date overrides, ratings, favorites, and associations. Localized classification CRUD, optional category route colors, year-tag backfill, bulk classification changes, and confirmed single or bulk deletion. Library retains nested GPX year/month accordions and its own filters. |
| M06–M07 · Workspace and map | Map opens after unlock. Routes and five-level Heatmap share filtered activity selection and totals. Map ribbon supports category, equipment, tag, month, and rating filters. Starting framing is configurable, with either a home-centered radius or Fit to screen. Wheel zoom, live center coordinates, recentering, and click-to-highlight with a read-only route card are implemented. OSM imagery requires remembered per-user consent. |
| M07 · Geometry and recent UI | Zoom detail is shared by Routes and Heatmap, with bounded overview fallbacks. Optional local Valhalla matching provides derived display geometry. The Lovable-inspired import, filter, library, detail, and edit layouts are merged. |
| M08–M09 · Statistics and release | Basic filtered totals are in the map. Dedicated statistics and category/equipment summaries are unfinished. Integrated verification and release review remain open. |

## Verified

- **Automated baseline:** [PR #31 CI](https://github.com/jvuotila/TrackAtlas/actions/runs/50486621428)
  passed the Python and Chromium suites, lint, type and syntax checks, the
  SQLCipher probe, and Hassfest. Tests use synthetic data, including the
  geometry fallback and a simulated loopback matcher. Home Assistant Core
  2026.4.0 is the development baseline and HACS minimum. The pinned integration
  dependency is `sqlcipher3==0.6.5`.
- **Earlier HA OS checks:** The maintainer verified automatic SQLCipher
  installation, restart locking, separate account vaults, and v1 → v2 and
  v2 → v3 unlock upgrades on a disposable Proxmox VM. They verified synthetic
  GPX preview and normalized duplicates, and later the 300 km starting
  view, wheel zoom, live coordinates, and route highlighting after HACS
  updates. These checks cover earlier builds.
- **Recovery evidence:** Core backup tests covered a closed vault and a
  synthetic import paused before commit. HA OS Supervisor smoke tests restored
  two synthetic vaults backed up while unlocked, and preserved an earlier GPX
  after a backup overlapped a later import. The Supervisor vault-copy timing
  and archive journal contents were unverified. See the [recovery procedure](TESTING.md#ha-os-supervisor-recovery-during-gpx-import).

## Known limits and next tasks

1. **Verify the current build through HACS on the Proxmox VM.** Use synthetic
   tracks to retest the earlier cutoff or disappearing routes in both modes,
   including dense libraries, wheel zoom in both directions, and panning.
   Check the restyled Finnish workflows and OSM imagery and attribution. Record
   the tested commit, HA versions, and results here. PR #31's coverage is
   automated and preview-based.
2. **Measure large-library behavior.** The newest 200 matching activities can
   enter the map query. An overview or detail can simplify geometry or omit
   paths when output caps are reached. The geometry warning can appear even
   when a fallback preserves coverage. Verify visible coverage, latency, and
   responsiveness on HA OS before changing caps.
3. **Verify a real local Valhalla service with synthetic routes.** Loopback
   transport, accepted/rejected responses, and source preservation have
   automated coverage. Deployment, real road matching quality, and resource
   use remain unverified. Follow the [setup instructions](../README.md#optional-local-road-matching).
4. **Triage remaining MVP work.** Compare current behavior with the
   [Specification](SPECIFICATION.md) and [Acceptance](ACCEPTANCE.md). Dedicated
   statistics, richer batch metadata assignment, a complete mobile/Companion
   App and theme walkthrough, supported platform validation, and release review
   remain open. Keep development synthetic-only until the applicable security
   gates are met. Release and tag creation require maintainer authorization.
