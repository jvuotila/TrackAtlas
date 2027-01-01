# TrackAtlas — functional specification

## Vision

A privacy-first, self-hosted personal activity atlas for Home Assistant: import recorded journeys, visualize movement history, explore new places, and manage activity metadata and equipment. Applicable to any activity (motorcycling, cycling, hiking, paddling, travel, etc.) without encoding any of them in domain logic.

Product identity: TrackAtlas; domain `trackatlas`; target `0.1.0-alpha.1`. English source UI with translations for the supported languages listed below; other locales remain extensible. Preserve the existing brand/icon.png and brand/icon@2x.png under custom_components/trackatlas/. This specification describes target behavior, not implemented functionality. Where ARCHITECTURE.md presents provisional product behavior, use this specification for the MVP; record conflicts explicitly rather than weakening a security requirement.

## MVP requirements

### F01 — Installation and first run
- UI-based configuration; no YAML required. One admin-installed config entry with one private vault per active HA user. The TrackAtlas sidebar is available to regular users. Only the authenticated owner can access their vault through TrackAtlas. No sharing; a portable encrypted backup may be restored to an authorized user on another installation as specified in F07. Document recovery limitations.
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
- The list's name search matches case-insensitive substrings of the displayed activity name, treating canonically equivalent Unicode spellings alike without ignoring accents. Show a flat list whenever a search or activity-selecting filter is active, newest effective dates first and undated items last; restore the calendar grouping when filters and search are cleared. Select activities in either view and review the selection before editing their categories, equipment, or tags together. A clear-selections button removes all checkbox selections, including those hidden by search or filters.
- The activity list and map share rating, favorites, category, equipment, tag and date filters; speed filters only the map. The activity list's name search further filters only the already-loaded list, without searching notes, changing the map or making another request. Opening one activity highlights its route without changing the filtered set or refetching map geometry. Checkbox multi-selection never changes the active route; if it overlaps an individually opened activity, that open activity remains the active route.
- Editable after any import: name, optional rating (integer 1–5 or null), notes (plain text), multiple categories, multiple equipment items, multiple tags, favorite, optional activity-date override. All are optional except a non-empty display name (default generated from GPX name or filename). No restriction on activity type.
- Show moving average speed and top speed in the map popup and activity details. Moving average is distance divided by time across cleaned legs at or above 1 km/h. Top speed uses the fastest corroborated short rolling ground-speed average after adaptive GPS spike rejection. Split the analysis at missing, non-increasing, and long timestamp intervals. If no eligible legs exist, show the value as unknown.
- When the optional top-speed display limit is enabled and exceeded, show the configured limit on the normal card. Activating the card flips it to the actual top speed; activating it again restores the limited value. This preference does not change the stored or calculated speed.
- Show elevation gain and loss as rounded whole-meter values and a responsive elevation profile in both activity detail views. Derive them from GPX elevations after median filtering and a documented noise threshold; do not connect profile lines across missing elevations or source segment boundaries. Hide these details when fewer than three plausible elevations are available or valid elevations cover less than 80% of the recorded points. Use cumulative geodesic distance for the horizontal axis when available, otherwise use point order. Persist only a bounded, versioned derived profile in the encrypted vault.
- On desktop, moving over or navigating the elevation profile highlights the nearest sampled original GPX position on the active route map. Hide the marker over profile gaps and when the detail closes or the vault locks; never interpolate across gaps. The marker may differ from a road-matched line because its location comes from the original recording. The map interaction is not supported on mobile.
- Create a printable PNG from checkbox-selected activities or the single activity
  open in the map detail, with a preview and options for map style, title,
  period, statistics, equipment, orientation, aspect ratio and output size.
  Opening from map details does not change checkbox selections. Default the
  title to the first selected activity's name, including multi-activity
  selections. Order fully timed activities by recorded start; otherwise retain
  selection order. Reject a chain when consecutive original endpoints are more
  than 500 m apart. Sum the existing distance, elapsed duration and elevation
  calculations and weight moving-average speeds by their cleaned moving times;
  show unknown totals rather than silently omit missing data. Elapsed duration
  sums each selected activity's recorded duration, not the gaps between
  activities, and is formatted in days, hours and minutes. Retain gaps in the
  displayed route and elevation profile. The dialog's footer has one “Create
  poster” action with an image icon; keep dismissal in the header.
- Poster text and route colors accept six-digit HEX values. They are linked by default, so changing the text color also changes the route color; an explicit lock control allows separate choices. The locked route color remains visible at full color while indicating that it cannot be edited. The route color remains unavailable for speed-gradient routes. Route width is a slider from 1–10 pixels per 1000 pixels of output width in 1-pixel steps, defaulting to 3. Optionally color each activity's accepted speed legs against its own moving average, using the map's gradient and green for unknown legs. Optional top speed is the maximum of the existing filtered top speeds, or unknown if any selected activity lacks one. One shared switch enables icons for the selected numeric statistics.
- Place equipment at the upper right of the footer, aligned with the title and using the same font size without changing its capitalization. Place numeric statistics below equipment; when no equipment is included, move the statistics to the equipment's position instead. Use the same base font size for the date and numeric statistics. Let statistics use the space left by the date or title; if they still do not fit, scale the statistics uniformly without distorting them or scaling the date.
- An optional map-frame switch adds a border over the map area. Its color follows the font color by default; a separate lock allows independent frame-color selection, and relocking synchronizes it to the font color. The locked swatch remains visible at full color. Frame width is 10–80 pixels per 1000 output pixels in 10-pixel steps, defaulting to 30. An optional shadow lightens the right and bottom edges toward white, simulating light from above and the left, with mitered 45-degree corner joins. A slider below the frame color selects lightening from 10–50% in 5-percentage-point steps, defaulting to 10%; it is disabled when the shadow is off. A separate margin slider sets the outer poster margin from 10–200 pixels per 1000 output pixels in 10-pixel steps, defaulting to 50. Place OSM attribution inside the map area, above the map but clear of the frame; offer horizontal or vertical text at the map's bottom-right. Frame controls are disabled when the frame is off. Keep the preview frame overlay above the map with `z-index: 1000 !important`; include the frame in exported PNGs.
- A single optional equipment control includes all equipment attached to the selected activities, with duplicate names shown once.
- Render included equipment as plain text in a font 30% larger than the statistics, separated by ` | ` rather than as badges. Align distance and elevation icons vertically with their values.
- When consecutive timestamped route points are separated by at least 15 minutes, an optional “Add pauses” switch places a pin at the last point before each pause that meets the selected duration. The pin's base size is 1.5 times the greater of 12 pixels and 1.2% of output width. Its nested duration input uses hours in 0.25-hour steps, defaults to 6.0 hours, and filters pauses across selected route chains and within activities. Do not infer pauses from calendar-day changes or mark the final endpoint.
- An optional “Driving direction” switch draws one small shaft-and-head arrow at the selected position along the connected selected route (default 33%), irrespective of how many source files form it. Give each visible arrow its own numbered position slider from 5% to 95% in route order. When pause settings change the route sections, preserve positions for unchanged sections, initialize new sections at 33%, and restore earlier values if the same sections reappear during the dialog session. An offset slider moves all arrows away from the track from 0–50 pixels per 1000 output pixels in 5-pixel steps, defaulting to 15. A shared side selector places all arrows to the left or right relative to the direction of travel, defaulting to right. When pause markers are enabled, use the same qualifying timestamp gaps to split the route into pause-delimited sections, including gaps between consecutive files, and draw one arrow in each section. If a file-boundary gap has missing or invalid timestamps, do not split there. Do not add arrows for individual source/display path fragments or connect geometry across gaps. For a single activity, keep the switch unindented; for multiple activities, indent it after “Add pauses” and its duration control.
- On wide dialogs, place poster settings and the “Include on poster” controls in adjacent columns. Stack them at narrow viewport widths.
- Poster inclusion controls are compact switches placed before their labels, with touch-friendly targets on coarse pointers. Only Dates is enabled by default. Place Equipment immediately below Dates, followed by a horizontal separator. Place Total duration after Distance. A second separator appears before “Add pauses” only when that option is available. One unindented green “Add icons” switch, separated slightly from and directly below Top speed, controls icons for all enabled numeric statistics; distance, duration and elevation icons match the activity-detail icons and align with their text.
- The poster footer offers local JSON style import and export. Include all
  editor settings, including color locks, arrow direction and offset, except
  the title, individual arrow positions and manually panned map position.
  Import uses current defaults for absent or unsupported values, rejects
  malformed or unsupported files without changing the editor, and keeps
  temporarily unavailable settings for a later style export. The file
  contains no activity names, geometry or other route data.
- Offer up to 100 named poster styles in the user's encrypted vault, using the
  same settings and defaults as style import/export. Open each poster with
  default settings; users can select a saved style, save the current settings
  under a name, or delete a style. Ask for the name in a dialog and confirm
  replacements and deletions. Names are case-sensitive and limited to 80
  characters. Place the save button before import and export.
- Offer poster map styles in this order: Normal (default), Parchment, Ocean, Graphite, Grayscale, Light monochrome, Midnight, Propia, Camilo, and Fantic. Light monochrome, Propia, Camilo and Fantic are illustrative color-filter approximations of the referenced Google Maps styles, not reproductions. Arrange styles in a three-column grid with locally generated illustrative thumbnails. Apply local color filters only to the existing consented OSM tiles; without a basemap, apply the selected style to the local blank background. Keep the route visible on dark styles and retain readable OSM attribution. Raster tile labels and features cannot be selectively removed or colored by these filters; disclose this limitation in the style selector.
- Allow the user to pan the map within the preview by pointer drag or arrow keys; Escape resets the pan. Move route geometry and map tiles together, but keep the OSM attribution and frame fixed over the map. Export the same panned composition shown in the preview.
- Use a consistent layout for posters with the same aspect ratio, orientation
  and margin, regardless of the selected tracks, included details, elevation
  availability or output resolution. Reserve the elevation-profile area even
  when no profile is available; leave it empty instead of inventing data.
  Position footer text near the bottom margin, leaving sufficient room for
  the title and profile, and use the remaining height for the map. Scale the
  preview and export proportionally, allowing for pixel rounding.
- Fit the poster map to the selected display geometry with 10% padding on the limiting map dimension. Portrait and landscape support 1:1, 4:3, 3:2, 16:9 and 2:1; 1k, 2k, 4k and 8k mean a 1000, 2000, 4000 or 8000 pixel long side. Poster preparation supports at most 1000 activities and one million displayed points. Warn that the exported PNG contains private data. Use the existing opt-in OSM tiles with attribution, or a local blank background without consent. Do not fetch country boundaries or mask the map by country.
- Original bytes, recorded timestamps, coordinate sequence, recorded elevations, original source identifiers and derived metrics are not editable. Recalculation changes only derived results. No geometry editor, snapping modifications or track trimming in alpha.
- Save/cancel and clear validation feedback. Atomic metadata updates. Use revision/version to reject stale writes where practical; never silently overwrite user changes. Bulk edit categories, equipment and tags with explicit add/remove/replace semantics and confirmation for destructive changes.
- Delete an activity after confirmation, including source bytes, normalized geometry, link rows and derived data. Invalidate dependent caches/stats. Explain deletion does not remove prior backups and does not guarantee forensic erasure from SSDs. Export original byte-for-byte GPX only by explicit owner action, with plaintext export warning and no server-side persistent staging.

### F04 — User-managed classifications
- Categories: CRUD with a name unique among categories. No seeded mandatory sports. Multiple categories per activity.
- Equipment: CRUD with a name unique among equipment. Multiple items per activity (e.g. bike and shoes or helmet). Show total distance, elapsed duration where known and count within the authenticated panel. When editing an existing item, show its last effective activity date below the name field, independent of filters. Distinguish never used from used with an unknown date. Do not sum equipment totals as global distance.
- Tags: user-created free-form labels, reusable with rename and removal. Normalize whitespace, define case-insensitive uniqueness, validate max lengths and render safely. Category/equipment names likewise unique by documented normalization within their collection. Use stable IDs; renaming retains associations.
- Archive referenced categories/equipment by default; keep history/filterability. Permanent deletion only if unreferenced or after explicit confirmation to unlink; never delete activities by deleting labels. No default mapping or mandatory categories.

### F05 — Map and heatmap
- Dedicated panel map with zoom/pan/fit, empty/loading/error/locked states and individual route mode plus heatmap mode. Selecting a route leads to activity details; overlapping lines do not imply unique road count.
- Routes and Heatmap use the same zoom-dependent display geometry. Simplify each continuous path, preserving recording gaps and using finer detail at closer zoom. When the owner enables local road matching, use accepted matches and retain recorded geometry for unmatched stretches. Heatmap counts overlapping activities at each rendered pixel once per activity, independent of recording density and repeat passes within one activity. This is a visual approximation of overlap. Show when geometry limits are reached.
- Route overlays may split at isolated, clearly unreliable timed GPS legs. This is display-only: do not modify imported GPX, derived activity metrics, or invent a connector across a rejected leg. If timestamps are unavailable, preserve the existing route rendering rather than infer a gap.
- For display reliability, reject an at-least-10-km interval longer than 60 seconds. Reject shorter multi-kilometre, minute-scale intervals when they are at least three-times larger in both distance and time than nearby median legs, or when they belong to an unstable cluster with at least three changing long legs. Preserve consistently sparse recordings without misclassifying cadence as corruption.
- The shared query supports day, ISO week (Monday start), calendar month, year, all time, custom date range, categories, equipment, tags, rating minimum or unrated, and favorite only. Name search applies only to the activity list. Each view exposes the controls appropriate to it. Multi-select within a dimension uses OR, across dimensions uses AND. Empty selection = no constraint; provide explicit uncategorized/untagged/no equipment filters. Archived items can be selected. A selected date scope excludes undated activities unless explicitly requested via undated filter.
- Time boundaries use configured HA time zone and effective activity start/date, with inclusive start/exclusive end and DST-safe conversion. Date-only overrides remain local calendar dates. Do not split activities at midnight in alpha; document this.
- The map speed filter shows whole routes of activities with at least one recorded leg in the selected km/h range; other routes are hidden. Heatmap geometry remains limited to matching legs. Use the usual route colors and active-route speed gradient. Hovering a reliable leg of the active route shows its speed beside the pointer; no speed is invented for unavailable legs. The slider uses 5 km/h increments and rounds up the highest filtered speed estimate among the map activities matching the other filters. Interpret speed as the average between adjacent recorded points, and skip intervals with missing or non-increasing timestamps. Do not join discontinuities. In Tracks mode the map summary describes whole matching activities and shows coverage when distance or elapsed duration is missing. Selection and coverage refer to the bounded map result, not additional matches beyond its limits.
- Show a legend for heatmap intensity and explain that it uses overlapping recorded tracks.
- Privacy mode: render tracks on a neutral local blank map by default, including useful scale/coordinates where feasible. Option to enable a verified basemap source (local URL preferred; explicit external provider opt-in and attribution). Keep filters and route payloads internal; never append route coordinates to external URLs. No dependency on native HA Map internals.

### F06 — Statistics
- Filtered activity count, total distance, sum of known elapsed durations (show coverage), and monthly distance breakdown. Use the existing equipment/category filters for their matched activity totals; cross-category totals may overlap. All aggregations count each activity once globally even if multiple tags/equipment/categories match. Average distance is not required.
- Edits/deletes update map, list and stats consistently, without restart. No sensitive HA entity states or events in alpha. An optional non-sensitive lock state entity may be considered only after privacy review; no activity statistics or history through HA entities in alpha. Further summary entities later, opt-in and privacy-reviewed.

### F07 — Settings, backup and security
- Security status, manual lock/unlock, default idle lock (15 minutes, configurable to 5, 15 or 30 minutes, 1 day, 1 week, 30 days, or no idle lock), error states and explicit tile privacy settings. General settings allow each owner to select English, Finnish, Swedish, or the Home Assistant system language, falling back to English if unsupported. Previously saved unsupported explicit language preferences migrate to English; automatic preferences remain automatic. They also allow the authenticated owner to change the unlocked vault's passphrase after verifying the current passphrase and confirming the new one. Idle defined as owner interaction with private panel/API, not background polling or keep-alives. Lock all sessions on timeout, restart, unload or manual lock. Revoking the configured owner's authorization also denies access and triggers locking when detected. No automatic persisted unlock in alpha.
- Document encrypted backup/restore and recovery limitations. An owner may
  configure a recovery key while unlocked and use it to reset the passphrase
  or restore later recovery-enabled backups. The experimental workflow is for
  disposable synthetic data until its security and HAOS release gates pass.
  Without a recovery key or usable backup, a lost passphrase prevents recovery.
  An authenticated owner can explicitly set aside their locked encrypted vault
  and start over; retain the old vault separately and require confirmation.
  Owners may restore their own archive with its original passphrase or
  explicitly delete a selected archive while unlocked. Take a closed-vault
  backup before changing the passphrase; existing backups retain their original
  passphrase. Explicit original GPX export is intentionally plaintext outside
  the vault. Never silently replace data during password reset.
- An authenticated, authorized destination user may restore an encrypted vault from another Home Assistant installation with the vault passphrase, even when the user ID differs. The original HA account is not required. Never silently merge or replace an existing vault; require explicit replacement confirmation and recommend a separate backup of the destination first. Preserve encryption and follow the restore safety requirements in SECURITY_ARCHITECTURE.md. The portable workflow is implemented for synthetic testing; HAOS-to-HAOS validation remains open.
- Portable backups must not have a fixed application-level total-size limit. Use bounded-memory transfer and validation, handle available storage and interrupted operations explicitly, and preserve the encrypted-storage requirements. Browser download resource use and supported-platform validation remain open for the experimental implementation.
- Restore supported older backup schemas through an encrypted migration before replacing anything. Reject unsupported or newer schemas without changing the existing vault or the original backup.
- No online integrations or telemetry by default. See [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) for mandatory details.

### Equipment and tag usage reports

- Open Reports on demand to inspect equipment or tag usage. Equipment usage
  has category and tag filters; tag usage has category and equipment filters.
  Filters default to All and are hidden only when no corresponding labels
  exist. All includes unlabelled activities; a single label can still be
  selected. Year and month selectors offer only dates with matching activities;
  select the latest available year and All months by default. Months are
  limited to those with data in the selected year. All years aggregates all
  dated activities and disables the month selector.
- Group by effective local date; exclude undated activities and disclose their
  count. Show moving time, distance and activity count, with measurement coverage.
  Credit each linked equipment item or tag for the complete activity; show
  untagged activities separately in tag usage, but omit the unassigned row in
  equipment usage. Count each matching activity once in the summary, including
  those without equipment.
  Filters select activities, and grouped rows include all of their labels.
- Sort the report table by its columns, defaulting to distance descending.
  Reuse encrypted per-activity speed
  analysis where possible, and calculate aggregates from current activity data
  only when Reports is requested.
- Season highlights offers a year and measurement selector for distance,
  moving average speed, elapsed duration or elevation gain. For each equipment
  item, show the highest known value from a single activity in that year,
  sorted descending by default. Credit an activity to each linked item; omit
  activities without equipment and keep missing measurements unknown. Use the
  same measurements and effective dates as activity details. Show the
  corresponding activity name, opening its details without changing map filters.
  Highlight it only when its route is already visible on the map.

## Screens

1. Locked / first-time setup.
2. Map: heatmap, tracks, combined filters, summary and route selection.
3. Activities: searchable/scrollable list, import, details, edit, bulk edit, delete, export.
4. Categories, Equipment and Tags: reusable management and statistics.
5. Settings: lock controls, basemap configuration, backup instructions and version/about.
6. Reports: equipment and tag usage by year or month, with classification filters.

### F08 — Responsive UI and quality
- Mobile-first and desktop-capable: all MVP functions work on phones, tablets and large desktop screens. Use adaptive layout, touch-friendly controls, mobile file picker, accessible filter drawers, responsive map and forms, and HA theme/localization support. No desktop-only core flows. Follow `UI_GUIDELINES.md` for viewport, interaction and accessibility acceptance.
- Provide keyboard-operable controls, accessible labels, visible loading/error/locked states, no external assets, no fake controls or hardcoded demo values in production.
- Comprehensive, risk-based testing is mandatory from the first implementation. Cover functional behavior, boundary/failure cases, security, encryption, privacy, HA lifecycle, responsive UI, performance, migration and recovery as applicable. Follow `TESTING.md` and report actual verification and outstanding gaps. No release with failing mandatory security or core mobile/desktop checks.

## Explicitly out of scope for alpha

Unvisited roads, road coverage statistics, explorer tiles, route planning and GPX planned-route export, waypoint notes/photos, maintenance reminders, FIT/TCX/KML, watched folders, Garmin/Strava/Traccar/OwnTracks, external ingest API/webhooks, sharing/multi-user vaults, auto-unlock, native HA map overlay, dashboard cards and sensitive HA stats/events. These must not block core MVP. Recovery keys remain experimental and must pass their security and HAOS release gates. See [ROADMAP.md](ROADMAP.md).

The post-MVP [route planning and exploration plan](ROUTE_PLANNING.md) defines
local vector maps, route editing, passive activity history and future
history-aware routing. It does not change the 0.1.0 MVP scope.
