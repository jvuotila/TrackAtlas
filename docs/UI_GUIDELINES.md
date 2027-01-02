# TrackAtlas — responsive UI and accessibility requirements

## Mobile-first, desktop-capable

Mobile use is a first-class requirement from the first implementation. Every MVP user flow must be possible on a phone and a desktop without a separate reduced-functionality mobile UI. Prioritize a map-centered experience, touch-friendly interaction and Home Assistant native visual conventions. Use responsive CSS, container-aware layouts, flexible dimensions and HA theme variables rather than device sniffing or fixed desktop widths. The breakpoints below are starting points, not a device whitelist.

| Viewport (CSS pixels) | Expected layout |
| --- | --- |
| 320–479 wide | Single-column, map with compact controls, filters in accessible drawer/sheet, full-width forms and clear action buttons. |
| 480–767 wide | Single-column or compact adaptive layout, suitable for phone landscape when height permits. |
| 768–1023 wide | Tablet layout with optional secondary panel where space allows. |
| 1024–1439 wide | Map and sidebar/detail pane where useful; tables with accessible responsive alternatives. |
| 1440–2560 wide | Wide desktop layout uses available space for map and details; keep text/forms at readable widths rather than stretching every input. |

Representative browser test sizes: 320x568, 390x844, 844x390, 768x1024, 1024x768, 1440x900, 1920x1080 and 2560x1440. Test actual HA panel available width (including host navigation) and standalone test harness where applicable. Adapt to viewport changes, sidebar opening/closing and orientation changes without losing filters or unsaved edits.

The approved window layout, its design tokens and the decisions that must not be reversed are described in `LAYOUT_PATTERNS.md`.

## Interaction requirements

- No page-level horizontal overflow at supported widths; intentional map panning and explicitly labeled scrollable data regions are exceptions. No hidden primary actions or desktop-only hover menus. Touch targets should be at least 44x44 CSS pixels where practical; maintain adequate spacing and clear focus indicators.
- Map supports touch pan/pinch, mouse and keyboard interaction where supported by the map engine; provide accessible zoom/fit buttons. Resize the map when its container changes (e.g. ResizeObserver and appropriate map resize API). Do not hijack all page scrolling or trap focus in map controls. Preserve viewport during filtering unless user requests fit or documented behavior requires it. Opening one activity from the activity list explicitly fits the map to that route.
- Date period, category, equipment, tag and rating filters remain accessible at all widths. On phones use a drawer/sheet or equivalent compact controls with apply/reset and visible active-filter summary. On wide screens prefer persistent filters when useful. Preserve selection across layout changes; clear private state on lock.
- The map Date filter skips months with no dated activities matching the other activity filters. Split each editable endpoint into digit-only month and year fields alongside the slider.
- Activity listing uses responsive cards/list or an appropriate table layout. No essential information or edit/export/delete actions disappear on mobile. Forms support touch, keyboard, mobile file picker, and desktop drag/drop as enhancement only. Show GPX per-file progress, errors and duplicate outcomes.
- Season highlights activity links open the map activity details without closing
  the report. When the panels overlap, place activity details above the report.
- Keep activity-list selection, bulk actions, search and filters beneath the
  fixed drawer heading, pinned to the top of the independently scrolling
  activity index. Limit their height and allow
  them to scroll independently when expanded or on short screens, leaving
  space to reach the activity list.
- At viewport widths of 1280 px and above, the activity workspace without an
  open detail is at most half the viewport width and never wider than 1000 px.
- When activity details are shown beside the list, retain the list's original
  width so its selection toolbar does not reflow and expand the workspace to
  give the details a usable wider column, limited by the available panel width.
  The approved desktop index is 420 px and the combined workspace is at most
  1040 px; reserve scrollbar space within each column, not by shrinking the index.
  Narrow workspaces show either the list or details at a time.
- Star rating supports touch, keyboard and screen-reader labels (1–5 and unrated). Notes, classifications and equipment editing must be comfortable on a phone. Modal dialogs manage focus, support cancel and prevent background interaction. Primary actions remain reachable above virtual keyboard/safe areas; avoid fixed elements that conceal inputs.
- Use semantic elements, labeled controls, logical tab order, visible focus, sufficient contrast, and non-color status cues. Aim for WCAG 2.2 AA in applicable web UI criteria; verify rather than claim conformance. Support text enlargement and long localized labels; do not disable browser zoom. Provide textual activity/summary alternatives for map-only information.
- Support HA light/dark themes and the supported, extensible language resources; do not hardcode visible strings. Provide clear loading, empty, error, locked, success and offline states. Never cache private routes or metadata in persistent browser storage. Clear rendered data and transient frontend state on lock; do not show private map behind a lock dialog.
- Store frontend UI text, including icon and poster-style labels, in
  `custom_components/trackatlas/frontend/locales/<language>.json` with
  matching keys and interpolation placeholders. Home Assistant setup translations
  remain in `custom_components/trackatlas/translations/`. The English, Finnish and Swedish bootstrap
  error must remain available if the frontend language resources cannot load.
- General settings provide a per-owner language selector after the idle-lock
  setting, with language names and local flag icons. Automatic mode follows
  the Home Assistant system language and uses English when it is unsupported.
  Only English, Finnish and Swedish are supported. Previously saved removed
  languages become explicit English; automatic mode remains unchanged.
- Keep frontend assets local and avoid external fonts/scripts. Use bounded map queries/rendering and avoid unnecessary re-renders. Respect reduced-motion preferences.

## Final vault transport UI

- Use a centered, sage-toned lock screen with the connection policy above the
  passphrase. Keep the unlock action full-width and the private map hidden.
- On the locked screen, place recovery-key reset, archived vaults, backup
  restoration and starting over inside a keyboard-accessible, initially
  collapsed recovery options section. Keep backup restoration and available
  archived vaults directly visible during first-time vault setup; retain the
  existing confirmations for replacement and starting over.
- Use the same card styling for backup download and restore. Put the
  encryption note above the fields, group recovery-key selection with the
  restore fields, and place Cancel on the left and the primary action on
  the right below a divider. Add the standard close control in the title
  row. When a browser download has started, label the footer dismissal Close.
- In the archived-vault dialog place the newest-first radio
  list beside the selected archive and separate restore and delete cards.
  Stack the list and cards on narrow screens. Keep the dialog header and
  close button visible while scrolling. Both archive confirmations keep
  their checkbox beside their text and reset when the selection changes.
  The dialog closes with Escape or its accessible close button, except
  during archive deletion.
- While enabling a recovery key, show an indeterminate progress indication.
  The one-time key can be copied without displaying its value in notifications;
  remind users that the system clipboard can retain it.
- Recommend HTTPS. For eligible direct private-LAN HTTP, show the full
  transport warning when the vault owner first chooses to enable local HTTP,
  before accepting a vault passphrase over that connection. Explain that
  HTTP exposes the passphrase, session and data in transit.
- Remember the owner's choice in the Home Assistant config entry. Once
  enabled, show a short **Local HTTP enabled** status on HTTP. The owner can
  turn off **Allow local HTTP access** to require HTTPS again. Skip the full warning and
  confirmation on later unlocks. Show the warning again if the owner revokes
  the choice and later opts in again.
- Apply these presentation requirements when building the final UI. The
  M02 synthetic-test panel keeps its existing layout.

## Acceptance

All core functions must be available on both mobile and desktop: setup/unlock, GPX import, map/heatmap, date and metadata filtering, activity details/editing, category/equipment/tag management, statistics, export/delete and settings. Test viewport sizes in CI as described in `TESTING.md`; document manual verification on real devices, HA Companion App and browsers, with unverified support clearly stated. No release with a core flow that requires switching to desktop mode or an inaccessible primary control.

## Route colors

- `frontend/route-colors.js` is the shared source for the ordered 12-color
  palette and its Blue default. New imports and routes without a valid stored
  category color render Blue. Colors are never rotated or randomized.
- The category editor reuses the existing encrypted category color and activity
  associations. New categories preselect Blue. Existing six-digit HEX colors,
  including colors outside the palette, remain unchanged unless replaced or
  reset. Reset clears the category override, retaining existing category
  precedence when an activity has multiple categories.
- The picker has six columns and two rows of square, rounded swatches, with a
  checkmark for the selected palette color. Names are accessible labels only;
  no visible HEX/name text accompanies the swatches. Tab, arrow keys, Home/End,
  Enter/Space and Escape support keyboard operation.
- Normal route strokes are 4 px at full opacity over a 6 px outline at 0.9
  opacity, with round caps and joins. Unselected routes use a white outline on
  light maps and `#161B22` on dark maps. The active route draws above other
  routes with a black outline, subtle shadow, and strokes 1.5× wider than
  normal. Its accepted timed legs use the speed-relative gradient; missing or
  unreliable speed evidence leaves the route uniformly green. Checkbox
  multi-selection does not change the active route. OSM Routes imagery remains
  light independently of the HA theme; the local grid uses its actual
  rendered background.
- The speed-gradient legend lives below the activity distance, duration and
  moving-speed tiles. It labels only the low/high bounds and the 1.0× average;
  hovering or focusing the bar reveals the ratio at that color.
  Hovering a reliable leg of the active map route shows its speed beside the
  pointer; unavailable or rejected leg speeds do not display a value.
  The heatmap color controls use side-by-side endpoints. Small track samples
  update while adjusting a control. Settings save on committed changes, such
  as selecting a swatch or releasing a slider.
- A route opened directly from the map provides the same activity editor as
  the activity list, in a responsive detail panel comparable in width to the
  list's detail column. Its original GPX download uses the same plaintext
  confirmation as the list. Closing the panel or locking clears the editor.
  Both detail views show nonempty activity notes between the rating and
  original filename, preserving line breaks; omit the notes field when empty.
  The heatmap uses one color for a single activity and advances one color per
  overlap until it reaches the last color. Choose 2–12 total color steps,
  including the start and end colors. The map legend shows the total count
  alongside the route overlap range. Existing vaults keep the original five-color ramp
  until customized.
- Group Integration settings into accordions. Open the inactivity lock section
  by default. Keep map framing and heatmap colors together in the collapsed
  Map settings accordion. Activity details and local
  road matching also start collapsed. Opening an accordion closes the previous
  one. Settings save on committed changes.
- Put road matching runs in the map toolbar beside Classifications when the
  local Valhalla integration is configured. Keep setup and display options
  in Integration settings. Show the selected profiles and run progress in
  the dedicated view. Use an accessible name for the toolbar icon.
- Show passphrase-change progress and a prominent result beside its submit
  button. Use green text for success and red text for errors, with text and
  symbols as well as color. An uncertain result must remain visible on the
  lock or unavailable screen and explain how to verify access.

## Route planner (planned)

- Add Route planner as the third option in the existing map mode ribbon,
  ordered Routes, Heatmap, Route planner. Keep Routes as the default view.
- Initially use the existing Routes button icon for both Routes and Route
  planner. Do not change the Routes icon until a separate design decision.
- Follow the existing ribbon styling and active-state behavior. Keep the
  three options accessible and usable on narrow screens with localized
  labels. See [ROUTE_PLANNING.md](ROUTE_PLANNING.md).
- Make the routing mode for the next leg visible while editing; selecting
  any existing leg exposes that leg's own mode without changing the others.
  Support the same workflow through mouse, touch and keyboard controls.
- Include Manual / Free drawing (FI: Manuaalinen / Vapaa piirto) in the
  per-leg mode control. Use click/tap points on the map without snapping,
  retain ordinary map pan/zoom, and allow switching back to road routing.
  Differentiate manual geometry with a line pattern and an accessible
  status label, not color alone. Clearly distinguish unverified manual
  sections from failed or pending automatic routing.

- Center the planner layer toolbar at the bottom of the map. Show the
  Map layers disclosure, gates, road condition and future speed limits
  as quick controls; the upward-opening menu groups dark map, terrain,
  fuel chains and outdoor/overnight locations. Show only implemented layers
  whose required local packages are installed and compatible. Hide an empty
  group together with its heading and divider; show no toolbar without the
  base map. Keep saved preferences for temporarily missing packages.
  Match the existing green active treatment, subdued sage hover and keyboard
  focus states; on narrow screens wrap the toolbar and scroll the menu.
  Retain the upper-left development panel for diagnostics and status only.
  Preserve the map position and active route when toggling layers. Keep the
  private history overlay non-interactive.
- For optional terrain, use muted zoom-dependent contours with readable
  index labels beneath road and route geometry. Maintain legibility in
  both map themes; validate independently with other overlays enabled.
- Make motorway and main paved roads visibly dominant and smaller
  numbered paved roads use the same golden color and width steps as main
  roads when matched width exists. Use 100/150/200% for gold, 200% for
  orange motorways, and 100/170/240% of each existing blue base stroke
  for known narrow/intermediate/wide unpaved roads. Never let a measured
  overlay be narrower than its underlying stroke. Start with motorway `#FE7F01`, numbered paved `#F4D03F` and
  ordinary gravel/unpaved `#155DFC`. Use a one-pixel darker edge on each
  side of non-blue ordinary roads (30% lower RGB channels), but no casing
  on the blue strokes. Keep local streets, tracks and paths distinct. Check both
  themes at regional and close-up zoom levels with contours/hillshade and
  optional overlays enabled. Iterate style after maintainer visual QA.
- Render ordinary roads with unknown or other surface using the narrowest
  blue class-specific stroke without casing. The map legend explains the
  display assumption; unknown source data remains unknown, and an accepted
  surface observation still takes precedence.
- The route planner has a separate square Map legend button immediately
  after the mode ribbon, with the same 8 px gap as the settings/about
  controls. On narrow displays it may wrap rather than hiding map mode
  labels. Use an accessible, scrollable modal with the standard × close
  control and keyboard Escape; show the current map theme's road colors,
  widths, casings and track patterns. Explain width-data limitations.
- For future speed limits, use red-rimmed yellow circles with black limit
  numerals, collision-aware placement and separate legends. Show speed
  and condition together as an outer speed stroke plus central condition
  color; retaining one layer must not require disabling the other. The
  labels describe road-section restrictions, not physical sign locations.
- Group future fuel-station chain switches (ABC, Neste, SEO, St1, other)
  and outdoor/overnight-location switches (campsites, lean-tos, wilderness
  huts) under independent map-layer groups; preserve owner selections.
  Distinguish stale/unverified, unavailable and disabled data in details.


## Map package management (planned)

- Provide a localized Map packages settings view separate from Map layers.
  Group by country and package purpose; show installed/available/update
  status, size (actual or clearly labeled estimate), disk space, source,
  coverage and freshness before download.
- Support explicit install, update, cancel and remove actions with progress,
  actionable failures and clear dependency/space warnings. Confirm removal
  and explain which features become unavailable. Never download by merely
  selecting a map-layer checkbox.
- Keep optional contours uninstalled by default. Show unavailable layers
  distinctly with a path to package settings; keep ordinary local history
  usable without optional packages or network access. Preserve map center
  and saved routes when a package becomes unavailable.
- Use accessible, responsive controls in both themes and languages.
- RP02.5.4: keep the map-package dialog heading, Refresh and Close visible
  during scrolling. Place a free-space and installed-archive summary above
  the country inventory; never present unknown archive sizes as zero or
  imply that the archive sum includes the routing graph or retained files.
  Use a single column on narrow displays and two package cards side by side
  when their content fits. Keep the existing source, version, candidate,
  recovery and compatibility information visible. Distinguish available
  installation/update actions from destructive actions with text and theme
  colors; keep all existing confirmations and version guards. Show transfer
  progress only when a valid total and transferred byte count are reported.
