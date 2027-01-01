import { test } from "node:test";
import assert from "node:assert/strict";
import { pickMapFeature, mapFeatureDetails } from "../custom_components/trackatlas/frontend/local-map/preview.mjs";
import { addDigiroadStyle } from "../custom_components/trackatlas/frontend/local-map/digiroad-style.mjs";
import { mapStyle } from "../custom_components/trackatlas/frontend/local-map/style.mjs";

const point = {x: 10, y: 20};
const road = {source: "osm", properties: {name: "Synthetic road", surface: "gravel"}};
const gate = {source: "osm", properties: {barrier: "gate", access: "private"}};
const digiroad = {source: "digiroad", properties: {condition: 2, width_cm: 450}};
const cluster = {geometry: {coordinates: [24.6, 60.8]}};

function testMap(features) {
  return {
    isStyleLoaded: () => true,
    getLayer: id => Object.hasOwn(features, id),
    queryRenderedFeatures(location, {layers}) {
      assert.equal(location, point);
      assert.ok(layers.length);
      assert.ok(layers.every(id => Object.hasOwn(features, id)));
      return layers.flatMap(id => features[id]);
    },
    getZoom: () => 10,
    easeTo(options) { this.camera = options; },
  };
}

test("planner opens road details with or without optional Digiroad data", () => {
  const base = testMap({roads: [road]});
  assert.deepEqual(pickMapFeature(base, point, false), {
    feature: road, title: "localMapRoadDetails",
  });
  const enriched = testMap({roads: [road], "digiroad-details": [digiroad]});
  assert.deepEqual(pickMapFeature(enriched, point, false), {
    feature: digiroad, title: "localMapDigiroadDetails",
  });
  const overview = {source: "condition-overview", properties: {condition: 3}};
  assert.deepEqual(pickMapFeature(testMap({"digiroad-condition-overview": [overview]}), point, false), {
    feature: overview, title: "localMapConditionOverviewDetails",
  });
  assert.equal(pickMapFeature(testMap({roads: []}), point, true), undefined);
});

test("visible gates take priority over roads, while clusters expand instead of opening details", () => {
  const map = testMap({roads: [road], barriers: [gate]});
  assert.deepEqual(pickMapFeature(map, point, true), {
    feature: gate, title: "localMapBarrierDetails",
  });
  assert.equal(pickMapFeature(map, point, false).feature, road);
  const clustered = testMap({"barrier-clusters": [cluster], barriers: [gate]});
  assert.equal(pickMapFeature(clustered, point, true), undefined);
  assert.deepEqual(clustered.camera, {center: [24.6, 60.8], zoom: 12});
});

test("optional Digiroad details layer is queryable without changing map paint", () => {
  const style = mapStyle("http://local.test/finland.pmtiles", false, false, []);
  addDigiroadStyle(style, "http://local.test/digiroad.pmtiles", false,
    {coverage: false, condition: false});
  const details = style.layers.find(layer => layer.id === "digiroad-details");
  assert.equal(details.paint["line-opacity"], 0);
  assert.equal(details.layout.visibility, "visible");
  assert.equal(details["source-layer"], "digiroad");
});

test("detail fields use text content, not executable markup, and empty values are omitted", () => {
  const document = {createElement: tag => ({
    tag, children: [],
    append(child) { this.children.push(child); },
  })};
  const details = mapFeatureDetails({
    title: "localMapDigiroadDetails",
    feature: {source: "digiroad", properties: {
      name: "<img src=x onerror=alert(1)>", width_cm: 0, condition: 2, unknown: "",
    }},
  }, {localMapDigiroadDetails: "Digiroad"}, document);
  assert.deepEqual(details.children.map(child => child.textContent), [
    "Digiroad", "name: <img src=x onerror=alert(1)>", "condition: 2",
  ]);
  assert.ok(details.children.every(child => !Object.hasOwn(child, "innerHTML")));
});
