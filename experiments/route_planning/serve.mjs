// Development-only server. It serves an explicit public archive and fixed
// prototype assets. Do not expose it on the LAN or point it at private data.
import { createServer } from "node:http";
import { constants, createReadStream } from "node:fs";
import { access, open, readFile, stat } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve, dirname } from "node:path";
import { createHash } from "node:crypto";
import { buildBarrierOverview, buildConditionOverviewTile } from "./overview-data.mjs";
import { maxPavementBytes, validatePavementPilot } from "./pavement-pilot.mjs";
import { validateBarrierPilot } from "./barrier-pilot.mjs";
import { validateHillshadeManifest } from "./hillshade.mjs";
import { bytesToHeader, TileType } from "pmtiles";

export function parseRange(header, size) {
  if (header === undefined) return null;
  const match = /^bytes=(\d*)-(\d*)$/.exec(header);
  if (!match || (!match[1] && !match[2]) || size <= 0) return false;
  const first = match[1] ? Number(match[1]) : null;
  const last = match[2] ? Number(match[2]) : null;
  if ((first !== null && !Number.isSafeInteger(first)) ||
      (last !== null && !Number.isSafeInteger(last))) return false;
  const start = first ?? Math.max(0, size - last);
  const end = first === null ? size - 1 : Math.min(last ?? size - 1, size - 1);
  return start <= end && start < size ? { start, end } : false;
}

// Verify both byte-level integrity and the exact OSM input identity.
export async function validateDigiroad(archivePath, cache) {
  async function manifest(path) {
    const info = await stat(path);
    if (!info.isFile() || !info.size || info.size > 65536) throw new Error("Invalid manifest: " + path);
    return JSON.parse(await readFile(path, "utf8"));
  }
  async function verify(path, record) {
    const info = await stat(path);
    if (!info.isFile() || info.size < 127 || info.size !== record?.bytes ||
        !/^[a-f0-9]{64}$/.test(record?.sha256 ?? "")) throw new Error("Invalid archive: " + path);
    const hash = createHash("sha256");
    for await (const chunk of createReadStream(path)) hash.update(chunk);
    if (hash.digest("hex") !== record.sha256) throw new Error("Archive checksum mismatch: " + path);
  }
  const base = await manifest(resolve(dirname(archivePath), "..", "map.json"));
  const overlay = await manifest(resolve(cache, "digiroad.json"));
  if (base.region !== "finland" || overlay.region !== "Finland" || overlay.schema !== 1 ||
      overlay.format !== "pmtiles" || overlay.status !== "public-candidate-not-for-production" ||
      !overlay.sources?.surface?.first_retrieved ||
      base.source?.sha256 !== overlay.osm_source?.sha256 ||
      base.source?.bytes !== overlay.osm_source?.bytes ||
      !/^[a-f0-9]{64}$/.test(base.source?.sha256 ?? "")) {
    throw new Error("Digiroad requires the matching Finland OSM snapshot");
  }
  await verify(archivePath, base.archive);
  await verify(resolve(cache, "digiroad.pmtiles"), overlay.archive);
}

export async function validateReliefCache(cache) {
  const manifestPath = resolve(cache, "relief.json");
  const info = await stat(manifestPath);
  if (!info.isFile() || !info.size || info.size > 16384) throw new Error("Invalid relief manifest size");
  const data = JSON.parse(await readFile(manifestPath, "utf8"));
  if (data.schema !== 1 || data.region !== "Finland" || data.format !== "pmtiles" ||
      data.snapshot !== 2019 || data.vertical_datum !== "N2000" || data.grid_m !== 250 ||
      data.license !== "CC BY 4.0" || !/^\d{4}-\d{2}-\d{2}$/.test(data.retrieved) ||
      !Number.isSafeInteger(data.archive?.bytes) || data.archive.bytes <= 127 ||
      data.archive.bytes > 64 * 1024 ** 2 || !/^[a-f0-9]{64}$/.test(data.archive.sha256)) {
    throw new Error("Invalid relief manifest");
  }
  const path = resolve(cache, "relief.pmtiles");
  const archive = await stat(path);
  if (!archive.isFile() || archive.size !== data.archive.bytes) throw new Error("Relief archive size mismatch");
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(path)) hash.update(chunk);
  if (hash.digest("hex") !== data.archive.sha256) throw new Error("Relief archive checksum mismatch");
  const file = await open(path, "r");
  try {
    const buffer = new Uint8Array(127);
    const {bytesRead} = await file.read(buffer, 0, buffer.length, 0);
    if (bytesRead !== buffer.length || Buffer.from(buffer.subarray(0, 7)).toString() !== "PMTiles") {
      throw new Error("Invalid relief PMTiles header");
    }
    const header = bytesToHeader(buffer.buffer);
    if (header.specVersion !== 3 || header.tileType !== TileType.Mvt || !header.numAddressedTiles ||
        !header.tileDataLength || header.tileDataOffset + header.tileDataLength > archive.size) {
      throw new Error("Invalid relief vector archive");
    }
  } finally { await file.close(); }
}

export async function validateHillshadeCache(cache) {
  const manifestPath = resolve(cache, "hillshade.json");
  const manifestInfo = await stat(manifestPath);
  if (!manifestInfo.isFile() || !manifestInfo.size || manifestInfo.size > 256 * 1024) {
    throw new Error("Invalid hillshade manifest size");
  }
  const manifest = validateHillshadeManifest(JSON.parse(await readFile(manifestPath, "utf8")));
  if (manifest.status === "regional-preview" && manifestInfo.size > 65536) {
    throw new Error("Invalid regional hillshade manifest size");
  }
  const archivePath = resolve(cache, "hillshade.pmtiles");
  const info = await stat(archivePath);
  if (!info.isFile() || info.size !== manifest.archive.bytes) throw new Error(`Hillshade archive size mismatch`);
  const file = await open(archivePath, "r");
  try {
    const buffer = new Uint8Array(127);
    const { bytesRead } = await file.read(buffer, 0, buffer.length, 0);
    if (bytesRead !== buffer.length || Buffer.from(buffer.subarray(0, 7)).toString() !== "PMTiles") {
      throw new Error(`Invalid hillshade PMTiles header`);
    }
    const header = bytesToHeader(buffer.buffer);
    const bounds = [header.minLon, header.minLat, header.maxLon, header.maxLat];
    if (header.specVersion !== 3 || header.tileType !== TileType.Png ||
        header.minZoom !== manifest.min_zoom || header.maxZoom !== manifest.max_zoom ||
        !header.numAddressedTiles || !header.tileDataLength ||
        header.tileDataOffset + header.tileDataLength > info.size ||
        bounds.some((coordinate, index) => Math.abs(coordinate - manifest.bounds[index]) > 0.002)) {
      throw new Error(`Hillshade archive does not match PNG manifest`);
    }
  } finally { await file.close(); }
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(archivePath)) hash.update(chunk);
  if (hash.digest("hex") !== manifest.archive.sha256) throw new Error(`Hillshade archive checksum mismatch`);
}

export function previewServer(archivePath, enrichmentCache = null, terrainCache = null, digiroadCache = null, barrierPilot = null, hillshadeCache = null, reliefCache = null, pavementPilot = null) {
  const root = fileURLToPath(new URL(".", import.meta.url));
  const assets = new Map([
    ["/", ["index.html", "text/html; charset=utf-8"]],
    ["/preview.css", ["preview.css", "text/css"]],
    ["/preview.mjs", ["preview.mjs", "text/javascript"]],
    ["/terrain.mjs", ["terrain.mjs", "text/javascript"]],
    ["/digiroad.mjs", ["digiroad.mjs", "text/javascript"]],
    ["/enrichment-style.mjs", ["enrichment-style.mjs", "text/javascript"]],
    ["/style.mjs", ["style.mjs", "text/javascript"]],
    ["/barriers.mjs", ["barriers.mjs", "text/javascript"]],
    ["/pavement-pilot.mjs", ["pavement-pilot.mjs", "text/javascript"]],
    ["/barrier-pilot.mjs", ["barrier-pilot.mjs", "text/javascript"]],
    ["/hillshade.mjs", ["hillshade.mjs", "text/javascript"]],
    ["/maplibre-gl.css", ["node_modules/maplibre-gl/dist/maplibre-gl.css", "text/css"]],
    ["/maplibre-gl.js", ["node_modules/maplibre-gl/dist/maplibre-gl.js", "text/javascript"]],
    ["/pmtiles.js", ["node_modules/pmtiles/dist/pmtiles.js", "text/javascript"]],
  ]);
  if (enrichmentCache) {
    assets.set("/", ["enrichment.html", "text/html; charset=utf-8"]);
    assets.set("/enrichment.mjs", ["enrichment.mjs", "text/javascript"]);
    assets.set("/enrichment-style.mjs", ["enrichment-style.mjs", "text/javascript"]);
    assets.set("/qa.geojson", [resolve(enrichmentCache, "qa.geojson"), "application/geo+json"]);
    assets.set("/digiroad-surface.geojson", [resolve(enrichmentCache, "digiroad-surface.geojson"), "application/geo+json"]);
  }

  if (terrainCache) {
    assets.set("/terrain.json", [resolve(terrainCache, "terrain.json"), "application/json"]);
    assets.set("/contours.geojson", [resolve(terrainCache, "contours.geojson"), "application/geo+json"]);
    assets.set("/contours.pmtiles", [resolve(terrainCache, "contours.pmtiles"), "application/octet-stream"]);
  }
  if (digiroadCache) {
    assets.set("/digiroad.json", [resolve(digiroadCache, "digiroad.json"), "application/json"]);
    assets.set("/digiroad.pmtiles", [resolve(digiroadCache, "digiroad.pmtiles"), "application/octet-stream"]);
  }
  if (hillshadeCache) {
    assets.set("/hillshade.json", [resolve(hillshadeCache, "hillshade.json"), "application/json"]);
    assets.set("/hillshade.pmtiles", [resolve(hillshadeCache, "hillshade.pmtiles"), "application/octet-stream"]);
  }
  if (reliefCache) {
    assets.set("/relief.json", [resolve(reliefCache, "relief.json"), "application/json"]);
    assets.set("/relief.pmtiles", [resolve(reliefCache, "relief.pmtiles"), "application/octet-stream"]);
  }
  // Build once per preview process only when requested. Do not write to the
  // public archives or fetch any data from the network.
  let barrierOverview;
  const conditionTiles = new Map();
  return createServer(async (request, response) => {
    // No directory listing, arbitrary path lookup, cross-origin serving, or URL logging.
    response.setHeader("Content-Security-Policy",
      "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; " +
      "connect-src 'self'; worker-src 'self' blob:; img-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'");
    response.setHeader("X-Content-Type-Options", "nosniff");
    if (request.method !== "GET" && request.method !== "HEAD") {
      response.writeHead(405, { Allow: "GET, HEAD" }).end();
      return;
    }
    // Browser-added query parameters are not part of the asset path. Keep
    // exact allowlisted paths without decoding or normalizing path segments.
    const requestPath = request.url.split("?", 1)[0];
    if ((requestPath === "/terrain.json" && !terrainCache) ||
        (requestPath === "/digiroad.json" && !digiroadCache) ||
        (requestPath === "/relief.json" && !reliefCache) ||
        (requestPath === "/hillshade.json" && !hillshadeCache)) {
      response.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      response.end(request.method === "HEAD" ? undefined : "null");
      return;
    }
    if (requestPath === "/pavement-pilot.geojson") {
      response.writeHead(200, {"Content-Type": "application/json", "Cache-Control": "no-store"});
      response.end(request.method === "HEAD" ? undefined : pavementPilot ?? "null");
      return;
    }
    if (requestPath === "/barrier-pilot.geojson") {
      response.writeHead(200, {"Content-Type": "application/json", "Cache-Control": "no-store"});
      response.end(request.method === "HEAD" ? undefined : barrierPilot ?? "null");
      return;
    }
    if (requestPath === "/barriers-overview.geojson") {
      try {
        barrierOverview ??= buildBarrierOverview(archivePath);
        const result = await barrierOverview;
        const gzip = /\bgzip\b/.test(request.headers["accept-encoding"] ?? "");
        const data = gzip ? result.compressed : result.data;
        response.writeHead(200, {
          "Content-Type": "application/geo+json", "Content-Length": data.length,
          "Cache-Control": "no-store", Vary: "Accept-Encoding",
          ...(gzip ? { "Content-Encoding": "gzip" } : {}),
        });
        response.end(request.method === "HEAD" ? undefined : data);
      } catch {
        barrierOverview = undefined;
        response.writeHead(500).end();
      }
      return;
    }
    const conditionTile = /^\/condition-overview\/([89])\/(\d{1,3})\/(\d{1,3})\.mvt$/.exec(requestPath);
    if (digiroadCache && conditionTile) {
      const [zoom, x, y] = conditionTile.slice(1).map(Number);
      if (x >= 2 ** zoom || y >= 2 ** zoom) {
        response.writeHead(404).end();
        return;
      }
      try {
        if (!conditionTiles.has(requestPath)) {
          // Bounded in-memory cache; no new files or requests to external services.
          if (conditionTiles.size >= 32) conditionTiles.delete(conditionTiles.keys().next().value);
          conditionTiles.set(requestPath, buildConditionOverviewTile(
            resolve(digiroadCache, "digiroad.pmtiles"), zoom, x, y));
        }
        const data = await conditionTiles.get(requestPath);
        response.writeHead(200, { "Content-Type": "application/vnd.mapbox-vector-tile",
          "Content-Length": data.length, "Cache-Control": "no-store" });
        response.end(request.method === "HEAD" ? undefined : data);
      } catch {
        conditionTiles.delete(requestPath);
        response.writeHead(500).end();
      }
      return;
    }
    const archive = requestPath === "/sample.pmtiles";
    const asset = assets.get(requestPath);
    if (!archive && !asset) {
      response.writeHead(404).end();
      return;
    }
    const path = archive ? archivePath : resolve(root, asset[0]);
    try {
      const info = await stat(path);
      if (!info.isFile()) {
        response.writeHead(404).end();
        return;
      }
      const range = parseRange(request.headers.range, info.size);
      if (range === false) {
        response.writeHead(416, { "Content-Range": `bytes */${info.size}` }).end();
        return;
      }
      const headers = {
        "Accept-Ranges": "bytes",
        "Content-Type": archive ? "application/octet-stream" : asset[1],
        "Content-Length": range ? range.end - range.start + 1 : info.size,
        "Cache-Control": "no-store",
      };
      if (range) headers["Content-Range"] = `bytes ${range.start}-${range.end}/${info.size}`;
      response.writeHead(range ? 206 : 200, headers);
      if (request.method === "HEAD") response.end();
      else {
        const stream = createReadStream(path, range ?? {});
        stream.on("error", () => response.destroy());
        response.on("close", () => stream.destroy());
        stream.pipe(response);
      }
    } catch {
      response.writeHead(404).end();
    }
  });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const archivePath = process.argv[2];
  const flags = process.argv.slice(3);
  const options = new Map();
  for (let index = 0; index < flags.length; index += 2) {
    const flag = flags[index];
    if (!["--enrichment", "--terrain", "--digiroad", "--barriers", "--hillshade", "--relief", "--pavement"].includes(flag) || !flags[index + 1] || options.has(flag)) {
      console.error("Expected --enrichment CACHE, --terrain CACHE, --digiroad CACHE and/or --barriers GEOJSON --hillshade CACHE --relief CACHE --pavement GEOJSON");
      process.exit(1);
    }
    options.set(flag, flags[index + 1]);
  }
  const enrichmentCache = options.get("--enrichment");
  const terrainCache = options.get("--terrain");
  const digiroadCache = options.get("--digiroad");
  const barrierPath = options.get("--barriers");
  const hillshadeCache = options.get("--hillshade");
  const reliefCache = options.get("--relief");
  const pavementPath = options.get("--pavement");
  if (enrichmentCache && pavementPath) {
    console.error("Pavement pilot cannot be combined with the regional road QA preview");
    process.exit(1);
  }
  if (enrichmentCache && hillshadeCache) {
    console.error("Hillshade pilot cannot be combined with the regional road QA preview");
    process.exit(1);
  }
  if (enrichmentCache && barrierPath) {
    console.error("Barrier pilot cannot be combined with the regional road QA preview");
    process.exit(1);
  }
  if (enrichmentCache && digiroadCache) {
    console.error("National Digiroad cannot be combined with the regional QA preview");
    process.exit(1);
  }
  if (!archivePath) {
    console.error("Usage: node serve.mjs /path/to/public/sample.pmtiles");
    process.exitCode = 1;
  } else {
    const path = resolve(archivePath);
    try {
      const info = await stat(path);
      if (!info.isFile() || info.size < 127) {
        throw new Error("Expected a nonempty PMTiles archive with a complete header");
      }
      await access(path, constants.R_OK);
      const port = enrichmentCache ? 8766 : 8765;
      if (enrichmentCache) {
        for (const name of ["qa.geojson", "digiroad-surface.geojson"]) {
          await access(resolve(enrichmentCache, name), constants.R_OK);
        }
      }
      if (terrainCache) {
        const manifestPath = resolve(terrainCache, "terrain.json");
        const manifestInfo = await stat(manifestPath);
        if (!manifestInfo.isFile() || manifestInfo.size > 16384) throw new Error("Invalid terrain manifest");
        const manifest = JSON.parse(await readFile(manifestPath, "utf8"));
        const isNational = manifest.format === "pmtiles";
        const files = isNational
          ? [["contours.pmtiles", manifest.archive?.bytes]]
          : [["contours.geojson", 64 * 1024 * 1024]];
        for (const [name, maximum] of files) {
          const terrainPath = resolve(terrainCache, name);
          const terrainInfo = await stat(terrainPath);
          if (!terrainInfo.isFile() || !Number.isSafeInteger(maximum) || terrainInfo.size > maximum || !terrainInfo.size ||
              (isNational && (terrainInfo.size !== maximum || terrainInfo.size < 127))) {
            throw new Error("Invalid terrain artifact: " + name);
          }
          await access(terrainPath, constants.R_OK);
        }
      }
      if (digiroadCache) {
        console.log("Verifying base and Digiroad archive checksums…");
        await validateDigiroad(path, digiroadCache);
      }
      if (hillshadeCache) await validateHillshadeCache(hillshadeCache);
      if (reliefCache) await validateReliefCache(reliefCache);
      let barrierPilot = null;
      if (barrierPath) {
        const info = await stat(barrierPath);
        if (!info.isFile() || !info.size || info.size > 32 * 1024 * 1024) {
          throw new Error("Invalid regional barrier candidate size");
        }
        barrierPilot = await readFile(barrierPath);
        validateBarrierPilot(JSON.parse(barrierPilot));
      }
      let pavementPilot = null;
      if (pavementPath) {
        const info = await stat(pavementPath);
        if (!info.isFile() || !info.size || info.size > maxPavementBytes) throw new Error("Invalid pavement pilot size");
        pavementPilot = await readFile(pavementPath);
        if (pavementPilot.length > maxPavementBytes) throw new Error("Invalid pavement pilot size");
        validatePavementPilot(JSON.parse(pavementPilot));
      }
      previewServer(path, enrichmentCache, terrainCache, digiroadCache, barrierPilot, hillshadeCache, reliefCache, pavementPilot).listen(port, "127.0.0.1", () => {
        console.log(`Public archive: ${path} (${info.size} bytes)`);
        console.log(`${enrichmentCache ? "RP02.3a QA" : "RP01"} preview: http://127.0.0.1:${port}`);
      });
    } catch (error) {
      console.error(`Cannot open public archive: ${path}\n${error.message}`);
      process.exitCode = 1;
    }
  }
}
