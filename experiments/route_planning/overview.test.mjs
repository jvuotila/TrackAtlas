import { test } from "node:test";
import assert from "node:assert/strict";
import { VectorTile } from "@mapbox/vector-tile";
import Pbf from "pbf";
import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { mapStyle } from "./style.mjs";
import { addDigiroadStyle } from "./digiroad.mjs";
import { barrierLayerIds } from "./barriers.mjs";
import { overviewBarrier, buildRegionalBarrierSource, encodeConditionTile, buildConditionOverviewTile } from "./overview-data.mjs";

const origin = "http://127.0.0.1:8765";

test("barrier overview and detailed pictograms share one toggle without a zoom gap", () => {
  for (const dark of [true, false]) {
    for (const enabled of [true, false]) {
      const style = mapStyle(origin + "/sample.pmtiles", dark, enabled, ["barriers"]);
      assert.deepEqual(validateStyleMin(style), []);
      const layers = Object.fromEntries(style.layers.map(layer => [layer.id, layer]));
      for (const id of barrierLayerIds) {
        assert.equal(layers[id].layout.visibility, enabled ? "visible" : "none");
      }
      assert.equal(layers.barriers.type, "symbol");
      assert.equal(layers["barrier-overview"].minzoom, 8);
      assert.equal(layers["barrier-overview"].maxzoom, layers.barriers.minzoom);
      assert.equal(style.sources["barrier-overview"].clusterMaxZoom, 11);
      assert.equal(layers["barrier-cluster-labels"].minzoom, 8);
    }
  }
});

test("barrier overview removes buffered copies and retains original details", () => {
  const geojson = { properties: { barrier: "gate", locked: "yes" } };
  const makeFeature = (x, y) => ({
    type: 1, extent: 4096, loadGeometry: () => [[{ x, y }]],
    toGeoJSON: () => geojson,
  });
  assert.equal(overviewBarrier(makeFeature(0, 0), 1, 2, 12), geojson);
  for (const [x, y] of [[-1, 0], [4096, 1], [1, -1], [4, 4096]]) {
    assert.equal(overviewBarrier(makeFeature(x, y), 1, 2, 12), null);
  }
});

test("detailed barrier export rejects invalid or excessive regions before opening the archive", async () => {
  await assert.rejects(buildRegionalBarrierSource("unused", [24, 60, 26, 61]), /bounded Finnish/);
  await assert.rejects(buildRegionalBarrierSource("unused", [24, 60, 25, 61]), /tile budget/);
  await assert.rejects(buildRegionalBarrierSource("unused", [24, 60, NaN, 61]), /bounded Finnish/);
});

test("condition overview preserves actual class and line geometry in MVT", async () => {
  const lines = [[{ x: -5, y: 30 }, { x: 15, y: 25 }, { x: 30, y: 20 }],
    [{ x: 500, y: 500 }, { x: 400, y: 550 }]];
  const tile = new VectorTile(new Pbf(encodeConditionTile(new Map([[4, lines], [1, []]]), 8192)));
  const layer = tile.layers.condition;
  assert.equal(layer.length, 1);
  assert.equal(layer.extent, 8192);
  const feature = layer.feature(0);
  assert.equal(feature.properties.condition, 4);
  assert.deepEqual(feature.loadGeometry().map(line => line.map(({ x, y }) => ({ x, y }))), lines);
  await assert.rejects(buildConditionOverviewTile("unused", 7, 0, 0), /Invalid/);
  await assert.rejects(buildConditionOverviewTile("unused", 8, 256, 0), /Invalid/);
});

test("condition overview visible from z8 and matches detailed palette", () => {
  for (const dark of [true, false]) {
    for (const condition of [true, false]) {
      const style = addDigiroadStyle(mapStyle(origin + "/sample.pmtiles", dark, true, ["barriers"]),
        {}, dark, { surface: false, condition, coverage: false });
      assert.deepEqual(validateStyleMin(style), []);
      const overview = style.layers.find(layer => layer.id === "digiroad-condition-overview");
      const detail = style.layers.find(layer => layer.id === "digiroad-condition");
      assert.equal(overview.minzoom, 8);
      assert.equal(overview.maxzoom, detail.minzoom);
      assert.deepEqual(overview.paint["line-color"], detail.paint["line-color"]);
      assert.equal(overview.layout.visibility, condition ? "visible" : "none");
      assert.equal(style.sources["condition-overview"].tiles[0],
        origin + "/condition-overview/{z}/{x}/{y}.mvt");
      assert(style.layers.indexOf(overview) < style.layers.findIndex(layer => layer.id === "barriers"));
    }
  }
});
