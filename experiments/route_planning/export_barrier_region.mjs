// Development-only export of a bounded public OSM region from an existing base.
import { writeFile } from "node:fs/promises";
import { buildRegionalBarrierSource } from "./overview-data.mjs";

const [archive, output, ...coordinates] = process.argv.slice(2);
if (!archive || !output || coordinates.length !== 4 || coordinates.some(value => !value.trim())) {
  throw new Error("Usage: node export_barrier_region.mjs BASE.pmtiles OUTPUT.geojson WEST SOUTH EAST NORTH");
}
const collection = await buildRegionalBarrierSource(archive, coordinates.map(Number));
await writeFile(output, JSON.stringify(collection), { flag: "wx" });
console.log(`Exported ${collection.features.length} detailed OSM barriers`);
