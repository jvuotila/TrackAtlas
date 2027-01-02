import { addPavementStyle, compatiblePavement, pavementKinds, pavementDetailsRows } from "./pavement-style.mjs";
import { addTerrainStyle, setTerrainVisibility, conditionDateLabel } from "./terrain-style.mjs";
import { mapStyle, plannerLegendEntries } from "./style.mjs";
import { addDigiroadStyle, setDigiroadVisibility } from "./digiroad-style.mjs";
import { bindBarrierIcons, setBarrierVisibility, barrierHits, expandBarrierCluster } from "./barriers.mjs";

const base = new URL("./", import.meta.url).href;
const endpoint = "/api/trackatlas/public-map/";
const scripts = new Map();

// Load the bundled renderer only when the planner is opened.
function loadScript(name) {
  if (!scripts.has(name)) {
    const promise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = base + name;
      script.onload = resolve;
      script.onerror = () => {
        script.remove();
        scripts.delete(name);
        reject(new Error("Local renderer unavailable"));
      };
      document.head.append(script);
    });
    scripts.set(name, promise);
  }
  return scripts.get(name);
}

function loadStyles(workspace) {
  if (workspace.querySelector("link[data-local-map]")) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = base + "maplibre-gl.css";
    link.dataset.localMap = "";
    link.onload = resolve;
    link.onerror = () => {
      link.remove();
      reject(new Error("Local map stylesheet unavailable"));
    };
    workspace.prepend(link);
  });
}

// Rendering the legend does not load MapLibre or request any map data.
export function renderPlannerLegend(target, dark, text) {
  const document = target.ownerDocument;
  const svgNamespace = "http://www.w3.org/2000/svg";
  const content = document.createDocumentFragment();
  let list = document.createElement("ul");
  list.className = "map-legend-list";
  content.append(list);
  for (const entry of plannerLegendEntries(dark)) {
    if (entry.key === "legendTrack1") {
      const heading = document.createElement("h3");
      heading.textContent = text.legendTracks;
      list = document.createElement("ul");
      list.className = "map-legend-list";
      content.append(heading, list);
    }
    const row = document.createElement("li");
    const swatch = document.createElementNS(svgNamespace, "svg");
    swatch.setAttribute("viewBox", "0 0 84 26");
    swatch.setAttribute("aria-hidden", "true");
    swatch.style.backgroundColor = dark ? "#294c40" : "#c5dfb2";
    const line = (color, width) => {
      const stroke = document.createElementNS(svgNamespace, "line");
      for (const [name, value] of Object.entries({
        x1: 5, y1: 13, x2: 79, y2: 13, stroke: color, "stroke-width": width,
      })) stroke.setAttribute(name, String(value));
      if (entry.dash) stroke.setAttribute("stroke-dasharray", entry.dash.map(length => length * width).join(" "));
      stroke.setAttribute("stroke-linecap", "round");
      swatch.append(stroke);
    };
    if (entry.casing) line(entry.casing, entry.width + 2);
    line(entry.color, entry.width);
    const label = document.createElement("span");
    label.textContent = text[entry.key];
    row.append(swatch, label);
    list.append(row);
  }
  const note = document.createElement("p");
  note.className = "map-legend-note";
  note.textContent = text.legendWidthNote;
  target.replaceChildren(content, note);
}

export function compatibleDigiroadPackage(info, baseVersion) {
  return info.region === "finland" && [1, 2].includes(info.schema) &&
    Number.isSafeInteger(info.bytes) && info.bytes >= 127 &&
    typeof baseVersion === "string" && info.base_sha256 === baseVersion;
}

// Select the topmost relevant local feature, preserving cluster expansion
// and giving visible barriers precedence over the underlying road.
export function pickMapFeature(map, point, gates, pavement = {}, selected = []) {
  if (!map.isStyleLoaded()) return;
  if (gates && expandBarrierCluster(map, point)) return;
  const barrier = gates && barrierHits(map, point)[0];
  if (barrier) return {feature: barrier, title: "localMapBarrierDetails"};
  const hit = ids => {
    const layers = ids.filter(id => map.getLayer(id));
    return layers.length ? map.queryRenderedFeatures(point, {layers})[0] : undefined;
  };
  const work = hit(selected.filter(kind => Object.hasOwn(pavement, kind)).map(kind => "pavement-" + kind));
  if (work) {
    const kind = work.source.replace(/^pavement-/, "");
    return {feature: work, title: pavementKinds[kind].label, pavement: pavement[kind].pavement};
  }
  const estimated = hit(["digiroad-condition-estimate"]);
  if (estimated) return {feature: estimated, title: "roadDetailEstimatedCondition"};
  const supplemental = hit(["digiroad-condition-overview", "digiroad-condition",
    "digiroad-coverage", "digiroad-details"]);
  const reconciledRoad = hit(["reconciled-roads"]);
  if (supplemental) {
    if (reconciledRoad && supplemental.properties?.osm_id === reconciledRoad.properties?.osm_id) {
      return {feature: {...supplemental, properties: {
        ...supplemental.properties,
        width_min_cm: reconciledRoad.properties.width_min_cm,
        width_max_cm: reconciledRoad.properties.width_max_cm,
      }}, title: "localMapDigiroadDetails"};
    }
    return {feature: supplemental, title: supplemental.source === "condition-overview"
      ? "localMapConditionOverviewDetails" : "localMapDigiroadDetails"};
  }
  if (reconciledRoad) return {feature: reconciledRoad, title: "roadDetailReconciled"};
  const road = hit(["roads", "better-tracks", "other-tracks", "paths"]);
  if (road) return {feature: road, title: "localMapRoadDetails"};
}

function appendDetailRows(details, rows, text, document) {
  for (const [key, value] of rows) {
    if (value == null || value === "") continue;
    const row = document.createElement("div");
    row.className = "local-map-detail-row";
    const label = document.createElement("span");
    label.textContent = text[key];
    const content = document.createElement("span");
    content.textContent = String(value);
    row.append(label, content);
    details.append(row);
  }
}

export function roadDetailRows(properties, text) {
  const p = properties ?? {};
  const surfaces = {paved: "roadSurfacePaved", unpaved: "roadSurfaceUnpaved",
    unknown: "roadSurfaceUnknown", asphalt: "roadSurfaceAsphalt", gravel: "roadSurfaceGravel",
    compacted: "roadSurfaceCompacted", concrete: "roadSurfaceConcrete", dirt: "roadSurfaceDirt",
    ground: "roadSurfaceDirt", sand: "roadSurfaceSand"};
  const highway = {motorway: "roadClassMotorway", trunk: "roadClassMain", primary: "roadClassMain",
    secondary: "roadClassRegional", tertiary: "roadClassConnecting", residential: "roadClassResidential",
    service: "roadClassService", unclassified: "roadClassLocal", track: "roadClassTrack", path: "roadClassPath"};
  const conditions = {1: "roadConditionVeryPoor", 2: "roadConditionPoor", 3: "roadConditionFair",
    4: "roadConditionGood", 5: "roadConditionVeryGood"};
  const label = (values, value) => Object.hasOwn(values, value) ? text[values[value]] : value;
  const measured = Number.isInteger(p.condition) && p.condition >= 1 && p.condition <= 5;
  return [
    ["roadDetailName", p.name],
    ["roadDetailClass", label(highway, p.highway)],
    ["roadDetailSurface", label(surfaces, p.osm_surface || p.surface || p.osm_surface_group)],
    ["roadDetailCandidateSurface", label(surfaces, p.candidate_surface)],
    ["roadDetailWidth", Number.isFinite(p.width_cm) && p.width_cm > 0 ? p.width_cm : undefined],
    ["roadDetailWidthRange", Number.isFinite(p.width_min_cm) && p.width_min_cm > 0
      ? p.width_min_cm + "–" + p.width_max_cm : undefined],
    ["roadDetailCondition", measured ? label(conditions, p.condition) + " (" + p.condition + "/5)" : undefined],
    ["roadDetailPavingDate", p.paving_date],
    ["roadDetailMeasurementDate", p.observed],
    ["roadDetailSourceYears", p.source_years],
    ["roadDetailGravelClass", p.gravel_class],
    ["roadDetailTrackClass", p.tracktype],
  ];
}

export function mapFeatureDetails(selection, text, document) {
  const details = document.createElement("div");
  details.className = "local-map-feature-details";
  const heading = document.createElement("strong");
  heading.textContent = text[selection.title];
  details.append(heading);
  const properties = selection.feature.properties ?? {};
  const note = value => {
    const paragraph = document.createElement("p");
    paragraph.className = "local-map-detail-note";
    paragraph.textContent = value;
    details.append(paragraph);
  };
  if (selection.pavement) {
    note(text.pavementScheduleNote);
    appendDetailRows(details, pavementDetailsRows(properties, selection.pavement), text, document);
    return details;
  }
  if (selection.title !== "localMapBarrierDetails") {
    appendDetailRows(details, roadDetailRows(properties, text), text, document);
    if (selection.feature.source === "condition-estimate") {
      note(text.roadDetailEstimateNote);
      if (!properties.observed) note(text.roadDetailConditionDateUnknown);
    }
    if (selection.feature.source === "digiroad" || selection.feature.source === "condition-overview") {
      note(text.roadDetailCandidateNote);
      if (Number.isInteger(properties.condition) && properties.condition >= 1 && properties.condition <= 5) {
        note(text.roadDetailConditionDateUnknown);
      }
      if (properties.surface_change === "conflict") note(text.roadDetailConflict);
    }
    const raw = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = text.roadDetailSourceFields;
    raw.append(summary);
    for (const [name, value] of Object.entries(properties)) {
      if (value == null || value === "" || (selection.feature.source === "digiroad" && value === 0)) continue;
      const row = document.createElement("div");
      row.textContent = `${name}: ${value}`;
      raw.append(row);
    }
    details.append(raw);
    return details;
  }
  // Gate fields retain their existing source semantics (including zero values).
  for (const [name, value] of Object.entries(properties)) {
    if (value == null || value === "") continue;
    const row = document.createElement("div");
    row.textContent = `${name}: ${value}`;
    details.append(row);
  }
  return details;
}

// MapLibre emits errors for individual sources/tiles as well as startup errors.
// A cancelled request while panning is not a map service failure.
export function plannerErrorSource(event) {
  const error = event?.error;
  if (error?.name === "AbortError" || error?.message === "AbortError") return null;
  const labels = {
    osm: "mapPackageBase", digiroad: "mapPackageDigiroad",
    "condition-estimate": "localMapDigiroadCondition", "condition-overview": "localMapDigiroadCondition", "barrier-overview": "localMapGates",
    sea: "mapPackageSea", relief: "mapPackageRelief", hillshade: "mapPackageHillshade",
    terrain: "localMapTerrain", contours: "localMapTerrain",
    "pavement-roads": "mapPavementRoads", "pavement-cycling": "mapPavementCycling",
    "pavement-gravel": "mapPavementGravel",
  };
  return Object.hasOwn(labels, event?.sourceId) ? labels[event.sourceId] : "localMapUnknownSource";
}

export async function fetchLocalRange(fetch, resource, options) {
  let response = await fetch(resource, options);
  // A busy local companion may briefly reject a range. Retry once, never
  // relax the pinned version, range or integrity checks.
  if (response.status === 503 && !options.signal.aborted) {
    await new Promise(resolve => setTimeout(resolve, 150));
    options.signal.throwIfAborted();
    response = await fetch(resource, options);
  }
  return response;
}

export async function openPreview(workspace, hass, signal, text) {
  const status = workspace.querySelector(".local-map-status");
  const refresh = workspace.querySelector(".local-map-refresh");
  const container = workspace.querySelector(".local-map-canvas");
  const gates = workspace.querySelector(".local-map-gates");
  const dark = workspace.querySelector(".local-map-dark");
  const diagnostics = workspace.querySelector(".local-map-diagnostics");
  const coverage = workspace.querySelector(".local-map-digiroad-coverage");
  const condition = workspace.querySelector(".local-map-digiroad-condition");
  const terrain = workspace.querySelector(".local-map-terrain");
  const hillshade = workspace.querySelector(".local-map-hillshade");
  const toolbar = workspace.querySelector(".local-map-layer-controls");
  const terrainGroup = workspace.querySelector(".local-map-terrain-group");
  const pavementGroup = workspace.querySelector(".local-map-pavement-group");
  const pavementControls = Object.fromEntries(Object.keys(pavementKinds).map(kind =>
    [kind, workspace.querySelector(".local-map-pavement-" + kind)]));
  const pavement = {};
  const selectedPavement = () => Object.keys(pavement).filter(kind => pavementControls[kind]?.checked);
  if (pavementGroup) pavementGroup.hidden = true;
  for (const control of Object.values(pavementControls)) {
    if (control) {
      control.disabled = true;
      control.closest("label").hidden = true;
    }
  }
  const received = workspace.querySelector(".local-map-condition-date");
  received.hidden = true;
  toolbar.hidden = true;
  terrainGroup.hidden = true;
  terrain.closest("label").hidden = true;
  hillshade.closest("label").hidden = true;
  terrain.disabled = true;
  hillshade.disabled = true;
  let hillshadeDelivered;
  const terrainOptions = () => ({ terrain: terrain.checked, hillshade: hillshade.checked, hillshadeDelivered });
  const note = workspace.querySelector(".local-map-digiroad-note");
  const controls = [coverage, condition];
  diagnostics.hidden = true;
  condition.closest("label").hidden = true;
  condition.disabled = true;
  note.hidden = true;
  const options = () => ({ coverage: coverage.checked, condition: condition.checked });
  const start = performance.now();
  let map;
  let popup;
  let registered = false;
  let overviewRegistered = false;
  let controlObserver;
  const close = () => {
    if (controlObserver) {
      controlObserver.disconnect();
      controlObserver = undefined;
      workspace.style.removeProperty("--planner-attribution-space");
      workspace.style.removeProperty("--planner-layer-height");
    }
    popup?.remove();
    map?.remove();
    map = undefined;
    if (registered) window.maplibregl.removeProtocol("pmtiles");
    registered = false;
    if (overviewRegistered) window.maplibregl.removeProtocol("trackatlas-condition");
    overviewRegistered = false;
  };
  signal.addEventListener("abort", close, { once: true });
  const active = () => !signal.aborted;
  try {
    status.textContent = text.localMapLoading;
    const response = await hass.fetchWithAuth(endpoint + "status", { signal });
    if (!active()) return;
    if (response.status === 404) {
      status.textContent = text.localMapMissing;
      refresh.hidden = false;
      return;
    }
    if (!response.ok) throw new Error("Local map service unavailable");
    if (!active()) return;
    const info = await response.json();
    if (info.region !== "finland" || info.schema !== 5 || !Number.isSafeInteger(info.bytes) || info.bytes < 127) {
      throw new Error("Incompatible map package");
    }
    if (!active()) return;
    await Promise.all([loadScript("maplibre-gl.js"), loadScript("pmtiles.js"), loadStyles(workspace)]);
    if (!active()) return;
    const baseVersion = info.sha256;
    const archiveUrl = location.origin + endpoint + "finland.pmtiles";
    const source = (resource, packageInfo, url) => ({
      getKey: () => url,
      async getBytes(offset, length, tileSignal) {
        const end = offset + length - 1;
        if (!active() || !Number.isSafeInteger(offset) || !Number.isSafeInteger(length) ||
            offset < 0 || length < 1 || length > 8 * 1024 * 1024 || end >= packageInfo.bytes) {
          throw new Error("Invalid local map byte range");
        }
        const result = await fetchLocalRange((url, options) => hass.fetchWithAuth(url, options), endpoint + resource, {
          signal: tileSignal ? AbortSignal.any([signal, tileSignal]) : signal,
          headers: { Range: `bytes=${offset}-${end}`, "If-Match": `"${packageInfo.sha256}"` },
          cache: "no-store",
        });
        if (result.status !== 206 ||
            result.headers.get("Content-Range") !== `bytes ${offset}-${end}/${packageInfo.bytes}`) {
          throw new Error("Invalid local map response");
        }
        const data = await result.arrayBuffer();
        if (data.byteLength !== length) throw new Error("Incomplete local map range");
        return { data, etag: packageInfo.sha256 };
      },
    });
    const archive = new window.pmtiles.PMTiles(source("finland.pmtiles", info, archiveUrl));
    const header = await archive.getHeader();
    const metadata = await archive.getMetadata();
    if (!active()) return;
    if (header.specVersion !== 3 || !Array.isArray(metadata.vector_layers)) {
      throw new Error("Unsupported archive");
    }
    const layers = metadata.vector_layers.map(layer => layer.id).filter(id => id !== "barriers");
    const protocol = new window.pmtiles.Protocol();
    protocol.add(archive);
    let digiroadUrl;
    let digiroadVersion;
    let reconciled = false;
    try {
      const response = await hass.fetchWithAuth(endpoint + "digiroad-status", { signal });
      if (response.ok) {
        const info = await response.json();
        if (!compatibleDigiroadPackage(info, baseVersion)) {
          throw new Error("Unsupported Digiroad package");
        }
        const url = location.origin + endpoint + "digiroad.pmtiles";
        const digiroad = new window.pmtiles.PMTiles(source("digiroad.pmtiles", info, url));
        const header = await digiroad.getHeader();
        const metadata = await digiroad.getMetadata();
        if (header.specVersion !== 3 || !metadata.vector_layers?.some(layer => layer.id === "digiroad")) {
          throw new Error("Unsupported Digiroad archive");
        }
        if (info.schema === 2 && !metadata.vector_layers.some(layer => layer.id === "reconciled")) {
          throw new Error("Missing reconciled road layer");
        }
        reconciled = info.schema === 2;
        protocol.add(digiroad);
        digiroadUrl = url;
        digiroadVersion = info.sha256;
        diagnostics.hidden = false;
        condition.closest("label").hidden = false;
        condition.disabled = false;
        note.textContent = reconciled ? text.localMapReconciledNote : text.localMapDigiroadNote;
        note.hidden = false;
        received.textContent = conditionDateLabel(info.condition_retrieved, text, hass.language);
        received.hidden = !condition.checked;
      } else {
        throw new Error("Digiroad service unavailable");
      }
    } catch {
      if (!active()) return;
      note.textContent = text.localMapDigiroadUnavailable;
      note.hidden = false;
    }
    if (!active()) return;
    const terrainArchives = {};
    for (const [kind, resource, layer, control] of [
      ["sea", "sea.pmtiles", "sea"],
      ["relief", "relief.pmtiles", "relief"],
      ["terrain", "contours.pmtiles", "contours", terrain],
      ["hillshade", "hillshade.pmtiles", null, hillshade],
    ]) {
      try {
        const response = await hass.fetchWithAuth(endpoint + kind + "-status", { signal });
        if (!response.ok || !active()) continue;
        const info = await response.json();
        if (info.region !== "finland" || info.schema !== 1 || !Number.isSafeInteger(info.bytes) || info.bytes < 127) continue;
        const url = location.origin + endpoint + resource;
        const optional = new window.pmtiles.PMTiles(source(resource, info, url));
        const header = await optional.getHeader();
        if (!active()) return;
        if (header.specVersion !== 3) continue;
        if (kind === "hillshade") {
          if (header.tileType !== 2 || header.minZoom !== 8 || header.maxZoom !== 11 ||
              typeof info.delivered !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(info.delivered)) continue;
          hillshadeDelivered = info.delivered;
        } else {
          const metadata = await optional.getMetadata();
          if (!active()) return;
          if (!metadata.vector_layers?.some(item => item.id === layer)) continue;
        }
        protocol.add(optional);
        terrainArchives[kind] = url;
        if (control) {
          control.closest("label").hidden = false;
          control.disabled = false;
          terrainGroup.hidden = false;
        }
      } catch {
        // Optional data never prevents the base from opening.
      }
    }
    if (!active()) return;
    // Optional source data stays local; the HA proxy pins the verified snapshot.
    let pavementGeneration = 0;
    const pavementVersions = {};
    const loadPavement = async () => {
      const generation = ++pavementGeneration;
      const next = {};
      const versions = {};
      try {
        const response = await hass.fetchWithAuth(endpoint + "pavement-status", {signal});
        if (response.ok && active()) {
          const status = await response.json();
          if (status.schema === 1 && Array.isArray(status.families)) {
            for (const kind of Object.keys(pavementKinds)) {
              if (!active() || generation !== pavementGeneration) return false;
              const entry = status.families.find(row => row.kind === kind)?.active;
              if (!pavementControls[kind] || !entry || !/^[a-f0-9]{64}$/.test(entry.data_version)) continue;
              if (pavementVersions[kind] === entry.data_version) {
                next[kind] = pavement[kind];
                versions[kind] = entry.data_version;
                continue;
              }
              try {
                const result = await hass.fetchWithAuth(endpoint + "pavement-" + kind, {
                  signal, cache: "no-store", headers: {"If-Match": `"${entry.data_version}"`},
                });
                if (!result.ok || !active()) continue;
                const data = await result.json();
                if (!compatiblePavement(data, kind, entry) || !active()) continue;
                next[kind] = data;
                versions[kind] = entry.data_version;
              } catch {
                // Failure of one family must not prevent other map data from loading.
              }
            }
          }
        }
      } catch {
        // Older companion versions have no pavement source capability.
      }
      if (!active() || generation !== pavementGeneration) return false;
      const changed = Object.keys(pavementKinds).some(kind => versions[kind] !== pavementVersions[kind]);
      for (const [kind, control] of Object.entries(pavementControls)) {
        if (next[kind]) {
          pavement[kind] = next[kind];
          pavementVersions[kind] = versions[kind];
        } else {
          delete pavement[kind];
          delete pavementVersions[kind];
        }
        if (control) {
          control.disabled = !next[kind];
          control.closest("label").hidden = !next[kind];
        }
      }
      if (pavementGroup) pavementGroup.hidden = !Object.keys(pavement).length;
      return changed;
    };
    await loadPavement();
    if (!active()) return;
    let barrierOverview;
    let conditionOverview = false;
    let overviewVersion;
    let estimateAvailable = false;
    const emptyEstimate = {type: "FeatureCollection", features: []};
    let estimates = null;
    let estimateGeneration = 0;
    let estimateState = "unavailable";
    const conditionDateText = received.textContent;
    const estimateMessage = () => {
      if (!estimateAvailable) return;
      received.textContent = conditionDateText + " · " + text[
        estimateState === "loading" ? "roadEstimateLoading" :
        estimateState === "ready" ? "roadEstimateReady" : "roadEstimateUnavailable"
      ];
    };
    const conditionUrl = /^trackatlas-condition:\/\/tile\/([89])\/(\d{1,3})\/(\d{1,3})$/;
    try {
      const result = await hass.fetchWithAuth(endpoint + "overview-status", { signal });
      if (result.ok) {
        const overview = await result.json();
        if (overview.region === "finland" && [1, 2].includes(overview.schema) && (!overview.base_sha256 || overview.base_sha256 === baseVersion)) {
          overviewVersion = overview.sha256;
          estimateAvailable = reconciled && overview.schema === 2 && overview.condition_estimate === true &&
            overview.digiroad_sha256 === digiroadVersion;
          conditionOverview = overview.condition === true && Boolean(digiroadUrl) && (!overview.digiroad_sha256 || overview.digiroad_sha256 === digiroadVersion);
          if (overview.barriers === true) {
            const response = await hass.fetchWithAuth(endpoint + "barriers-overview", { signal, headers: overviewVersion ? { "If-Match": `"${overviewVersion}"` } : {} });
            if (response.ok) {
              const data = await response.json();
              if (data.type === "FeatureCollection" && Array.isArray(data.features)) barrierOverview = data;
            }
          }
        }
      }
    } catch {
      // The base and detailed Digiroad layers remain usable without overviews.
    }
    if (!active()) return;
    if (conditionOverview) {
      window.maplibregl.addProtocol("trackatlas-condition", async (params, controller) => {
        const match = conditionUrl.exec(params.url);
        if (!match || !active()) throw new Error("Invalid condition overview tile");
        const [, z, x, y] = match;
        const response = await hass.fetchWithAuth(endpoint + `condition-${z}-${x}-${y}.mvt`, {
          signal: AbortSignal.any([signal, controller.signal]), cache: "no-store",
          headers: overviewVersion ? { "If-Match": `"${overviewVersion}"` } : {},
        });
        if (!response.ok) throw new Error("Condition overview unavailable");
        return { data: await response.arrayBuffer() };
      });
      overviewRegistered = true;
    }
    const loadEstimates = async () => {
      const generation = ++estimateGeneration;
      if (!estimateAvailable || !overviewVersion || !condition.checked) return false;
      estimateState = "loading";
      estimateMessage();
      let next = null;
      try {
        const response = await fetchLocalRange((url, options) => hass.fetchWithAuth(url, options),
          endpoint + "condition-estimate", {signal, headers: {"If-Match": '"' + overviewVersion + '"'}});
        if (response.ok) {
          const data = await response.json();
          if (data.type === "FeatureCollection" && Array.isArray(data.features) &&
              data.overview_sha256 === overviewVersion) next = data;
        }
      } catch {
        // Measured condition remains usable if the optional estimate fails.
      }
      if (!active() || generation !== estimateGeneration) return false;
      estimates = next;
      estimateState = next ? "ready" : "unavailable";
      estimateMessage();
      return true;
    };
    window.maplibregl.addProtocol("pmtiles", protocol.tile);
    registered = true;
    const style = () => {
      const result = mapStyle(archiveUrl, dark.checked, gates.checked,
        barrierOverview ? [...layers, "barriers"] : layers);
      if (barrierOverview) result.sources["barrier-overview"].data = barrierOverview;
      addTerrainStyle(result, terrainArchives, dark.checked, terrainOptions());
      addDigiroadStyle(result, digiroadUrl, dark.checked, options(), conditionOverview, reconciled, estimateAvailable ? estimates ?? emptyEstimate : null);
      return addPavementStyle(result, pavement, dark.checked, selectedPavement());
    };
    map = new window.maplibregl.Map({
      container,
      center: [24.63, 60.81],
      zoom: 12,
      minZoom: header.minZoom,
      maxZoom: 18,
      touchZoomRotate: true,
      dragPan: true,
      cooperativeGestures: false,
      style: style(),
      transformRequest(url) {
        // No external tiles, glyphs, fonts, sprites, or fallback.
        if ([archiveUrl, digiroadUrl, ...Object.values(terrainArchives)].filter(Boolean).some(resource => url === "pmtiles://" + resource || url.startsWith("pmtiles://" + resource + "/"))) {
          return { url };
        }
        if (conditionOverview && conditionUrl.test(url)) return { url };
        throw new Error("Unexpected map resource blocked");
      },
    });
    bindBarrierIcons(map);
    const syncEstimates = () => {
      if (active() && map) map.getSource("condition-estimate")?.setData(estimates ?? emptyEstimate);
    };
    const clearEstimates = () => {
      estimateGeneration++;
      estimates = null;
      estimateState = "unavailable";
      estimateMessage();
      syncEstimates();
      popup?.remove();
    };
    const updateEstimates = async () => {
      if (await loadEstimates()) {
        popup?.remove();
        syncEstimates();
      }
    };
    if (estimateAvailable) {
      map.on("style.load", syncEstimates);
      estimateMessage();
      if (condition.checked) void updateEstimates();
    }
    const refreshSourceLayers = async () => {
      clearEstimates();
      const changed = await loadPavement();
      if (changed && active() && map) map.setStyle(style());
      if (condition.checked) await updateEstimates();
    };
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && active()) void refreshSourceLayers();
    }, {signal});
    workspace.addEventListener("trackatlas-pavement-changing", clearEstimates, {signal});
    workspace.addEventListener("trackatlas-pavement-changed", refreshSourceLayers, {signal});
    map.on("click", event => {
      popup?.remove();
      const selection = pickMapFeature(map, event.point, gates.checked, pavement, selectedPavement());
      if (!selection) return;
      popup = new window.maplibregl.Popup({closeOnClick: false, maxWidth: "min(360px, calc(100vw - 32px))"})
        .setLngLat(event.lngLat)
        .setDOMContent(mapFeatureDetails(selection, text, document))
        .addTo(map);
    });
    map.addControl(new window.maplibregl.NavigationControl(), "bottom-right");
    toolbar.hidden = false;
    // The attribution control may wrap as sources change or be expanded by
    // the user. Reserve its actual space instead of assuming a single row.
    const attribution = container.querySelector(".maplibregl-ctrl-attrib");
    const positionControls = () => {
      const bounds = attribution?.getBoundingClientRect();
      const space = bounds?.height ? Math.max(0, workspace.getBoundingClientRect().bottom - bounds.top) : 0;
      workspace.style.setProperty("--planner-attribution-space", Math.ceil(space) + "px");
      workspace.style.setProperty("--planner-layer-height", toolbar.offsetHeight + "px");
    };
    controlObserver = new ResizeObserver(positionControls);
    if (attribution) controlObserver.observe(attribution);
    controlObserver.observe(toolbar);
    positionControls();
    gates.addEventListener("change", () => {
      popup?.remove();
      if (map) setBarrierVisibility(map, gates.checked);
    }, { signal });
    for (const control of controls) control.addEventListener("change", () => { if (map) setDigiroadVisibility(map, options()); }, { signal });
    diagnostics.addEventListener("toggle", () => {
      if (!diagnostics.open) {
        coverage.checked = false;
        if (map) setDigiroadVisibility(map, options());
      }
    }, { signal });
    for (const control of [terrain, hillshade]) control.addEventListener("change", () => {
      if (map) setTerrainVisibility(map, terrainOptions());
    }, { signal });
    condition.addEventListener("change", () => {
      received.hidden = !condition.checked || !digiroadUrl;
      if (condition.checked) void updateEstimates();
      else clearEstimates();
    }, { signal });
    for (const [kind, control] of Object.entries(pavementControls)) {
      control?.addEventListener("change", () => {
        popup?.remove();
        const id = "pavement-" + kind;
        if (map?.getLayer(id)) map.setLayoutProperty(id, "visibility", control.checked ? "visible" : "none");
      }, {signal});
    }
    dark.addEventListener("change", () => {
      popup?.remove();
      map?.setStyle(style());
    }, { signal });
    let loadMs;
    const warnings = new Set();
    const warningText = () => text.localMapPartialFailure.replace("{sources}",
      [...warnings].map(key => text[key]).filter(Boolean).join(", "));
    map.on("error", event => {
      if (!active()) return;
      const source = plannerErrorSource(event);
      if (source === null) return;
      warnings.add(source);
      status.textContent = warningText();
      refresh.hidden = false;
    });
    map.on("idle", () => {
      if (!active() || !map) return;
      loadMs ??= Math.round(performance.now() - start);
      const roads = map.queryRenderedFeatures({ layers: ["roads", "better-tracks", "other-tracks", "paths"] }).length;
      status.textContent = text.localMapReady.replace("{ms}", String(loadMs))
        .replace("{zoom}", map.getZoom().toFixed(1)).replace("{roads}", String(roads)) +
        (warnings.size ? " · " + warningText() : "");
    });
  } catch {
    close();
    if (active()) {
      status.textContent = text.localMapFailed;
      refresh.hidden = false;
    }
  }
}
