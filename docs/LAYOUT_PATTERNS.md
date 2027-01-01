# TrackAtlas — layout patterns

This document describes the approved panel layout and the rules that keep it
intact. Read it before changing anything in
`custom_components/trackatlas/frontend/` that affects how the panel looks.

`UI_GUIDELINES.md` states what the interface must do (responsiveness,
accessibility, themes). This document states how the approved layout is built
and which decisions must not be reversed. Where the two disagree, security,
privacy and accessibility requirements win; raise the conflict instead of
resolving it silently.

## 1. Ground rules

1. **Behavior first.** The layout is a presentation of existing controls. Do
   not remove, replace or re-create a control to make a layout easier. Every
   handler, save path, translation, category color and icon keeps working.
2. **One place for layout.** Tokens and window layout live in
   `frontend/panel-layout.js`. Markup and behavior live in `frontend/panel.js`.
3. **Tokens, not literals.** Colors, borders and shadows in layout rules come
   from the `--ta-*` tokens in section 3. Do not write a color value in a rule.
4. **No external resources.** No web fonts, icon sets or stylesheets from the
   network. Icons are inline SVG or CSS masks. The panel uses the Home Assistant
   font; the owner chose it over bundling the Manrope typeface used in the
   design preview.
5. **Every visible string is translated.** Add English, Finnish and Swedish text to
   the corresponding JSON resources in `frontend/locales/`. Do not put text in CSS `content`.
6. **Check before and after.** Run the browser tests (section 9) at phone and
   desktop widths for the window you touch, then for the other windows that
   share its rules.

## 2. Where things live

| File | Holds | Do not put here |
| --- | --- | --- |
| `frontend/panel-layout.js` | `--ta-*` tokens, floating-window geometry, per-window patterns, responsive rules | Behavior, text |
| `frontend/panel.js` (first `<style>`) | Base structural rules that predate the layout layer | New visual rules |
| `frontend/panel.js` (template and class) | Markup, state, translations, event handlers | Color or size literals in inline styles |
| `frontend/poster.js` | Poster dialog markup and its base styles | Panel window rules |

The layout layer is the second `<style>` element in the panel's shadow root,
so a rule there wins over a base rule with the same specificity. Add a new
visual rule to `panel-layout.js`. When you change a base rule's value, move
the rule into the layout layer and delete the base copy rather than keeping
both. Section 10 lists the base rules still waiting for that move.

## 3. Design tokens

Defined on `:host` in `panel-layout.js`.

| Token | Role | Source |
| --- | --- | --- |
| `--ta-surface` | Window and card background | Home Assistant `--card-background-color` |
| `--ta-text` | Main text | Home Assistant `--primary-text-color` |
| `--ta-muted` | Secondary text, metadata lines | Mixed from text and surface |
| `--ta-primary` | Primary action, selection border, focus ring | Fixed green, light and dark values |
| `--ta-on-primary` | Text on a primary background | Fixed, light and dark values |
| `--ta-danger` | Destructive actions, error states | Fixed red, light and dark values |
| `--ta-page` | Field backgrounds, framed sub-cards | Mixed from surface |
| `--ta-inset` | Icon tiles, metric tiles, opened section headers, footers | Mixed from surface |
| `--ta-tint` | Selected rows and badges, value pills | Mixed from surface |
| `--ta-border` | Card and field outlines | 14% of text |
| `--ta-divider` | Lines that separate sections of one window | 24% of text |
| `--ta-field-border` | Input outlines | Mixed from text and surface |
| `--ta-shadow` | Floating windows and popovers | Fixed |

Rules:

- Surfaces and text follow the Home Assistant theme. Tints, borders and
  dividers are derived with `color-mix()` so they stay legible on any theme.
  Do not replace a derived token with a fixed light value.
- `--ta-divider` separates sections inside a window (header, list controls,
  month groups, list/details, action rows). `--ta-border` outlines a card or
  field. Do not swap them.
- Add a token only when a new role appears in at least two windows. Name it
  for its role, not its color.
- The same block maps five Home Assistant names (`--primary-color`,
  `--secondary-text-color`, `--text-primary-color`, `--divider-color`,
  `--error-color`) to tokens inside the panel only, because older rules still
  read them. Do not add to that list.

## 4. Floating windows

All work areas are floating windows (`.workspace`) over the map.

| Window | Side | Width |
| --- | --- | --- |
| Import GPX (`data-area="import"`) | Left | `min(520px, 100% - 40px)` |
| Classifications | Left | `min(560px, 100% - 40px)` |
| Integration settings | Right | `min(480px, 100% - 40px)` |
| Activities, list only | Right | List width (420px) plus window padding |
| Activities, with details | Right | `min(1040px, 100% - 40px)` |

- 20px from the panel edges, 16px corner radius, `--ta-shadow`, 24px padding.
- Maximum height is the space below the top controls minus 20px. The
  Activities window always uses that full height.
- At 859px and below, windows take the full width minus 24px.
- Top-left controls: import and classification management. Top-right
  controls: activity library, Settings (wrench), Data and licenses (circled i), and Lock vault, in that order
  on one row. The gear opens classification management; the wrench opens
  integration settings. Do not merge or swap them.

### Scrolling

A window never scrolls as a whole when it has regions with different jobs.

- **Activities:** the list column and the details column each scroll on their
  own (`overflow-y: auto`, `overscroll-behavior: contain`). Scrolling one
  never moves the other. The header and list controls stay in place.
- **Import GPX:** `.import-scroll` scrolls; `.import-footer` stays at the
  bottom.
- **Classifications editor:** Save and Cancel stay in a sticky footer of the
  editor.

When a window becomes `display: flex` or `grid`, scope the rule with
`:not([hidden])`. A plain `display` rule overrides the `hidden` attribute and
shows a closed window.

## 5. Window patterns

### 5.1 Activities

- The list column is `--activity-list-width` (420px). **Its width does not
  change when details open.** The window grows instead; details get the rest
  (at least 500px on desktop). Do not make the list or the details narrower
  to fit both.
- Details open beside the list when the window's container is at least 800px
  wide; below that, the window shows either the list or the details.
- Activity rows: 10px/12px padding, 10px radius, surface background, 32px
  icon tile on `--ta-inset`, bold 13px name, 11px metadata with tabular
  numerals. Selected or current rows use `--ta-tint`, a `--ta-primary`
  border and a 3px inset edge. Hover gives unselected rows `--ta-inset`.
- Selection checkboxes, the bulk toolbar (Create poster, Bulk edit
  classifications, Delete with count), search and filters stay above the
  list in that order.
- Details: 22px heading, metric tiles in two columns on `--ta-inset`,
  elevation profile and speed legend directly in the details without an
  extra frame, actions at the bottom above a `--ta-divider` line.

### 5.2 Import GPX

Order, top to bottom: **Choose files** → **Import options** → **Review
files** → sticky footer.

- Each stage has a subtle `h3.import-section-heading`. No numbered steps and
  no extra instruction text.
- Options (filename prefix, tag by GPX year) are one bordered card above the
  previews.
- The prefix placeholder is generic (`importPrefixPlaceholder`). Do not put
  an example from a specific app in it.
- The footer shows the ready-file count on the left (`role="status"`) and
  **Import files** on the right. The count is the number of files whose
  preview succeeded, including previews hidden behind "Show more"; failed
  files are not counted. The footer is visible exactly when the options are.
- Each file row carries `data-import-state`: `ready`, `result` or `error`.
  Error rows have a danger-tinted border and background plus their message
  text; never signal an error with color alone.

### 5.3 Classifications

- Collection tabs are pills; the active pill is tinted.
- The add/edit form is a framed card with a `--ta-primary` border and its own
  footer: Save (primary) and Cancel (neutral), as text.
- The listing sits below a divider and is compact: borderless rows with a 1px
  line between them, icon and color swatch before the name. Do not turn rows
  back into cards.
- Row actions are 32px icon buttons (44px on coarse pointers): pencil for
  edit, trash for delete. Each has a translated `aria-label` and the same
  text as `title`.

### 5.4 Integration settings

- Sections are native `<details>` accordions; one open at a time.
- An open section has an `--ta-inset` header with a border below it. A closed
  section shows a primary border and tinted header on hover, and a focus
  ring on keyboard focus.
- Content inside a section is grouped into bordered cards on `--ta-page`
  (map framing, heatmap colors, passphrase form, road setup). Switches are
  full-width rows. A slider's current value sits in a tinted pill beside its
  label, with the slider full width below.

### 5.5 Map filters

- **Categories, Equipment, Tags:** clickable badges in two aligned columns
  (one column at 480px and below), 36px high (44px on coarse pointers),
  capped at `min(320px, 50vh)` with scrolling. Selected badges use
  `--ta-tint` with a `--ta-primary` border and text, and
  `aria-pressed="true"`. No checkboxes or checkmarks, and no search field.
- **Date:** each endpoint is one bordered field holding month and year, with
  a focus ring on the pair. The two-handle slider, occupied-month logic and
  immediate updates stay as they are.
- **Rating, Speed:** the current value sits in a `--ta-tint` pill.
- Filters apply immediately; there is no apply button.

### 5.6 Poster dialog

- Width `min(1440px, 100vw - 40px)`. Options on the left
  (`clamp(540px, 44vw, 620px)`), preview on the right taking all remaining
  width.
- Options are two columns (format settings, inclusion switches) with a
  divider. The two columns stack at 600px and below; options and preview
  stack below 1100px.
- Orientation choices are 48px-high buttons with icon and label in one row.

## 6. Action roles

Actions must not look interchangeable.

| Role | Look | Examples |
| --- | --- | --- |
| Primary | `--ta-primary` background, `--ta-on-primary` text | Import files, Create poster, Save |
| Secondary | Surface or page background, border, main text | Cancel, Bulk edit classifications |
| Destructive | `--ta-danger` text or tint, never primary green | Delete, bulk delete |
| Repeated row action | 32px icon button with tooltip and `aria-label` | Edit and delete in listings |
| Navigation and close | Borderless icon button | Close window, back from details |

One primary action per window region. A destructive action always asks for
confirmation through the existing flow.

## 7. States, focus and motion

- Focus: `outline: 2px solid var(--ta-primary)` with a 2px offset on every
  interactive element. Never remove an outline without replacing it.
- Hover effects go inside `@media (hover: hover)`. Nothing may be reachable
  only by hover.
- Touch: interactive targets are at least 44px on `@media (pointer: coarse)`.
- Transitions are short (150ms) and limited to background and border.
  Disable them under `prefers-reduced-motion: reduce`.
- Numbers that change or line up use `font-variant-numeric: tabular-nums`.

## 8. Decisions that must not be reversed

These were tried or proposed and rejected by the owner. Do not reintroduce
them without asking.

- A search field inside the category, equipment and tag filters.
- Tall single-column rows for those filters (too tall with 20 or more items).
- Checkboxes or checkmarks inside filter badges.
- Uneven wrapping badge pills for filters.
- Numbered steps or extra guidance text in the import window.
- An app-specific example as the filename-prefix placeholder.
- **Import files** placed above the previews.
- A single options column in the poster dialog on wide screens.
- Tall square orientation buttons in the poster dialog.
- Card-style rows in classification listings.
- Text "Edit" and "Delete" buttons in classification listings.
- An activity list that changes width, or details that shrink, when details
  open.
- A calendar-style date picker in place of the two-handle date slider.
- Blue accents in filter value pills.

## 9. Changing the layout safely

1. Find the pattern in section 5. If the change contradicts it or section 8,
   stop and ask the owner.
2. Change `panel-layout.js`. Change markup in `panel.js` only when a rule
   needs a hook, and prefer a `data-*` state attribute over a new class.
3. Run:
   - `npm run check`, `npm test`, `npm run build`
   - `uv run --locked pytest tests/test_panel_browser.py`
4. Check the touched window at 390×844 and 1440×900 at minimum, in English
   and Finnish, light and dark. For Activities also check that the list is
   420px wide with and without details and that both columns scroll alone.
5. Add or update a browser test for each rule a user would notice breaking
   (widths that must hold, counts, visibility of an action).
6. Record the change in `docs/PROGRESS.md`.

## 10. Open items

These are known gaps, not approved end states.

- **Dark theme.** Tokens adapt to dark themes, but the dark appearance has
  not been reviewed by the owner.
- **Base rules.** Many rules in the first `<style>` of `panel.js` are
  overridden by the layout layer. Fold them window by window: move the final
  values into `panel-layout.js`, delete the base copy, run the tests.
- **Poster dialog.** Its layout rules live in `panel-layout.js` under
  `:host .poster-dialog`, while its base styles are in `poster.js`. Fold them
  into `poster.js`.
- **Theme-name mapping.** Replace the remaining uses of the five mapped Home
  Assistant names in `panel.js` and `poster.js` with tokens, then delete the
  mapping.
- **Real devices.** The layout has been checked in desktop Chromium only, not
  on phones or the Home Assistant Companion App.
