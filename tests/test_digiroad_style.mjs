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

test('compatible Digiroad retains stable base roads; condition and diagnostics are optional', () => {
  for (const dark of [true, false]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    assert.equal(style.sources.digiroad.url, 'pmtiles://' + overlay);
    assert.equal(style.sources.osm.url, 'pmtiles://' + archive);
    const layers = style.layers.filter(layer => layer.source === 'digiroad');
    assert.equal(layers.length, 3);
    const layer = id => layers.find(item => item.id === id);
    const base = mapStyle(archive, dark);
    for (const id of ["roads", "road-casing", "better-tracks", "other-tracks", "paths"]) {
      assert.deepEqual(style.layers.find(item => item.id === id), base.layers.find(item => item.id === id));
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
      ['legendGravelWide', 'primary', 'gravel'],
      ['legendGravelMiddle', 'tertiary', 'gravel'],
      ['legendGravelNarrow', 'service', 'gravel'],
      ['legendLocal', 'residential', 'asphalt'],
      ['legendUnknown', 'service', undefined],
    ]) {
      const props = {highway, surface};
      assert.equal(samples[key].color, evaluate(layer('roads').paint['line-color'], props));
      const casing = ['road-casing', 'wide-gravel-casing'].map(layer)
        .find(item => evaluate(item.filter, props));
      assert.equal(samples[key].casing, casing ?
        evaluate(casing.paint['line-color'], props) : null);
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

test('missing surface does not interrupt numbered roads or residential streets', () => {
  for (const dark of [false, true]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    const base = style.layers.find(layer => layer.id === 'roads');
    const casing = style.layers.find(layer => layer.id === 'road-casing');
    for (const highway of ['motorway', 'primary', 'secondary', 'tertiary', 'residential', 'living_street']) {
      const known = {highway, surface: 'asphalt'};
      for (const surface of [undefined, '']) {
        const missing = {highway, surface};
        assert.equal(evaluate(base.paint['line-color'], missing), evaluate(base.paint['line-color'], known));
        assert.equal(evaluate(casing.filter, missing), true);
        for (const zoom of [10, 13, 17]) {
          assert.equal(evaluate(base.paint['line-width'], missing, zoom),
            evaluate(base.paint['line-width'], known, zoom));
        }
      }
      // Never recolour a genuinely recorded unpaved section to paved.
      assert.equal(evaluate(base.paint['line-color'], {highway, surface: 'gravel'}), '#155DFC');
      assert.equal(evaluate(casing.filter, {highway, surface: 'gravel'}), false);
    }
    for (const highway of ['service', 'unclassified']) {
      assert.equal(evaluate(base.paint['line-color'], {highway}), '#155DFC');
      assert.equal(evaluate(casing.filter, {highway}), false);
    }
    assert.equal(evaluate(base.paint['line-color'], {highway: 'primary', surface: 'unknown'}), '#155DFC');
  }
});

test('adjacent short width observations cannot change the road stroke or overwrite source surfaces', () => {
  for (const dark of [false, true]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options);
    const roads = style.layers.find(layer => layer.id === 'roads');
    const casing = style.layers.find(layer => layer.id === 'road-casing');
    const theme = dark ? 'dark' : 'light';
    for (const surface of ['asphalt', 'gravel']) {
      const base = {highway: 'tertiary', surface};
      for (const zoom of [10, 11.7, 13, 17]) {
        for (const width_cm of [250, 449, 450, 599, 600, 649, 650, 699, 700]) {
          const fragment = {...base, width_cm, matched_sources: 'surface,width',
            surface_code: surface === 'asphalt' ? 3 : 1, surface_change: 'conflict'};
          for (const key of ['line-width', 'line-color']) {
            assert.equal(evaluate(roads.paint[key], fragment, zoom), evaluate(roads.paint[key], base, zoom));
          }
        }
      }
    }
    assert.equal(evaluate(roads.paint['line-color'], {highway: 'tertiary', surface: 'gravel'}), surfaceGroups[1][theme]);
    assert.equal(evaluate(casing.filter, {highway: 'tertiary', surface: 'gravel'}), false);
    assert.ok(!style.layers.some(layer => layer.id === 'digiroad-surface' || layer.id === 'digiroad-surface-casing'));
    assert.equal(style.layers.find(layer => layer.id === 'digiroad-details').paint['line-opacity'], 0);
  }
});

test('approved palette and casing retain stable class-based width hierarchy at every zoom', () => {
  for (const dark of [false, true]) {
    const style = mapStyle(archive, dark);
    const roads = style.layers.find(layer => layer.id === 'roads');
    const casing = style.layers.find(layer => layer.id === 'road-casing');
    for (const zoom of [4, 10, 11.7, 13, 17]) {
      const width = (highway, surface) => evaluate(roads.paint['line-width'], {highway, surface}, zoom);
      const reference = width('tertiary', 'asphalt');
      for (const [highway, ratio] of [['motorway', 2], ['primary', 2], ['trunk', 2], ['secondary', 1.5], ['tertiary', 1]]) {
        const props = {highway, surface: 'asphalt'};
        assert.equal(evaluate(roads.paint['line-color'], props), highway === 'motorway' ? '#FE7F01' : '#F4D03F');
        assert.equal(evaluate(casing.paint['line-color'], props), highway === 'motorway' ? '#B25901' : '#AB922C');
        assert.ok(Math.abs(width(highway, 'asphalt') - reference * ratio) < 1e-8);
        assert.ok(Math.abs(evaluate(casing.paint['line-width'], props, zoom) - width(highway, 'asphalt') - 2) < 1e-8);
      }
      assert.ok(width('primary', 'gravel') > width('secondary', 'gravel'));
      assert.ok(width('secondary', 'gravel') > width('service', 'gravel'));
      assert.ok(width('tertiary', 'gravel') >= width('service', 'gravel'));
      assert.equal(width('service', 'gravel'), width('service', undefined));
    }
  }
});

import { compatibleDigiroadPackage } from '../custom_components/trackatlas/frontend/local-map/preview.mjs';

test('a stale or unbound OSM snapshot cannot enable Digiroad observations', () => {
  const info = {region: 'finland', schema: 1, bytes: 127, base_sha256: 'current'};
  assert.equal(compatibleDigiroadPackage(info, 'current'), true);
  assert.equal(compatibleDigiroadPackage(info, 'newer'), false);
  assert.equal(compatibleDigiroadPackage({...info, base_sha256: undefined}, 'current'), false);
  assert.equal(compatibleDigiroadPackage({...info, base_sha256: undefined}, undefined), false);
  assert.equal(compatibleDigiroadPackage({...info, schema: 2}, 'current'), true);
  assert.equal(compatibleDigiroadPackage({...info, schema: 3}, 'current'), false);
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

test('schema 2 draws coherent measured width classes without narrowing the class-based base', () => {
  for (const dark of [false, true]) {
    const style = addDigiroadStyle(mapStyle(archive, dark), overlay, dark, options, false, true);
    const layer = id => style.layers.find(item => item.id === id);
    const baseWidth = layer('roads').paint['line-width'];
    const wholeWidth = layer('reconciled-roads').paint['line-width'];
    const props = {highway: 'tertiary', surface: 'asphalt', candidate_surface: 'paved', osm_surface_group: 'paved'};
    const neutral = evaluate(baseWidth, props);
    assert.equal(evaluate(wholeWidth, {...props, width_class: 1}), neutral);
    assert.equal(evaluate(wholeWidth, {...props, width_class: 2}), 1.5 * neutral);
    assert.equal(evaluate(wholeWidth, {...props, width_class: 3}), 2 * neutral);
    assert.equal(evaluate(layer('reconciled-road-casing').paint['line-width'], {...props, width_class: 3}), 2 * neutral + 2);
    const gravel = {...props, highway: 'service', surface: 'gravel', candidate_surface: 'unpaved', osm_surface_group: 'unpaved'};
    const gravelBase = evaluate(baseWidth, gravel);
    assert.equal(evaluate(wholeWidth, {...gravel, width_class: 1}), gravelBase);
    assert.equal(evaluate(wholeWidth, {...gravel, width_class: 2}), 1.7 * gravelBase);
    assert.equal(evaluate(wholeWidth, {...gravel, width_class: 3}), 2.4 * gravelBase);
    const casing = layer('reconciled-road-casing');
    for (const highway of ['primary', 'secondary', 'tertiary', 'service']) {
      for (const width_class of [0, 1, 2, 3]) {
        for (const sample of [props, gravel]) {
          const road = {...sample, highway, width_class};
          assert.ok(evaluate(wholeWidth, road) >= evaluate(baseWidth, road));
        }
      }
    }
    for (const width_class of [0, 1, 2, 3]) {
      const measured = {...gravel, width_class};
      assert.equal(evaluate(casing.filter, measured), width_class === 3);
      if (width_class === 3) {
        assert.equal(evaluate(casing.paint['line-color'], measured), '#0F41B0');
        for (const zoom of [10, 11.7, 13, 17]) {
          for (const osm_surface_group of ['unpaved', 'unknown']) {
            const corrected = {...measured, osm_surface_group};
            assert.ok(Math.abs(evaluate(casing.paint['line-width'], corrected, zoom)
              - evaluate(wholeWidth, corrected, zoom) - 2) < 1e-8);
          }
        }
      }
    }
  }
});

test('estimated condition has the same toggle and good color but distinct source', () => {
  const data = {type: 'FeatureCollection', features: [{type: 'Feature', properties: {condition: 2, estimated_condition: 4}, geometry: {type: 'LineString', coordinates: [[24,60],[24.001,60]]}}]};
  const style = addDigiroadStyle(mapStyle(archive), overlay, false, options, true, true, data);
  const layer = style.layers.find(item => item.id === 'digiroad-condition-estimate');
  assert.equal(layer.source, 'condition-estimate');
  assert.equal(layer.paint['line-color'], '#168344');
  assert.equal(layer.layout.visibility, 'none');
  const changes = [];
  setDigiroadVisibility({getLayer: id => style.layers.find(item => item.id === id), setLayoutProperty: (...args) => changes.push(args)}, {condition:true, coverage:false});
  assert.ok(changes.some(args => args[0] === layer.id && args[2] === 'visible'));
  assert.equal(data.features[0].properties.condition, 2);
});

test('only the widest regular gravel road class receives a darker one-pixel casing', () => {
  for (const dark of [false, true]) {
    const style = mapStyle(archive, dark);
    const layer = id => style.layers.find(item => item.id === id);
    const casing = layer('wide-gravel-casing');
    assert.equal(casing.paint['line-color'], '#0F41B0');
    for (const highway of ['primary', 'primary_link', 'trunk', 'secondary', 'tertiary', 'service', 'track', 'path']) {
      const props = {highway, surface: 'gravel'};
      assert.equal(evaluate(casing.filter, props), ['primary', 'primary_link', 'trunk'].includes(highway));
      assert.equal(evaluate(casing.filter, {...props, surface: 'unknown'}), false);
      for (const zoom of [4, 10, 11.7, 13, 17]) {
        assert.ok(Math.abs(evaluate(casing.paint['line-width'], props, zoom)
          - evaluate(layer('roads').paint['line-width'], props, zoom) - 2) < 1e-8);
      }
    }
    assert.ok(style.layers.indexOf(casing) < style.layers.indexOf(layer('roads')));
  }
});
