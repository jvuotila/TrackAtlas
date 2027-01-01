// Regional, local-only preview. Never modifies the production base or routing graph.
const sources = ["osm", "mml_barrier", "mml_gate"];
const markers = ["gate", "lift_gate", "swing_gate", "bollard", "block", "unknown_barrier", "fence_opening"];

export function validateBarrierPilot(data) {
  const pilot = data?.pilot;
  if (data?.type !== "FeatureCollection" || pilot?.schema !== 1 ||
      pilot.status !== "local-candidate-not-for-distribution" ||
      !Array.isArray(data.features) || data.features.length > 20000 ||
      pilot.markers !== data.features.length || pilot.match_metres !== 5 ||
      !Array.isArray(pilot.bounds) || pilot.bounds.length !== 4 ||
      !pilot.bounds.every(Number.isFinite)) {
    throw new Error("Invalid regional barrier candidate");
  }
  const [west, south, east, north] = pilot.bounds;
  if (!(19 <= west && west < east && east <= 32 && east - west <= 1 &&
      59 <= south && south < north && north <= 71 && north - south <= 1)) {
    throw new Error("Invalid regional barrier bounds");
  }
  for (const source of sources) {
    const record = pilot.sources?.[source];
    if (!record || !/^\d{4}-\d{2}-\d{2}$/.test(record.delivery_date) ||
        !/^[a-f0-9]{64}$/.test(record.sha256) ||
        !Number.isSafeInteger(record.regional_features) || record.regional_features < 0) {
      throw new Error("Missing barrier source provenance");
    }
  }
  const counts = Object.fromEntries(sources.map(source => [source, 0]));
  let observations = 0;
  for (const feature of data.features) {
    const coordinates = feature?.geometry?.coordinates;
    const properties = feature?.properties;
    if (feature?.type !== "Feature" || feature.geometry?.type !== "Point" ||
        !Array.isArray(coordinates) || coordinates.length !== 2 ||
        !coordinates.every(Number.isFinite) || coordinates[0] < west || coordinates[0] > east ||
        coordinates[1] < south || coordinates[1] > north || !markers.includes(properties?.marker) ||
        !["single", "ambiguous", "candidate_pair"].includes(properties.association) ||
        properties.observation_count !== (properties.association === "candidate_pair" ? 2 : 1) ||
        typeof properties.observations !== "string") {
      throw new Error("Invalid regional barrier marker");
    }
    const members = JSON.parse(properties.observations);
    if (!Array.isArray(members) || members.length !== properties.observation_count ||
        new Set(members.map(member => member?.source)).size !== members.length ||
        members.some(member => !sources.includes(member?.source) ||
          !Array.isArray(member.coordinates) || ![2, 3].includes(member.coordinates.length) ||
          !member.coordinates.every(Number.isFinite) || member.coordinates[0] < west ||
          member.coordinates[0] > east || member.coordinates[1] < south || member.coordinates[1] > north ||
          !member.properties || typeof member.properties !== "object" || Array.isArray(member.properties))) {
      throw new Error("Invalid barrier marker provenance");
    }
    for (const member of members) counts[member.source]++;
    observations += members.length;
  }
  if (observations !== pilot.observations ||
      sources.some(source => counts[source] !== pilot.sources[source].regional_features)) {
    throw new Error("Inconsistent regional observation counts");
  }
  return data;
}

export function addBarrierPilotStyle(style, data, dark) {
  if (!data) return style;
  const overview = style.sources["barrier-overview"];
  const layer = style.layers.find(item => item.id === "barrier-overview");
  if (!overview || !layer) throw new Error("Pilot requires a basemap with OSM barriers");
  // Use one point collection at all zoom levels. The original OSM barrier
  // layers are replaced only in this explicit regional preview mode.
  overview.data = {type: "FeatureCollection", features: data.features};
  overview.maxzoom = 18;
  overview.attribution = "© Maanmittauslaitos KMTK (CC BY 4.0), barrier " +
    data.pilot.sources.mml_barrier.delivery_date + ", gate " + data.pilot.sources.mml_gate.delivery_date +
    "; local association candidate";
  delete layer.maxzoom;
  layer.layout["icon-image"] = ["match", ["get", "marker"],
    "gate", "barrier-gate", ["lift_gate", "swing_gate"], "barrier-lift",
    ["bollard", "block"], "barrier-block", "fence_opening", "barrier-opening", "barrier-unknown"];
  style.layers = style.layers.filter(item => item.id !== "barriers");
  const [west, south, east, north] = data.pilot.bounds;
  style.sources["barrier-pilot-boundary"] = {type: "geojson", data: {
    type: "Feature", properties: {}, geometry: {type: "LineString", coordinates:
      [[west, south], [east, south], [east, north], [west, north], [west, south]]},
  }};
  style.layers.splice(style.layers.findIndex(item => item.id === "barrier-clusters"), 0, {
    id: "barrier-pilot-boundary", type: "line", source: "barrier-pilot-boundary",
    paint: {"line-color": dark ? "#ffd270" : "#805300", "line-width": 2, "line-dasharray": [3, 2]},
  });
  return style;
}

// Multiple ambiguous markers can overlap visually, even at detailed zooms.
// Expose all distinct observations returned at the selected point.
export function appendBarrierPilotDetails(target, hits) {
  const title = document.createElement("strong");
  title.textContent = "Mapped observations, not live access information";
  target.append(title);
  target.className = "barrier-pilot-details";
  const labels = {osm: "OpenStreetMap", mml_barrier: "MML road barrier", mml_gate: "MML fence opening"};
  const seen = new Set();
  for (const hit of hits) {
    const properties = hit.properties;
    if (seen.has(properties.observations)) continue;
    seen.add(properties.observations);
    const status = document.createElement("p");
    status.textContent = {
      candidate_pair: "Nearby candidate pair (not confirmed)",
      ambiguous: "Uncertain association — separate marker",
      single: "Single supplied observation",
    }[properties.association];
    target.append(status);
    for (const observation of JSON.parse(properties.observations)) {
      const row = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = labels[observation.source] +
        (observation.source_id == null ? " (source ID unavailable)" : " · " + observation.source_id);
      const raw = document.createElement("pre");
      raw.textContent = JSON.stringify({coordinates: observation.coordinates, properties: observation.properties}, null, 2);
      row.append(summary, raw);
      target.append(row);
    }
  }
}
