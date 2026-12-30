// Decode geographically distributed public terrain tiles without loading the archive.
import assert from "node:assert/strict";
import { open } from "node:fs/promises";
import { PMTiles, TileType } from "pmtiles";
import { VectorTile } from "@mapbox/vector-tile";
import Pbf from "pbf";
import { validateContourElevation } from "./terrain-validation.mjs";

const path = process.argv[2];
if (!path) throw new Error("Usage: node inspect_country_terrain.mjs contours.pmtiles");
const file = await open(path, "r");
try {
  const { size } = await file.stat();
  const archive = new PMTiles({
    getKey: () => path,
    async getBytes(offset, length) {
      assert(offset >= 0 && length >= 0 && offset < size);
      const data = new Uint8Array(Math.min(length, size - offset));
      const { bytesRead } = await file.read(data, 0, data.length, offset);
      assert.equal(bytesRead, data.length, "Incomplete archive read");
      return { data: data.buffer };
    },
  });
  const header = await archive.getHeader();
  assert.equal(header.specVersion, 3);
  assert.equal(header.tileType, TileType.Mvt);
  assert.equal(header.minZoom, 9);
  assert.equal(header.maxZoom, 14);
  assert(header.numAddressedTiles > 0);
  assert(header.tileDataOffset + header.tileDataLength <= size);
  const metadata = await archive.getMetadata();
  assert.equal(metadata.name, "trackatlas-finland-terrain");
  assert.match(metadata.attribution, /Maanmittauslaitos/);
  assert(metadata.vector_layers.some(layer => layer.id === "contours"));
  const locations = [
    ["Nuuksio", 24.56, 60.29], ["Tervakoski", 24.63, 60.81],
    ["Koli", 29.81, 63.10], ["Ruka", 29.15, 66.17],
    ["Inari", 27.03, 68.91], ["Kilpisjärvi", 20.79, 69.05],
    ["Turku", 22.27, 60.45], ["Ylläs", 24.23, 67.56],
  ];
  const samples = [];
  const levels = { major: 0, intermediate: 0, minor: 0 };
  for (const [name, lon, lat] of locations) {
    for (const zoom of [9, 11, 13]) {
      const scale = 2 ** zoom;
      const x = Math.floor((lon + 180) / 360 * scale);
      const y = Math.floor((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * scale);
      let count = 0;
      const radius = zoom === 13 ? 1 : 0;
      for (let dx = -radius; dx <= radius; dx++) {
        for (let dy = -radius; dy <= radius; dy++) {
          const result = await archive.getZxy(zoom, x + dx, y + dy);
          if (!result) continue;
          const layer = new VectorTile(new Pbf(new Uint8Array(result.data))).layers.contours;
          for (let i = 0; i < (layer?.length ?? 0); i++) {
            const feature = layer.feature(i);
            const elevation = feature.properties.elevation;
            assert.equal(feature.type, 2, "Contours must be lines");
            validateContourElevation(elevation, zoom, name);
            levels[elevation % 50 === 0 ? "major" : elevation % 10 === 0 ? "intermediate" : "minor"]++;
            count++;
          }
        }
      }
      if (zoom === 13) assert(count > 0, `Missing detail contours near ${name}`);
      samples.push({ name, zoom, count });
    }
  }
  assert(Object.values(levels).every(count => count > 0), "All contour classes must be represented");
  console.log(JSON.stringify({ bytes: size, tiles: header.numAddressedTiles, samples, levels }));
} finally {
  await file.close();
}
