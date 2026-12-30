// Local candidate data only; never alters routing or access decisions.
import { pavedRoadColor, surfaceGroups } from "./style.mjs";

export const conditionLegend = [
  { value: 4, label: "Good / very good", light: "#168344", dark: "#54df86" },
  { value: 3, label: "Satisfactory", light: "#c5a000", dark: "#f6d54a" },
  { value: 2, label: "Poor", light: "#d66a13", dark: "#ffab60" },
  { value: 1, label: "Very poor", light: "#c62f3a", dark: "#ff707c" },
];
export const conflictColor = { light: "#c51c3a", dark: "#ff7699" };

const surfaceLayers = ["digiroad-paved-casing", "digiroad-additions", "digiroad-conflicts"];
const conditionLayer = "digiroad-condition";
const overviewLayer = "digiroad-condition-overview";
const coverageLayer = "digiroad-coverage";

// Raw source classifications, not the reconciled OSM candidate. Codes 4
// (mixed) and any other/absent code on a matched observation are uncertain.
export const coverageLegend = [
  { codes: [1, 2, 99], label: "Coverage: paved", light: "#006f77", dark: "#55e0dc" },
  { codes: [3], label: "Coverage: unpaved", light: "#6841c6", dark: "#c5a5ff" },
  { label: "Coverage: unclear surface", light: "#a86e00", dark: "#ffd27a" },
];
const coverageFilter = ["in", ",surface,",
  ["concat", ",", ["coalesce", ["get", "matched_sources"], ""], ","]];
const visibility = enabled => enabled ? "visible" : "none";

export function addDigiroadStyle(style, archiveUrl, dark, options, overview = false) {
  if (!archiveUrl) return style;
  const theme = dark ? "dark" : "light";
  style.sources.digiroad = {
    type: "vector",
    url: "pmtiles://" + archiveUrl,
    attribution: "© Digiroad/Fintraffic (CC BY 4.0); Väylävirasto · candidate road data",
  };
  const baseRoad = style.layers.find(layer => layer.id === "roads");
  const baseCasing = style.layers.find(layer => layer.id === "paved-minor-casing");
  const ordinary = ["!=", ["get", "highway"], "track"];
  const added = ["==", ["get", "surface_change"], "added"];
  const paved = ["==", ["get", "candidate_surface"], "paved"];
  const line = (id, enabled, filter, paint) => ({
    id, type: "line", source: "digiroad", "source-layer": "digiroad", minzoom: 10,
    ...(filter ? { filter } : {}),
    layout: { visibility: visibility(enabled), "line-cap": "round", "line-join": "round" },
    paint,
  });
  const overlays = [
    line(surfaceLayers[0], options.surface, ["all", added, ordinary, paved,
      ["!", ["in", ["get", "highway"], ["literal", ["motorway", "motorway_link",
        "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link"]]]]],
      baseCasing.paint),
    line(surfaceLayers[1], options.surface, ["all", added, ordinary], {
      "line-color": ["match", ["get", "candidate_surface"], "paved", pavedRoadColor(dark),
        "unpaved", surfaceGroups[1][theme], surfaceGroups[2][theme]],
      "line-width": baseRoad.paint["line-width"],
    }),
    line(coverageLayer, options.coverage, coverageFilter, {
      "line-color": ["match", ["get", "surface_code"],
        ...coverageLegend.slice(0, -1).flatMap(item => [item.codes, item[theme]]),
        coverageLegend.at(-1)[theme]],
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 4, 14, 6, 17, 9],
      "line-opacity": 0.95,
    }),
    line(surfaceLayers[2], options.surface, ["==", ["get", "surface_change"], "conflict"], {
      "line-color": conflictColor[theme], "line-width": baseRoad.paint["line-width"],
      "line-dasharray": [1.5, 1.5],
    }),
    line(conditionLayer, options.condition,
      ["in", ["get", "condition"], ["literal", [1, 2, 3, 4, 5]]], {
        "line-color": ["match", ["get", "condition"], 5, conditionLegend[0][theme],
          ...conditionLegend.flatMap(item => [item.value, item[theme]]), "#808080"],
        "line-width": ["interpolate", ["linear"], ["zoom"], 10, 5, 14, 8, 17, 12],
      }),
  ];
  if (overview) {
    style.sources["condition-overview"] = {
      type: "vector", tiles: ["trackatlas-condition://tile/{z}/{x}/{y}"],
      minzoom: 8, maxzoom: 9,
    };
    overlays.push({
      ...overlays.find(layer => layer.id === conditionLayer),
      id: overviewLayer, source: "condition-overview", "source-layer": "condition",
      minzoom: 8, maxzoom: 10,
      paint: {
        ...overlays.find(layer => layer.id === conditionLayer).paint,
        "line-width": ["interpolate", ["linear"], ["zoom"], 8, 2.5, 10, 5],
      },
    });
  }
  // Ordinary-road additions leave track grades alone. Keep labels and gates on top.
  const index = style.layers.findIndex(layer => layer.id === "road-names" ||
    layer.id === "place-names" || layer.id === "barrier-clusters" || layer.id === "barriers");
  style.layers.splice(index, 0, ...overlays);
  return style;
}

export function setDigiroadVisibility(map, options) {
  for (const [ids, enabled] of [[surfaceLayers, options.surface], [[conditionLayer, overviewLayer], options.condition], [[coverageLayer], options.coverage]]) {
    for (const id of ids) {
      if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visibility(enabled));
    }
  }
}
