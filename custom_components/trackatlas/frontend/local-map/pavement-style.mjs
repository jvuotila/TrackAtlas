// Public work schedules, not evidence of present road condition or access.
export const pavementKinds = {
  roads: { label: "mapPavementRoads", light: "#9333ea", dark: "#c084fc" },
  cycling: { label: "mapPavementCycling", light: "#007d80", dark: "#2dd4bf" },
  gravel: { label: "mapPavementGravel", light: "#c02667", dark: "#fb7185" },
};

export function compatiblePavement(data, kind, active) {
  const metadata = data?.pavement;
  return Object.hasOwn(pavementKinds, kind) && data?.type === "FeatureCollection" &&
    metadata?.schema === 1 && metadata.kind === kind && metadata.year === active.year &&
    metadata.source === "Väylävirasto" && metadata.license === "https://creativecommons.org/licenses/by/4.0/" &&
    typeof metadata.retrieved_utc === "string" && Array.isArray(data.features) &&
    data.features.length > 0 && data.features.length <= 30000 &&
    data.features.length === metadata.feature_count && metadata.feature_count === active.feature_count;
}

export function addPavementStyle(style, snapshots, dark, selected) {
  const layers = [];
  for (const [kind, definition] of Object.entries(pavementKinds)) {
    const data = snapshots[kind];
    if (!data) continue;
    const id = "pavement-" + kind;
    style.sources[id] = {
      type: "geojson", data: {type: "FeatureCollection", features: data.features},
      attribution: "Väylävirasto · CC BY 4.0 · " + data.pavement.year,
    };
    layers.push({
      id, source: id, type: "line",
      layout: { visibility: selected.includes(kind) ? "visible" : "none", "line-join": "round" },
      // Dashed and offset so existing road/condition strokes remain visible.
      paint: { "line-color": dark ? definition.dark : definition.light, "line-dasharray": [3, 2],
        "line-width": ["interpolate", ["linear"], ["zoom"], 4, 1.5, 10, 3, 16, 5],
        "line-offset": ["interpolate", ["linear"], ["zoom"], 8, 0, 12, 4, 16, 7] },
    });
  }
  const firstLabel = style.layers.findIndex(layer => layer.type === "symbol");
  style.layers.splice(firstLabel < 0 ? style.layers.length : firstLabel, 0, ...layers);
  return style;
}

export function pavementDetailsRows(properties, metadata) {
  const p = properties ?? {};
  // Dates from the source remain schedules. A zero road address is valid.
  return [
    ["pavementProject", p.nimi], ["pavementYear", metadata.year],
    ["pavementStart", p.kohteen_aloitus || p.kohteen_aloitus_date],
    ["pavementPaving", p.paallystys_valmis || p.paallystys_valmis_date],
    ["pavementMarking", p.tiemerkinta_valmis || p.tiemerkinta_valmis_date],
    ["pavementCompletion", p.kohde_valmis || p.kohde_valmis_date],
    ["pavementContract", p.urakan_tunnus], ["pavementAuthority", p.elinvoimakeskus_fi],
    ["pavementEly", p.ely_fi], ["pavementRegion", p.maakunta_fi],
    ["pavementMunicipality", p.kunta_fi], ["pavementRoad", p.tienumero],
    ["pavementCarriageway", p.ajorata], ["pavementStartSection", p.aosa],
    ["pavementStartDistance", p.aet], ["pavementEndSection", p.losa],
    ["pavementEndDistance", p.let], ["pavementLane", p.kaista],
    ["pavementLaneLength", p.kaistapituus], ["pavementUpdated", p.aikataulu_paivitetty_viimeksi],
    ["pavementMethod", p.paallystetyomenetelma], ["pavementId", p.fid],
    ["pavementRetrieved", metadata.retrieved_utc], ["pavementSource", "Väylävirasto · CC BY 4.0"],
  ].filter(([, value]) => value != null && value !== "");
}
