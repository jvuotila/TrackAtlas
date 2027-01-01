import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { PMTiles, zxyToTileId } from "pmtiles";
import { addHillshadeStyle, isHillshadeArchiveRequest, validateHillshadeManifest } from "./hillshade.mjs";
import { mapStyle } from "./style.mjs";
import { addTerrainStyle } from "./terrain.mjs";
import { addDigiroadStyle } from "./digiroad.mjs";
import { validateHillshadeCache } from "./serve.mjs";

const origin = "http://127.0.0.1:8765";
const bounds = [24.40, 60.68, 24.91, 60.87];
const manifest = resolution => ({schema: 1, status: "regional-preview", format: "pmtiles",
  source: "Maanmittauslaitos Rinnevarjoste", license: "https://creativecommons.org/licenses/by/4.0/", delivered: "2027-01-01", resolution_m: resolution,
  bounds, tile_size: 256, min_zoom: 8, max_zoom: resolution === 8 ? 13 : 11,
  archive: {bytes: 500, sha256: "a".repeat(64)}});

test("optional hillshade is a separate raster above land and below all other overlays", () => {
  for (const resolution of [8, 32]) for (const dark of [false, true]) for (const visible of [false, true]) {
    const base = mapStyle(origin + "/sample.pmtiles", dark, true, ["barriers", "places"]);
    assert.equal(addHillshadeStyle(base, null, dark, visible), base);
    assert.equal(base.sources.hillshade, undefined);
    const data = validateHillshadeManifest(manifest(resolution));
    const originalRoad = structuredClone(base.layers.find(layer => layer.id === "roads"));
    const style = addDigiroadStyle(addTerrainStyle(addHillshadeStyle(base, data, dark, visible),
      {delivered: data.delivered}, dark, true), {}, dark, {surface: true, condition: true, coverage: false});
    assert.deepEqual(validateStyleMin(style), []);
    const ids = style.layers.map(layer => layer.id);
    assert.equal(ids.indexOf("hillshade"), ids.indexOf("land") + 1);
    for (const id of ["water", "contours-major", "roads", "digiroad-condition", "place-names", "barrier-overview"]) {
      assert(ids.indexOf("hillshade") < ids.indexOf(id));
    }
    assert.deepEqual(style.layers.find(layer => layer.id === "roads"), originalRoad);
    assert.equal(style.sources.hillshade.type, "raster");
    assert.equal(style.sources.hillshade.tileSize, 256);
    assert.equal(style.sources.hillshade.maxzoom, data.max_zoom);
    assert.match(style.sources.hillshade.attribution, /href="https:\/\/creativecommons\.org\/licenses\/by\/4\.0\/">CC BY 4.0/);
    assert.equal(style.layers.find(layer => layer.id === "hillshade").layout.visibility, visible ? "visible" : "none");
    assert.equal(isHillshadeArchiveRequest(style.sources.hillshade.url, origin, data), true);
    assert.equal(isHillshadeArchiveRequest(style.sources.hillshade.url + "/13/1/1", origin, data), true);
    assert.equal(isHillshadeArchiveRequest(style.sources.hillshade.url, origin, null), false);
    assert.equal(isHillshadeArchiveRequest("pmtiles://https://example.test/hillshade.pmtiles", origin, data), false);
  }
});

test("manifest rejects wrong resolution, external inputs, excessive archive and zoom mismatch", () => {
  for (const bad of [{resolution_m: 2}, {source: "https://example.test"}, {license: "https://example.test"}, {bounds: [19,60,32,70]},
    {max_zoom: 16}, {tile_size: 512}, {archive: {bytes: 1e9, sha256: "a".repeat(64)}}]) {
    assert.throws(() => validateHillshadeManifest({...manifest(8), ...bad}));
  }
});

// A minimal synthetic readable PNG PMTiles archive, not real MML imagery.
function rasterFixture(data) {
  const tile = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAQAAAAEAAQAAAAB0CZXLAAAANUlEQVR42u3KoQEAAAgDoOn/P+sHZgNkanLrCIIgCIIgCIIgCIIgCIIgCIIgCIIgCIIgvA4LAt8C/7gxw98AAAAASUVORK5CYII=", "base64");
  const entries = [];
  for (let z = data.min_zoom; z <= data.max_zoom; z++) {
    const x = Math.floor((24.65 + 180) / 360 * 2 ** z);
    const y = Math.floor((1 - Math.asinh(Math.tan(60.77 * Math.PI / 180)) / Math.PI) / 2 * 2 ** z);
    entries.push({z, x, y, id: zxyToTileId(z, x, y)});
  }
  const directory = [];
  function varint(value) {
    while (value >= 128) { directory.push(value % 128 + 128); value = Math.floor(value / 128); }
    directory.push(value);
  }
  varint(entries.length);
  entries.forEach((entry, i) => varint(entry.id - (i ? entries[i - 1].id : 0)));
  entries.forEach(() => varint(1)); // run length
  entries.forEach(() => varint(tile.length));
  entries.forEach(() => varint(1)); // reuse the same tile bytes at offset 0
  const header = Buffer.alloc(127);
  header.write("PMTiles"); header[7] = 3;
  const metadata = Buffer.from("{}");
  const values = [127, directory.length, 127 + directory.length, metadata.length,
    127 + directory.length + metadata.length, 0, 127 + directory.length + metadata.length,
    tile.length, entries.length, entries.length, 1];
  values.forEach((value, i) => header.writeBigUInt64LE(BigInt(value), 8 + i * 8));
  header[96] = 1; header[97] = 1; header[98] = 1; header[99] = 2;
  header[100] = data.min_zoom; header[101] = data.max_zoom;
  data.bounds.forEach((value, i) => header.writeInt32LE(Math.round(value * 1e7), 102 + i * 4));
  return {bytes: Buffer.concat([header, Buffer.from(directory), metadata, tile]), tile, entries};
}

test("real PMTiles reader decodes a synthetic raster and local cache refuses corrupt archives", async t => {
  const cache = await mkdtemp(join(tmpdir(), "trackatlas-hillshade-test-"));
  t.after(() => rm(cache, {recursive: true, force: true}));
  const data = manifest(32);
  const {bytes, tile, entries} = rasterFixture(data);
  data.archive = {bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex")};
  await writeFile(join(cache, "hillshade.json"), JSON.stringify(data));
  const path = join(cache, "hillshade.pmtiles");
  await writeFile(path, bytes);
  await validateHillshadeCache(cache);
  const archive = new PMTiles({getKey: () => "synthetic", async getBytes(offset, length) {
    const slice = Uint8Array.from(bytes.subarray(offset, offset + length));
    return {data: slice.buffer};
  }});
  for (const {z, x, y} of entries) {
    assert.deepEqual(Buffer.from((await archive.getZxy(z, x, y)).data), tile);
  }
  const changed = Buffer.from(bytes); changed[changed.length - 1] ^= 1;
  await writeFile(path, changed);
  await assert.rejects(validateHillshadeCache(cache), /checksum/);
  changed[99] = 1; // MVT is not a grayscale raster, even with a matching digest.
  data.archive.sha256 = createHash("sha256").update(changed).digest("hex");
  await writeFile(join(cache, "hillshade.json"), JSON.stringify(data));
  await writeFile(path, changed);
  await assert.rejects(validateHillshadeCache(cache), /PNG manifest/);
});


test("Finland candidate is limited to 32 m and the fixed national bounds", () => {
  const data = {...manifest(32), status: "finland-preview",
    bounds: [19.0, 59.4, 31.7, 70.2],
    archive: {bytes: 600_000_000, sha256: "a".repeat(64)}};
  assert.equal(validateHillshadeManifest(data), data);
  for (const bad of [{resolution_m: 8}, {bounds}, {max_zoom: 13},
    {archive: {bytes: 3 * 1024 ** 3, sha256: "a".repeat(64)}}]) {
    assert.throws(() => validateHillshadeManifest({...data, ...bad}));
  }
  assert.throws(() => validateHillshadeManifest({...data, status: "regional-preview"}));
});
