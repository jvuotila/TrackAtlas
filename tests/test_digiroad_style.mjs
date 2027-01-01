import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mapStyle, surfaceGroups, plannerLegendEntries } from '../custom_components/trackatlas/frontend/local-map/style.mjs';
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
function evaluate(expression, properties, zoom = 13) {
  if (!Array.isArray(expression)) return expression;
  const [operator, ...args] = expression;
  const value = index => evaluate(args[index], properties, zoom);
  switch (operator) {
    case 'literal': return args[0];
    case 'get': return properties[args[0]] ?? null;
    case 'zoom': return zoom;
    case 'number': return typeof value(0) === 'number' ? value(0) : value(1);
    case '!=': return value(0) !== value(1);
    case '>': return value(0) > value(1);
    case '>=': return value(0) >= value(1);
    case '+': return value(0) + value(1);
    case '*': return value(0) * value(1);
    case 'max': return Math.max(value(0), value(1));
    case 'match': {
      const input = value(0);
      for (let index = 1; index < args.length - 1; index += 2) {
        const label = args[index];
        if (Array.isArray(label) ? label.includes(input) : label === input) return value(index + 1);
      }
      return value(args.length - 1);
    }
    case 'interpolate': {
      const input = value(1);
      for (let index = 2; index < args.length; index += 2) {
        if (input <= args[index]) {
          if (index === 2) return value(index + 1);
          const fraction = (input - args[index - 2]) / (args[index] - args[index - 2]);
          return value(index - 1) + fraction * (value(index + 1) - value(index - 1));
        }
      }
      return value(args.length - 1);
    }
    case 'coalesce': return value(0) ?? value(1);
    case 'concat': return args.map(arg => evaluate(arg, properties, zoom)).join('');
    case 'in': return value(1).includes(value(0));
    case '==': return value(0) === value(1);
    case '!': return !value(0);
    case 'all': return args.every(arg => evaluate(arg, properties, zoom));
    case 'any': return args.some(arg => evaluate(arg, properties, zoom));
    case 'case': {
      for (let index = 0; index < args.length - 1; index += 2) {
        if (value(index)) return value(index + 1);
      }
      return value(args.length - 1);
    }
    default: throw new Error('Unsupported test operator: ' + operator);
  }
}

test('planner legend uses the actual road colors, casing and track patterns in both themes', () => {
  for (const dark of [false, true]) {
    const samples = Object.fromEntries(plannerLegendEntries(dark).map(item => [item.key, item]));
    const style = mapStyle(archive, dark);
    const layer = id => style.layers.find(item => item.id === id);
    for (const [key, highway, surface] of [
      ['legendMotorway', 'motorway', 'asphalt'],
      ['legendPavedWide', 'primary', 'asphalt'],
      ['legendPavedMiddle', 'secondary', 'asphalt'],
      ['legendPavedNarrow', 'tertiary', 'asphalt'],
      ['legendGravelWide', 'tertiary', 'gravel'],
      ['legendGravelMiddle', 'tertiary', 'gravel'],
      ['legendGravelNarrow', 'tertiary', 'gravel'],
      ['legendLocal', 'residential', 'asphalt'],
      ['legendUnknown', 'residential', undefined],
    ]) {
      const props = {highway, surface};
      assert.equal(samples[key].color, evaluate(layer('roads').paint['line-color'], props));
      const hasCasing = evaluate(layer('road-casing').filter, props);
      assert.equal(samples[key].casing, hasCasing ?
        evaluate(layer('road-casing').paint['line-color'], props) : null);
    }
    for (const [key, ratio] of [['Wide', 2], ['Middle', 1.5], ['Narrow', 1]]) {
      assert.equal(samples['legendPaved' + key].width / samples.legendPavedNarrow.width, ratio);
    }
    for (const [key, ratio] of [['Wide', 2.4], ['Middle', 1.7], ['Narrow', 1]]) {
      assert.ok(Math.abs(samples['legendGravel' + key].width / samples.legendGravelNarrow.width - ratio) < 1e-8);
    }
    for (const grade of [1, 2, 3, 4, 5, undefined]) {
      const track = layer(grade <= 2 ? 'better-tracks' : 'other-tracks');
      const sample = samples[grade ? 'legendTrack' + grade : 'legendTrackUnknown'];
      assert.equal(sample.color, evaluate(track.paint['line-color'], {tracktype: grade ? 'grade' + grade : undefined}));
      assert.deepEqual(sample.dash, track.paint['line-dasharray']);
      assert.equal(sample.casing, null);
    }
    assert.equal(samples.legendPath.color, layer('paths').paint['line-color']);
    assert.deepEqual(samples.legendPath.dash, layer('paths').paint['line-dasharray']);
    assert.equal(Object.keys(samples).length, 16);
  }
});

test('unknown ordinary surfaces use the narrow gravel stroke without claiming a matched surface', () => {
  for (const dark of [false, true]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    const layer = id => style.layers.find(item => item.id === id);
    const base = layer('roads'), casing = layer('road-casing');
    const corrected = layer('digiroad-surface');
    for (const highway of ['service', 'unclassified', 'residential', 'tertiary', 'primary']) {
      const unknown = {highway};
      const gravel = {highway, surface: 'gravel'};
      assert.equal(evaluate(base.paint['line-color'], unknown), '#155DFC');
      assert.equal(evaluate(casing.filter, unknown), false);
      for (const zoom of [10, 13, 17]) {
        const floor = evaluate(base.paint['line-width'], gravel, zoom);
        assert.equal(evaluate(base.paint['line-width'], unknown, zoom), floor);
        // Even a wide width-only fragment is still of unknown surface.
        const widthOnly = {highway, osm_surface_group: 'unknown',
          matched_sources: 'width', width_cm: 250, surface_change: 'unchanged'};
        assert.equal(evaluate(corrected.filter, widthOnly), false);
        assert.equal(evaluate(corrected.filter, {...widthOnly, width_cm: 700}), false);
        // Verified gravel is now able to use its measured width without
        // covering a non-existent unknown-surface casing.
        const confirmed = {...widthOnly, matched_sources: 'surface,width',
          surface_code: 3, surface_change: 'added'};
        assert.equal(evaluate(corrected.filter, confirmed), true);
        assert.equal(evaluate(corrected.paint['line-width'], confirmed, zoom), floor);
        const paved = {...confirmed, surface_code: 1};
        assert.equal(evaluate(corrected.filter, paved), true);
        assert.notEqual(evaluate(corrected.paint['line-color'], paved), '#155DFC');
        assert.equal(evaluate(layer('digiroad-surface-casing').filter, paved), true);
      }
    }
    const legend = plannerLegendEntries(dark);
    const unknown = legend.find(item => item.key === 'legendUnknown');
    const narrow = legend.find(item => item.key === 'legendGravelNarrow');
    assert.equal(unknown.color, narrow.color);
    assert.equal(unknown.width, narrow.width);
    assert.equal(unknown.casing, null);
  }
});

test('recognized matched codes correct only affected ordinary-road fragments in both themes', () => {
  const match = { matched_sources: 'condition,surface,width', highway: 'unclassified',
    surface_change: 'conflict', osm_surface_group: 'paved', candidate_surface: 'unknown' };
  for (const dark of [false, true]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    const surface = style.layers.find(layer => layer.id === 'digiroad-surface');
    const casing = style.layers.find(layer => layer.id === 'digiroad-surface-casing');
    const theme = dark ? 'dark' : 'light';
    for (const code of [1, 2, 99, 3]) {
      assert.equal(evaluate(surface.filter, {...match, surface_code: code}), true);
    }
    const gravel = {...match, surface_code: 3};
    assert.equal(evaluate(surface.paint['line-color'], gravel), surfaceGroups[1][theme]);
    assert.equal(evaluate(casing.filter, gravel), false);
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
    assert.deepEqual(style.layers.find(layer => layer.id === 'roads').paint['line-color'], baseRoad.paint['line-color']);
  }
});

test('approved palette, one-pixel edges and width steps stay above the base in both themes', () => {
  for (const dark of [false, true]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    const layer = id => style.layers.find(item => item.id === id);
    const base = layer('roads'), casing = layer('road-casing');
    const road = layer('digiroad-surface'), edge = layer('digiroad-surface-casing');
    const get = (item, key, props, zoom = 13) => evaluate(item.paint[key], props, zoom);
    for (const zoom of [10, 11.7, 13, 17]) {
      const motorway = {highway: 'motorway', surface: 'asphalt'};
      const reference = get(base, 'line-width', motorway, zoom) / 2;
      assert.equal(get(base, 'line-color', motorway), '#FE7F01');
      assert.equal(get(casing, 'line-color', motorway), '#B25901');
      for (const highway of ['trunk','primary','secondary','tertiary']) {
        const properties = {highway, surface: 'asphalt', osm_surface_group: 'paved',
          surface_code: 1, matched_sources: 'surface,width', surface_change: 'unchanged'};
        assert.equal(get(base, 'line-color', properties), '#F4D03F');
        assert.equal(get(casing, 'line-color', properties), '#AB922C');
        assert.equal(get(base, 'line-width', properties, zoom), reference);
        assert.equal(get(casing, 'line-width', properties, zoom), reference + 2);
        for (const [width, ratio] of [[640,1], [650,1.5], [699,1.5], [700,2]]) {
          const measured = {...properties, width_cm: width};
          assert.equal(evaluate(road.filter, measured), true);
          const rendered = get(road, 'line-width', measured, zoom);
          assert.ok(Math.abs(rendered - reference * ratio) < 1e-8);
          assert.ok(Math.abs(get(edge, 'line-width', measured, zoom) - rendered - 2) < 1e-8);
        }
      }
      for (const highway of ['tertiary', 'unclassified', 'secondary']) {
        const properties = {highway, surface: 'gravel', osm_surface_group: 'unpaved',
          surface_code: 3, matched_sources: 'surface,width', surface_change: 'unchanged'};
        const floor = get(base, 'line-width', properties, zoom);
        assert.equal(get(base, 'line-color', properties), '#155DFC');
        assert.equal(evaluate(casing.filter, properties), false);
        for (const [width, ratio] of [[449,1], [450,1.7], [599,1.7], [600,2.4]]) {
          const measured = {...properties, width_cm: width};
          assert.equal(evaluate(road.filter, measured), true);
          assert.equal(evaluate(edge.filter, measured), false);
          assert.ok(Math.abs(get(road, 'line-width', measured, zoom) - floor * ratio) < 1e-8);
        }
      }
    }
    // Width-only observations preserve the recorded OSM surface and do not
    // infer a width from a source token or an untrusted/nonpositive value.
    const fallback = {highway: 'tertiary', osm_surface_group: 'unpaved', matched_sources: 'width', width_cm: 600};
    assert.equal(evaluate(road.filter, fallback), true);
    assert.equal(get(road, 'line-color', fallback), '#155DFC');
    for (const props of [{...fallback,width_cm:0}, {...fallback,width_cm:'600'}, {...fallback,matched_sources:'surface'}, {...fallback,highway:'track'}, {...fallback,osm_surface_group:'unknown'}]) {
      assert.equal(evaluate(road.filter, props), false);
    }
    const correction = {highway:'tertiary',surface:'asphalt',osm_surface_group:'paved',
      matched_sources:'surface,width',surface_change:'conflict',surface_code:3,width_cm:400};
    assert.equal(evaluate(edge.filter, correction), false);
    assert.ok(get(road, 'line-width', correction) >= get(casing,'line-width', correction));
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
