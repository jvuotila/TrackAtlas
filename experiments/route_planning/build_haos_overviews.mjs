// Build once on the preparation machine; HAOS only serves verified assets.
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { buildBarrierOverview, buildConditionOverviewTile, conditionOverviewBounds,
  encodeConditionTile } from "./overview-data.mjs";

const [base, digiroad, output] = process.argv.slice(2);
const overview = await buildBarrierOverview(base);
const barriers = JSON.parse(overview.data);
for (const feature of barriers.features) {
  feature.properties = { barrier: feature.properties.barrier };
  delete feature.id;
}
await writeFile(join(output, "barriers.geojson"), JSON.stringify(barriers));
console.log(`${overview.count} barriers`);
await writeFile(join(output, "condition-empty.mvt"), encodeConditionTile(new Map(), 4096));
for (const zoom of [8, 9]) {
  const [west, north, east, south] = await conditionOverviewBounds(base, zoom);
  if ((east - west + 1) * (south - north + 1) > 2000) throw new Error("Overview exceeds Finland tile limit");
  for (let x = west; x <= east; x++) {
    for (let y = north; y <= south; y++) {
      const tile = await buildConditionOverviewTile(digiroad, zoom, x, y);
      await writeFile(join(output, `condition-${zoom}-${x}-${y}.mvt`), tile);
    }
  }
  console.log(`Condition z${zoom} complete`);
}
