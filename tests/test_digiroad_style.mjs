import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mapStyle } from '../custom_components/trackatlas/frontend/local-map/style.mjs';
import { addDigiroadStyle, setDigiroadVisibility } from '../custom_components/trackatlas/frontend/local-map/digiroad-style.mjs';

const archive = 'https://local.test/api/trackatlas/public-map/finland.pmtiles';
const overlay = 'https://local.test/api/trackatlas/public-map/digiroad.pmtiles';
const options = { surface: false, coverage: false, condition: false };

test('missing Digiroad never changes base map', () => {
  const style = mapStyle(archive);
  assert.equal(addDigiroadStyle(style, undefined, false, options), style);
  assert.equal(style.sources.digiroad, undefined);
});

test('Digiroad overlays use the independent archive and are off by default', () => {
  for (const dark of [true, false]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    assert.equal(style.sources.digiroad.url, 'pmtiles://' + overlay);
    assert.equal(style.sources.osm.url, 'pmtiles://' + archive);
    const layers = style.layers.filter(layer => layer.source === 'digiroad');
    assert.equal(layers.length, 5);
    assert.ok(layers.every(layer => layer.layout.visibility === 'none'));
    assert.ok(layers.every(layer => style.layers.indexOf(layer) < style.layers.findIndex(layer => layer.id === 'barriers')));
    const updates = new Map();
    setDigiroadVisibility({getLayer: id => layers.find(layer => layer.id === id), setLayoutProperty: (id, _, value) => updates.set(id, value)}, {surface: true, coverage: false, condition: true});
    assert.equal(updates.get('digiroad-additions'), 'visible');
    assert.equal(updates.get('digiroad-condition'), 'visible');
    assert.equal(updates.get('digiroad-coverage'), 'none');
  }
});

test('condition overview switches to detailed data at zoom 10; both use one toggle', () => {
  const style = addDigiroadStyle(mapStyle(archive, false, true, ['barriers']), overlay, false, options, true);
  const low = style.layers.find(layer => layer.id === 'digiroad-condition-overview');
  const high = style.layers.find(layer => layer.id === 'digiroad-condition');
  assert.equal(low.minzoom, 8);
  assert.equal(low.maxzoom, high.minzoom);
  assert.equal(style.sources['condition-overview'].maxzoom, 9);
  assert.deepEqual(low.filter, high.filter);
  const updates = new Map();
  setDigiroadVisibility({getLayer: id => style.layers.find(layer => layer.id === id), setLayoutProperty: (id, _, value) => updates.set(id, value)}, {...options, condition: true});
  assert.equal(updates.get(low.id), 'visible');
  assert.equal(updates.get(high.id), 'visible');
  assert.equal(style.layers.find(layer => layer.id === 'barrier-clusters').minzoom, 8);
  assert.equal(style.layers.find(layer => layer.id === 'barrier-clusters').maxzoom, 12);
});

import { addTerrainStyle, setTerrainVisibility, conditionDateLabel } from '../custom_components/trackatlas/frontend/local-map/terrain-style.mjs';

test('elevation tint is always visible with installed data and contours remain optional', () => {
  for (const dark of [true, false]) {
    const urls = { terrain: overlay, relief: overlay, sea: overlay };
    const style = addTerrainStyle(mapStyle(archive, dark), urls, dark, { terrain: false });
    const index = id => style.layers.findIndex(layer => layer.id === id);
    assert.ok(index('elevation-tint') < index('contours-major'));
    assert.ok(index('contours-major') < index('sea-fill'));
    assert.ok(index('sea-fill') < index('water'));
    assert.ok(index('water') < index('roads'));
    assert.equal(style.layers[index('contours-major')].layout.visibility, 'none');
    assert.equal(style.layers[index('elevation-tint')].layout.visibility, 'visible');
    assert.equal(style.layers[index('background')].paint['background-color'], dark ? '#202b32' : '#f2f3f2');
    const updates = new Map();
    setTerrainVisibility({ getLayer: id => style.layers.find(layer => layer.id === id),
      setLayoutProperty: (id, _, value) => updates.set(id, value) }, { terrain: true });
    assert.ok(!updates.has('elevation-tint'));
    assert.equal(updates.get('contours-major'), 'visible');
    assert.ok(!updates.has('sea-fill'));
    const recreated = addTerrainStyle(mapStyle(archive, dark), urls, dark, { terrain: true });
    assert.equal(recreated.layers.find(layer => layer.id === 'elevation-tint').layout.visibility, 'visible');
    assert.equal(recreated.layers.find(layer => layer.id === 'contours-major').layout.visibility, 'visible');
  }
});

test('missing terrain packages do not touch the base', () => {
  const style = mapStyle(archive);
  assert.deepEqual(addTerrainStyle(structuredClone(style), {}, false, {}), style);
});

test('condition date distinguishes unknown from retrieval date', () => {
  const text = { localMapConditionDateUnknown: 'Unknown', localMapConditionRetrieved: 'Retrieved {date}' };
  assert.equal(conditionDateLabel(null, text, 'fi'), 'Unknown');
  assert.equal(conditionDateLabel('invalid', text, 'fi'), 'Unknown');
  assert.match(conditionDateLabel('2026-12-29T22:01:21+00:00', text, 'fi'), /^Retrieved .*2026$/);
});
