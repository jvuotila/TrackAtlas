// Local preview only: derive small overview layers from the already installed archives.
import { open } from "node:fs/promises";
import { gzipSync } from "node:zlib";
import { PMTiles } from "pmtiles";
import { VectorTile } from "@mapbox/vector-tile";
import Pbf from "pbf";

async function withArchive(path, action) {
  const file = await open(path, "r");
  try {
    const { size } = await file.stat();
    const archive = new PMTiles({
      getKey: () => path,
      async getBytes(offset, length) {
        const data = new Uint8Array(Math.min(length, size - offset));
        const { bytesRead } = await file.read(data, 0, data.length, offset);
        if (bytesRead !== data.length) throw new Error("Incomplete overview archive read");
        return { data: data.buffer };
      },
    });
    return await action(archive);
  } finally { await file.close(); }
}

function tileBounds(bounds, zoom) {
  const scale = 2 ** zoom;
  const clamp = value => Math.max(0, Math.min(scale - 1, Math.floor(value)));
  const x = lon => clamp((lon + 180) / 360 * scale);
  const y = lat => clamp((1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * scale);
  return [x(bounds.minLon), y(bounds.maxLat), x(bounds.maxLon), y(bounds.minLat)];
}

export function overviewBarrier(feature, x, y, zoom) {
  if (feature.type !== 1) return null;
  // Ignore buffered copies in adjacent tiles. Use the actual tile owner.
  const points = feature.loadGeometry().flat();
  if (points.length !== 1 || points.some(p => p.x < 0 || p.y < 0 ||
      p.x >= feature.extent || p.y >= feature.extent)) return null;
  return feature.toGeoJSON(x, y, zoom);
}

export async function buildBarrierOverview(path) {
  const zoom = 12;
  const features = await withArchive(path, async archive => {
    const bounds = await archive.getHeader();
    const [west, north, east, south] = tileBounds(bounds, zoom);
    if ((east - west + 1) * (south - north + 1) > 100_000) {
      throw new Error("Overview exceeds regional preview tile limit");
    }
    const result = [];
    for (let x = west; x <= east; x++) {
      for (let y = north; y <= south; y++) {
        const tile = await archive.getZxy(zoom, x, y);
        if (!tile) continue;
        const layer = new VectorTile(new Pbf(new Uint8Array(tile.data))).layers.barriers;
        for (let i = 0; i < (layer?.length ?? 0); i++) {
          const feature = overviewBarrier(layer.feature(i), x, y, zoom);
          if (feature) result.push(feature);
        }
      }
    }
    return result;
  });
  const data = Buffer.from(JSON.stringify({ type: "FeatureCollection", features }));
  return { data, compressed: gzipSync(data), count: features.length };
}

// Use detailed, ID-bearing OSM points for metre-scale pilot associations.
// The z12 display overview deliberately remains unchanged.
export async function buildRegionalBarrierSource(path, bounds) {
  const [west, south, east, north] = bounds;
  if (bounds.length !== 4 || !bounds.every(Number.isFinite) ||
      !(19 <= west && west < east && east <= 32 && east - west <= 1 &&
        59 <= south && south < north && north <= 71 && north - south <= 1)) {
    throw new Error("Expected a bounded Finnish WGS84 pilot region (max 1° × 1°)");
  }
  const zoom = 16;
  const [firstX, firstY, lastX, lastY] = tileBounds({
    minLon: west, minLat: south, maxLon: east, maxLat: north,
  }, zoom);
  if ((lastX - firstX + 1) * (lastY - firstY + 1) > 20_000) {
    throw new Error("Detailed barrier export exceeds pilot tile budget");
  }
  return withArchive(path, async archive => {
    const header = await archive.getHeader();
    const metadata = await archive.getMetadata();
    if (header.maxZoom < zoom || !metadata.vector_layers?.some(layer => layer.id === "barriers")) {
      throw new Error("Expected a detailed public base archive with OSM barriers");
    }
    const features = [];
    const ids = new Set();
    for (let x = firstX; x <= lastX; x++) {
      for (let y = firstY; y <= lastY; y++) {
        const tile = await archive.getZxy(zoom, x, y);
        if (!tile) continue;
        const layer = new VectorTile(new Pbf(new Uint8Array(tile.data))).layers.barriers;
        for (let i = 0; i < (layer?.length ?? 0); i++) {
          const feature = overviewBarrier(layer.feature(i), x, y, zoom);
          if (!feature) continue;
          const [lon, lat] = feature.geometry.coordinates;
          if (lon < west || lon > east || lat < south || lat > north) continue;
          if (!Number.isSafeInteger(feature.id) || feature.id <= 0 || ids.has(feature.id)) {
            throw new Error("Detailed OSM barrier ID missing or repeated");
          }
          if (features.length >= 20_000) throw new Error("Regional barrier feature budget exceeded");
          ids.add(feature.id);
          features.push(feature);
        }
      }
    }
    return { type: "FeatureCollection", features };
  });
}

// MVT line commands: move to the first point, then delta-encoded line-to
// commands. Group by original condition class without inventing road geometry.
export function encodeConditionTile(groups, extent) {
  const pbf = new Pbf();
  pbf.writeMessage(3, (_, layer) => {
    layer.writeStringField(1, "condition");
    layer.writeStringField(3, "condition");
    layer.writeVarintField(5, extent);
    layer.writeVarintField(15, 2);
    for (let condition = 1; condition <= 5; condition++) {
      layer.writeMessage(4, (value, writer) => writer.writeVarintField(5, value), condition);
    }
    for (const [condition, lines] of groups) {
      if (!lines.length) continue;
      layer.writeMessage(2, (_, writer) => {
        writer.writePackedVarint(2, [0, condition - 1]);
        writer.writeVarintField(3, 2);
        const geometry = [];
        const zigzag = value => value >= 0 ? 2 * value : -2 * value - 1;
        let x = 0, y = 0;
        for (const line of lines) {
          if (line.length < 2) continue;
          geometry.push(9);
          for (let i = 0; i < line.length; i++) {
            if (i === 1) geometry.push((line.length - 1) * 8 + 2);
            const point = line[i];
            geometry.push(zigzag(point.x - x), zigzag(point.y - y));
            x = point.x; y = point.y;
          }
        }
        writer.writePackedVarint(4, geometry);
      });
    }
  }, null);
  return Buffer.from(pbf.finish());
}

export async function buildConditionOverviewTile(path, zoom, x, y) {
  if (![8, 9].includes(zoom) || !Number.isInteger(x) || !Number.isInteger(y) ||
      x < 0 || y < 0 || x >= 2 ** zoom || y >= 2 ** zoom) {
    throw new Error("Invalid condition overview tile");
  }
  const childZoom = 10;
  const factor = 2 ** (childZoom - zoom);
  const extent = 4096 * factor;
  const groups = new Map([5, 4, 3, 2, 1].map(value => [value, []]));
  await withArchive(path, async archive => {
    for (let dx = 0; dx < factor; dx++) {
      for (let dy = 0; dy < factor; dy++) {
        const tile = await archive.getZxy(childZoom, x * factor + dx, y * factor + dy);
        if (!tile) continue;
        const layer = new VectorTile(new Pbf(new Uint8Array(tile.data))).layers.digiroad;
        for (let i = 0; i < (layer?.length ?? 0); i++) {
          const feature = layer.feature(i);
          const lines = groups.get(feature.properties.condition);
          if (feature.type !== 2 || !lines) continue;
          for (const line of feature.loadGeometry()) {
            if (line.length < 2) continue;
            lines.push(line.map(point => ({
              x: Math.round(point.x * 4096 / feature.extent) + dx * 4096,
              y: Math.round(point.y * 4096 / feature.extent) + dy * 4096,
            })));
          }
        }
      }
    }
  });
  return encodeConditionTile(groups, extent);
}

export function conditionOverviewBounds(path, zoom) {
  return withArchive(path, async archive => tileBounds(await archive.getHeader(), zoom));
}
