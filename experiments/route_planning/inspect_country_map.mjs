// Read only the requested ranges from a public PMTiles file, not the whole map.
import assert from "node:assert/strict";
import { open } from "node:fs/promises";
import { PMTiles, TileType } from "pmtiles";
import { VectorTile } from "@mapbox/vector-tile";
import Pbf from "pbf";

const locations = [
  ["Helsinki", 24.9384, 60.1699],
  ["Tampere", 23.7610, 61.4978],
  ["Joensuu", 29.7636, 62.6010],
  ["Rovaniemi", 25.7294, 66.5039],
  ["Nuuksio", 24.56, 60.29],
  ["Inari", 27.0270, 68.9060],
];

function tileCoordinates(lon, lat, zoom) {
  const scale = 2 ** zoom;
  return [
    Math.floor((lon + 180) / 360 * scale),
    Math.floor((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * scale),
  ];
}

const filePath = process.argv[2];
if (!filePath) throw new Error("Usage: node inspect_country_map.mjs finland.pmtiles");
const file = await open(filePath, "r");
try {
  const { size } = await file.stat();
  const archive = new PMTiles({
    getKey: () => filePath,
    async getBytes(offset, length) {
      assert(offset >= 0 && length >= 0 && offset < size, "Invalid archive range");
      const data = new Uint8Array(Math.min(length, size - offset));
      const { bytesRead } = await file.read(data, 0, data.length, offset);
      assert.equal(bytesRead, data.length, "Incomplete archive read");
      return { data: data.buffer };
    },
  });
  const header = await archive.getHeader();
  assert.equal(header.specVersion, 3);
  assert.equal(header.tileType, TileType.Mvt);
  assert.equal(header.minZoom, 4);
  assert.equal(header.maxZoom, 16);
  assert(header.numAddressedTiles > 0);
  assert(header.tileDataOffset + header.tileDataLength <= size, "Truncated archive");
  const metadata = await archive.getMetadata();
  assert.match(metadata.attribution, /OpenStreetMap/);
  assert.equal(metadata.name, "trackatlas-country");
  assert(["3", "4", "5"].includes(metadata.version), "Unsupported country schema");
  if (process.argv.includes("--expect-v5")) assert.equal(metadata.version, "5");
  if (process.argv.includes("--expect-v4")) assert.equal(metadata.version, "4");
  assert.equal(metadata["planetiler:version"], "0.12.0");
  const layers = metadata.vector_layers.map(layer => layer.id);
  for (const layer of ["roads", "barriers", "land", "water", "coastline", "places"]) {
    assert(layers.includes(layer), `Missing layer: ${layer}`);
  }
  if (["4", "5"].includes(metadata.version)) assert(layers.includes("country_boundaries"), "Missing country boundaries");
  const samples = [];
  const surfaces = new Set();
  const roadTypes = new Set();
  let barrierCount = 0;
  for (const [name, lon, lat] of locations) {
    for (const zoom of [4, 6, 8, 10, 12, 16]) {
      const [x, y] = tileCoordinates(lon, lat, zoom);
      let roadCount = 0;
      let barriers = 0;
      let water = 0;
      let land = 0;
      let coastline = 0;
      let namedPlaces = 0;
      let countryBoundaries = 0;
      // A town center or a forest sample may fall just inside an empty tile.
      // Inspect a bounded neighborhood at detail zooms rather than demand
      // that an arbitrary center coordinate lies on a road.
      const radius = zoom <= 8 ? 0 : 1;
      for (let dx = -radius; dx <= radius; dx++) {
        for (let dy = -radius; dy <= radius; dy++) {
          const result = await archive.getZxy(zoom, x + dx, y + dy);
          if (!result) continue;
          const tile = new VectorTile(new Pbf(new Uint8Array(result.data)));
          const roads = tile.layers.roads;
          roadCount += roads?.length ?? 0;
          for (let index = 0; index < (roads?.length ?? 0); index++) {
            const { highway, surface } = roads.feature(index).properties;
            if (highway) roadTypes.add(highway);
            if (surface) surfaces.add(surface);
          }
          barriers += tile.layers.barriers?.length ?? 0;
          water += tile.layers.water?.length ?? 0;
          land += tile.layers.land?.length ?? 0;
          coastline += tile.layers.coastline?.length ?? 0;
          const boundaries = tile.layers.country_boundaries;
          for (let index = 0; index < (boundaries?.length ?? 0); index++) {
            if (boundaries.feature(index).properties.boundary === "administrative") countryBoundaries++;
          }
          const places = tile.layers.places;
          for (let index = 0; index < (places?.length ?? 0); index++) {
            if (places.feature(index).properties.name) namedPlaces++;
          }
        }
      }
      assert(roadCount > 0, `No roads near ${name} z${zoom}`);
      barrierCount += barriers;
      samples.push({ name, zoom, roads: roadCount, barriers, water, land, coastline, namedPlaces, countryBoundaries });
    }
  }
  const overview = samples.filter(sample => sample.zoom === 4);
  assert(overview.some(sample => sample.water > 0), "No water at country overview");
  assert(overview.some(sample => sample.land > 0), "No land at country overview");
  assert(overview.some(sample => sample.coastline > 0), "No coastline at country overview");
  assert(overview.some(sample => sample.namedPlaces > 0), "No named cities at country overview");
  if (["4", "5"].includes(metadata.version)) assert(overview.some(sample => sample.countryBoundaries > 0), "No administrative country boundaries at overview");
  // Overview tiles span hundreds of kilometres. A western maritime line
  // alone used to pass the check even when the eastern border was missing.
  const borderSamples = [];
  if (layers.includes("country_boundaries")) {
    for (const [name, lon, lat] of [
      ["Vaalimaa", 27.86, 60.60],
      ["Vartius", 29.98, 64.53],
      ["Raja-Jooseppi", 28.48, 68.48],
      ["Tornio", 24.15, 65.85],
    ]) {
      const zoom = 10;
      const [x, y] = tileCoordinates(lon, lat, zoom);
      let count = 0;
      for (let dx = -1; dx <= 1; dx++) {
        for (let dy = -1; dy <= 1; dy++) {
          const result = await archive.getZxy(zoom, x + dx, y + dy);
          if (!result) continue;
          const tile = new VectorTile(new Pbf(new Uint8Array(result.data)));
          const boundaries = tile.layers.country_boundaries;
          for (let i = 0; i < (boundaries?.length ?? 0); i++) {
            const feature = boundaries.feature(i);
            if (feature.type === 2 && feature.properties.boundary === "administrative") count++;
          }
        }
      }
      borderSamples.push({ name, zoom, count });
      if (metadata.version === "5") assert(count > 0, `Missing national boundary near ${name}`);
    }
  }
  assert(barrierCount > 0, "No barriers in sampled area");
  assert(surfaces.has("asphalt") || surfaces.has("paved"), "No paved surface sampled");
  assert(surfaces.has("gravel") || surfaces.has("fine_gravel"), "No gravel sampled");
  assert(roadTypes.has("track"), "No tracks sampled");
  assert(roadTypes.has("path"), "No paths sampled");
  console.log(JSON.stringify({
    bytes: size, header, layers, samples, borderSamples,
    generatorVersion: metadata["planetiler:version"],
    replicationTimestamp: metadata["planetiler:osm:osmosisreplicationtime"] ===
      "1970-01-01T00:00:00Z" ? null : metadata["planetiler:osm:osmosisreplicationtime"] ?? null,
    replicationSequence: metadata["planetiler:osm:osmosisreplicationseq"] ?? null,
    surfaces: [...surfaces].sort(),
    roadTypes: [...roadTypes].sort(), sampledBarrierOccurrences: barrierCount,
  }, null, 2));
} finally {
  await file.close();
}
