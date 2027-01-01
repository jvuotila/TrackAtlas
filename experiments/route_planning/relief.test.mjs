import {test} from "node:test";
import assert from "node:assert/strict";
import {validateStyleMin} from "@maplibre/maplibre-gl-style-spec";
import {addTerrainStyle, addReliefStyle, isReliefArchiveRequest} from "./terrain.mjs";
import {addHillshadeStyle} from "./hillshade.mjs";
import {mapStyle} from "./style.mjs";
import {addTerrainStyle as productionTerrain} from "../../custom_components/trackatlas/frontend/local-map/terrain-style.mjs";

const origin = "http://127.0.0.1:8765";
const hillshade = {
  tile_size: 256, bounds: [24.62, 60.78, 24.69, 60.82],
  min_zoom: 8, max_zoom: 11, resolution_m: 32, delivered: "2027-01-01",
};

test("relief restores approved automatic elevation colors below hillshade", () => {
  for (const dark of [false, true]) {
    const base = () => mapStyle(origin + "/sample.pmtiles", dark, true, ["places", "barriers"]);
    const approved = productionTerrain(base(), {relief: origin + "/relief.pmtiles"}, dark, {});
    assert.equal(addReliefStyle(base(), null, dark).sources.relief, undefined);
    const style = addTerrainStyle(addReliefStyle(addHillshadeStyle(base(), hillshade, dark, true), {}, dark), {delivered: hillshade.delivered}, dark);
    assert.deepEqual(validateStyleMin(style), []);
    const ids = style.layers.map(layer => layer.id);
    assert(ids.indexOf("land") < ids.indexOf("elevation-tint"));
    assert(ids.indexOf("elevation-tint") < ids.indexOf("hillshade"));
    assert(ids.indexOf("hillshade") < ids.indexOf("contours-major"));
    assert(ids.indexOf("contours-major") < ids.indexOf("water"));
    assert.deepEqual(style.layers.find(layer => layer.id === "elevation-tint"),
      approved.layers.find(layer => layer.id === "elevation-tint"));
    assert(isReliefArchiveRequest(style.sources.relief.url, origin, {}));
    assert(!isReliefArchiveRequest("pmtiles://https://example.test/relief.pmtiles", origin, {}));
  }
});
