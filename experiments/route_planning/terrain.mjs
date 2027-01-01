// Optional regional or nationwide public terrain. No online map or elevation requests.
const layers = ["contours-major", "contours-intermediate", "contours-minor", "contour-labels"];

export async function loadTerrain() {
  const response = await fetch("/terrain.json");
  if (!response.ok) throw new Error("Could not read local terrain manifest");
  const terrain = await response.json();
  if (terrain) {
    const national = terrain.format === "pmtiles" && terrain.region === "Finland" &&
      terrain.snapshot === 2019 && /^\d{4}-\d{2}-\d{2}$/.test(terrain.retrieved);
    const regional = !terrain.format && /^\d{4}-\d{2}-\d{2}$/.test(terrain.delivered);
    if (terrain.interval_m !== 5 || terrain.vertical_datum !== "N2000" ||
        (!national && !regional)) {
      throw new Error("Unsupported terrain manifest");
    }
    document.querySelector("#terrain-control").hidden = false;
    const note = document.querySelector("#terrain-note");
    note.hidden = false;
    note.textContent = national
      ? "KM10 contours: Finland · Paituli 2019 snapshot · 5 m at detailed zoom · N2000"
      : "KM10 contours: Tervakoski pilot only · 5 m at detailed zoom · N2000";
  }
  return terrain;
}

export function addTerrainStyle(style, terrain, dark, visible = true) {
  if (!terrain) return style;
  const national = terrain.format === "pmtiles";
  const sourceLayer = national ? { "source-layer": "contours" } : {};
  style.sources.terrain = national
    ? { type: "vector", url: "pmtiles://" + new URL("/contours.pmtiles",
        style.sources.osm.url.slice("pmtiles://".length)).href,
        attribution: `© Maanmittauslaitos – Korkeusmalli 10 m, Paituli 2019 snapshot (retrieved ${terrain.retrieved}), CC BY 4.0` }
    : { type: "geojson", data: "/contours.geojson",
        attribution: `© Maanmittauslaitos – Korkeusmalli 10 m, ${terrain.delivered}, CC BY 4.0 (derived contours)` };
  const major = ["==", ["%", ["get", "elevation"], 50], 0];
  const intermediate = ["all", ["!", major], ["==", ["%", ["get", "elevation"], 10], 0]];
  const minor = ["!=", ["%", ["get", "elevation"], 10], 0];
  const color = dark ? "#c2a37d" : "#986c45";
  const visibility = visible ? "visible" : "none";
  const line = (id, filter, minzoom, width, opacity) => ({
    id, type: "line", source: "terrain", ...sourceLayer, filter, minzoom,
    layout: { visibility, "line-join": "round" },
    paint: { "line-color": color, "line-width": width, "line-opacity": opacity },
  });
  const terrainLayers = [
    line(layers[0], major, 9, 1.25, 0.85),
    line(layers[1], intermediate, 11, 0.8, 0.7),
    line(layers[2], minor, 13, 0.55, 0.6),
    { id: layers[3], type: "symbol", source: "terrain", ...sourceLayer, filter: major, minzoom: 11,
      layout: { visibility, "symbol-placement": "line", "symbol-spacing": 350,
        "text-field": ["concat", ["to-string", ["get", "elevation"]], " m"],
        "text-font": ["sans-serif"], "text-size": 11 },
      paint: { "text-color": color, "text-halo-color": dark ? "#26332d" : "#f8f2d9",
        "text-halo-width": 1.2 } },
  ];
  // Cover contours with water and leave roads and labels above terrain.
  style.layers.splice(style.layers.findIndex(layer => layer.id === "water"), 0, ...terrainLayers);
  return style;
}

export function bindTerrainControl(map, terrain) {
  if (!terrain) return;
  const checkbox = document.querySelector("#contours");
  checkbox.addEventListener("change", () => {
    for (const layer of layers) {
      if (map.getLayer(layer)) map.setLayoutProperty(layer, "visibility", checkbox.checked ? "visible" : "none");
    }
  });
}

export function reportTerrain(map, terrain, status) {
  if (!terrain) return;
  const visible = document.querySelector("#contours").checked;
  status.dataset.contours = String(visible);
  status.dataset.contourFeatures = String(visible ? map.queryRenderedFeatures({ layers: layers.slice(0, 3) }).length : 0);
}

// The PMTiles protocol must never be allowed to fetch an arbitrary source URL.
export function isTerrainArchiveRequest(url, origin, terrain) {
  if (terrain?.format !== "pmtiles") return false;
  const archive = "pmtiles://" + new URL("/contours.pmtiles", origin).href;
  return url === archive || url.startsWith(archive + "/");
}

// The same approved palette and opacity as the HAOS basemap.
export async function loadRelief() {
  const response = await fetch("/relief.json");
  if (!response.ok) throw new Error("Could not read local elevation-color manifest");
  return response.json();
}

export function addReliefStyle(style, relief, dark) {
  if (!relief) return style;
  const palette = ["#c5dfb2", "#b4d09a", "#d4d69a", "#dfc18d", "#c7a078", "#af815d", "#906344"];
  style.sources.relief = {
    type: "vector",
    url: "pmtiles://" + new URL("/relief.pmtiles", style.sources.osm.url.slice("pmtiles://".length)).href,
    attribution: "© Maanmittauslaitos – Korkeusmalli 10 m, Paituli 2019, CC BY 4.0 (derived)",
  };
  // Hillshade must be above the tint; inland water and roads remain above both.
  style.layers.splice(style.layers.findIndex(layer => layer.id === "land") + 1, 0, {
    id: "elevation-tint", type: "fill", source: "relief", "source-layer": "relief",
    layout: { visibility: "visible" },
    paint: { "fill-color": ["match", ["get", "band"], ...palette.flatMap((color, band) => [band, color]), palette[0]],
      "fill-opacity": dark ? 0.4 : 0.85, "fill-antialias": false },
  });
  return style;
}

export function isReliefArchiveRequest(url, origin, relief) {
  if (!relief) return false;
  const archive = "pmtiles://" + new URL("/relief.pmtiles", origin).href;
  return url === archive || url.startsWith(archive + "/");
}
