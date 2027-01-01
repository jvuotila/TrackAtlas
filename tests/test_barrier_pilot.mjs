import { test } from "node:test";
import assert from "node:assert/strict";
import { addBarrierPilotStyle, validateBarrierPilot } from "../experiments/route_planning/barrier-pilot.mjs";
import { mapStyle } from "../experiments/route_planning/style.mjs";
import { setBarrierVisibility } from "../experiments/route_planning/barriers.mjs";

function candidate() {
  const members = [{source: "mml_gate", source_id: "synthetic", coordinates: [24.5, 60.8], properties: {}}];
  const record = regional_features => ({delivery_date: "2026-12-29", sha256: "a".repeat(64), regional_features});
  return {
    type: "FeatureCollection", features: [{
      type: "Feature", geometry: {type: "Point", coordinates: [24.5, 60.8]},
      properties: {marker: "fence_opening", association: "single", observation_count: 1, observations: JSON.stringify(members)},
    }],
    pilot: {schema: 1, status: "local-candidate-not-for-distribution", bounds: [24.4, 60.7, 24.7, 61],
      match_metres: 5, observations: 1, markers: 1, sources: {osm: record(0), mml_barrier: record(0), mml_gate: record(1)}},
  };
}

test("regional pilot replaces only barrier display, clusters the same points and respects the toggle", () => {
  for (const dark of [false, true]) {
    const data = validateBarrierPilot(candidate());
    const base = mapStyle("http://local.test/sample.pmtiles", dark, true, ["barriers"]);
    const originalRoad = structuredClone(base.layers.find(layer => layer.id === "roads"));
    assert.equal(addBarrierPilotStyle(base, null, dark), base);
    const style = addBarrierPilotStyle(base, data, dark);
    const overview = style.sources["barrier-overview"];
    const points = style.layers.find(layer => layer.id === "barrier-overview");
    assert.deepEqual(overview.data.features, data.features);
    assert.equal(overview.cluster, true);
    assert.equal(overview.clusterMaxZoom, 11);
    assert.equal(points.minzoom, 8);
    assert.equal(points.maxzoom, undefined);
    assert.equal(style.layers.some(layer => layer.id === "barriers"), false);
    assert.deepEqual(style.layers.find(layer => layer.id === "roads"), originalRoad);
    assert.ok(overview.attribution.includes("Maanmittauslaitos KMTK"));
    assert.ok(points.layout["icon-image"].includes("barrier-opening"));
    assert.ok(points.layout["icon-image"].includes("barrier-unknown"));
    assert.equal(style.sources["barrier-pilot-boundary"].data.geometry.type, "LineString");
    const layers = new Map(style.layers.map(layer => [layer.id, layer]));
    const map = {getLayer: id => layers.get(id),
      getLayoutProperty: (id, name) => layers.get(id).layout[name],
      setLayoutProperty: (id, name, value) => layers.get(id).layout[name] = value};
    setBarrierVisibility(map, false);
    for (const id of ["barrier-overview", "barrier-clusters", "barrier-cluster-labels"]) {
      assert.equal(layers.get(id).layout.visibility, "none");
    }
    setBarrierVisibility(map, true);
    assert.equal(points.layout.visibility, "visible");
  }
});

test("incomplete or inconsistent candidates cannot replace OSM barriers", () => {
  const cases = [
    data => delete data.pilot.sources.mml_gate,
    data => data.pilot.bounds = [19, 59, 32, 71],
    data => data.features[0].geometry.coordinates = [24.8, 60.8],
    data => data.features[0].properties.observations = "[]",
    data => data.pilot.markers = 2,
    data => data.pilot.observations = 2,
    data => data.pilot.sources.osm.regional_features = 1,
  ];
  for (const change of cases) {
    const data = candidate();
    change(data);
    assert.throws(() => validateBarrierPilot(data));
  }
});
