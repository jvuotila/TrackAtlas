import { PMTiles } from "pmtiles";
import { open } from "node:fs/promises";
import { VectorTile } from "@mapbox/vector-tile";
import Pbf from "pbf";

// Representative geographic samples, not a substitute for visual review.
const samples = {
  sea: [
    ["Baltic Sea", 21, 59, true],
    ["Gulf of Bothnia", 20.5, 63.5, true],
    ["Tervakoski", 24.63, 60.81, false],
    ["Lake Päijänne", 25.5, 61.5, false],
  ],
  relief: [
    ["Tervakoski", 24.63, 60.81, 1],
    ["Halti", 21.273, 69.307, 6],
    ["Rovaniemi", 25.73, 66.5, 0],
    ["Outside Finland", 15, 57, null],
  ],
};

function contains(x, y, rings) {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const a = ring[i], b = ring[j];
      if ((a.y > y) !== (b.y > y) && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) {
        inside = !inside;
      }
    }
  }
  return inside;
}

async function sampleAt(tiles, kind, longitude, latitude) {
  const zoom = kind === "sea" ? 12 : 10;
  const scale = 2 ** zoom;
  const x = (longitude + 180) / 360 * scale;
  const y = (1 - Math.asinh(Math.tan(latitude * Math.PI / 180)) / Math.PI) / 2 * scale;
  const tile = await tiles.getZxy(zoom, Math.floor(x), Math.floor(y));
  if (!tile) return [];
  const layer = new VectorTile(new Pbf(new Uint8Array(tile.data))).layers[kind];
  const values = [];
  if (layer) {
    for (let i = 0; i < layer.length; i++) {
      const feature = layer.feature(i);
      if (contains((x % 1) * feature.extent, (y % 1) * feature.extent, feature.loadGeometry())) {
        values.push(kind === "sea" ? true : feature.properties.band);
      }
    }
  }
  return values;
}
const [filename, kind] = process.argv.slice(2);
const file = await open(filename, "r");
try {
  const tiles = new PMTiles({
    getKey: () => filename,
    async getBytes(offset, length) {
      const data = Buffer.alloc(length);
      const { bytesRead } = await file.read(data, 0, length, offset);
      return { data: data.buffer.slice(data.byteOffset, data.byteOffset + bytesRead) };
    },
  });
  const header = await tiles.getHeader();
  const metadata = await tiles.getMetadata();
  if (header.specVersion !== 3 || header.tileType !== 1 ||
      header.minZoom !== 4 || header.numAddressedTiles < 1 ||
      !metadata.vector_layers?.some(layer => layer.id === kind)) {
    throw new Error("Invalid terrain overlay");
  }
  for (const [label, longitude, latitude, expected] of samples[kind]) {
    const values = await sampleAt(tiles, kind, longitude, latitude);
    if (expected === false || expected === null ? values.length !== 0 : !values.includes(expected)) {
      throw new Error(`Unexpected ${kind} coverage at ${label}: ${values}`);
    }
    console.log(`${kind}: ${label} OK`);
  }
  console.log(kind, header.numAddressedTiles, "tiles");
} finally {
  await file.close();
}
