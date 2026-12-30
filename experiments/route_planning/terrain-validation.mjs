import assert from "node:assert/strict";

// The national terrain includes open-pit mines below sea level.
// Keep a generous but finite sanity bound for the dated Finnish KM10 source,
// not a claim about the country's natural elevation extrema.
export function validateContourElevation(elevation, zoom, name) {
  assert(
    Number.isInteger(elevation) && elevation % 5 === 0 &&
      elevation >= -200 && elevation <= 1500,
    `Invalid contour elevation ${elevation} near ${name} (z${zoom})`,
  );
  if (zoom === 9) assert(elevation % 50 === 0, "Invalid overview contour interval");
  if (zoom === 11) assert(elevation % 10 === 0, "Invalid intermediate contour interval");
}
