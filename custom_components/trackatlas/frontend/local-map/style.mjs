import { barrierLayers } from "./barriers.mjs";

// Surface and road purpose are independent. Do not infer either from the other.
export const surfaceGroups = [
  { label: "Paved", values: ["paved", "asphalt", "concrete", "concrete:lanes",
    "concrete:plates", "paving_stones", "sett", "cobblestone"], light: "#fffdfa", dark: "#d8d6cb" },
  { label: "Gravel / unpaved", values: ["gravel", "fine_gravel", "unpaved", "compacted", "dirt", "earth",
    "ground", "sand", "grass", "mud", "pebblestone"], light: "#326eb6", dark: "#82b7ff" },
  { label: "Unknown / other surface", values: [], light: "#78766d", dark: "#a7adb3" },
];

export const pathTypes = ["path", "footway", "cycleway", "bridleway", "steps"];

const motorway = { label: "Paved motorway", light: "#b56d47", dark: "#efad85" };
const mainRoad = { label: "Paved main road", light: "#c5a14f", dark: "#e8c972" };
const motorwayTypes = ["motorway", "motorway_link"];
const mainRoadTypes = ["trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link"];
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
  motorway, mainRoad, { ...surfaceGroups[0], label: "Paved minor road", pattern: "paved-minor" },
  ...surfaceGroups.slice(1), ...trackLegend, pathLegend,
];

export function pavedRoadColor(dark) {
  const palette = dark ? "dark" : "light";
  return ["match", ["get", "highway"],
    motorwayTypes, motorway[palette], mainRoadTypes, mainRoad[palette], surfaceGroups[0][palette]];
}

function surfaceColor(dark) {
  const palette = dark ? "dark" : "light";
  return ["match", ["get", "surface"],
    surfaceGroups[0].values, pavedRoadColor(dark),
    surfaceGroups[1].values, surfaceGroups[1][palette], surfaceGroups[2][palette]];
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
  const roadLayer = (id, filter, dash, color = surfaceColor(dark), extraWidth = 0) => ({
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
      roadLayer("paved-minor-casing", ["all", ["!", isTrack], ["!", isPath],
        ["in", ["get", "surface"], ["literal", surfaceGroups[0].values]],
        ["!", ["in", ["get", "highway"], ["literal", [...motorwayTypes, ...mainRoadTypes]]]]],
        null, dark ? "#52605c" : "#899381", 1.2),
      roadLayer("roads", ["all", ["!", isTrack], ["!", isPath]]),
      roadLayer("better-tracks", ["all", isTrack, betterTrack], [5, 2], trackColor(dark)),
      roadLayer("other-tracks", ["all", isTrack, ["!", betterTrack]], [2, 2], trackColor(dark)),
      roadLayer("paths", isPath, [0.5, 2], pathLegend[dark ? "dark" : "light"]),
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
