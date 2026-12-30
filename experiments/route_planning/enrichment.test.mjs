import { test } from "node:test";
import assert from "node:assert/strict";
import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { enrichmentStyle, conditionLegend } from "./enrichment-style.mjs";

const archive = "http://127.0.0.1:8766/sample.pmtiles";
const byId = style => Object.fromEntries(style.layers.map(layer => [layer.id, layer]));
test("QA comparison preserves the OSM baseline and isolates independent overlays", () => {
  for (const dark of [false, true]) {
    const base = enrichmentStyle(archive, dark, true, ["places"], { mode: "osm", condition: false, raw: false });
    const enriched = enrichmentStyle(archive, dark, false, ["places"], { mode: "enriched", condition: true, raw: true });
    const matching = enrichmentStyle(archive, dark, true, ["places"], { mode: "matching", condition: false, raw: false });
    for (const style of [base, enriched, matching]) assert.deepEqual(validateStyleMin(style), []);
    const a = byId(base), b = byId(enriched), c = byId(matching);
    assert.deepEqual(a.roads, b.roads);
    for (const id of ["qa-additions", "qa-additions-better-tracks", "qa-additions-other-tracks", "qa-conflicts", "qa-matches", "qa-condition", "qa-source"]) assert.equal(a[id].layout.visibility, "none");
    assert.equal(b["qa-additions"].layout.visibility, "visible");
    assert.equal(b["qa-additions-better-tracks"].layout.visibility, "visible");
    assert.deepEqual(b["qa-additions-better-tracks"].paint["line-dasharray"], b["better-tracks"].paint["line-dasharray"]);
    assert.deepEqual(b["qa-additions-other-tracks"].paint["line-dasharray"], b["other-tracks"].paint["line-dasharray"]);
    assert.equal(b["qa-conflicts"].layout.visibility, "visible");
    assert.equal(b["qa-condition"].layout.visibility, "visible");
    assert.equal(b["qa-source"].layout.visibility, "visible");
    assert.equal(b.barriers.layout.visibility, "none");
    assert.equal(c["qa-matches"].layout.visibility, "visible");
    assert.equal(c["qa-additions"].layout.visibility, "none");
    assert.equal(conditionLegend.length, 4);
    assert.equal(base.sources.qa.data, "/qa.geojson");
    assert.equal(base.sources.digiroad.data, "/digiroad-surface.geojson");
    assert.equal(base.glyphs, undefined);
  }
});

test("road condition is wider than other diagnostic overlays in both themes", () => {
  for (const dark of [false, true]) {
    const layers = byId(enrichmentStyle(archive, dark, true, ["country_boundaries"], {
      mode: "matching", condition: true, raw: false,
    }));
    assert.deepEqual(layers["qa-condition"].paint["line-width"],
      ["interpolate", ["linear"], ["zoom"], 4, 3.5, 10, 5, 14, 8, 17, 12]);
    assert.notDeepEqual(layers["qa-condition"].paint["line-width"], layers["qa-matches"].paint["line-width"]);
    assert.equal(layers["country-boundaries"]["source-layer"], "country_boundaries");
  }
});
