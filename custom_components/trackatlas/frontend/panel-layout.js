// Layout layer for the TrackAtlas panel: design tokens, floating windows and
// the per-window patterns described in docs/LAYOUT_PATTERNS.md.
// It is appended after the base rules in panel.js, so a rule here wins over a
// base rule with the same specificity. Keep behavior out of this file.
export const PANEL_LAYOUT_STYLES = `
/* Design tokens. Surfaces and text follow the Home Assistant theme; greens,
   tints and borders are derived from them so light and dark themes both work.
   See docs/LAYOUT_PATTERNS.md before changing or adding a token. */
:host {
  --map-activity-detail-width: 560px;
  --tcx-activity-detail-width: calc(1.5 * var(--map-activity-detail-width));
  --ta-surface: var(--card-background-color, Canvas);
  --ta-text: var(--primary-text-color, CanvasText);
  --ta-muted: color-mix(in oklab, var(--ta-text) 62%, var(--ta-surface));
  --ta-primary: light-dark(oklch(0.48 0.13 150), oklch(0.80 0.13 150));
  --ta-on-primary: light-dark(oklch(0.99 0.005 110), oklch(0.20 0.03 150));
  --ta-danger: light-dark(oklch(0.58 0.20 25), oklch(0.72 0.17 25));
  --ta-page: color-mix(in oklab, var(--ta-surface) 92%, oklch(0.75 0.06 140));
  --ta-inset: color-mix(in oklab, var(--ta-surface) 80%, oklch(0.75 0.06 140));
  --ta-tint: color-mix(in oklab, var(--ta-surface) 70%, oklch(0.77 0.12 145));
  --ta-border: color-mix(in oklab, var(--ta-text) 14%, transparent);
  --ta-divider: color-mix(in oklab, var(--ta-text) 24%, transparent);
  --ta-field-border: color-mix(in oklab, var(--ta-text) 20%, var(--ta-surface));
  --ta-shadow: 0 10px 32px -8px oklch(0.35 0.025 150 / 16%), 0 2px 6px oklch(0.35 0.025 150 / 6%);
  /* Panel-scoped mapping: older rules in panel.js and poster.js read these
     Home Assistant names. They resolve to the tokens above inside TrackAtlas only. */
  --secondary-text-color: var(--ta-muted);
  --primary-color: var(--ta-primary);
  --text-primary-color: var(--ta-on-primary);
  --divider-color: var(--ta-border);
  --error-color: var(--ta-danger);
}
:is(.workspace, .map-ribbon, .map-filter-popover, .map-track-detail, .map-library-controls) {
  --workspace-surface: var(--ta-surface);
  --workspace-accent: var(--ta-primary);
  --workspace-action: var(--ta-primary);
  --workspace-border: var(--ta-border);
  --workspace-inset: var(--ta-inset);
  --workspace-tint: var(--ta-tint);
  --workspace-selected: var(--ta-tint);
  --workspace-shadow: var(--ta-shadow);
}
.workspace {
  --workspace-padding: 24px;
  --drawer-header-padding: 20px;
  inset-inline: auto 20px;
  inset-block-end: auto;
  max-height: calc(100% - var(--map-panel-top, 86px) - 20px);
  border-radius: 16px;
  color: var(--ta-text);
  font-size: 13px;
  box-shadow: var(--ta-shadow);
}
.workspace[data-side="left"] { inset-inline: 20px auto; width: min(560px, calc(100% - 40px)); }
.workspace[data-area="import"] { width: min(520px, calc(100% - 40px)); }
.workspace[data-area="import"]:not([hidden]) { display: flex; flex-direction: column; overflow: hidden; }
.workspace[data-area="import"] > .drawer-header { flex: none; }
.workspace .import-panel:not([hidden]) { display: flex; flex-direction: column; min-height: 0; }
.workspace .import-scroll { min-height: 0; overflow-y: auto; overscroll-behavior: contain; scrollbar-gutter: stable; padding-inline-end: 4px; }
.workspace .import-footer:not([hidden]) { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex: none; position: sticky; inset-block-end: 0; z-index: 1; padding: 16px; margin-block-start: 16px; border: 1px solid var(--ta-border); border-radius: 12px; background: var(--ta-inset); }
.workspace .import-ready-count { color: var(--ta-muted); font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums; }
.workspace .import-footer button { flex: none; }
.workspace[data-area="settings"] { width: min(480px, calc(100% - 40px)); }
.map-shortcuts { position: relative; }
.map-shortcuts [data-map="reports"] {
  position: absolute; inset-block-start: calc(100% + var(--map-shortcut-gap)); inset-inline-start: 0;
}
@container trackatlas-panel (max-width: 1600px) {
  .map-shortcuts [data-map="reports"] { position: static; }
}
@container trackatlas-panel (max-width: 420px) {
  .map-shortcuts [data-map="reports"] {
    position: absolute;
  }
}
.workspace[data-area="reports"] { width: min(840px, calc(100% - 40px)); }
.reports-panel:not([hidden]) { display: block; padding-block: 20px; }
.reports-panel h3 { margin: 18px 0 0; font-size: 18px; }
.reports-panel p { color: var(--ta-muted); }
.report-controls { display: flex; flex-wrap: wrap; align-items: end; gap: 12px; }
.report-dates, .report-classifications:not([hidden]) {
  display: flex; flex: 1 1 280px; flex-wrap: wrap; align-items: end; gap: 12px; min-width: 0;
}
.report-controls-divider { align-self: end; height: 24px; margin-block-end: 10px; border-inline-start: 1px solid var(--ta-border); }
.report-controls label { display: grid; flex: 1 1 130px; gap: 6px; font-weight: 600; }
.report-controls label[hidden] { display: none; }
.workspace[data-area="reports"] .report-controls select { width: 100%; }
.workspace[data-area="reports"] .report-controls select,
.workspace[data-area="settings"] .settings-content select,
.workspace[data-area="road-matching"] .road-panel select,
.workspace[data-area="import"] .import-panel select {
  appearance: none; padding-inline-end: 32px;
  background-image: linear-gradient(45deg, transparent 50%, var(--ta-text) 50%),
    linear-gradient(135deg, var(--ta-text) 50%, transparent 50%);
  background-repeat: no-repeat; background-size: 4px 4px;
  background-position: right 16px center, right 12px center;
}
@media (forced-colors: active) {
  .workspace[data-area="reports"] .report-controls select,
  .workspace[data-area="settings"] .settings-content select,
  .workspace[data-area="road-matching"] .road-panel select,
  .workspace[data-area="import"] .import-panel select { appearance: auto; background-image: none; }
}
.report-kinds { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px; border-radius: 10px; background: var(--ta-inset); }
.report-kinds button { min-height: 36px; border: 0; border-radius: 8px; background: transparent; color: var(--ta-text); padding-inline: 14px; cursor: pointer; }
.report-kinds button[aria-pressed="true"] { background: var(--ta-primary); color: var(--ta-on-primary); }
.report-summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-block: 20px; }
.report-summary > div { min-width: 0; padding: 14px; border-radius: 10px; background: var(--ta-inset); }
.report-summary dt { color: var(--ta-muted); }
.report-summary dd { margin: 6px 0 0; font-size: 17px; font-weight: 700; overflow-wrap: anywhere; }
.report-table-scroll { overflow-x: auto; }
.report-table-scroll table { width: 100%; border-collapse: collapse; text-align: start; font-variant-numeric: tabular-nums; }
.report-table-scroll :is(th, td) { min-width: 110px; padding: 12px 8px; border-bottom: 1px solid var(--ta-border); text-align: start; }
.report-table-scroll thead button { min-height: 44px; padding: 4px 0; border: 0; background: transparent; color: var(--ta-text); font-weight: 700; cursor: pointer; }
.report-table-scroll .report-activity { min-height: 44px; padding: 4px 0; border: 0; background: transparent; color: var(--ta-primary); text-align: start; text-decoration: underline; overflow-wrap: anywhere; cursor: pointer; }
.map-track-detail { z-index: 3; }
.report-table-scroll small { color: var(--ta-muted); }
.report-bar { display: block; height: 5px; margin-top: 6px; border-radius: 4px; background: var(--ta-inset); }
.report-bar > span { display: block; height: 100%; border-radius: inherit; background: var(--ta-primary); }
@media (max-width: 480px) {
  .report-summary { grid-template-columns: 1fr; }
}
.workspace[data-area="activities"] {
  --activity-list-width: 420px;
  width: min(calc(var(--activity-list-width) + 2 * var(--workspace-padding) + 2px), calc(100% - 40px));
  max-width: 1040px;
  height: calc(100% - var(--map-panel-top, 86px) - 20px);
  flex-direction: column;
  overflow: hidden;
  transition: none;
}
.workspace[data-area="activities"]:has(.activity-grid[data-detail]) {
  width: min(1040px, calc(100% - 40px));
  max-width: 1040px;
}
.workspace[data-area="activities"]:has(.activity-grid[data-detail][data-tcx]) {
  width: min(
    calc(var(--activity-list-width) + 24px + var(--tcx-activity-detail-width) + 2 * var(--workspace-padding) + 2px),
    calc(100% - 40px)
  );
  max-width: none;
}
.map-track-detail[data-tcx] { width: min(var(--tcx-activity-detail-width), calc(100% - 24px)); }
:is(.map-track-detail[data-tcx], .activity-grid[data-tcx] .activity-detail) { container: tcx-detail / inline-size; }
:is(.map-track-detail[data-tcx], .activity-grid[data-tcx] .activity-detail) .detail-metric-row {
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 7rem), 1fr));
  gap: 10px;
}
@container tcx-detail (min-width: 720px) {
  :is(.map-track-detail[data-tcx], .activity-grid[data-tcx] .activity-detail) .detail-metric-row {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
}
.detail-metrics[data-compact] { container: compact-metrics / inline-size; }
.detail-metrics[data-compact] .detail-metric-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
@container compact-metrics (min-width: 430px) {
  .detail-metrics[data-compact] .detail-metric-row { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
:is(.elevation-profile, .speed-profile, .tcx-sensor) svg[data-compact-profile] {
  block-size: clamp(72px, 17.1875cqi, 92px);
}
.profile-plot { position: relative; }
.profile-cursor:not([hidden]) {
  position: absolute; transform: translate(-50%, -50%); pointer-events: none;
  width: 10px; height: 10px; box-sizing: border-box; border-radius: 50%;
  border: 2px solid var(--ta-surface); background: var(--profile-line, #1b8a2a);
  box-shadow: 0 0 0 1px var(--profile-line, #1b8a2a);
}
.compact-profile-label {
  position: absolute; transform: translateY(-50%); pointer-events: none;
  color: var(--secondary-text-color, CanvasText); font-size: .6875rem;
  font-variant-numeric: tabular-nums; line-height: 1; white-space: nowrap;
}
.compact-profile-label[data-end] { transform: translate(-100%, -50%); }
.workspace[data-area="activities"]:not([hidden]) { display: flex; }
.workspace[data-area="activities"] > .drawer-header,
.workspace[data-area="activities"] > .file-action-message { flex: none; }
.workspace[data-area="activities"] .activity-grid { flex: 1; min-height: 0; overflow: hidden; align-items: stretch; }
.workspace[data-area="activities"] :is(.activity-index, .activity-detail) {
  min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  scrollbar-gutter: stable; scroll-padding-block: 12px;
}
/* Rows scrolled into view must clear the sticky list controls. */
.workspace[data-area="activities"] .activity-index {
  scroll-padding-block-start: calc(var(--activity-controls-height, 0px) + 12px);
}
/* Keep scrolled activity actions clear of the sticky detail heading. */
.workspace[data-area="activities"] .activity-detail {
  scroll-padding-block-start: calc(var(--activity-detail-header-height, 0px) + 12px);
}
.workspace[data-area="activities"] .activity-list-controls { inset-block-start: 0; }
.workspace > .drawer-header,
.workspace .activity-list-controls { border-block-end-color: var(--ta-divider); }
.workspace .activity-list > li > details > ul > li + li:has(> .activity-month) {
  border-block-start-color: var(--ta-divider);
}
.workspace > .drawer-header { gap: 12px; background: var(--ta-surface); }
.workspace > .drawer-header h2 { font-size: 18px; font-weight: 800; letter-spacing: -.025em; }
.workspace-icon { width: 40px; height: 40px; border-radius: 12px; background: var(--ta-inset); }
.workspace-icon svg { width: 20px; height: 20px; }
.workspace :is(.drawer-close, .detail-close) { border-radius: 8px; }
.workspace :is(input[type="search"], input[type="text"], input[type="password"], input[type="number"], select, textarea) {
  box-sizing: border-box; min-height: 44px; border-radius: 8px;
  border-color: var(--ta-field-border); background: var(--ta-page); color: var(--ta-text);
  font-size: 13px; padding-inline: 12px;
}
.workspace :is(input[type="checkbox"], input[type="radio"]) { accent-color: var(--ta-primary); }
.workspace :is(button, input, select, textarea, summary):focus-visible { outline: 2px solid var(--ta-primary); outline-offset: 2px; }
.workspace .activity-list-controls { padding: 12px 4px; }
.workspace .activity-list > li > details { border-radius: 12px; }
.workspace .activity-list > li > details > summary { background: var(--ta-inset); padding-block: 14px; border-radius: 11px; }
.workspace .activity-month > summary { min-height: 48px; }
.workspace .activity-list li:has(> input[type="checkbox"]) + li:has(> input[type="checkbox"]) { margin-block-start: 6px; }
.workspace .activity-row { min-height: 56px; padding: 10px 12px; gap: 10px; border-radius: 10px; background: var(--ta-surface); border-color: var(--ta-border); box-shadow: none; transition: background 150ms ease, border-color 150ms ease; }
.workspace .activity-row > .workspace-icon { width: 32px; height: 32px; border-radius: 9px; background: var(--ta-inset); color: var(--ta-primary); }
.workspace .activity-row > .workspace-icon svg { width: 18px; height: 18px; }
.workspace .activity-row::after { color: var(--ta-muted); }
.workspace .activity-row .row-text { gap: 4px; }
.workspace .row-name { font-size: 13px; line-height: 1.5; font-weight: 700; }
.workspace .row-meta { font-size: 11px; line-height: 1.6; color: var(--ta-muted); font-variant-numeric: tabular-nums; }
.workspace .activity-row[aria-current="true"],
.workspace .activity-list li:has(> input[type="checkbox"]:checked) > .activity-row { background: var(--ta-tint); border-color: var(--ta-primary); box-shadow: inset 3px 0 var(--ta-primary); }
@media (hover: hover) {
  .workspace .activity-row:not(:disabled):hover { background: var(--ta-inset); border-color: var(--ta-primary); }
  .workspace .activity-row[aria-current="true"]:hover,
  .workspace .activity-list li:has(> input[type="checkbox"]:checked) > .activity-row:hover { background: var(--ta-tint); }
}
@media (prefers-reduced-motion: reduce) {
  .workspace .activity-row { transition: none; }
}
.workspace .activity-group-totals { font-size: 11px; font-variant-numeric: tabular-nums; }
.workspace .activity-detail h2 { font-size: 22px; font-weight: 800; letter-spacing: -.025em; line-height: 1.4; }
.workspace .activity-detail-category { font-size: 10px; letter-spacing: .16em; }
.workspace .detail-metrics { gap: 12px; margin-block: 24px; }
.workspace .detail-metric-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.workspace .detail-metric-row > div { padding: 16px; border-radius: 12px; background: var(--ta-inset); }
.workspace .detail-metrics dd { font-size: 20px; letter-spacing: -.025em; }
.workspace .detail-metrics dt { font-size: 11px; }
.workspace .detail-data { gap: 20px; margin-block: 24px; }
.workspace .detail-data dd { margin-top: 8px; }
.workspace .detail-actions { padding-top: 20px; border-top: 1px solid var(--ta-divider); }
.workspace .list-toolbar { gap: 10px; padding-block: 4px 8px; }
.workspace .list-toolbar button, .workspace .detail-actions button { min-height: 40px; border-radius: 8px; font-size: 12px; font-weight: 700; }
.workspace .poster-button, :is(.workspace, .map-track-detail) .activity-primary { background: var(--ta-primary); color: var(--ta-on-primary); border-color: var(--ta-primary); }
.workspace .bulk-classifications { background: var(--ta-page); color: var(--ta-text); border-color: var(--ta-border); }
.workspace .bulk-delete-button { display: inline-flex; width: auto; gap: 8px; padding-inline: 12px; color: var(--ta-danger); border-color: var(--ta-border); }
.workspace .bulk-delete-count { position: static; transform: none; background: var(--ta-danger); color: var(--ta-on-primary); }
.workspace #bulk-editor:not([hidden]) { padding: 20px; margin-block: 12px 20px; border: 1px solid var(--ta-border); border-radius: 12px; background: var(--ta-page); }
.workspace .settings-section { border-radius: 12px; }
.workspace .settings-section > summary { min-height: 56px; padding: 16px; font-size: 13px; }
.workspace .settings-content { padding: 8px 16px 20px; }
.workspace .settings-panel:not([hidden]) { gap: 16px; margin-top: 20px; }
.workspace .map-settings { padding: 8px 16px 16px; }
.workspace .software-version-list { display: grid; }
.workspace .software-version-row { display: flex; flex-wrap: wrap; align-items: center;
  justify-content: space-between; gap: 12px; padding: 16px 0; border-bottom: 1px solid var(--ta-border); }
.workspace .software-version-row > div { min-width: 0; overflow-wrap: anywhere; }
.workspace .software-version-row h3 { margin: 0 0 6px; font-size: 14px; }
.workspace .software-version-row p { margin: 4px 0; color: var(--ta-muted); font-size: 12px; }
.workspace .software-version-status { font-size: 12px; padding: 4px 8px; border-radius: 8px; background: var(--ta-inset); }
.workspace .software-version-status[data-state="up_to_date"] { background: var(--ta-tint); color: var(--ta-primary); }
.workspace .software-versions-refresh { margin-top: 12px; min-height: 40px; }
.workspace .software-update-button { min-height: 40px; padding: 8px 14px; border-radius: 8px;
  background: var(--ta-primary); color: var(--ta-on-primary); border-color: var(--ta-primary); }
.workspace .software-retention { margin-top: 12px; padding: 12px; border-radius: 8px; background: var(--ta-inset); }
.workspace .software-retention strong { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.workspace .software-retention svg { width: 16px; height: 16px; flex: none; fill: none; stroke: var(--ta-primary); stroke-width: 1.8; }
.workspace .software-retention p, .workspace .software-update-result { margin: 6px 0 0; color: var(--ta-muted); font-size: 12px; line-height: 1.5; }


.workspace .map-settings > :is(.map-packages-open, .framing-settings, .heatmap-settings) {
  padding: 18px; border: 1px solid var(--ta-border); border-radius: 12px;
  background: var(--ta-page);
}
/* A full-width settings card is also the dialog launcher. */
.workspace .map-settings > .map-packages-open:not([hidden]) {
  display: flex; align-items: center; gap: 12px; box-sizing: border-box;
  width: 100%; min-height: 60px; text-align: start; color: var(--ta-text);
  font-size: 14px; font-weight: 800; letter-spacing: -.015em;
}
.workspace .map-packages-open svg {
  width: 22px; height: 22px; flex: none; fill: none; stroke: var(--ta-primary);
  stroke-width: 1.65; stroke-linecap: round; stroke-linejoin: round;
}
.workspace .map-packages-open span { min-width: 0; overflow-wrap: anywhere; }
.workspace .map-packages-open::after {
  content: ""; flex: none; width: 7px; height: 7px; margin-inline-start: auto;
  border: solid var(--ta-primary); border-width: 0 1.5px 1.5px 0;
  transform: rotate(-45deg);
}
.workspace .map-settings > .map-packages-open:hover,
.workspace .map-settings > .map-packages-open:focus-visible {
  border-color: var(--ta-primary); background: var(--ta-tint);
}
.workspace .map-settings h3 { margin-bottom: 18px; font-size: 14px; font-weight: 800; letter-spacing: -.015em; }
.workspace .framing-radius-label { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px; align-items: center; }
.workspace .framing-radius-label > span { font-size: 12px; font-weight: 600; }
.workspace .framing-radius-label > output { grid-column: 2; grid-row: 1; padding: 6px 10px; background: var(--ta-tint); color: var(--ta-primary); border-radius: 8px; font-weight: 700; font-variant-numeric: tabular-nums; }
.workspace .framing-radius-label > input { grid-column: 1 / -1; grid-row: 2; width: 100%; min-height: 28px; margin: 0; accent-color: var(--ta-primary); }
.workspace .framing-fit { margin-block: 12px 20px; font-size: 12px; }
.workspace .map-quality-label { gap: 8px; font-size: 12px; font-weight: 600; }
.workspace #map-quality-hint { display: block; margin-top: 8px; line-height: 1.6; font-size: 11px; }
.workspace .heatmap-settings fieldset { gap: 16px; }
.workspace .heatmap-settings label, .workspace .heatmap-settings .category-color-field { font-size: 12px; gap: 8px; }
.workspace .heatmap-color-fields { gap: 12px; }
.workspace .heatmap-color-fields .category-color-picker > summary { min-height: 44px; width: 100%; justify-content: space-between; background: var(--ta-surface); border-color: var(--ta-field-border); }
.workspace .heatmap-settings canvas { width: 100%; border-radius: 10px; }
.workspace .settings-section[open] > summary { background: var(--ta-inset); border-radius: 12px 12px 0 0; border-bottom: 1px solid var(--ta-border); }
.workspace .settings-section > summary { cursor: pointer; }
.workspace .settings-section > summary:focus-visible { outline: 2px solid var(--ta-primary); outline-offset: 2px; }
@media (hover: hover) {
  .workspace .settings-section:not([open]):hover { border-color: var(--ta-primary); }
  .workspace .settings-section:not([open]) > summary:hover { background: var(--ta-tint); color: var(--ta-primary); border-radius: 12px; }
}
.workspace .settings-content :is(label, .settings-switch) { font-size: 12px; }
.workspace .settings-content label:not(.consent) { gap: 8px; font-weight: 600; }
.workspace .settings-content small { display: block; color: var(--ta-muted); font-size: 11px; font-weight: 400; line-height: 1.65; }
.workspace .settings-content fieldset { gap: 16px; }
.workspace .settings-content :is(#settings-form, #change-passphrase-form) {
  padding: 18px; border: 1px solid var(--ta-border); border-radius: 12px;
  background: var(--ta-page); margin-block: 16px 0;
}
.workspace #change-passphrase-form h3 { font-size: 14px; font-weight: 800; letter-spacing: -.015em; }
.workspace #change-passphrase-form > button { width: 100%; margin-top: 16px; min-height: 44px; border-radius: 8px; background: var(--ta-primary); color: var(--ta-on-primary); border-color: var(--ta-primary); font-weight: 700; }
.workspace .settings-content .settings-switch { width: 100%; padding: 14px; border-color: var(--ta-border); background: var(--ta-surface); }
.workspace .settings-switch[aria-checked="true"] .settings-switch-track { background: var(--ta-primary); color: var(--ta-on-primary); }
.workspace .settings-policy:has(#transport:not([hidden])) { padding-bottom: 16px; margin-bottom: 0; }
.workspace .top-speed-limit-settings > fieldset { padding: 18px; margin-top: 8px; border: 1px solid var(--ta-border); border-radius: 12px; background: var(--ta-page); }
.workspace .road-settings-note { padding: 16px; margin-block: 8px 16px; border: 1px solid var(--ta-border); border-radius: 12px; background: var(--ta-page); line-height: 1.65; color: var(--ta-muted); }
.workspace .road-setup { margin: 0; border: 1px solid var(--ta-border); border-radius: 12px; background: var(--ta-page); }
.workspace .road-setup > summary { padding: 14px 16px; font-weight: 700; color: var(--ta-primary); }
.workspace .road-setup > :is(fieldset, ol) { margin: 16px; }
.workspace .road-setup ol { padding-inline-start: 20px; font-size: 12px; line-height: 1.75; }
.workspace .road-setup li + li { margin-top: 14px; }
.workspace .road-setup a { color: var(--ta-primary); text-underline-offset: 3px; }
.workspace .road-setup pre { padding: 12px; border: 1px solid var(--ta-border); border-radius: 8px; background: var(--ta-surface); font-size: 11px; }
.workspace .road-settings-controls:not([hidden]) { padding: 18px; margin-top: 16px; border: 1px solid var(--ta-border); border-radius: 12px; background: var(--ta-page); }
.workspace .classification-list { gap: 0; }
.workspace .classification-list li { padding: 8px 4px; border: 0; border-block-end: 1px solid var(--ta-border); border-radius: 0; background: transparent; }
.workspace .classifications-panel { padding: 0; border: 0; background: transparent; }
.workspace .classifications-panel > .activity-toolbar { gap: 8px; padding-block: 20px 4px; }
.workspace .classification-collection { flex: 1; min-height: 44px; border-radius: 10px; }
.workspace .classification-collection[aria-pressed="true"] { background: var(--ta-tint); color: var(--ta-primary); border-color: var(--ta-primary); }
.workspace .classification-name-editor:not([hidden]) {
  gap: 16px; padding: 20px; margin-block: 4px 12px;
  border: 1px solid var(--ta-primary); border-radius: 12px;
  background: var(--ta-page); box-shadow: var(--ta-shadow);
}
.workspace .classification-name-editor > label { gap: 8px; font-size: 12px; font-weight: 600; }
.workspace .classification-name-editor > .classification-last-used { margin: -8px 0 0; font-size: 12px; color: var(--ta-text); }
.workspace .classification-name-editor > .detail-actions {
  position: sticky; bottom: -24px; z-index: 1;
  margin: 4px -20px -20px; padding: 16px 20px;
  background: var(--ta-surface); border-top: 1px solid var(--ta-border);
  border-radius: 0 0 12px 12px;
}
.workspace .classification-name-editor button[value="save"] { background: var(--ta-primary); color: var(--ta-on-primary); border-color: var(--ta-primary); flex: 1; }
.workspace .classification-name-editor button[value="cancel"] { background: var(--ta-page); color: var(--ta-text); border-color: var(--ta-field-border); }
.workspace .classification-list { padding-top: 8px; border-top: 1px solid var(--ta-border); }
.workspace .classification-list li { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 8px; }
.workspace .classification-list li > strong { min-width: 0; overflow-wrap: anywhere; }
.workspace .classification-list .detail-actions { padding: 0; border: 0; flex-wrap: nowrap; }
.workspace .classification-list .detail-actions button { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; min-height: 32px; padding: 0; border-radius: 6px; font-size: 0; line-height: 0; }
.workspace .classification-list .detail-actions button::before { content: ""; width: 16px; height: 16px; background: currentColor; mask: var(--ta-listing-action-icon) center / contain no-repeat; }
.workspace .classification-list button[value="edit"] { --ta-listing-action-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m16 3 5 5M3 21l5-1L21 7a2.8 2.8 0 0 0-4-4L4 16l-1 5Z'/%3E%3C/svg%3E"); }
.workspace .classification-list button[value="delete"] { --ta-listing-action-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7'/%3E%3C/svg%3E"); }
.workspace .classification-list .danger { color: var(--ta-danger); }
@media (pointer: coarse) {
  .workspace .classification-list .detail-actions button { width: 44px; height: 44px; min-height: 44px; }
}
.workspace .import-section-heading { margin: 0 0 12px; font-size: 13px; font-weight: 700; color: var(--ta-text); }
.workspace .gpx-drop { padding: 24px 20px; gap: 12px; background: var(--ta-page); border-color: var(--ta-field-border); }
.workspace .gpx-drop:focus-within { border-color: var(--ta-primary); background: var(--ta-inset); }
.workspace .gpx-drop[data-dragging] { border-color: var(--ta-primary); background: var(--ta-tint); }
.workspace #gpx-help { display: block; margin-block: 12px 4px; line-height: 1.6; font-size: 11px; }
[data-tcx-details]:not([hidden], :empty) { display: grid; gap: 12px; min-width: 0; margin-block: 12px; }
:is(.elevation-profile, .speed-profile, .tcx-sensor) figcaption,
.tcx-laps caption, .speed-gradient-title, .detail-data dt {
  color: var(--ta-text); font-size: .9rem; font-weight: 600;
}
.tcx-sensor p { margin: 0; font-size: .75rem; color: var(--ta-muted); }
:is(.speed-profile, [data-metric-series="speed"]) { --profile-line: #1d5c86; --profile-fill: #79b8e2; }
:is(.elevation-profile, [data-metric-series="elevation"]) { --profile-line: #6d4c41; --profile-fill: #c2a399; }
:is(.tcx-sensor[data-sensor="heartRate"], [data-metric-series="heartRate"]) { --profile-line: #c93745; --profile-fill: rgb(201 55 69 / 14%); }
:is(.tcx-sensor[data-sensor="cadence"], [data-metric-series="cadence"]) { --profile-line: #f39c12; --profile-fill: #fad7a0; }
:is(.tcx-sensor[data-sensor="power"], [data-metric-series="power"]) { --profile-line: #116045; --profile-fill: #31d492; }
:is(.tcx-sensor[data-sensor="temperature"], [data-metric-series="temperature"]) { --profile-line: #8b3fa5; --profile-fill: rgb(139 63 165 / 15%); }
.detail-metric-row > [data-metric-series]:not([hidden]) {
  background: linear-gradient(var(--profile-fill), var(--profile-fill)), var(--ta-surface);
}
.detail-metric-row > [data-metric-series="speed"] { color: #172936; }
.detail-metric-row > [data-metric-series="speed"] dt { color: #223b4c; }
.detail-metric-row > [data-metric-series="elevation"] { color: #2a1c18; }
.detail-metric-row > [data-metric-series="elevation"] dt { color: #402d26; }
.detail-metric-row > [data-metric-series="cadence"] { color: #362006; }
.detail-metric-row > [data-metric-series="cadence"] :is(dt, svg) { color: #573413; }
.detail-metric-row > [data-metric-series="power"] { color: #0c3025; }
.detail-metric-row > [data-metric-series="power"] :is(dt, svg) { color: #124333; }
.detail-metric-row > :is([data-metric-series="speed"], [data-metric-series="elevation"]) svg { color: var(--profile-line); }
[data-recording-device] .detail-badges > span {
  background: light-dark(#ffead2, #5c3415);
  color: light-dark(#733705, #ffd6af);
  overflow-wrap: anywhere;
}
.tcx-lap-scroll { min-width: 0; overflow-x: auto; }
.tcx-laps { width: 100%; border-collapse: collapse; font-size: .8rem; }
.tcx-laps caption { text-align: start; padding-block-end: 6px; }
.tcx-laps :is(th, td) { padding: 6px 8px; text-align: start; border-block-end: 1px solid var(--ta-border); }
.tcx-laps td { white-space: nowrap; }
.workspace .import-options:not([hidden]) { display: grid; gap: 10px; padding: 16px; margin-block: 20px; border: 1px solid var(--ta-border); border-radius: 12px; background: var(--ta-page); }
.workspace .import-options .import-section-heading { margin: 0 0 2px; }
/* The help bubble hangs below its own row, so content above the row cannot shift it over the button. */
.workspace .import-options .gpx-prefix-heading { position: relative; }
.workspace .import-options #gpx-prefix-help { inset: calc(100% + 4px) 0 auto; font-weight: 400; pointer-events: none; }
.workspace .import-toggles { display: grid; }
.workspace .import-toggles > .consent:not([hidden]) {
  display: flex; justify-content: flex-start; align-items: center;
  gap: 7px; min-height: 28px; margin: 0; padding: 0;
  font-size: 12px; line-height: 1.5;
}
.workspace .import-toggles > .consent[hidden] { display: none; }
.workspace .import-toggles input[type="checkbox"] {
  flex: none; margin: 0; accent-color: var(--ta-primary);
}
.workspace .import-matching-summary { margin: 0; }
@media (pointer: coarse) {
  .workspace .import-toggles > .consent:not([hidden]) { min-height: 44px; }
}
.workspace .import-options #gpx-prefix { width: 100%; min-width: 0; background: var(--ta-surface); }
.workspace .import-message:not([hidden]) { padding: 10px 12px; margin: 0 0 12px; border-radius: 8px; background: var(--ta-inset); color: var(--ta-muted); font-size: 12px; line-height: 1.5; }
.workspace .gpx-selection-error:not([hidden]) { padding: 12px; margin-block: 12px 0; border: 1px solid var(--ta-danger); border-radius: 8px; background: color-mix(in oklab, var(--ta-danger) 6%, var(--ta-surface)); color: var(--ta-danger); line-height: 1.5; }
.workspace .import-file { padding: 14px; background: var(--ta-surface); border-radius: 10px; gap: 10px; }
.workspace .import-file header strong { font-size: 13px; line-height: 1.5; }
.workspace .import-file header small { font-size: 11px; line-height: 1.5; overflow-wrap: anywhere; }
.workspace .import-file-metrics { padding-block-start: 10px; border-block-start: 1px solid var(--ta-border); }
.workspace .import-file-metrics dd { font-size: 14px; }
.workspace .import-file-counts { font-size: 11px; color: var(--ta-muted); }
.workspace .import-file-status { font-size: 11px; line-height: 1.5; }
.workspace .import-file-badges > .import-file-status { background: var(--ta-tint); color: var(--ta-primary); font-weight: 600; }
.workspace .import-file[data-import-state="error"] { border-color: color-mix(in oklab, var(--ta-danger) 45%, var(--ta-surface)); background: color-mix(in oklab, var(--ta-danger) 4%, var(--ta-surface)); }
.workspace .import-file[data-import-state="error"] .import-file-status { color: var(--ta-danger); font-weight: 600; }
.workspace .import-more { width: 100%; margin-block-start: 12px; min-height: 40px; border: 1px solid var(--ta-border); border-radius: 8px; background: var(--ta-page); }
@container activity-workspace (min-width: 800px) {
  .workspace .activity-grid[data-detail] { grid-template-columns: var(--activity-list-width) minmax(0, 1fr); gap: 24px; }
  .workspace .activity-grid[data-detail] .activity-index { display: block; }
  .workspace .activity-grid[data-detail] .activity-detail { border-inline-start: 1px solid var(--ta-divider); border-radius: 0; padding-inline-start: 24px; animation: none; }
}
:is(.map-filter-popover, .map-track-detail) { border-radius: 16px; box-shadow: var(--ta-shadow); }
.map-filter-popover > div { padding: 20px; }
.map-filter-popover[data-kind="badges"] { width: min(520px, 100%); min-width: 0; max-width: 100%; }
.map-filter-popover .map-filter-badges[data-filter] { box-sizing: border-box; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-content: start; gap: 4px 12px; padding: 8px 12px; max-height: min(320px, 50vh); overflow-y: auto; }
.map-filter-popover .map-filter-badges[data-filter] button { justify-content: flex-start; width: 100%; min-height: 36px; gap: 8px; padding: 6px 8px; border: 1px solid var(--ta-border); border-radius: 8px; background: var(--ta-surface); color: var(--ta-text); font-size: 13px; line-height: 1.5; }
.map-filter-popover .filter-choice-label { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.map-filter-popover .map-filter-badges[data-filter] button[aria-pressed="true"] { background: var(--ta-tint); border-color: var(--ta-primary); color: var(--ta-primary); }
.map-filter-popover button:focus-visible { outline: 2px solid var(--ta-primary); outline-offset: -2px; }
@media (max-width: 480px) {
  .map-filter-popover .map-filter-badges[data-filter] { grid-template-columns: minmax(0, 1fr); }
}
@media (pointer: coarse) {
  .map-filter-popover .map-filter-badges[data-filter] button { min-height: 44px; }
}
@media (hover: hover) {
  .map-filter-popover .map-filter-badges[data-filter] button:hover { background: var(--ta-inset); }
  .map-filter-popover .map-filter-badges[data-filter] button[aria-pressed="true"]:hover { background: var(--ta-tint); }
}
.map-filter-popover .map-filter-range output { background: var(--ta-tint); color: var(--ta-text); }
.map-filter-popover .map-filter-range:has(.map-date-fields) { gap: 16px; }
.map-filter-popover .map-date-fields { width: 100%; flex-wrap: nowrap; gap: 12px; color: var(--ta-muted); }
.map-filter-popover .map-date-endpoint { gap: 0; padding: 4px; border: 1px solid var(--ta-field-border); border-radius: 10px; background: var(--ta-page); }
.map-filter-popover .map-date-endpoint:focus-within { border-color: var(--ta-primary); outline: 2px solid var(--ta-tint); outline-offset: 2px; }
.map-filter-popover .map-date-endpoint input[type="text"] { box-sizing: border-box; inline-size: 44px; min-height: 36px; padding: 6px; border: 0; border-radius: 6px; background: transparent; color: var(--ta-text); font: 600 14px/1.4 'Manrope', ui-sans-serif, system-ui, sans-serif; font-variant-numeric: tabular-nums; }
.map-filter-popover .map-date-endpoint input[type="text"][maxlength="4"] { inline-size: 64px; }
.map-filter-popover .map-date-endpoint input[type="text"]:focus-visible { outline: 0; background: var(--ta-surface); box-shadow: inset 0 -2px var(--ta-primary); }
.map-filter-popover .map-date-endpoint input[type="text"]:invalid { color: var(--ta-danger); }
@media (max-width: 400px) {
  .map-filter-popover .map-date-fields { gap: 6px; }
  .map-filter-popover .map-date-endpoint input[type="text"] { inline-size: 36px; }
  .map-filter-popover .map-date-endpoint input[type="text"][maxlength="4"] { inline-size: 56px; }
}
.map-ribbon, .map-summary, .map-zoom, .brand-card { box-shadow: var(--ta-shadow); }
.map-summary { border-radius: 16px; }
.map-summary-metrics dt { color: var(--ta-muted); font-size: 11px; }
.map-layers button[aria-pressed="true"] { background: var(--ta-tint); color: var(--ta-primary); }
.map-ribbon button { font-size: 12px; }
.vault-card[data-locked] {
  --vault-accent: var(--ta-primary); --vault-input: var(--ta-page); --vault-border: var(--ta-border);
  width: min(420px, calc(100% - 40px)); box-sizing: border-box; padding: 32px;
  border-radius: 16px; background: var(--ta-surface); box-shadow: var(--ta-shadow);
}
.vault-card[data-locked] .vault-icon { width: 48px; height: 48px; border-radius: 12px; background: var(--ta-inset); color: var(--ta-primary); }
.vault-card[data-locked] h2 { font-size: 24px; font-weight: 800; }
.vault-card[data-locked] .vault-brand { color: var(--ta-primary); font-size: 10px; letter-spacing: .18em; }
.vault-card[data-locked] #vault-entry input[type="password"] { min-height: 48px; background: var(--ta-page); }
.vault-card[data-locked] #vault-entry .vault-unlock { min-height: 48px; background: var(--ta-primary); color: var(--ta-on-primary); border-color: var(--ta-primary); }
:host .poster-dialog { width: min(1440px, calc(100vw - 40px)); border-radius: 16px; border-color: var(--ta-border); color: var(--ta-text); background: var(--ta-surface); box-shadow: var(--ta-shadow); font-size: 13px; }
:host .poster-dialog .poster-header { padding: 20px 24px; }
:host .poster-dialog .poster-header h2 { font-size: 18px; font-weight: 800; }
:host .poster-dialog .poster-layout { grid-template-columns: clamp(540px, 44vw, 620px) minmax(0, 1fr); }
:host .poster-dialog .poster-fields { grid-template-columns: minmax(0, 1.1fr) minmax(0, .9fr); border-inline-end: 1px solid var(--ta-divider); }
:host .poster-dialog .poster-orientation label { aspect-ratio: auto; height: 48px; }
:host .poster-dialog .poster-orientation span { flex-direction: row; gap: 10px; padding: 8px 12px; }
:host .poster-dialog .poster-orientation-portrait span::before { width: 18px; flex: none; }
:host .poster-dialog .poster-orientation-landscape span::before { width: 24px; flex: none; }
:host .poster-dialog .poster-inclusions { border-inline-start: 1px solid var(--ta-divider); border-block-start: 0; padding-inline-start: 16px; }
:host .poster-dialog .poster-preview { background: var(--ta-inset); padding: 24px; }
:host .poster-dialog input, :host .poster-dialog select { border-color: var(--ta-field-border); border-radius: 8px; }
:host .poster-dialog input[type="range"] { box-sizing: border-box; margin-inline: 0; }
@media (max-width: 1099px) {
  :host .poster-dialog .poster-layout { grid-template-columns: minmax(0, 1fr); }
  :host .poster-dialog .poster-fields { border-inline-end: 0; }
}
@media (max-width: 859px) {
  .workspace { --workspace-padding: 16px; --drawer-header-padding: 16px; }
}
@media (max-width: 600px) {
  :host .poster-dialog .poster-fields { grid-template-columns: minmax(0, 1fr); }
  :host .poster-dialog .poster-inclusions { border-inline-start: 0; border-block-start: 1px solid var(--ta-divider); padding: 16px 0 0; }
  .workspace, .workspace[data-side="left"] { inset-inline: 12px; width: calc(100% - 24px); }
  .workspace[data-area="activities"]:has(.activity-grid[data-detail][data-tcx]),
  .workspace[data-area="activities"], .workspace[data-area="activities"]:has(.activity-grid[data-detail]), .workspace[data-area="settings"], .workspace[data-area="import"] { width: calc(100% - 24px); }
  .workspace #bulk-editor:not([hidden]) { padding: 12px; }
}
/* Application information shares the compact, theme-aware dialog layout. */
:host .map-about-dialog {
  width: min(560px, calc(100vw - 32px)); max-height: 85dvh;
  padding: 20px; box-sizing: border-box; border: 1px solid var(--ta-border);
  border-radius: 16px; background: var(--ta-surface); color: var(--ta-text);
  box-shadow: var(--ta-shadow);
}
@container trackatlas-panel (max-width: 420px) {
  /* Keep the toolbar to one row so the activity drawer retains usable height. */
  :host .map-library-controls {
    min-width: 0; max-width: 100%; gap: 5px; flex-wrap: nowrap; justify-content: flex-end;
  }
  :host .map-library-controls .map-icon-button { flex: none; }
  :host .map-library-controls .activity-launcher { min-width: 0; gap: 4px; padding-inline: 8px; }
  :host .activity-launcher svg, :host .activity-launcher::before { flex: none; }
  :host .activity-launcher-label { min-width: 0; }
  :host .activity-launcher-label :is(strong, small) {
    min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
}
/* Map packages: storage summary, status and responsive country inventory. */
:host .map-packages-dialog {
  box-sizing: border-box; inline-size: min(64rem, calc(100% - 24px));
  max-block-size: calc(100dvh - 24px); padding: 0; overflow: auto;
  border: 1px solid var(--ta-border); border-radius: 16px;
  background: var(--ta-page); color: var(--ta-text); box-shadow: var(--ta-shadow);
}
:host .map-packages-dialog::backdrop { background: rgb(0 0 0 / 60%); }
:host .map-packages-header {
  position: sticky; inset-block-start: 0; z-index: 1;
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 8px 16px; padding: 12px clamp(12px, 2vw, 24px);
  background: var(--ta-surface); border-block-end: 1px solid var(--ta-divider);
}
:host .map-packages-header h2 { margin: 0; min-width: 0; font-size: 1.25rem; overflow-wrap: anywhere; }
:host .map-packages-header-actions { display: flex; flex-wrap: wrap; gap: 8px; }
:host .map-packages-inventory {
  display: grid; gap: 12px; padding: clamp(12px, 2vw, 24px);
  min-width: 0; overflow-wrap: anywhere;
}
:host .map-packages-inventory p { margin: 0; }
:host .map-package-summary {
  display: flex; flex-wrap: wrap; gap: 8px 20px; justify-content: space-between;
  padding: 14px; border: 1px solid var(--ta-border); border-radius: 12px;
  background: var(--ta-surface); font-weight: 600; font-variant-numeric: tabular-nums;
}
:host .map-package-guidance { display: grid; gap: 8px; color: var(--ta-muted); }
:host .map-package-country { margin: 8px 0 0; font-size: 1.1rem; }
:host .map-package-list {
  list-style: none; padding: 0; margin: 0; display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr)); gap: 12px;
}
:host .map-package-row {
  display: flex; flex-direction: column; gap: 6px; min-width: 0;
  padding: 14px; border: 1px solid var(--ta-border); border-radius: 12px;
  background: var(--ta-surface);
}
:host .map-package-title {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px 12px;
}
:host .map-package-state {
  border-radius: 8px; padding: 4px 8px; font-size: .85rem;
  font-weight: 600; background: var(--ta-page); color: var(--ta-muted);
}
:host .map-package-state[data-state="installed"] { color: var(--ta-primary); background: var(--ta-tint); }
:host .map-package-state:is([data-state="invalid"], [data-state="incompatible"]) { color: var(--ta-danger); }
:host .map-package-row p { color: var(--ta-muted); font-size: .9rem; }
:host .map-package-row .map-package-description { color: var(--ta-text); }
:host .map-package-staged {
  display: grid; gap: 6px; padding: 10px; margin-block-start: 4px;
  border: 1px solid var(--ta-border); border-radius: 8px; background: var(--ta-page);
}
:host .map-package-actions {
  display: flex; flex-wrap: wrap; gap: 8px; padding-block-start: 10px;
  margin-block-start: auto; border-block-start: 1px solid var(--ta-divider);
}
:host .map-package-actions:empty { display: none; }
:host .map-packages-dialog button {
  min-height: 44px; max-width: 100%; padding: 8px 12px; border-radius: 8px;
  border: 1px solid var(--ta-field-border); background: var(--ta-surface);
  color: var(--ta-text); white-space: normal; overflow-wrap: anywhere;
}
:host .map-packages-dialog button:focus-visible { outline: 2px solid var(--ta-primary); outline-offset: 2px; }
:host .map-package-actions button:is([data-action="install"], [data-action="update"], [data-action="download"]) {
  background: var(--ta-primary); color: var(--ta-on-primary); border-color: var(--ta-primary);
}
:host .map-package-actions button:is([data-action="remove"], [data-action^="discard_"], [data-action="quarantine"]) {
  color: var(--ta-danger);
}
:host .map-package-operation {
  display: grid; gap: 8px; padding: 14px; border: 1px solid var(--ta-border);
  border-radius: 12px; background: var(--ta-surface);
}
:host .map-package-operation > [role="status"] { font-weight: 600; }
:host .map-package-operation[data-state="failed"] > [role="status"] { color: var(--ta-danger); }
:host .map-package-operation progress { width: 100%; accent-color: var(--ta-primary); }
:host .map-package-operation button { justify-self: start; }

/* Pairing guidance is prominent when package operations are unavailable. */
:host .map-packages-dialog .map-management-setup {
  padding: 14px; border: 1px solid var(--ta-primary);
  border-radius: 12px; background: var(--ta-page); color: var(--ta-text);
}
:host .map-packages-dialog .map-management-setup summary {
  cursor: pointer; color: var(--ta-primary); font-weight: 700;
  min-height: 44px; align-content: center;
}
:host .map-packages-dialog .map-management-setup summary:focus-visible {
  outline: 2px solid var(--ta-primary); outline-offset: 3px;
}
:host .map-packages-dialog .map-management-steps { padding-inline-start: 24px; }
:host .map-packages-dialog .map-management-steps li + li { margin-block-start: 12px; }
:host .map-packages-dialog .map-management-steps pre {
  padding: 10px; white-space: pre-wrap; overflow-wrap: anywhere;
  border: 1px solid var(--ta-border); border-radius: 8px; background: var(--ta-surface);
  font-size: 12px; user-select: text;
}
:host .map-packages-dialog .map-management-private { color: var(--ta-muted); }
:host .map-packages-dialog .map-management-enabled { color: var(--ta-primary); font-weight: 600; }
/* The planner legend uses the same modal surface as application information. */
:host .map-legend-dialog {
  box-sizing: border-box; inline-size: min(520px, calc(100% - 24px));
  max-block-size: calc(100dvh - 24px); padding: 0; overflow: auto;
  border: 1px solid var(--ta-border); border-radius: 16px;
  background: var(--ta-surface); color: var(--ta-text); box-shadow: var(--ta-shadow);
}
:host .map-legend-dialog::backdrop { background: rgb(0 0 0 / 60%); }
:host .map-legend-header {
  position: sticky; inset-block-start: 0; z-index: 1;
  display: flex; justify-content: space-between; align-items: center; gap: 12px;
  padding: 12px 16px; border-bottom: 1px solid var(--ta-border);
  background: var(--ta-surface);
}
:host .map-legend-header h2 { margin: 0; font-size: 1.25rem; }
:host .map-legend-close { min-height: 44px; flex: none; }
:host .map-legend-content { padding: 12px 16px 16px; }
:host .map-legend-list { display: grid; gap: 2px; margin: 0; padding: 0; list-style: none; }
:host .map-legend-list li {
  display: grid; grid-template-columns: 84px minmax(0, 1fr);
  align-items: center; gap: 12px; min-height: 32px; overflow-wrap: anywhere;
}
:host .map-legend-list svg { width: 84px; height: 26px; border-radius: 5px; }
:host .map-legend-note { color: var(--ta-muted); font-size: .85rem; margin: 12px 0 0; }
:host .map-legend-content h3 { margin: 14px 0 6px; font-size: .95rem; }
:host .map-about-dialog::backdrop { background: rgb(0 0 0 / 60%); }
:host .map-about-header { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
:host .map-about-header h2 { margin: 0; font-size: 1.25rem; }
:host .map-about-content h3 { margin: 20px 0 8px; }
:host .map-about-content ul { padding-inline-start: 20px; }
:host .map-about-content li { margin-block: 8px; overflow-wrap: anywhere; }
:host .map-about-content a { color: var(--ta-primary); }
:host .map-about-content p { color: var(--ta-muted); }


:host .map-update-count[hidden] { display: none; }
:host :is([data-map="settings"], .map-packages-open, summary:has(.map-update-count)) {
  position: relative; overflow: visible;
}
`;
