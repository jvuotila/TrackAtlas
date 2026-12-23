# TrackAtlas — functional specification

## Vision

A privacy-first, self-hosted personal activity atlas for Home Assistant: import recorded journeys, visualize movement history, explore new places, and manage activity metadata and equipment. Applicable to any activity (motorcycling, cycling, hiking, paddling, travel, etc.) without encoding any of them in domain logic.

Product identity: TrackAtlas; domain `trackatlas`; target `0.1.0-alpha.1`. English source UI with Finnish translation; other locales extensible. Preserve the existing brand/icon.png and brand/icon@2x.png under custom_components/trackatlas/. This specification describes target behavior, not implemented functionality. Where ARCHITECTURE.md presents provisional product behavior, use this specification for the MVP; record conflicts explicitly rather than weakening a security requirement.

## MVP requirements

### F01 — Installation and first run
- UI-based configuration; no YAML required. One admin-installed config entry with one private vault per active HA user. The TrackAtlas sidebar is available to regular users. Only the authenticated owner can access their vault through TrackAtlas. No sharing or owner transfer UI in alpha; document recovery limitations.
- First run sets a strong passphrase with confirmation and initializes a verified encrypted vault. Existing vault must never be replaced implicitly. On restart, show locked state and require manual unlock.
- Register TrackAtlas as a sidebar panel; use normal HA navigation and theme variables. Setup/unload/reload must not register duplicates or leave jobs/connections behind.
- HACS-compatible layout, packaged frontend, manifest, translations, documentation and manual custom_components installation. Public HACS listing is not required in alpha.

### F02 — GPX import
- Accept one or several GPX files via picker or drag/drop. A single file represents one activity, retaining all valid track segments in original order. Do not silently merge separate files or draw connectors across segment gaps. GPX `trk/trkseg/trkpt` supported; files with only planned routes/waypoints are rejected with a clear explanation for alpha.
- Show a preview/summary and allow metadata assignment after the owner has unlocked the vault. Preview data is transient and subject to the same privacy rules as saved activities. Support shared metadata defaults for batches with per-file overrides, per-file success/error/duplicate result. Import each file atomically, failures do not corrupt successful imports. No disk-backed unencrypted upload staging.
- Store original bytes exactly as received, original filename as private metadata, and normalized points for rendering/analysis. Compute SHA-256 over the original bytes and store the digest only inside the encrypted vault for exact duplicates; also detect identical normalized tracks with reliable timestamps via a versioned fingerprint. Validate the fingerprint rules against synthetic fixtures before enabling automatic skipping of normalized duplicates. Never silently merge merely similar tracks or timestamp-free tracks from distinct files; present warning/skip/explicit override where ambiguous. Repeat import is idempotent by default.
- Validate XML safely, coordinate ranges, finite numbers, limits, and supported GPX format. Reject corrupt or empty tracks with sanitized errors. No XML external entities, DTDs or external resource resolution. Preserve original bytes even when normalized representations differ.
- Extract recorded start/end times when available, distance, duration and elevation where reliable. Do not invent missing times, elevation or distance. Distance is a geodesic sum within each segment only; elapsed duration is end minus start when valid, not moving time. Missing values shown as unknown. Elevation gain and loss require documented, tested filtering; omit them when elevation coverage is insufficient.
- Keep recorded timestamps immutable. Allow a separate user-editable activity date (override) for missing or incorrect dates; never rewrite GPX. If date is missing, ask for a date or allow undated. Never silently use import date as recorded date.

### F03 — Activity management
- Scrollable list grouped by recorded year and month, newest groups first and earliest recordings first within each month, with search, filters, date, name, category, equipment, distance, duration and rating. Undated items explicitly identified. Select an activity to show its track and details.
- The list's name search matches case-insensitive substrings of the displayed activity name. Show a flat list whenever a search or activity-selecting filter is active, newest effective dates first and undated items last; restore the calendar grouping when filters and search are cleared. Select activities in either view and review the selection before editing their categories, equipment, or tags together.
- The activity list and map share one filter state and matching activity set. The activity list filter panel applies minimum rating, favorites, category, equipment, and tag badges immediately; the map toolbar provides date and speed controls. Activity name/notes search also filters the map. Opening one activity highlights its route without changing the filtered set or refetching map geometry. Checkbox multi-selection never changes the active route; if it overlaps an individually opened activity, that open activity remains the active route.
- Editable after any import: name, optional rating (integer 1–5 or null), notes (plain text), multiple categories, multiple equipment items, multiple tags, favorite, optional activity-date override. All are optional except a non-empty display name (default generated from GPX name or filename). No restriction on activity type.
- Show moving average speed and top speed in the map popup and activity details. Moving average is distance divided by time across cleaned legs at or above 1 km/h. Top speed uses the fastest corroborated short rolling ground-speed average after adaptive GPS spike rejection. Split the analysis at missing, non-increasing, and long timestamp intervals. If no eligible legs exist, show the value as unknown.
- Show elevation gain and loss as rounded whole-meter values and a responsive elevation profile in both activity detail views. Derive them from GPX elevations after median filtering and a documented noise threshold; do not connect profile lines across missing elevations or source segment boundaries. Hide these details when fewer than three plausible elevations are available or valid elevations cover less than 80% of the recorded points. Use cumulative geodesic distance for the horizontal axis when available, otherwise use point order. Persist only a bounded, versioned derived profile in the encrypted vault.
- Original bytes, recorded timestamps, coordinate sequence, recorded elevations, original source identifiers and derived metrics are not editable. Recalculation changes only derived results. No geometry editor, snapping modifications or track trimming in alpha.
- Save/cancel and clear validation feedback. Atomic metadata updates. Use revision/version to reject stale writes where practical; never silently overwrite user changes. Bulk edit categories, equipment and tags with explicit add/remove/replace semantics and confirmation for destructive changes.
- Delete an activity after confirmation, including source bytes, normalized geometry, link rows and derived data. Invalidate dependent caches/stats. Explain deletion does not remove prior backups and does not guarantee forensic erasure from SSDs. Export original byte-for-byte GPX only by explicit owner action, with plaintext export warning and no server-side persistent staging.

### F04 — User-managed classifications
- Categories: CRUD with a name unique among categories. No seeded mandatory sports. Multiple categories per activity.
- Equipment: CRUD with a name unique among equipment. Multiple items per activity (e.g. bike and shoes or helmet). Show total distance, elapsed duration where known, count and last effective date within the authenticated panel. Do not sum equipment totals as global distance.
- Tags: user-created free-form labels, reusable with rename and removal. Normalize whitespace, define case-insensitive uniqueness, validate max lengths and render safely. Category/equipment names likewise unique by documented normalization within their collection. Use stable IDs; renaming retains associations.
- Archive referenced categories/equipment by default; keep history/filterability. Permanent deletion only if unreferenced or after explicit confirmation to unlink; never delete activities by deleting labels. No default mapping or mandatory categories.

### F05 — Map and heatmap
- Dedicated panel map with zoom/pan/fit, empty/loading/error/locked states and individual route mode plus heatmap mode. Selecting a route leads to activity details; overlapping lines do not imply unique road count.
- Routes and Heatmap use the same zoom-dependent display geometry. Simplify each continuous path, preserving recording gaps and using finer detail at closer zoom. When the owner enables local road matching, use accepted matches and retain recorded geometry for unmatched stretches. Heatmap counts overlapping activities at each rendered pixel once per activity, independent of recording density and repeat passes within one activity. This is a visual approximation of overlap. Show when geometry limits are reached.
- Route overlays may split at isolated, clearly unreliable timed GPS legs. This is display-only: do not modify imported GPX, derived activity metrics, or invent a connector across a rejected leg. If timestamps are unavailable, preserve the existing route rendering rather than infer a gap.
- The shared query supports day, ISO week (Monday start), calendar month, year, all time, custom date range, categories, equipment, tags, rating minimum or unrated, favorite only, and name/notes search. Each view exposes the controls appropriate to it. Multi-select within a dimension uses OR, across dimensions uses AND. Empty selection = no constraint; provide explicit uncategorized/untagged/no equipment filters. Archived items can be selected. A selected date scope excludes undated activities unless explicitly requested via undated filter.
- Time boundaries use configured HA time zone and effective activity start/date, with inclusive start/exclusive end and DST-safe conversion. Date-only overrides remain local calendar dates. Do not split activities at midnight in alpha; document this.
- The map speed filter clips route and heatmap geometry to the selected km/h range. The slider uses 5 km/h increments and rounds up the highest filtered speed estimate among the map activities matching the other filters. Render matching routes in red in Tracks mode. Interpret speed as the average between adjacent recorded points, and skip intervals with missing or non-increasing timestamps. Apply the range before simplification without joining discontinuities. The map summary continues to describe whole activities.
- Show a legend for heatmap intensity and explain that it uses overlapping recorded tracks.
- Privacy mode: render tracks on a neutral local blank map by default, including useful scale/coordinates where feasible. Option to enable a verified basemap source (local URL preferred; explicit external provider opt-in and attribution). Keep filters and route payloads internal; never append route coordinates to external URLs. No dependency on native HA Map internals.

### F06 — Statistics
- Filtered activity count, total distance, sum of known elapsed durations (show coverage), average distance and monthly distance breakdown. Equipment/category views show the same metrics for their matched activities; cross-category totals may overlap. All aggregations count each activity once globally even if multiple tags/equipment/categories match.
- Edits/deletes update map, list and stats consistently, without restart. No sensitive HA entity states or events in alpha. An optional non-sensitive lock state entity may be considered only after privacy review; no activity statistics or history through HA entities in alpha. Further summary entities later, opt-in and privacy-reviewed.

### F07 — Settings, backup and security
- Security status, manual lock/unlock, default idle lock (15 minutes, configurable to 5, 15 or 30 minutes, 1 day, 1 week, 30 days, or no idle lock), error states and explicit tile privacy settings. Idle defined as owner interaction with private panel/API, not background polling or keep-alives. Lock all sessions on timeout, restart, unload or manual lock. Revoking the configured owner's authorization also denies access and triggers locking when detected. No automatic persisted unlock in alpha.
- Document tested encrypted backup/restore procedure and recovery limitations; lost passphrase means data cannot be recovered in alpha. Explicit original GPX export is intentionally plaintext outside the vault. No password reset that silently replaces data. Key rotation and recovery key workflow deferred until securely designed/tested.
- No online integrations or telemetry by default. See [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) for mandatory details.

## Screens

1. Locked / first-time setup.
2. Map: heatmap, tracks, combined filters, summary and route selection.
3. Activities: searchable/scrollable list, import, details, edit, bulk edit, delete, export.
4. Categories, Equipment and Tags: reusable management and statistics.
5. Settings: lock controls, basemap configuration, backup instructions and version/about.

### F08 — Responsive UI and quality
- Mobile-first and desktop-capable: all MVP functions work on phones, tablets and large desktop screens. Use adaptive layout, touch-friendly controls, mobile file picker, accessible filter drawers, responsive map and forms, and HA theme/localization support. No desktop-only core flows. Follow `UI_GUIDELINES.md` for viewport, interaction and accessibility acceptance.
- Provide keyboard-operable controls, accessible labels, visible loading/error/locked states, no external assets, no fake controls or hardcoded demo values in production.
- Comprehensive, risk-based testing is mandatory from the first implementation. Cover functional behavior, boundary/failure cases, security, encryption, privacy, HA lifecycle, responsive UI, performance, migration and recovery as applicable. Follow `TESTING.md` and report actual verification and outstanding gaps. No release with failing mandatory security or core mobile/desktop checks.

## Explicitly out of scope for alpha

Unvisited roads, road coverage statistics, explorer tiles, route planning and GPX planned-route export, waypoint notes/photos, maintenance reminders, FIT/TCX/KML, watched folders, Garmin/Strava/Traccar/OwnTracks, external ingest API/webhooks, sharing/multi-user vaults, auto-unlock, recovery keys, native HA map overlay, dashboard cards and sensitive HA stats/events. These must not block core MVP. See [ROADMAP.md](ROADMAP.md).
