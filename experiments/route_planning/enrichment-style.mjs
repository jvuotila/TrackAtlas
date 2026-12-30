import { mapStyle, surfaceGroups, pavedRoadColor } from "./style.mjs";

export const matchLegend = [
  { value: "matched", label: "Matched", light: "#15803d", dark: "#57d38c" },
  { value: "partial", label: "Partial", light: "#d97706", dark: "#ffbd59" },
  { value: "ambiguous", label: "Ambiguous", light: "#a736a5", dark: "#e9a1f2" },
  { value: "missing", label: "No match / no source", light: "#929292", dark: "#8e97a2" },
];
export const conditionLegend = [
  { value: 4, label: "Good / very good", light: "#168344", dark: "#54df86" },
  { value: 3, label: "Satisfactory", light: "#c5a000", dark: "#f6d54a" },
  { value: 2, label: "Poor", light: "#d66a13", dark: "#ffab60" },
  { value: 1, label: "Very poor", light: "#c62f3a", dark: "#ff707c" },
];
export const conflictColor = { light: "#c51c3a", dark: "#ff7699" };
export const sourceColor = { light: "#067baf", dark: "#6cd6ff" };
export const pilotBounds = [[24.40, 60.68], [24.91, 60.87]];
const visibility = visible => visible ? "visible" : "none";

// Only accepted additions/conflicts alter the base surface styling. QA modes
// are diagnostic overlays, never inputs to Valhalla or access permissions.
export function enrichmentStyle(archiveUrl, dark, gates, contextLayers, options) {
  const style = mapStyle(archiveUrl, dark, gates, contextLayers);
  const theme = dark ? "dark" : "light";
  style.sources.qa = { type: "geojson", data: "/qa.geojson", maxzoom: 18,
    attribution: "Väylävirasto / Digiroad – unvalidated local pilot" };
  style.sources.digiroad = { type: "geojson", data: "/digiroad-surface.geojson", maxzoom: 18 };
  const [[west, south], [east, north]] = pilotBounds;
  style.sources["qa-boundary"] = { type: "geojson", data: {
    type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [
      [west, south], [east, south], [east, north], [west, north], [west, south],
    ] },
  } };
  const line = (id, source, visible, color, filter, extra = {}) => ({
    id, type: "line", source, ...(filter ? { filter } : {}),
    layout: { visibility: visibility(visible), "line-cap": "round", "line-join": "round" },
    paint: { "line-color": color,
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 2, 14, 4, 17, 7], ...extra },
  });
  const additions = ["match", ["get", "candidate_surface"],
    "paved", pavedRoadColor(dark), "unpaved", surfaceGroups[1][theme], surfaceGroups[2][theme]];
  const matching = ["match", ["get", "surface_status"],
    ...matchLegend.slice(0, -1).flatMap(item => [item.value, item[theme]]), matchLegend.at(-1)[theme]];
  const condition = ["match", ["get", "condition_kunto_lk_nro"], 5, conditionLegend[0][theme],
    ...conditionLegend.flatMap(item => [item.value, item[theme]]), "#808080"];
  const added = ["==", ["get", "surface_change"], "added"];
  const track = ["==", ["get", "highway"], "track"];
  const betterTrack = ["in", ["get", "tracktype"], ["literal", ["grade1", "grade2"]]];
  const roadWidth = style.layers.find(layer => layer.id === "roads").paint["line-width"];
  const overlays = [
    line("qa-boundary", "qa-boundary", true, dark ? "#a6b0bd" : "#64748b", null,
      { "line-width": 1.5, "line-dasharray": [4, 3] }),
    line("qa-additions", "qa", options.mode === "enriched", additions,
      ["all", added, ["!", track]], { "line-width": roadWidth }),
    line("qa-additions-better-tracks", "qa", options.mode === "enriched", additions,
      ["all", added, track, betterTrack], { "line-width": roadWidth, "line-dasharray": [5, 2] }),
    line("qa-additions-other-tracks", "qa", options.mode === "enriched", additions,
      ["all", added, track, ["!", betterTrack]], { "line-width": roadWidth, "line-dasharray": [2, 2] }),
    line("qa-conflicts", "qa", options.mode === "enriched", conflictColor[theme],
      ["==", ["get", "surface_change"], "conflict"], { "line-dasharray": [2, 1] }),
    line("qa-matches", "qa", options.mode === "matching", matching, null),
    line("qa-condition", "qa", options.condition, condition,
      ["all", ["==", ["get", "condition_status"], "matched"],
        ["in", ["get", "condition_kunto_lk_nro"], ["literal", [1, 2, 3, 4, 5]]]],
      { "line-width": ["interpolate", ["linear"], ["zoom"], 4, 3.5, 10, 5, 14, 8, 17, 12] }),
    line("qa-source", "digiroad", options.raw, sourceColor[theme], null,
      { "line-dasharray": [2, 2], "line-width": 2.5 }),
    line("qa-hit", "qa", true, "#000000", null, { "line-opacity": 0, "line-width": 12 }),
  ];
  // Keep place/road names and gates above diagnostic geometry.
  const index = style.layers.findIndex(layer => layer.type === "symbol" || layer.id === "barrier-clusters");
  style.layers.splice(index, 0, ...overlays);
  return style;
}
