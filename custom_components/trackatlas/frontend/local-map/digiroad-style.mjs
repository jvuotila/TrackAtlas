// Local candidate data only; never alters routing or access decisions.
import { roadColor, roadStrokeWidth } from "./style.mjs";

export const conditionLegend = [
  { value: 4, label: "Good / very good", light: "#168344", dark: "#54df86" },
  { value: 3, label: "Satisfactory", light: "#c5a000", dark: "#f6d54a" },
  { value: 2, label: "Poor", light: "#d66a13", dark: "#ffab60" },
  { value: 1, label: "Very poor", light: "#c62f3a", dark: "#ff707c" },
];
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

export function addDigiroadStyle(style, archiveUrl, dark, options, overview = false, reconciled = false, estimates = null) {
  if (!archiveUrl) return style;
  const theme = dark ? "dark" : "light";
  style.sources.digiroad = {
    type: "vector",
    url: "pmtiles://" + archiveUrl,
    attribution: "© Digiroad/Fintraffic (CC BY 4.0); Väylävirasto · candidate road data",
  };
  const baseRoad = style.layers.find(layer => layer.id === "roads");
  // Legacy matched fragments are useful as observations, but independent
  // width and surface strokes produce gaps and repeated jagged transitions.
  // Leave the base geometry intact; only explicit diagnostic/condition
  // layers draw on top until the source can be reconciled along whole roads.
  const line = (id, enabled, filter, paint) => ({
    id, type: "line", source: "digiroad", "source-layer": "digiroad", minzoom: 10,
    ...(filter ? { filter } : {}),
    layout: { visibility: visibility(enabled), "line-cap": "round", "line-join": "round" },
    paint,
  });
  const overlays = [
    // Keep details available even with condition and diagnostics off.
    line("digiroad-details", true, null, {
      "line-color": "#000000", "line-opacity": 0,
      "line-width": baseRoad.paint["line-width"],
    }),
    line(coverageLayer, options.coverage, coverageFilter, {
      "line-color": ["match", ["get", "surface_code"],
        ...coverageLegend.slice(0, -1).flatMap(item => [item.codes, item[theme]]),
        coverageLegend.at(-1)[theme]],
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 4, 14, 6, 17, 9],
      "line-opacity": 0.95,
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
  if (reconciled) {
    const surface = ["get", "candidate_surface"];
    const whole = (id, filter, paint) => ({
      id, type: "line", source: "digiroad", "source-layer": "reconciled", minzoom: 10,
      ...(filter ? {filter} : {}),
      layout: {"line-cap": "round", "line-join": "round"}, paint,
    });
    overlays.unshift(
      whole("reconciled-road-casing", ["any", ["==", surface, "paved"],
        ["all", ["==", surface, "unpaved"], ["==", ["get", "width_class"], 3]]], {
        "line-color": roadColor(dark, surface, true),
        "line-width": roadStrokeWidth(surface, {measured: true, correction: true, extra: 2}),
      }),
      whole("reconciled-roads", null, {
        "line-color": roadColor(dark, surface),
        "line-width": roadStrokeWidth(surface, {measured: true, correction: true}),
      }),
    );
  }
  if (estimates) {
    style.sources["condition-estimate"] = {
      type: "geojson", data: estimates,
      attribution: "© Väylävirasto; estimated condition, not a measurement",
    };
    overlays.push({
      id: "digiroad-condition-estimate", type: "line", source: "condition-estimate",
      minzoom: overview ? 8 : 10,
      layout: {visibility: visibility(options.condition), "line-cap": "round", "line-join": "round"},
      paint: {
        "line-color": conditionLegend[0][theme],
        "line-width": ["interpolate", ["linear"], ["zoom"], 8, 2.5, 10, 5, 14, 8, 17, 12],
      },
    });
  }
  // Diagnostics and conditions stay above roads, but below labels and gates.
  const index = style.layers.findIndex(layer => layer.id === "road-names" ||
    layer.id === "place-names" || layer.id === "barrier-clusters" || layer.id === "barriers");
  style.layers.splice(index, 0, ...overlays);
  return style;
}

export function setDigiroadVisibility(map, options) {
  for (const [ids, enabled] of [[[conditionLayer, overviewLayer, "digiroad-condition-estimate"], options.condition], [[coverageLayer], options.coverage]]) {
    for (const id of ids) {
      if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visibility(enabled));
    }
  }
}
