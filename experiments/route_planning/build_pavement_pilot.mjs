// Convert explicit local public WFS downloads; never access the network.
import { readFile, stat, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { gzipSync } from "node:zlib";
import { maxPavementBytes, pavementKinds, validatePavementPilot, validatePavementSourceRecord } from "./pavement-pilot.mjs";

const sha256 = bytes => createHash("sha256").update(bytes).digest("hex");
async function boundedRead(path, limit) {
  const info = await stat(path);
  if (!info.isFile() || !info.size || info.size > limit) throw new Error(`Invalid source size: ${path}`);
  const bytes = await readFile(path);
  if (bytes.length > limit) throw new Error(`Source exceeds byte budget: ${path}`);
  return bytes;
}

export async function buildPavementPilot(directory) {
  const manifest = JSON.parse(await boundedRead(resolve(directory, "download-manifest.json"), 65536));
  if (!/^20\d{2}$/.test(manifest.year) || !Array.isArray(manifest.datasets) || manifest.datasets.length !== 3) throw new Error("Expected three annual pavement source records");
  const {datasets, ...provenance} = manifest;
  const data = {type: "FeatureCollection", pilot: {...provenance, schema: 1, status: "local-pilot-not-for-distribution", datasets: {}}, features: []};
  for (const [kind, definition] of Object.entries(pavementKinds)) {
    const record = datasets.find(item => item.filename === `${definition.filename}-${manifest.year}.geojson`);
    validatePavementSourceRecord(record, kind, manifest.year);
    const bytes = await boundedRead(resolve(directory, record.filename), maxPavementBytes);
    if (record.bytes !== bytes.length || record.sha256 !== sha256(bytes)) throw new Error(`Source checksum mismatch: ${kind}`);
    const collection = JSON.parse(bytes);
    if (collection.type !== "FeatureCollection" || collection.crs !== undefined || !Array.isArray(collection.features) || collection.features.length !== record.features) throw new Error(`Source collection mismatch: ${kind}`);
    data.pilot.datasets[kind] = record;
    for (const feature of collection.features) {
      if (!feature.properties || Array.isArray(feature.properties) || typeof feature.properties !== "object" || Object.keys(feature.properties).some(key => key.startsWith("pilot_"))) throw new Error("Invalid source properties");
      data.features.push({...feature, id: `${kind}:${feature.id}`, properties: {...feature.properties, pilot_kind: kind, pilot_source_id: feature.id}});
    }
  }
  return validatePavementPilot(data);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [directory, output] = process.argv.slice(2);
  if (!directory || !output) throw new Error("Usage: node build_pavement_pilot.mjs DOWNLOAD_DIRECTORY OUTPUT_GEOJSON");
  const data = await buildPavementPilot(directory);
  const bytes = Buffer.from(JSON.stringify(data));
  if (bytes.length > maxPavementBytes) throw new Error("Pilot output exceeds byte budget");
  await writeFile(output, bytes, {flag: "wx"});
  console.log(JSON.stringify({features: data.features.length, bytes: bytes.length, gzip_bytes: gzipSync(bytes).length, sha256: sha256(bytes)}, null, 2));
}
