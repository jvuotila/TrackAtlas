import { test } from "node:test";
import assert from "node:assert/strict";
import { Writable } from "node:stream";
import { once } from "node:events";
import { fileURLToPath } from "node:url";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createPropertyExpression, latest, validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { mapStyle, localMapRequest, surfaceGroups, roadLegend, trackLegend, pathLegend } from "./style.mjs";
import { parseRange, previewServer } from "./serve.mjs";

const origin = "http://127.0.0.1:8765";

test("style keeps distinct road, track and path layers and retains unknowns", () => {
  const style = mapStyle(origin + "/sample.pmtiles");
  const roads = style.layers.filter(layer => layer.type === "line" &&
    layer["source-layer"] === "roads");
  assert.deepEqual(roads.map(layer => layer.id),
    ["paved-minor-casing", "roads", "better-tracks", "other-tracks", "paths"]);
  assert.equal(roads[1].paint["line-color"].at(-1), surfaceGroups.at(-1).light);
  assert.notDeepEqual(roads[2].paint["line-dasharray"], roads[3].paint["line-dasharray"]);
  assert.notDeepEqual(roads[3].paint["line-dasharray"], roads[4].paint["line-dasharray"]);
  assert.equal(style.sources.osm.url, "pmtiles://" + origin + "/sample.pmtiles");
  assert.equal(style.glyphs, undefined);
  assert.equal(style.sprite, undefined);
});

test("barrier toggle and dark map are independent", () => {
  const light = mapStyle(origin + "/sample.pmtiles");
  const dark = mapStyle(origin + "/sample.pmtiles", true, false);
  assert.equal(light.layers.at(-1).layout.visibility, "visible");
  assert.equal(dark.layers.at(-1).layout.visibility, "none");
  assert.notEqual(light.layers[0].paint["background-color"],
    dark.layers[0].paint["background-color"]);
  assert.deepEqual(light.layers.map(layer => layer.filter),
    dark.layers.map(layer => layer.filter));
});

test("approved palette distinguishes paved road classes and all track grades in both themes", () => {
  for (const dark of [false, true]) {
    const style = mapStyle(origin + "/sample.pmtiles", dark, true, ["places", "coastline"]);
    assert.deepEqual(validateStyleMin(style), []);
    const layers = Object.fromEntries(style.layers.map(layer => [layer.id, layer]));
    const palette = dark ? "dark" : "light";
    const evaluate = (layer, property, properties, zoom = 13) => {
      const expression = createPropertyExpression(layer.paint[property], latest.paint_line[property]);
      assert.equal(expression.result, "success");
      return expression.value.evaluate({ zoom }, { type: 2, properties });
    };
    const color = (layer, properties) => evaluate(layer, "line-color", properties).toString();
    const expectedColor = value => {
      const expression = createPropertyExpression(value, latest.paint_line["line-color"]);
      return expression.value.evaluate({}, { type: 2, properties: {} }).toString();
    };
    for (const [highway, entry] of [["motorway", 0], ["primary", 1], ["residential", 2]]) {
      assert.equal(color(layers.roads, { highway, surface: "asphalt" }), expectedColor(roadLegend[entry][palette]));
      for (const surface of surfaceGroups[1].values) {
        assert.equal(color(layers.roads, { highway, surface }), expectedColor(surfaceGroups[1][palette]));
      }
      assert.equal(color(layers.roads, { highway }), expectedColor(surfaceGroups[2][palette]));
    }
    for (const grade of trackLegend) {
      const layer = ["grade1", "grade2"].includes(grade.value) ? layers["better-tracks"] : layers["other-tracks"];
      for (const surface of ["asphalt", "gravel", undefined]) {
        assert.equal(color(layer, { highway: "track", tracktype: grade.value, surface }),
          expectedColor(grade[palette]));
      }
    }
    assert.equal(new Set(trackLegend.map(grade => grade[palette])).size, 6);
    assert.equal(color(layers.paths, { highway: "path", surface: "gravel" }), expectedColor(pathLegend[palette]));
    for (const zoom of [4, 10, 13, 16]) {
      const width = (highway, surface) => evaluate(layers.roads, "line-width", { highway, surface }, zoom);
      for (const highway of ["primary", "secondary", "unclassified"]) {
        for (const surface of ["gravel", "asphalt", undefined]) {
          assert.equal(width(highway, surface), width(highway, "unpaved"));
        }
      }
      assert(width("primary", "gravel") > width("secondary", "gravel"));
      assert(width("secondary", "gravel") > width("unclassified", "gravel"));
    }
  }
});

test("country context uses source names and local fonts without remote resources", () => {
  for (const dark of [false, true]) {
    const style = mapStyle(origin + "/sample.pmtiles", dark, true, ["coastline", "places"]);
    assert.equal(style.glyphs, undefined);
    assert.equal(style.sprite, undefined);
    const byId = Object.fromEntries(style.layers.map(layer => [layer.id, layer]));
    assert.equal(byId.coastline["source-layer"], "coastline");
    assert.deepEqual(byId["place-names"].layout["text-field"], ["get", "name"]);
    assert.deepEqual(byId["road-names"].layout["text-field"], ["get", "name"]);
    assert.deepEqual(byId["place-names"].layout["text-font"], ["sans-serif"]);
    assert.equal(byId["road-names"].minzoom, 14);
    assert.equal(byId.roads.paint["line-color"].at(-1),
      surfaceGroups.at(-1)[dark ? "dark" : "light"]);
  }
  const old = mapStyle(origin + "/sample.pmtiles");
  assert(!old.layers.some(layer => layer.id === "place-names" || layer.id === "coastline"));
});

test("resource guard rejects other origins and non-HTTP resources", () => {
  assert.deepEqual(localMapRequest("/tile", origin), { url: origin + "/tile" });
  for (const url of ["https://example.com/font", "http://127.0.0.1:8002/route",
    "http://localhost.example.com:8765/tile", "file:///tmp/tile", "data:text/plain,x"]) {
    assert.throws(() => localMapRequest(url, origin), /Non-local/);
  }
});

test("preview reports which startup step failed instead of hiding the cause", async t => {
  const status = { dataset: {}, textContent: "Loading local map…" };
  const headerError = new Error("Synthetic archive range failure");
  // Simulate an archive read failure without opening a browser or socket.
  globalThis.document = { querySelector: () => status };
  globalThis.location = { origin };
  globalThis.maplibregl = { addProtocol() {} };
  globalThis.pmtiles = {
    Protocol: class { add() {} },
    PMTiles: class { async getHeader() { throw headerError; } },
  };
  t.mock.method(console, "error", () => {});
  try {
    await import("./preview.mjs");
    assert.equal(status.dataset.loadError, "reading PMTiles header");
    assert.match(status.textContent, /reading PMTiles header.*Synthetic archive range failure/);
    assert.equal(console.error.mock.callCount(), 1);
  } finally {
    for (const name of ["document", "location", "maplibregl", "pmtiles"]) {
      delete globalThis[name];
    }
  }
});

test("range parser handles valid ranges and rejects malformed or multiple ranges", () => {
  assert.equal(parseRange(undefined, 20), null);
  assert.deepEqual(parseRange("bytes=2-5", 20), { start: 2, end: 5 });
  assert.deepEqual(parseRange("bytes=2-", 20), { start: 2, end: 19 });
  assert.deepEqual(parseRange("bytes=-3", 20), { start: 17, end: 19 });
  assert.deepEqual(parseRange("bytes=18-80", 20), { start: 18, end: 19 });
  for (const range of ["bytes=-0", "bytes=-", "bytes=21-", "bytes=4-2",
    "bytes=0-1,4-5", "bytes=99999999999999999-", "items=0-1"]) {
    assert.equal(parseRange(range, 20), false);
  }
});

test("server handler streams only requested bytes and denies arbitrary paths", async t => {
  // Invoke the actual handler without binding a socket (restricted CI environments).
  // Use a public source file as a byte fixture; this is not a PMTiles decoder test.
  const path = fileURLToPath(new URL("./schema.yml", import.meta.url));
  const expected = await readFile(path);
  const server = previewServer(path);
  async function send(url, range, method = "GET", activeServer = server) {
    const chunks = [];
    const response = new Writable({
      write(chunk, encoding, callback) {
        chunks.push(chunk);
        callback();
      },
    });
    response.headers = {};
    response.setHeader = (name, value) => { response.headers[name] = value; };
    response.writeHead = (status, headers) => {
      response.statusCode = status;
      Object.assign(response.headers, headers);
      return response;
    };
    const finished = once(response, "finish");
    activeServer.emit("request", { method, url, headers: { range } }, response);
    await finished;
    return { status: response.statusCode, headers: response.headers, body: Buffer.concat(chunks) };
  }
  const page = await send("/");
  const trackedPage = await send("/?utm_source=chatgpt.com");
  assert.equal(page.status, 200);
  assert.equal(trackedPage.status, 200);
  assert.deepEqual(trackedPage.body, page.body);
  assert.equal((await send("/preview.mjs?v=1")).status, 200);
  assert.equal((await send("/../schema.yml?utm_source=chatgpt.com")).status, 404);
  assert.equal((await send("/%2e%2e/schema.yml?utm_source=chatgpt.com")).status, 404);
  assert.equal((await send("/mml-barrier.geojson?utm_source=chatgpt.com")).status, 404);
  assert.equal((await send("/?file=../schema.yml")).status, 200);
  assert.deepEqual((await send("/?file=../schema.yml")).body, page.body);
  const partial = await send("/sample.pmtiles", "bytes=5-12");
  assert.equal(partial.status, 206);
  assert.equal(partial.headers["Content-Range"], `bytes 5-12/${expected.length}`);
  assert.equal(partial.headers["Content-Length"], 8);
  assert.deepEqual(partial.body, expected.subarray(5, 13));
  const csp = partial.headers["Content-Security-Policy"];
  assert.match(csp, /(?:^|; )script-src 'self';/);
  assert.doesNotMatch(csp, /unsafe-eval/);
  const head = await send("/sample.pmtiles", undefined, "HEAD");
  assert.equal(head.status, 200);
  assert.equal(head.headers["Content-Length"], expected.length);
  assert.equal(head.body.length, 0);
  assert.equal((await send("/sample.pmtiles", "bytes=999999-")).status, 416);
  assert.equal((await send("/../schema.yml")).status, 404);
  assert.equal((await send("/%2e%2e/schema.yml")).status, 404);
  assert.equal((await send("/sample.pmtiles", undefined, "POST")).status, 405);
  assert.equal((await send("/qa.geojson")).status, 404);
  assert.equal((await send("/terrain.json")).body.toString(), "null");
  assert.equal((await send("/barrier-pilot.geojson")).body.toString(), "null");
  const barrierFixture = Buffer.from('{"type":"FeatureCollection","features":[]}');
  const barrierServer = previewServer(path, null, null, null, barrierFixture);
  const barrierResponse = await send("/barrier-pilot.geojson", undefined, "GET", barrierServer);
  assert.equal(barrierResponse.status, 200);
  assert.equal(barrierResponse.headers["Cache-Control"], "no-store");
  assert.deepEqual(barrierResponse.body, barrierFixture);
  assert.equal((await send("/barrier-pilot.geojson", undefined, "HEAD", barrierServer)).body.length, 0);
  assert.equal((await send("/barrier-pilot.geojson", undefined, "POST", barrierServer)).status, 405);
  assert.equal((await send("/mml_barrier.geojson", undefined, "GET", barrierServer)).status, 404);
  assert.equal((await send("/pavement-pilot.geojson")).body.toString(), "null");
  const pavementFixture = Buffer.from('{"type":"FeatureCollection","features":[]}');
  const pavementServer = previewServer(path, null, null, null, null, null, null, pavementFixture);
  const pavementResponse = await send("/pavement-pilot.geojson", undefined, "GET", pavementServer);
  assert.equal(pavementResponse.status, 200);
  assert.equal(pavementResponse.headers["Cache-Control"], "no-store");
  assert.deepEqual(pavementResponse.body, pavementFixture);
  assert.equal((await send("/pavement-pilot.geojson", undefined, "HEAD", pavementServer)).body.length, 0);
  assert.equal((await send("/pavement-pilot.geojson", undefined, "POST", pavementServer)).status, 405);
  assert.equal((await send("/download-manifest.json", undefined, "GET", pavementServer)).status, 404);
  assert.equal((await send("/digiroad.json")).body.toString(), "null");
  assert.equal((await send("/digiroad.pmtiles")).status, 404);
  assert.equal((await send("/contours.geojson")).status, 404);
  const cache = await mkdtemp(join(tmpdir(), "trackatlas-qa-test-"));
  t.after(() => rm(cache, { recursive: true, force: true }));
  const fixture = '{"type":"FeatureCollection","features":[]}';
  await writeFile(join(cache, "qa.geojson"), fixture);
  await writeFile(join(cache, "digiroad-surface.geojson"), fixture);
  await writeFile(join(cache, "not-public.json"), "not exposed");
  await writeFile(join(cache, "terrain.json"), '{}');
  await writeFile(join(cache, "contours.geojson"), fixture);
  await writeFile(join(cache, "contours.pmtiles"), expected);
  await writeFile(join(cache, "digiroad.json"), "{}");
  await writeFile(join(cache, "digiroad.pmtiles"), expected);
  assert.equal((await send("/hillshade.json")).body.toString(), "null");
  assert.equal((await send("/hillshade.pmtiles")).status, 404);
  assert.equal((await send("/orthophoto.json")).status, 404);
  assert.equal((await send("/orthophoto.pmtiles")).status, 404);
  await writeFile(join(cache, "hillshade.json"), '{}');
  await writeFile(join(cache, "hillshade.pmtiles"), expected);
  await writeFile(join(cache, "source.tif"), expected);
  const hillshadeServer = previewServer(path, null, null, null, null, cache);
  assert.equal((await send("/hillshade.json", undefined, "GET", hillshadeServer)).body.toString(), "{}");
  const hillshadeRange = await send("/hillshade.pmtiles", "bytes=1-7", "GET", hillshadeServer);
  assert.equal(hillshadeRange.status, 206);
  assert.deepEqual(hillshadeRange.body, expected.subarray(1, 8));
  assert.equal((await send("/source.tif", undefined, "GET", hillshadeServer)).status, 404);
  const countryServer = previewServer(path, null, cache, cache);
  const digiroadRange = await send("/digiroad.pmtiles", "bytes=1-7", "GET", countryServer);
  assert.equal(digiroadRange.status, 206);
  assert.deepEqual(digiroadRange.body, expected.subarray(1, 8));
  assert.equal((await send("/digiroad.json", undefined, "GET", countryServer)).body.toString(), "{}");
  assert.equal((await send("/roads.gpkg", undefined, "GET", countryServer)).status, 404);
  const qaServer = previewServer(path, cache, cache);
  const terrainRange = await send("/contours.pmtiles", "bytes=1-7", "GET", qaServer);
  assert.equal(terrainRange.status, 206);
  assert.deepEqual(terrainRange.body, expected.subarray(1, 8));
  assert.equal((await send("/contours.pmtiles")).status, 404);
  assert.equal((await send("/terrain.json", undefined, "GET", qaServer)).body.toString(), "{}");
  assert.equal((await send("/contours.geojson", undefined, "GET", qaServer)).body.toString(), fixture);
  for (const url of ["/qa.geojson", "/digiroad-surface.geojson"]) {
    const data = await send(url, undefined, "GET", qaServer);
    assert.equal(data.status, 200);
    assert.equal(data.headers["Cache-Control"], "no-store");
    assert.equal(data.body.toString(), fixture);
  }
  const qaPage = await send("/", undefined, "GET", qaServer);
  assert.match(qaPage.body.toString(), /Tervakoski/);
  assert.equal((await send("/not-public.json", undefined, "GET", qaServer)).status, 404);
});

test("country borders are optional for older archives and visible above land in both themes", () => {
  for (const dark of [false, true]) {
    const style = mapStyle(origin + "/sample.pmtiles", dark, true, ["country_boundaries"]);
    const ids = style.layers.map(layer => layer.id);
    const boundary = style.layers.find(layer => layer.id === "country-boundaries");
    assert.equal(boundary["source-layer"], "country_boundaries");
    assert.deepEqual(boundary.filter, ["==", ["get", "boundary"], "administrative"]);
    const halo = style.layers.find(layer => layer.id === "country-boundary-halo");
    assert(ids.indexOf("water") < ids.indexOf("country-boundary-halo"));
    assert(ids.indexOf("country-boundary-halo") < ids.indexOf("country-boundaries"));
    assert(boundary.paint["line-width"][4] >= 3);
    assert(halo.paint["line-width"][4] > boundary.paint["line-width"][4]);
    assert.equal(boundary.paint["line-dasharray"], undefined);
    assert.deepEqual(validateStyleMin(style), []);
    assert(ids.indexOf("country-boundaries") < ids.indexOf("roads"));
    assert(!mapStyle(origin + "/sample.pmtiles", dark).layers.some(layer => layer.id === "country-boundaries"));
  }
});

test("optional KM10 contours respect themes, visibility and layer ordering", async () => {
  const { addTerrainStyle } = await import("./terrain.mjs");
  const { enrichmentStyle } = await import("./enrichment-style.mjs");
  for (const dark of [false, true]) {
    for (const visible of [false, true]) {
      const styles = [
        mapStyle(origin + "/sample.pmtiles", dark),
        enrichmentStyle(origin + "/sample.pmtiles", dark, true, [], { mode: "enriched", condition: true }),
      ];
      for (const base of styles) {
        const style = addTerrainStyle(base, { delivered: "2026-12-29" }, dark, visible);
        assert.deepEqual(validateStyleMin(style), []);
        assert.equal(style.sources.terrain.data, "/contours.geojson");
        const ids = style.layers.map(layer => layer.id);
        for (const layer of style.layers.filter(layer => layer.source === "terrain")) {
          assert.equal(layer.layout.visibility, visible ? "visible" : "none");
          assert(ids.indexOf(layer.id) < ids.indexOf("water"));
          assert(ids.indexOf(layer.id) > ids.indexOf("land"));
        }
      }
    }
  }
  assert(!addTerrainStyle(mapStyle(origin + "/sample.pmtiles"), null, false).sources.terrain);
});

test("national terrain is a separate local PMTiles source with independent styles", async () => {
  const { addTerrainStyle, isTerrainArchiveRequest } = await import("./terrain.mjs");
  const terrain = { format: "pmtiles", region: "Finland", snapshot: 2019, retrieved: "2026-12-29" };
  for (const dark of [true, false]) {
    const style = addTerrainStyle(mapStyle(origin + "/sample.pmtiles", dark), terrain, dark, false);
    assert.deepEqual(validateStyleMin(style), []);
    assert.equal(style.sources.terrain.type, "vector");
    assert.equal(style.sources.terrain.url, "pmtiles://" + origin + "/contours.pmtiles");
    for (const layer of style.layers.filter(layer => layer.source === "terrain")) {
      assert.equal(layer["source-layer"], "contours");
      assert.equal(layer.layout.visibility, "none");
    }
  }
  assert(isTerrainArchiveRequest("pmtiles://" + origin + "/contours.pmtiles", origin, terrain));
  assert(isTerrainArchiveRequest("pmtiles://" + origin + "/contours.pmtiles/13/4/5", origin, terrain));
  assert(!isTerrainArchiveRequest("pmtiles://https://example.org/contours.pmtiles", origin, terrain));
  assert(!isTerrainArchiveRequest("pmtiles://" + origin + "/contours.pmtiles-other", origin, terrain));
  assert(!isTerrainArchiveRequest("pmtiles://" + origin + "/contours.pmtiles", origin, null));
});
