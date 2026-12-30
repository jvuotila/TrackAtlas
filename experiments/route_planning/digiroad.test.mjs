import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdir, mkdtemp, writeFile, rm } from "node:fs/promises";
import { createHash } from "node:crypto";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { createPropertyExpression, featureFilter, latest, validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { mapStyle } from "./style.mjs";
import { addTerrainStyle } from "./terrain.mjs";
import { addDigiroadStyle, coverageLegend, isDigiroadArchiveRequest } from "./digiroad.mjs";
import { validateDigiroad } from "./serve.mjs";

const origin = "http://127.0.0.1:8765";
const terrain = { format: "pmtiles", region: "Finland", snapshot: 2019, retrieved: "2026-12-29" };
const digiroad = { schema: 1 };

test("national Digiroad and terrain are independent layers in both themes", () => {
  for (const dark of [false, true]) {
    for (const surface of [false, true]) {
      for (const condition of [false, true]) {
        const base = addTerrainStyle(mapStyle(origin + "/sample.pmtiles", dark, true, ["places"]),
          terrain, dark, true);
        const style = addDigiroadStyle(base, digiroad, dark, { surface, condition });
        assert.deepEqual(validateStyleMin(style), []);
        assert.equal(style.sources.digiroad.url, "pmtiles://" + origin + "/digiroad.pmtiles");
        const byId = Object.fromEntries(style.layers.map(layer => [layer.id, layer]));
        const ids = style.layers.map(layer => layer.id);
        for (const id of ["digiroad-paved-casing", "digiroad-additions", "digiroad-conflicts"]) {
          assert.equal(byId[id].layout.visibility, surface ? "visible" : "none");
        }
        assert.equal(byId["digiroad-condition"].layout.visibility, condition ? "visible" : "none");
        assert.equal(byId["digiroad-details"].layout.visibility, surface || condition ? "visible" : "none");
        assert.equal(byId["digiroad-condition"].paint["line-width"].at(-1), 12);
        assert.equal(byId["contours-major"].layout.visibility, "visible");
        assert(ids.indexOf("roads") < ids.indexOf("digiroad-additions"));
        assert(ids.indexOf("digiroad-condition") < ids.indexOf("road-names"));
        assert.deepEqual(byId["digiroad-condition"].filter,
          ["in", ["get", "condition"], ["literal", [1, 2, 3, 4, 5]]]);
      }
    }
  }
  assert(!addDigiroadStyle(mapStyle(origin + "/sample.pmtiles"), null, false, {}).sources.digiroad);
});

test("coverage uses only matched surface observations, including unchanged and conflicting roads", () => {
  for (const dark of [false, true]) {
    const theme = dark ? "dark" : "light";
    const style = addDigiroadStyle(mapStyle(origin + "/sample.pmtiles", dark),
      digiroad, dark, { surface: false, condition: false, coverage: true });
    assert.deepEqual(validateStyleMin(style), []);
    const layer = style.layers.find(layer => layer.id === "digiroad-coverage");
    assert.equal(layer.layout.visibility, "visible");
    assert.equal(style.layers.find(layer => layer.id === "digiroad-additions").layout.visibility, "none");
    assert.equal(style.layers.find(layer => layer.id === "digiroad-condition").layout.visibility, "none");
    const filter = featureFilter(layer.filter).filter;
    const expression = createPropertyExpression(layer.paint["line-color"], latest.paint_line["line-color"]);
    assert.equal(expression.result, "success");
    const feature = properties => ({ type: 2, properties });
    const color = properties => expression.value.evaluate({zoom: 12}, feature(properties)).toString();
    const expected = value => createPropertyExpression(value, latest.paint_line["line-color"])
      .value.evaluate({}, feature({})).toString();
    for (const change of ["added", "unchanged", "conflict"]) {
      for (const code of [1, 2, 3, 4, 99, 0, undefined]) {
        const properties = { matched_sources: "condition,surface,width", surface_code: code,
          candidate_surface: "unknown", surface_change: change, highway: "track" };
        assert(filter({zoom: 12}, feature(properties)));
        const entry = coverageLegend.find(item => item.codes?.includes(code)) ?? coverageLegend.at(-1);
        assert.equal(color(properties), expected(entry[theme]));
      }
    }
    for (const matched_sources of ["surface", "surface,width", "condition,surface"]) {
      assert(filter({zoom: 12}, feature({matched_sources})));
    }
    for (const matched_sources of ["width", "condition,width", "surface_other", "", undefined]) {
      assert(!filter({zoom: 12}, feature({matched_sources, surface_code: 3})));
    }
    const off = addDigiroadStyle(mapStyle(origin + "/sample.pmtiles"), digiroad, dark,
      {surface: true, condition: true, coverage: false});
    assert.equal(off.layers.find(layer => layer.id === "digiroad-coverage").layout.visibility, "none");
  }
});

test("only fixed local Digiroad archive URL is permitted", () => {
  for (const suffix of ["", "/12/123/456"]) {
    assert(isDigiroadArchiveRequest("pmtiles://" + origin + "/digiroad.pmtiles" + suffix, origin, digiroad));
  }
  assert(!isDigiroadArchiveRequest("pmtiles://https://example.com/digiroad.pmtiles", origin, digiroad));
  assert(!isDigiroadArchiveRequest("pmtiles://" + origin + "/digiroad.pmtiles-other", origin, digiroad));
  assert(!isDigiroadArchiveRequest("pmtiles://" + origin + "/digiroad.pmtiles", origin, null));
});

test("national overlay rejects mismatching OSM versions and damaged archives", async t => {
  const root = await mkdtemp(join(tmpdir(), "trackatlas-digiroad-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  const baseCache = join(root, "map_cache");
  const overlay = join(root, "overlay");
  await mkdir(baseCache); await mkdir(overlay);
  const bytes = Buffer.alloc(128, 42);
  const record = { bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") };
  const path = join(baseCache, "finland.pmtiles");
  await writeFile(path, bytes);
  await writeFile(join(overlay, "digiroad.pmtiles"), bytes);
  const osm = { bytes: 42, sha256: "f".repeat(64) };
  await writeFile(join(root, "map.json"), JSON.stringify({ region: "finland", source: osm, archive: record }));
  const manifest = { region: "Finland", schema: 1, format: "pmtiles",
    status: "public-candidate-not-for-production", osm_source: osm,
    sources: { surface: { first_retrieved: "2026-12-29" } }, archive: record };
  const manifestPath = join(overlay, "digiroad.json");
  await writeFile(manifestPath, JSON.stringify(manifest));
  await validateDigiroad(path, overlay);
  await writeFile(manifestPath, JSON.stringify({ ...manifest, osm_source: { ...osm, sha256: "e".repeat(64) } }));
  await assert.rejects(validateDigiroad(path, overlay), /matching Finland OSM snapshot/);
  await writeFile(manifestPath, JSON.stringify(manifest));
  await writeFile(join(overlay, "digiroad.pmtiles"), Buffer.alloc(128, 43));
  await assert.rejects(validateDigiroad(path, overlay), /checksum mismatch/);
});
