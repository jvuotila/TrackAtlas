// Decode geographically distributed public Digiroad tiles without loading the archive.
import assert from "node:assert/strict";
import { open } from "node:fs/promises";
import { PMTiles, TileType } from "pmtiles";
import { VectorTile } from "@mapbox/vector-tile";
import Pbf from "pbf";

const path = process.argv[2];
const reconciled = process.argv.includes("--reconciled");
if (!path) throw new Error("Usage: node inspect_country_digiroad.mjs digiroad.pmtiles");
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
  assert.equal(header.minZoom, 10);
  assert.equal(header.maxZoom, 14);
  assert(header.numAddressedTiles > 0);
  assert(header.tileDataOffset + header.tileDataLength <= size);
  const metadata = await archive.getMetadata();
  assert.equal(metadata.name, "trackatlas-finland-digiroad");
  assert.match(metadata.attribution, /Digiroad/);
  assert(metadata.vector_layers.some(layer => layer.id === "digiroad"));
  if (reconciled) assert(metadata.vector_layers.some(layer => layer.id === "reconciled"));
  const locations = [
    ["Helsinki", 24.94, 60.17], ["Tervakoski", 24.63, 60.81],
    ["Tampere", 23.76, 61.50], ["Joensuu", 29.76, 62.60],
    ["Rovaniemi", 25.73, 66.50], ["Inari", 27.03, 68.91],
  ];
  const samples = [];
  let wholeWays = 0;
  const counts = { added: 0, conflict: 0, condition: 0, width: 0 };
  for (const [name, lon, lat] of locations) {
    for (const zoom of [10, 12, 14]) {
      const scale = 2 ** zoom;
      const x = Math.floor((lon + 180) / 360 * scale);
      const y = Math.floor((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * scale);
      let count = 0;
      const radius = zoom === 12 ? 1 : 0;
      for (let dx = -radius; dx <= radius; dx++) {
        for (let dy = -radius; dy <= radius; dy++) {
          const result = await archive.getZxy(zoom, x + dx, y + dy);
          if (!result) continue;
          const tile = new VectorTile(new Pbf(new Uint8Array(result.data)));
          if (reconciled) {
            const whole = tile.layers.reconciled;
            for (let i = 0; i < (whole?.length ?? 0); i++) {
              const feature = whole.feature(i);
              assert.equal(feature.type, 2);
              assert.match(feature.properties.osm_id, /^w[0-9]+$/);
              assert(["paved", "unpaved"].includes(feature.properties.candidate_surface));
              assert([0, 1, 2, 3].includes(feature.properties.width_class ?? 0));
              wholeWays++;
            }
          }
          const layer = tile.layers.digiroad;
          for (let i = 0; i < (layer?.length ?? 0); i++) {
            const feature = layer.feature(i);
            const p = feature.properties;
            assert.equal(feature.type, 2);
            assert.match(p.osm_id, /^w[0-9]+$/);
            assert(["paved", "unpaved", "unknown"].includes(p.candidate_surface));
            assert(["added", "conflict", "unchanged"].includes(p.surface_change));
            if (p.surface_change === "added") {
              assert.equal(p.osm_surface_group, "unknown");
              assert.notEqual(p.candidate_surface, "unknown");
              counts.added++;
            }
            if (p.surface_change === "conflict") {
              assert.equal(p.candidate_surface, "unknown");
              counts.conflict++;
            }
            if (p.condition) {
              assert([1, 2, 3, 4, 5].includes(p.condition));
              counts.condition++;
            }
            if (p.width_cm) {
              assert(Number.isInteger(p.width_cm) && p.width_cm > 0);
              counts.width++;
            }
            assert(p.matched_sources);
            count++;
          }
        }
      }
      if (zoom === 12) assert(count > 0, `Missing road enrichment near ${name}`);
      samples.push({ name, zoom, count });
    }
  }
  assert(counts.added && counts.condition && counts.width, "Missing sampled supplemental attributes");
  if (reconciled) assert(wholeWays > 0, "No sampled complete-way display features");
  console.log(JSON.stringify({ wholeWays, bytes: size, tiles: header.numAddressedTiles, samples, counts }));
} finally {
  await file.close();
}
