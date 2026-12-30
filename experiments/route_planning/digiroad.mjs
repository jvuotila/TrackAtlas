// National public candidate overlay; no changes to base tiles or routing.
import { pavedRoadColor, surfaceGroups } from "./style.mjs";
import { conditionLegend, conflictColor } from "./enrichment-style.mjs";

const surfaceLayers = ["digiroad-paved-casing", "digiroad-additions", "digiroad-conflicts"];
const conditionLayer = "digiroad-condition";
const conditionOverviewLayer = "digiroad-condition-overview";
const conditionLayers = [conditionLayer, conditionOverviewLayer];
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
const detailsLayer = "digiroad-details";
const visibility = enabled => enabled ? "visible" : "none";
const controls = () => ({
  surface: document.querySelector("#digiroad-surface").checked,
  condition: document.querySelector("#road-condition").checked,
  coverage: document.querySelector("#digiroad-coverage").checked,
});
const archiveURL = origin => "pmtiles://" + new URL("/digiroad.pmtiles", origin).href;

export async function loadDigiroad() {
  const response = await fetch("/digiroad.json");
  if (!response.ok) throw new Error("Could not read local Digiroad manifest");
  const data = await response.json();
  if (!data) return null;
  if (data.schema !== 1 || data.format !== "pmtiles" || data.region !== "Finland" ||
      data.status !== "public-candidate-not-for-production") {
    throw new Error("Unsupported Digiroad manifest");
  }
  for (const id of ["digiroad-control", "coverage-control", "condition-control", "digiroad-note"]) {
    document.querySelector("#" + id).hidden = false;
  }
  const date = data.sources.surface.first_retrieved.slice(0, 10);
  document.querySelector("#digiroad-note").textContent =
    `Digiroad / Väylävirasto: nationwide candidate, retrieved ${date}. Matched data only; not live conditions or access information.`;
  return data;
}

export function addDigiroadStyle(style, data, dark, options) {
  if (!data) return style;
  const theme = dark ? "dark" : "light";
  style.sources.digiroad = {
    type: "vector",
    url: archiveURL(style.sources.osm.url.slice("pmtiles://".length)),
    attribution: "© Digiroad/Fintraffic (CC BY 4.0); Väylävirasto · candidate road data",
  };
  style.sources["condition-overview"] = {
    type: "vector", tiles: [new URL("/condition-overview/{z}/{x}/{y}.mvt",
      style.sources.osm.url.slice("pmtiles://".length)).href.replaceAll("%7B", "{").replaceAll("%7D", "}")],
    minzoom: 8, maxzoom: 9,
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
    line(detailsLayer, options.surface || options.condition, null, {
      "line-color": "#000000", "line-opacity": 0, "line-width": 8,
    }),
  ];
  const condition = overlays.find(layer => layer.id === conditionLayer);
  overlays.splice(overlays.indexOf(condition), 0, {
    ...condition, id: conditionOverviewLayer, source: "condition-overview",
    "source-layer": "condition", minzoom: 8, maxzoom: 10,
    layout: { ...condition.layout, "line-sort-key": ["-", ["get", "condition"]] },
    paint: { ...condition.paint, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 3, 10, 5] },
  });
  // Ordinary-road additions leave track grades alone. Keep labels and gates on top.
  const index = style.layers.findIndex(layer => layer.id === "road-names" ||
    layer.id === "place-names" || layer.id === "barrier-clusters" || layer.id === "barriers");
  style.layers.splice(index, 0, ...overlays);
  return style;
}

export function digiroadOptions() { return controls(); }

export function bindDigiroadControls(map, data) {
  if (!data) return;
  const update = () => {
    const { surface, condition, coverage } = controls();
    for (const [ids, enabled] of [[surfaceLayers, surface], [conditionLayers, condition],
      [[coverageLayer], coverage], [[detailsLayer], surface || condition]]) {
      for (const id of ids) {
        if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visibility(enabled));
      }
    }
    updateDigiroadLegend(document.querySelector("#dark").checked);
  };
  for (const id of ["digiroad-surface", "road-condition", "digiroad-coverage"]) {
    document.querySelector("#" + id).addEventListener("change", update);
  }
  // Also sync after a theme change or early checkbox interaction during style loading.
  map.on("styledata", () => {
    const { surface, condition, coverage } = controls();
    for (const [ids, enabled] of [[surfaceLayers, surface], [conditionLayers, condition],
      [[coverageLayer], coverage], [[detailsLayer], surface || condition]]) {
      for (const id of ids) {
        if (map.getLayer(id) && map.getLayoutProperty(id, "visibility") !== visibility(enabled)) {
          map.setLayoutProperty(id, "visibility", visibility(enabled));
        }
      }
    }
  });
}

export function updateDigiroadLegend(dark) {
  const { surface, condition, coverage } = controls();
  const theme = dark ? "dark" : "light";
  const legend = document.querySelector("#digiroad-legend");
  if (document.querySelector("#digiroad-control").hidden) return;
  legend.hidden = !surface && !condition && !coverage;
  const list = legend.querySelector("ul");
  list.replaceChildren();
  const append = (color, label, pattern = "") => {
    const row = document.createElement("li");
    const swatch = document.createElement("span");
    swatch.className = "sample " + pattern;
    swatch.style.color = color;
    row.append(swatch, label);
    list.append(row);
  };
  if (coverage) for (const item of coverageLegend) append(item[theme], item.label);
  if (surface) append(conflictColor[theme], "Surface conflict", "short-dash");
  if (condition) for (const item of conditionLegend) append(item[theme], item.label);
  list.style.backgroundColor = dark ? "#1c252c" : "";
  list.style.color = dark ? "#fff" : "";
}

export function reportDigiroad(map, data, status) {
  if (!data) return;
  const { surface, condition, coverage } = controls();
  const count = ids => map.queryRenderedFeatures({ layers: ids }).length;
  status.dataset.digiroad = String(surface);
  status.dataset.condition = String(condition);
  status.dataset.coverage = String(coverage);
  status.dataset.coverageFeatures = String(coverage ? count([coverageLayer]) : 0);
  status.dataset.digiroadFeatures = String(surface || condition ? count([detailsLayer]) :
    coverage ? count([coverageLayer]) : 0);
  status.dataset.addedFeatures = String(surface ? count([surfaceLayers[1]]) : 0);
  status.dataset.conflictFeatures = String(surface ? count([surfaceLayers[2]]) : 0);
  status.dataset.conditionFeatures = String(condition ? count(conditionLayers) : 0);
}

export function digiroadDetailLayer(map, data) {
  if (!data) return null;
  const { surface, condition, coverage } = controls();
  const layer = condition && map.getZoom() < 10 ? conditionOverviewLayer :
    surface || condition ? detailsLayer : coverage ? coverageLayer : null;
  return layer && map.getLayer(layer) ? layer : null;
}

export function isDigiroadArchiveRequest(url, origin, data) {
  if (!data) return false;
  const archive = archiveURL(origin);
  return url === archive || url.startsWith(archive + "/");
}
