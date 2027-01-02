import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { buildPavementPilot } from "./build_pavement_pilot.mjs";
import { addPavementStyle, appendPavementDetails, pavementDetailRows, pavementEndpoint, pavementKinds, pavementLicense, validatePavementPilot } from "./pavement-pilot.mjs";
import { mapStyle } from "./style.mjs";

async function fixture(t) {
  const directory = await mkdtemp(join(tmpdir(), "pavement-test-"));
  t.after(() => rm(directory, {recursive: true, force: true}));
  const manifest = {source: "Väylävirasto", endpoint: pavementEndpoint, license: pavementLicense,
    retrieved_utc: "2027-01-01T10:00:00Z", year: "2026", datasets: []};
  for (const [kind, definition] of Object.entries(pavementKinds)) {
    const layer = `${definition.family}_nykyinen_vuosi`;
    const feature = {type: "Feature", id: `${layer}.1`, geometry: {type: "MultiLineString", coordinates: [[[24, 60], [24.01, 60.01]], [[24.02, 60.02], [24.03, 60.03]]]},
      properties: {fid: 1, nimi: "Synthetic road work", tienumero: 54, ajorata: 0, aet: 0, paallystys_valmis: kind === "gravel" ? null : "05.01.2027", kohde_valmis: null, kaistapituus: "200", urakan_tunnus: null}};
    const bytes = JSON.stringify({type: "FeatureCollection", features: [feature]});
    const filename = `${definition.filename}-2026.geojson`;
    manifest.datasets.push({filename, title: `${definition.title} 2026`, layer: `hanketiedot:${layer}`, features: 1, bytes: Buffer.byteLength(bytes), sha256: createHash("sha256").update(bytes).digest("hex")});
    await writeFile(join(directory, filename), bytes);
  }
  await writeFile(join(directory, "download-manifest.json"), JSON.stringify(manifest));
  return {directory, manifest};
}

test("build preserves three independent source features, geometry and source year despite next-year dates", async t => {
  const {directory} = await fixture(t);
  const data = await buildPavementPilot(directory);
  assert.equal(data.pilot.year, "2026");
  assert.equal(data.features.length, 3);
  assert.equal(new Set(data.features.map(feature => feature.id)).size, 3);
  assert.equal(data.features[0].geometry.coordinates.length, 2);
  assert.equal(data.features[0].properties.paallystys_valmis, "05.01.2027");
  assert.equal(data.features[2].properties.paallystys_valmis, null);
  assert.equal(data.features[0].properties.ajorata, 0);
});

test("build fails on changed download or misidentified source year", async t => {
  const {directory, manifest} = await fixture(t);
  const path = join(directory, manifest.datasets[0].filename);
  await writeFile(path, "{}");
  await assert.rejects(buildPavementPilot(directory), /checksum/);
  manifest.datasets[0].title = "Maanteiden päällystystyöt 2027";
  await writeFile(join(directory, "download-manifest.json"), JSON.stringify(manifest));
  await assert.rejects(buildPavementPilot(directory), /source record/);
});

test("pilot rejects invalid coordinate, duplicate identity, missing dataset or wrong property type", async t => {
  const {directory} = await fixture(t);
  const data = await buildPavementPilot(directory);
  for (const mutate of [
    candidate => candidate.features[0].geometry.coordinates[0][0][0] = 400,
    candidate => candidate.features.push(candidate.features[0]),
    candidate => candidate.features.pop(),
    candidate => candidate.features[0].properties.ajorata = "0",
    candidate => delete candidate.pilot.datasets.gravel,
  ]) {
    const candidate = structuredClone(data);
    mutate(candidate);
    assert.throws(() => validatePavementPilot(candidate));
  }
});

test("details retain zero values, omit missing dates and localize labels without inventing status", async t => {
  const {directory} = await fixture(t);
  const data = await buildPavementPilot(directory);
  for (const language of ["fi", "sv", "en"]) {
    const road = pavementDetailRows(data.features[0], data.pilot, language);
    const gravel = pavementDetailRows(data.features[2], data.pilot, language);
    assert(road.some(([, value]) => value === "05.01.2027"));
    assert.equal(gravel.filter(([, value]) => value === 0).length, 2);
    assert(!gravel.some(([, value]) => value == null || value === "05.01.2027"));
    assert(gravel.some(([, value]) => value === "2026"));
    assert(gravel.some(([, value]) => value === "Väylävirasto · CC BY 4.0"));
  }
  assert.equal(pavementDetailRows(data.features[0], data.pilot, "fi")[0][0], "Hankkeen nimi");
  assert.equal(pavementDetailRows(data.features[0], data.pilot, "sv")[0][0], "Projektnamn");
});

test("style provides independent opt-in layers without changing original road style, in both themes", async t => {
  const {directory} = await fixture(t);
  const data = await buildPavementPilot(directory);
  for (const dark of [false, true]) {
    const style = mapStyle("http://127.0.0.1:8765/sample.pmtiles", dark);
    const originalLayers = structuredClone(style.layers);
    const updated = addPavementStyle(style, data, dark, ["cycling"]);
    assert.deepEqual(validateStyleMin(updated), []);
    assert.deepEqual(updated.layers.filter(layer => layer.source !== "pavement-pilot"), originalLayers);
    const overlay = updated.layers.filter(layer => layer.source === "pavement-pilot");
    assert.deepEqual(overlay.map(layer => layer.layout.visibility), ["none", "visible", "none"]);
    assert.equal(new Set(overlay.map(layer => layer.paint["line-color"])).size, 3);
  }
});


test("overlapping projects appear once each and source text is never interpreted as markup", async t => {
  const {directory} = await fixture(t);
  const data = await buildPavementPilot(directory);
  const [road, cycling] = data.features;
  road.properties.nimi = "<img src=x onerror=alert(1)>";
  const element = () => ({textContent: "", children: [], append(...children) { this.children.push(...children); }});
  const target = element();
  const previousDocument = globalThis.document;
  globalThis.document = {createElement: element};
  try {
    appendPavementDetails(target, [road, road, cycling], data, "en");
    const text = target.children.map(child => child.textContent);
    assert.equal(text.filter(value => value === "Road paving works").length, 1);
    assert.equal(text.filter(value => value === "Walking and cycling paving works").length, 1);
    assert(text.includes("Project name: <img src=x onerror=alert(1)>"));
    assert.equal(text.filter(value => value.startsWith("Source ID:")).length, 2);
    assert(!target.children.some(child => Object.hasOwn(child, "innerHTML")));
  } finally {
    if (previousDocument === undefined) delete globalThis.document;
    else globalThis.document = previousDocument;
  }
});
