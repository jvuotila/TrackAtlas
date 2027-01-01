import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mapStyle, surfaceGroups, pavedRoadColor } from '../custom_components/trackatlas/frontend/local-map/style.mjs';
import { addDigiroadStyle, setDigiroadVisibility } from '../custom_components/trackatlas/frontend/local-map/digiroad-style.mjs';

const archive = 'https://local.test/api/trackatlas/public-map/finland.pmtiles';
const overlay = 'https://local.test/api/trackatlas/public-map/digiroad.pmtiles';
const options = { coverage: false, condition: false };

test('missing Digiroad never changes base map', () => {
  const style = mapStyle(archive);
  assert.equal(addDigiroadStyle(style, undefined, false, options), style);
  assert.equal(style.sources.digiroad, undefined);
});

test('compatible Digiroad automatically corrects surfaces; condition and diagnostics are optional', () => {
  for (const dark of [true, false]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    assert.equal(style.sources.digiroad.url, 'pmtiles://' + overlay);
    assert.equal(style.sources.osm.url, 'pmtiles://' + archive);
    const layers = style.layers.filter(layer => layer.source === 'digiroad');
    assert.equal(layers.length, 5);
    const layer = id => layers.find(item => item.id === id);
    for (const id of ['digiroad-surface', 'digiroad-surface-casing']) {
      assert.equal(layer(id).layout.visibility, 'visible');
      assert.equal(layer(id).layout['line-cap'], 'butt');
      assert.ok(style.layers.indexOf(layer(id)) < style.layers.findIndex(item => item.id === 'better-tracks'));
    }
    assert.equal(layer('digiroad-details').paint['line-opacity'], 0);
    assert.equal(layer('digiroad-details').layout.visibility, 'visible');
    assert.equal(layer('digiroad-condition').layout.visibility, 'none');
    assert.equal(layer('digiroad-coverage').layout.visibility, 'none');
    assert.ok(layers.every(item => style.layers.indexOf(item) < style.layers.findIndex(item => item.id === 'barriers')));
    const updates = new Map();
    const map = {getLayer: layer, setLayoutProperty: (id, _, value) => updates.set(id, value)};
    setDigiroadVisibility(map, {coverage: true, condition: true});
    assert.equal(updates.get('digiroad-condition'), 'visible');
    assert.equal(updates.get('digiroad-coverage'), 'visible');
    setDigiroadVisibility(map, options);
    assert.equal(updates.get('digiroad-coverage'), 'none');
    assert.equal(updates.get('digiroad-condition'), 'none');
    assert.ok(!updates.has('digiroad-surface'));
    assert.ok(!updates.has('digiroad-surface-casing'));
  }
});

// Evaluate only the MapLibre filter operators used by the surface rules.
// Failing on any unexpected operator avoids silently accepting a new rule.
function evaluate(expression, properties) {
  if (!Array.isArray(expression)) return expression;
  const [operator, ...args] = expression;
  const value = index => evaluate(args[index], properties);
  switch (operator) {
    case 'literal': return args[0];
    case 'get': return properties[args[0]] ?? null;
    case 'coalesce': return value(0) ?? value(1);
    case 'concat': return args.map(arg => evaluate(arg, properties)).join('');
    case 'in': return value(1).includes(value(0));
    case '==': return value(0) === value(1);
    case '!': return !value(0);
    case 'all': return args.every(arg => evaluate(arg, properties));
    case 'any': return args.some(arg => evaluate(arg, properties));
    case 'case': return value(0) ? value(1) : value(2);
    default: throw new Error('Unsupported test operator: ' + operator);
  }
}

test('recognized matched codes correct only affected ordinary-road fragments in both themes', () => {
  const match = { matched_sources: 'condition,surface,width', highway: 'unclassified',
    surface_change: 'conflict', osm_surface_group: 'paved', candidate_surface: 'unknown' };
  for (const dark of [false, true]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    const surface = style.layers.find(layer => layer.id === 'digiroad-surface');
    const casing = style.layers.find(layer => layer.id === 'digiroad-surface-casing');
    const theme = dark ? 'dark' : 'light';
    assert.deepEqual(surface.paint['line-color'].slice(2), [pavedRoadColor(dark), surfaceGroups[1][theme]]);
    for (const code of [1, 2, 99, 3]) {
      assert.equal(evaluate(surface.filter, {...match, surface_code: code}), true);
    }
    const gravel = {...match, surface_code: 3};
    assert.equal(evaluate(surface.paint['line-color'], gravel), surfaceGroups[1][theme]);
    assert.equal(evaluate(casing.filter, gravel), true);
    assert.equal(evaluate(casing.filter, {...gravel, highway: 'primary'}), false);
    assert.equal(evaluate(casing.filter, {...gravel, osm_surface_group: 'unknown', surface_change: 'added'}), false);
    assert.equal(evaluate(surface.filter, {...gravel, osm_surface_group: 'unknown', surface_change: 'added'}), true);
    assert.equal(evaluate(casing.filter, {...match, surface_code: 1, osm_surface_group: 'unpaved'}), true);
    for (const overrides of [
      {surface_code: 4}, {surface_code: 0}, {surface_code: null}, {surface_code: '3'},
      {matched_sources: 'condition,width'}, {matched_sources: undefined},
      {matched_sources: 'not_surface'}, {surface_change: 'unchanged'},
      {highway: 'track'}, {highway: 'path'}, {highway: 'footway'},
    ]) {
      assert.equal(evaluate(surface.filter, {...gravel, ...overrides}), false);
    }
    const baseRoad = mapStyle(archive, dark).layers.find(layer => layer.id === 'roads');
    assert.deepEqual(style.layers.find(layer => layer.id === 'roads'), baseRoad);
  }
});

import { compatibleDigiroadPackage } from '../custom_components/trackatlas/frontend/local-map/preview.mjs';

test('a stale or unbound OSM snapshot cannot enable automatic Digiroad surfaces', () => {
  const info = {region: 'finland', schema: 1, bytes: 127, base_sha256: 'current'};
  assert.equal(compatibleDigiroadPackage(info, 'current'), true);
  assert.equal(compatibleDigiroadPackage(info, 'newer'), false);
  assert.equal(compatibleDigiroadPackage({...info, base_sha256: undefined}, 'current'), false);
  assert.equal(compatibleDigiroadPackage({...info, base_sha256: undefined}, undefined), false);
  assert.equal(compatibleDigiroadPackage({...info, schema: 2}, 'current'), false);
  assert.equal(compatibleDigiroadPackage({...info, bytes: 126}, 'current'), false);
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


test('national hillshade is an independent raster overlay in both themes', async () => {
    const { addTerrainStyle, setTerrainVisibility } = await import('../custom_components/trackatlas/frontend/local-map/terrain-style.mjs');
    const hillshade = 'https://local.test/api/trackatlas/public-map/hillshade.pmtiles';
    for (const dark of [false, true]) {
        const style = addTerrainStyle(mapStyle(archive, dark),
            { relief: overlay, hillshade, terrain: overlay, sea: overlay }, dark,
            { terrain: true, hillshade: true, hillshadeDelivered: '2027-01-01' });
        const source = style.sources.hillshade;
        assert.equal(source.type, 'raster');
        assert.equal(source.url, 'pmtiles://' + hillshade);
        assert.equal(source.maxzoom, 11);
        assert.match(source.attribution, /Rinnevarjoste 32 m.*2027-01-01.*CC BY 4.0/);
        const index = id => style.layers.findIndex(layer => layer.id === id);
        assert.ok(index('elevation-tint') < index('hillshade'));
        for (const id of ['contours-major', 'sea-fill', 'water', 'barriers']) {
            assert.ok(index('hillshade') < index(id));
        }
        const layer = style.layers[index('hillshade')];
        assert.equal(layer.paint['raster-opacity'], dark ? 0.24 : 0.36);
        const map = {
            getLayer: id => style.layers[index(id)],
            setLayoutProperty: (id, property, value) => { style.layers[index(id)].layout[property] = value; },
        };
        setTerrainVisibility(map, { terrain: true, hillshade: false });
        assert.equal(layer.layout.visibility, 'none');
        assert.equal(style.layers[index('contours-major')].layout.visibility, 'visible');
    }
    const without = addTerrainStyle(mapStyle(archive), {}, false, {});
    assert.equal(without.sources.hillshade, undefined);
});

test('missing planner package offers a retry without loading the renderer', async () => {
    const { openPreview } = await import('../custom_components/trackatlas/frontend/local-map/preview.mjs');
    const elements = new Map();
    const workspace = {
        querySelector(selector) {
            if (!elements.has(selector)) elements.set(selector, { hidden: true, closest() { return this; } });
            return elements.get(selector);
        },
    };
    const controller = new AbortController();
    await openPreview(workspace, { fetchWithAuth: async () => ({ status: 404 }) },
        controller.signal, { localMapLoading: 'Loading', localMapMissing: 'Missing' });
    assert.equal(elements.get('.local-map-status').textContent, 'Missing');
    assert.equal(elements.get('.local-map-refresh').hidden, false);
    controller.abort();
});

test('late missing-package response cannot overwrite a newer planner session', async () => {
    const { openPreview } = await import('../custom_components/trackatlas/frontend/local-map/preview.mjs');
    const elements = new Map();
    const workspace = {
        querySelector(selector) {
            if (!elements.has(selector)) elements.set(selector, { hidden: true, closest() { return this; } });
            return elements.get(selector);
        },
    };
    const controller = new AbortController();
    let resolveStatus;
    const pending = openPreview(workspace, {
        fetchWithAuth: () => new Promise(resolve => { resolveStatus = resolve; }),
    }, controller.signal, { localMapLoading: 'Loading', localMapMissing: 'Missing' });
    controller.abort();
    elements.get('.local-map-status').textContent = 'New session';
    resolveStatus({ status: 404 });
    await pending;
    assert.equal(elements.get('.local-map-status').textContent, 'New session');
    assert.equal(elements.get('.local-map-refresh').hidden, true);
});
