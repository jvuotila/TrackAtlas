import { barrierLayers } from "./barriers.mjs";

// Keep recorded surface and visual fallback distinct.
const gravelColor = "#155DFC";
export const surfaceGroups = [
  { label: "Paved", values: ["paved", "asphalt", "concrete", "concrete:lanes",
    "concrete:plates", "paving_stones", "sett", "cobblestone"], light: "#fffdfa", dark: "#d8d6cb" },
  { label: "Gravel / unpaved", values: ["gravel", "fine_gravel", "unpaved", "compacted", "dirt", "earth",
    "ground", "sand", "grass", "mud", "pebblestone"], light: gravelColor, dark: gravelColor },
  { label: "Unknown / other surface (displayed as unpaved)", values: [], light: gravelColor, dark: gravelColor },
];

export const pathTypes = ["path", "footway", "cycleway", "bridleway", "steps"];

const motorway = { label: "Paved motorway", light: "#FE7F01", dark: "#FE7F01" };
const mainRoad = { label: "Paved main road", light: "#F4D03F", dark: "#F4D03F" };
const motorwayTypes = ["motorway", "motorway_link"];
const mainRoadTypes = ["trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link"];
const numberedRoadTypes = [...mainRoadTypes, "tertiary", "tertiary_link"];
const wideRoadTypes = [...motorwayTypes, "trunk", "trunk_link", "primary", "primary_link"];
const middleRoadTypes = ["secondary", "secondary_link"];
const gravelMiddleRoadTypes = [...middleRoadTypes, "tertiary", "tertiary_link"];
export const trackLegend = [
  { value: "grade1", label: "Track grade 1", light: "#14849a", dark: "#67d2e0", pattern: "long-dash" },
  { value: "grade2", label: "Track grade 2", light: "#247b52", dark: "#74d7a0", pattern: "long-dash" },
  { value: "grade3", label: "Track grade 3", light: "#9b812a", dark: "#e9c85d", pattern: "short-dash" },
  { value: "grade4", label: "Track grade 4", light: "#a95d26", dark: "#f4a365", pattern: "short-dash" },
  { value: "grade5", label: "Track grade 5", light: "#b7444a", dark: "#ff8f99", pattern: "short-dash" },
  { label: "Track – ungraded", light: "#858c89", dark: "#a7adb3", pattern: "short-dash" },
];
export const pathLegend = { label: "Path", light: "#626e63", dark: "#aebbb0", pattern: "dots" };
export const roadLegend = [
  motorway, mainRoad, { ...surfaceGroups[0], label: "Paved local road", pattern: "paved-minor" },
  ...surfaceGroups.slice(1), ...trackLegend, pathLegend,
];

const pavedWidths = { middleRatio: 1.5, wideRatio: 2 };
const gravelWidths = { middleRatio: 1.7, wideRatio: 2.4 };
const trackDashes = { long: [5, 2], short: [2, 2], path: [0.5, 2] };

function darker(color) {
  return "#" + color.slice(1).match(/.{2}/g).map(channel =>
    Math.round(parseInt(channel, 16) * 0.7).toString(16).padStart(2, "0")).join("").toUpperCase();
}

// Representative strokes, not a physical or zoom-specific scale. Share the
// map's palette, casing, ratios and dash lengths rather than duplicating them.
export function plannerLegendEntries(dark) {
  const theme = dark ? "dark" : "light";
  const sample = (key, entry, width, casing = false, dash = null) => ({
    key, color: entry[theme], width, casing: casing ? darker(entry[theme]) : null, dash,
  });
  return [
    sample("legendMotorway", motorway, 8, true),
    sample("legendPavedWide", mainRoad, 4 * pavedWidths.wideRatio, true),
    sample("legendPavedMiddle", mainRoad, 4 * pavedWidths.middleRatio, true),
    sample("legendPavedNarrow", mainRoad, 4, true),
    sample("legendGravelWide", surfaceGroups[1], 3 * gravelWidths.wideRatio, true),
    sample("legendGravelMiddle", surfaceGroups[1], 3 * gravelWidths.middleRatio),
    sample("legendGravelNarrow", surfaceGroups[1], 3),
    sample("legendLocal", surfaceGroups[0], 3, true),
    sample("legendUnknown", surfaceGroups[2], 3),
    ...trackLegend.map((entry, index) => sample(
      entry.value ? "legendTrack" + (index + 1) : "legendTrackUnknown", entry, 2.5,
      false, entry.pattern === "long-dash" ? trackDashes.long : trackDashes.short,
    )),
    sample("legendPath", pathLegend, 2, false, trackDashes.path),
  ];
}

export function pavedRoadColor(dark, casing = false) {
  const palette = dark ? "dark" : "light";
  const color = group => casing ? darker(group[palette]) : group[palette];
  return ["match", ["get", "highway"],
    motorwayTypes, color(motorway), numberedRoadTypes, color(mainRoad), color(surfaceGroups[0])];
}

export const osmRoadSurface = ["match", ["get", "surface"],
  surfaceGroups[0].values, "paved", surfaceGroups[1].values, "unpaved", "unknown"];

// A missing surface tag on a numbered road or residential street should
// not introduce a gravel-coloured gap. Explicit surface tags still win.
// This fallback is only for drawing, not routing or the reported surface.
const displayRoadSurface = ["case",
  ["all", ["==", ["coalesce", ["get", "surface"], ""], ""],
    ["in", ["get", "highway"], ["literal", [...motorwayTypes, ...numberedRoadTypes,
      "residential", "living_street"]]]], "paved", osmRoadSurface];

export function roadColor(dark, surface, casing = false) {
  const palette = dark ? "dark" : "light";
  return ["match", surface, "paved", pavedRoadColor(dark, casing),
    "unpaved", casing ? darker(surfaceGroups[1][palette]) : surfaceGroups[1][palette], surfaceGroups[2][palette]];
}

// Schema 1 Digiroad observations describe short, independently matched
// fragments. Use a stable class-based stroke until a complete-road
// reconciliation can supply consistent surface and width information.
export function roadStrokeWidth(surface, { extra = 0, measured = false, correction = false } = {}) {
  const highway = ["get", "highway"];
  const widthAt = (reference, secondary, other) => {
    const ordinary = ["match", highway, wideRoadTypes, reference,
      middleRoadTypes, secondary, other];
    const paved = ["match", highway, wideRoadTypes, reference * pavedWidths.wideRatio,
      middleRoadTypes, reference * pavedWidths.middleRatio,
      ["tertiary", "tertiary_link"], reference, other];
    const gravel = ["match", highway,
      wideRoadTypes, ["*", ordinary, gravelWidths.wideRatio],
      gravelMiddleRoadTypes, ["*", ordinary, gravelWidths.middleRatio], ordinary];
    const motorway = ["in", highway, ["literal", motorwayTypes]];
    const numbered = ["in", highway, ["literal", numberedRoadTypes]];
    let stroke = ["match", surface, "paved", paved, "unpaved", gravel, ordinary];
    if (measured) {
      const ratio = (middle, wide) => ["match", ["get", "width_class"], 3, wide, 2, middle, 1];
      const measuredPaved = ["case", motorway, reference * 2, numbered,
        ["*", reference, ratio(pavedWidths.middleRatio, pavedWidths.wideRatio)], other];
      const measuredGravel = ["*", ordinary, ratio(gravelWidths.middleRatio, gravelWidths.wideRatio)];
      // Sparse measured coverage must not narrow the accepted class-based map.
      stroke = ["max", stroke,
        ["match", surface, "paved", measuredPaved, "unpaved", measuredGravel, ordinary]];
      if (correction) {
        // Blue must cover a previous visual paved casing, including local roads.
        const oldPaved = paved;
        stroke = ["case", ["all", ["==", surface, "unpaved"], ["==", ["get", "osm_surface_group"], "unknown"]],
          ["max", stroke, ["+", oldPaved, 2]], stroke];
      }
    }
    return extra ? ["+", stroke, extra] : stroke;
  };
  const stops = [[4, 2, 1.3, 0.8], [8, 2.8, 1.8, 1.2],
    [13, 4.5, 3.4, 2.5], [17, 7, 5.8, 5]];
  return ["interpolate", ["linear"], ["zoom"],
    ...stops.flatMap(([zoom, reference, secondary, other]) =>
      [zoom, widthAt(reference, secondary, other)])];
}

function trackColor(dark) {
  const palette = dark ? "dark" : "light";
  return ["match", ["get", "tracktype"],
    ...trackLegend.slice(0, -1).flatMap(grade => [grade.value, grade[palette]]),
    trackLegend.at(-1)[palette]];
}

export function mapStyle(archiveUrl, dark = false, gates = true, contextLayers = []) {
  // Road hierarchy and track grade affect presentation, never source tags.
  const majorRoads = ["motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link"];
  const roadWidth = (major, secondary, other) => ["match", ["get", "highway"],
    majorRoads, major, ["secondary", "secondary_link"], secondary, other];
  const labelPaint = {
    "text-color": dark ? "#e5e9ef" : "#28363d",
    "text-halo-color": dark ? "#202b32" : "#f2f3f2",
    "text-halo-width": 1.4,
  };
  const roadLayer = (id, filter, dash, color = roadColor(dark, displayRoadSurface), extraWidth = 0) => ({
    id, type: "line", source: "osm", "source-layer": "roads", filter,
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": color,
      "line-width": ["interpolate", ["linear"], ["zoom"],
        4, roadWidth(2 + extraWidth, 1.3 + extraWidth, 0.8 + extraWidth),
        8, roadWidth(2.8 + extraWidth, 1.8 + extraWidth, 1.2 + extraWidth),
        13, roadWidth(4.5 + extraWidth, 3.4 + extraWidth, 2.5 + extraWidth),
        17, roadWidth(7 + extraWidth, 5.8 + extraWidth, 5 + extraWidth)],
      ...(dash ? { "line-dasharray": dash } : {}),
    },
  });
  const isTrack = ["==", ["get", "highway"], "track"];
  const isPath = ["in", ["get", "highway"], ["literal", pathTypes]];
  const betterTrack = ["in", ["get", "tracktype"], ["literal", ["grade1", "grade2"]]];
  const overview = contextLayers.includes("barriers");
  return {
    version: 8,
    sources: {
      ...(overview ? { "barrier-overview": { type: "geojson", data: "/barriers-overview.geojson",
        cluster: true, clusterRadius: 35, clusterMaxZoom: 11, maxzoom: 12 } } : {}),
      osm: {
        type: "vector",
        url: "pmtiles://" + archiveUrl,
        attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
      },
    },
    layers: [
      { id: "background", type: "background", paint: {
        "background-color": dark ? "#202b32" : "#f2f3f2",
      } },
      { id: "land", type: "fill", source: "osm", "source-layer": "land",
        paint: { "fill-color": dark ? "#294c40" : "#c5dfb2" } },
      { id: "water", type: "fill", source: "osm", "source-layer": "water",
        paint: { "fill-color": dark ? "#234c64" : "#8bcfe5" } },
      ...(contextLayers.includes("coastline") ? [
        { id: "coastline", type: "line", source: "osm", "source-layer": "coastline",
          paint: { "line-color": dark ? "#6fa9c3" : "#438fab", "line-width": 1.3 } },
      ] : []),
      ...(contextLayers.includes("country_boundaries") ? [
        ...[
          { id: "country-boundary-halo", color: dark ? "#202b32" : "#f2f3f2", extraWidth: 3 },
          { id: "country-boundaries", color: dark ? "#db9bf5" : "#79388f", extraWidth: 0 },
        ].map(({ id, color, extraWidth }) => ({
          id, type: "line", source: "osm", "source-layer": "country_boundaries",
          filter: ["==", ["get", "boundary"], "administrative"],
          layout: { "line-join": "round", "line-cap": "round" },
          paint: { "line-color": color,
            "line-width": ["interpolate", ["linear"], ["zoom"],
              4, 3.5 + extraWidth, 10, 4.5 + extraWidth, 16, 6 + extraWidth] },
        })),
      ] : []),
      { ...roadLayer("road-casing", ["all", ["!", isTrack], ["!", isPath],
        ["==", displayRoadSurface, "paved"]], null, roadColor(dark, displayRoadSurface, true)),
        paint: { "line-color": roadColor(dark, displayRoadSurface, true),
          "line-width": roadStrokeWidth(displayRoadSurface, { extra: 2 }) } },
      // Keep the accepted class-based fallback even with sparse reconciled data.
      { ...roadLayer("wide-gravel-casing", ["all", ["==", displayRoadSurface, "unpaved"],
        ["in", ["get", "highway"], ["literal", wideRoadTypes]]], null),
        paint: { "line-color": darker(gravelColor),
          "line-width": roadStrokeWidth(displayRoadSurface, {extra: 2}) } },
      { ...roadLayer("roads", ["all", ["!", isTrack], ["!", isPath]]),
        paint: { "line-color": roadColor(dark, displayRoadSurface),
          "line-width": roadStrokeWidth(displayRoadSurface, {}) } },
      roadLayer("better-tracks", ["all", isTrack, betterTrack], trackDashes.long, trackColor(dark)),
      roadLayer("other-tracks", ["all", isTrack, ["!", betterTrack]], trackDashes.short, trackColor(dark)),
      roadLayer("paths", isPath, trackDashes.path, pathLegend[dark ? "dark" : "light"]),
      ...(contextLayers.includes("places") ? [
        // No glyph URL: MapLibre draws glyphs using the local system font.
        { id: "road-names", type: "symbol", source: "osm", "source-layer": "roads",
          minzoom: 14, filter: ["has", "name"],
          layout: { "text-field": ["get", "name"], "text-font": ["sans-serif"],
            "symbol-placement": "line", "text-size": 11, "text-max-angle": 35 },
          paint: labelPaint },
        { id: "place-names", type: "symbol", source: "osm", "source-layer": "places",
          filter: ["has", "name"],
          layout: { "text-field": ["get", "name"], "text-font": ["sans-serif"],
            "text-size": ["match", ["get", "place"], "city", 15, "town", 13, 11],
            "text-max-width": 12,
            "symbol-sort-key": ["match", ["get", "place"], "city", 0, "town", 1, 2] },
          paint: labelPaint },
      ] : []),
      ...barrierLayers(gates, overview),
    ],
  };
}

// A same-origin rule also blocks accidental external style, font and sprite URLs.
export function localMapRequest(url, origin) {
  const resource = new URL(url, origin);
  if (resource.origin !== origin || !["http:", "https:"].includes(resource.protocol)) {
    throw new Error("Non-local map resource blocked");
  }
  return { url: resource.href };
}
