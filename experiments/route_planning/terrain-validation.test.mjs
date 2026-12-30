import assert from "node:assert/strict";
import test from "node:test";
import { validateContourElevation } from "./terrain-validation.mjs";

test("national contours allow below-sea-level quarry elevations", () => {
  validateContourElevation(-100, 9, "Parainen");
  validateContourElevation(-160, 11, "Quarry");
  validateContourElevation(-125, 13, "Quarry");
  validateContourElevation(1320, 13, "Mountain");
});

test("national contours still reject invalid values and incorrect zoom intervals", () => {
  for (const elevation of [-9999, -205, 1505, 23, 12.5, undefined, "100"]) {
    assert.throws(() => validateContourElevation(elevation, 13, "Fixture"));
  }
  assert.throws(() => validateContourElevation(-125, 9, "Fixture"));
  assert.throws(() => validateContourElevation(-125, 11, "Fixture"));
});
