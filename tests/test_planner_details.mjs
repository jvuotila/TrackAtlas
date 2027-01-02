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
    append(...children) { this.children.push(...children); },
  })};
  const details = mapFeatureDetails({
    title: "localMapDigiroadDetails",
    feature: {source: "digiroad", properties: {
      name: "<img src=x onerror=alert(1)>", width_cm: 0, condition: 2, unknown: "",
    }},
  }, {localMapDigiroadDetails: "Digiroad", roadDetailName: "Name", roadDetailCondition: "Condition",
    roadConditionPoor: "Poor", roadDetailCandidateNote: "Matched section",
    roadDetailConditionDateUnknown: "Unknown observation date", roadDetailSourceFields: "Source details"}, document);
  const rows = details.children.filter(child => child.className === "local-map-detail-row");
  assert.deepEqual(rows.map(row => row.children.map(child => child.textContent)), [
    ["Name", "<img src=x onerror=alert(1)>"], ["Condition", "Poor (2/5)"],
  ]);
  assert.equal(details.children.at(-1).tag, "details");
  const raw = details.children.at(-1).children;
  assert.ok(raw.some(row => row.textContent === "condition: 2"));
  assert.ok(raw.every(row => !Object.hasOwn(row, "innerHTML")));
});

test("map source errors distinguish cancelled requests from partial failures", async () => {
  const { plannerErrorSource } = await import("../custom_components/trackatlas/frontend/local-map/preview.mjs");
  assert.equal(plannerErrorSource({error: {name: "AbortError"}, sourceId: "osm"}), null);
  assert.equal(plannerErrorSource({error: new Error("Invalid range"), sourceId: "hillshade"}), "mapPackageHillshade");
  assert.equal(plannerErrorSource({error: new Error("Invalid source"), sourceId: "osm"}), "mapPackageBase");
  assert.equal(plannerErrorSource({error: new Error("Unknown")}), "localMapUnknownSource");
});

test("local range retries one busy response without weakening version or range", async () => {
  const { fetchLocalRange } = await import("../custom_components/trackatlas/frontend/local-map/preview.mjs");
  const calls = [];
  const options = {signal: new AbortController().signal, headers: {Range: "bytes=0-127", "If-Match": '"abc"'}};
  const response = await fetchLocalRange(async (url, args) => {
    calls.push([url, args]);
    return {status: calls.length === 1 ? 503 : 206};
  }, "/synthetic", options);
  assert.equal(response.status, 206);
  assert.deepEqual(calls, [["/synthetic", options], ["/synthetic", options]]);
  calls.length = 0;
  const stale = await fetchLocalRange(async () => { calls.push(1); return {status: 412}; }, "/synthetic", options);
  assert.equal(stale.status, 412);
  assert.equal(calls.length, 1);
});

test("local range does not retry after cancellation or loop on persistent failure", async () => {
  const { fetchLocalRange } = await import("../custom_components/trackatlas/frontend/local-map/preview.mjs");
  const controller = new AbortController();
  let calls = 0;
  const busy = await fetchLocalRange(async () => { calls++; return {status: 503}; }, "/synthetic", {signal: controller.signal});
  assert.equal(busy.status, 503);
  assert.equal(calls, 2);
  calls = 0;
  await assert.rejects(fetchLocalRange(async () => {
    calls++;
    setTimeout(() => controller.abort(), 10);
    return {status: 503};
  }, "/synthetic", {signal: controller.signal}), {name: "AbortError"});
  assert.equal(calls, 1);
});


test("installed pavement families are independent and work details preserve available fields", async () => {
  const { compatiblePavement, addPavementStyle, pavementDetailsRows } =
    await import("../custom_components/trackatlas/frontend/local-map/pavement-style.mjs");
  const metadata = {schema: 1, kind: "roads", year: 2026, source: "Väylävirasto",
    license: "https://creativecommons.org/licenses/by/4.0/", retrieved_utc: "2027-01-01T00:00:00Z", feature_count: 1};
  const data = {type: "FeatureCollection", pavement: metadata, features: [{
    type: "Feature", id: "synthetic.1", properties: {fid: 1, tienumero: 54, aet: 0, paallystys_valmis: "07.09.2026"},
    geometry: {type: "LineString", coordinates: [[24, 60], [24.01, 60.01]]},
  }]};
  assert.ok(compatiblePavement(data, "roads", {year: 2026, feature_count: 1}));
  assert.equal(compatiblePavement(data, "cycling", {year: 2026, feature_count: 1}), false);
  assert.equal(compatiblePavement(data, "roads", {year: 2027, feature_count: 1}), false);
  const style = mapStyle("http://local.test/finland.pmtiles", false, false, []);
  addPavementStyle(style, {roads: data}, false, ["roads"]);
  assert.equal(style.layers.find(layer => layer.id === "pavement-roads").layout.visibility, "visible");
  assert.ok(!style.sources["pavement-cycling"]);
  const work = {source: "pavement-roads", properties: data.features[0].properties};
  const map = testMap({"pavement-roads": [work], roads: [road]});
  assert.equal(pickMapFeature(map, point, false, {roads: data}, []).feature, road);
  const selection = pickMapFeature(map, point, false, {roads: data}, ["roads"]);
  assert.equal(selection.feature, work);
  assert.equal(selection.pavement, metadata);
  const rows = Object.fromEntries(pavementDetailsRows(work.properties, metadata));
  assert.equal(rows.pavementStartDistance, 0);
  assert.equal(rows.pavementPaving, "07.09.2026");
  assert.ok(!Object.hasOwn(rows, "pavementCompletion"));
  assert.equal(rows.pavementYear, 2026);
});
