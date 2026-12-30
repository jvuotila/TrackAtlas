// Development-only server. It serves an explicit public archive and fixed
// prototype assets. Do not expose it on the LAN or point it at private data.
import { createServer } from "node:http";
import { constants, createReadStream } from "node:fs";
import { access, readFile, stat } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve, dirname } from "node:path";
import { createHash } from "node:crypto";
import { buildBarrierOverview, buildConditionOverviewTile } from "./overview-data.mjs";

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

export function previewServer(archivePath, enrichmentCache = null, terrainCache = null, digiroadCache = null) {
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
    if ((request.url === "/terrain.json" && !terrainCache) ||
        (request.url === "/digiroad.json" && !digiroadCache)) {
      response.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      response.end(request.method === "HEAD" ? undefined : "null");
      return;
    }
    if (request.url === "/barriers-overview.geojson") {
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
    const conditionTile = /^\/condition-overview\/([89])\/(\d{1,3})\/(\d{1,3})\.mvt$/.exec(request.url);
    if (digiroadCache && conditionTile) {
      const [zoom, x, y] = conditionTile.slice(1).map(Number);
      if (x >= 2 ** zoom || y >= 2 ** zoom) {
        response.writeHead(404).end();
        return;
      }
      try {
        if (!conditionTiles.has(request.url)) {
          // Bounded in-memory cache; no new files or requests to external services.
          if (conditionTiles.size >= 32) conditionTiles.delete(conditionTiles.keys().next().value);
          conditionTiles.set(request.url, buildConditionOverviewTile(
            resolve(digiroadCache, "digiroad.pmtiles"), zoom, x, y));
        }
        const data = await conditionTiles.get(request.url);
        response.writeHead(200, { "Content-Type": "application/vnd.mapbox-vector-tile",
          "Content-Length": data.length, "Cache-Control": "no-store" });
        response.end(request.method === "HEAD" ? undefined : data);
      } catch {
        conditionTiles.delete(request.url);
        response.writeHead(500).end();
      }
      return;
    }
    const archive = request.url === "/sample.pmtiles";
    const asset = assets.get(request.url);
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
    if (!["--enrichment", "--terrain", "--digiroad"].includes(flag) || !flags[index + 1] || options.has(flag)) {
      console.error("Expected --enrichment CACHE, --terrain CACHE and/or --digiroad CACHE");
      process.exit(1);
    }
    options.set(flag, flags[index + 1]);
  }
  const enrichmentCache = options.get("--enrichment");
  const terrainCache = options.get("--terrain");
  const digiroadCache = options.get("--digiroad");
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
      previewServer(path, enrichmentCache, terrainCache, digiroadCache).listen(port, "127.0.0.1", () => {
        console.log(`Public archive: ${path} (${info.size} bytes)`);
        console.log(`${enrichmentCache ? "RP02.3a QA" : "RP01"} preview: http://127.0.0.1:${port}`);
      });
    } catch (error) {
      console.error(`Cannot open public archive: ${path}\n${error.message}`);
      process.exitCode = 1;
    }
  }
}
