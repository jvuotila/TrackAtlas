// Independent public overlays. No online elevation or coastline requests.
const contourIds = ["contours-major", "contours-intermediate", "contours-minor", "contour-labels"];
const palette = [
  "#c5dfb2", "#b4d09a", "#d4d69a", "#dfc18d", "#c7a078", "#af815d", "#906344",
];

export function addTerrainStyle(style, archives, dark, options) {
  const visibility = enabled => enabled ? "visible" : "none";
  const km10 = "© Maanmittauslaitos – Korkeusmalli 10 m, Paituli 2019, CC BY 4.0 (derived)";
  const source = (id, attribution) => {
    style.sources[id] = { type: "vector", url: "pmtiles://" + archives[id], attribution };
  };
  const aboveLand = layers => style.layers.splice(
    style.layers.findIndex(layer => layer.id === "water"), 0, ...layers
  );
  if (archives.relief) {
    source("relief", km10);
    aboveLand([{ id: "elevation-tint", type: "fill", source: "relief", "source-layer": "relief",
      layout: { visibility: "visible" },
      paint: { "fill-color": ["match", ["get", "band"], ...palette.flatMap((color, band) => [band, color]), palette[0]],
        "fill-opacity": dark ? 0.4 : 0.85, "fill-antialias": false } }]);
  }
  if (archives.hillshade) {
    style.sources.hillshade = {
      type: "raster", url: "pmtiles://" + archives.hillshade, tileSize: 256,
      bounds: [19.0, 59.4, 31.7, 70.2], minzoom: 8, maxzoom: 11,
      attribution: `© Maanmittauslaitos – Rinnevarjoste 32 m (${options.hillshadeDelivered}), <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, mosaicked, cropped, reprojected and resampled`,
    };
    aboveLand([{ id: "hillshade", type: "raster", source: "hillshade", minzoom: 8,
      layout: { visibility: visibility(options.hillshade) },
      paint: { "raster-opacity": dark ? 0.24 : 0.36, "raster-brightness-max": dark ? 0.52 : 1,
        "raster-resampling": "linear" } }]);
  }
  if (archives.terrain) {
    source("terrain", km10);
    const major = ["==", ["%", ["get", "elevation"], 50], 0];
    const intermediate = ["all", ["!", major], ["==", ["%", ["get", "elevation"], 10], 0]];
    const minor = ["!=", ["%", ["get", "elevation"], 10], 0];
    const color = dark ? "#c2a37d" : "#986c45";
    const line = (id, filter, minzoom, width, opacity) => ({
      id, type: "line", source: "terrain", "source-layer": "contours", filter, minzoom,
      layout: { visibility: visibility(options.terrain), "line-join": "round" },
      paint: { "line-color": color, "line-width": width, "line-opacity": opacity },
    });
    aboveLand([
      line(contourIds[0], major, 9, 1.25, 0.85),
      line(contourIds[1], intermediate, 11, 0.8, 0.7),
      line(contourIds[2], minor, 13, 0.55, 0.6),
      { id: contourIds[3], type: "symbol", source: "terrain", "source-layer": "contours", filter: major, minzoom: 11,
        layout: { visibility: visibility(options.terrain), "symbol-placement": "line",
          "symbol-spacing": 350, "text-field": ["concat", ["to-string", ["get", "elevation"]], " m"],
          "text-font": ["sans-serif"], "text-size": 11 },
        paint: { "text-color": color, "text-halo-color": dark ? "#26332d" : "#f2f3f2", "text-halo-width": 1.2 } },
    ]);
  }
  if (archives.sea) {
    source("sea", "© OpenStreetMap contributors (ODbL), derived coastline water polygons");
    aboveLand([{ id: "sea-fill", type: "fill", source: "sea", "source-layer": "sea",
      paint: { "fill-color": dark ? "#234c64" : "#8bcfe5", "fill-antialias": false } }]);
  }
  return style;
}

export function setTerrainVisibility(map, options) {
  if (map.getLayer("hillshade")) map.setLayoutProperty("hillshade", "visibility", options.hillshade ? "visible" : "none");
  for (const id of contourIds) {
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", options.terrain ? "visible" : "none");
  }
}

export function conditionDateLabel(timestamp, text, locale) {
  if (typeof timestamp !== "string" || !timestamp) return text.localMapConditionDateUnknown;
  const date = new Date(timestamp);
  if (!Number.isFinite(date.getTime())) return text.localMapConditionDateUnknown;
  return text.localMapConditionRetrieved.replace("{date}", date.toLocaleDateString(locale || undefined));
}
