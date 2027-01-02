import { addPavementStyle, validatePavementPilot, pavementKinds, pavementText, pavementLayerId, appendPavementDetails } from "./pavement-pilot.mjs";
import { bindBarrierIcons, renderBarrierLegend, setBarrierVisibility, barrierHits, expandBarrierCluster, barrierPointLayers } from "./barriers.mjs";
import { loadDigiroad, addDigiroadStyle, digiroadOptions, bindDigiroadControls, reportDigiroad, isDigiroadArchiveRequest, updateDigiroadLegend, digiroadDetailLayer } from "./digiroad.mjs";
import { loadRelief, addReliefStyle, isReliefArchiveRequest, loadTerrain, addTerrainStyle, bindTerrainControl, reportTerrain, isTerrainArchiveRequest } from "./terrain.mjs";
import { loadHillshade, addHillshadeStyle, bindHillshadeControl, isHillshadeArchiveRequest } from "./hillshade.mjs";
import { localMapRequest, mapStyle, roadLegend } from "./style.mjs";
import { addBarrierPilotStyle, validateBarrierPilot, appendBarrierPilotDetails } from "./barrier-pilot.mjs";

const status = document.querySelector("#status");
const gates = document.querySelector("#gates");
const dark = document.querySelector("#dark");
const archiveUrl = new URL("/sample.pmtiles", location.origin).href;
const start = performance.now();
let loadingStage = "initializing local map libraries";

function showLoadError(stage, error) {
  // This isolated preview only serves public data. Keep detailed diagnostic
  // errors here, not in the production integration or private-data logs.
  status.dataset.loadError = stage;
  status.textContent = `Could not load local map (${stage}): ${error?.message ?? String(error)}`;
  console.error(`Local map failed while ${stage}`, error);
}

async function openMap() {
  const protocol = new pmtiles.Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  const archive = new pmtiles.PMTiles(archiveUrl);
  protocol.add(archive);
  loadingStage = "reading PMTiles header";
  const header = await archive.getHeader();
  loadingStage = "reading PMTiles metadata";
  const metadata = await archive.getMetadata();
  const contextLayers = (metadata.vector_layers ?? []).map(layer => layer.id);
  const terrain = await loadTerrain();
  loadingStage = "reading optional elevation-color manifest";
  const relief = await loadRelief();
  loadingStage = "reading optional hillshade manifest";
  const hillshade = await loadHillshade();
  loadingStage = "reading optional Digiroad manifest";
  const digiroad = await loadDigiroad();
  loadingStage = "reading regional barrier candidate";
  const barrierResponse = await fetch("/barrier-pilot.geojson");
  if (!barrierResponse.ok) throw new Error("Barrier candidate unavailable");
  const barrierData = await barrierResponse.json();
  const barrierPilot = barrierData ? validateBarrierPilot(barrierData) : null;
  if (barrierPilot) {
    const candidate = barrierPilot.pilot;
    const note = document.querySelector("#barrier-pilot-note");
    note.hidden = false;
    note.textContent = "Regional association pilot only. Barriers are shown only inside the dashed boundary. " +
      candidate.observations + " supplied observations, " + candidate.markers + " candidate markers. " +
      "OSM: " + candidate.sources.osm.delivery_date + "; MML barrier: " +
      candidate.sources.mml_barrier.delivery_date + "; MML gate: " + candidate.sources.mml_gate.delivery_date +
      ". Source coverage may be incomplete. Dates describe source delivery, not live conditions. Nearby pairs are not confirmed identities.";
  }
  loadingStage = "reading national pavement pilot";
  const pavementResponse = await fetch("/pavement-pilot.geojson");
  if (!pavementResponse.ok) throw new Error("Pavement candidate unavailable");
  const pavementData = await pavementResponse.json();
  const pavementPilot = pavementData ? validatePavementPilot(pavementData) : null;
  const pavementLanguage = new URLSearchParams(location.search).get("lang") ?? "en";
  const pavementControls = new Map();
  const selectedPavement = () => [...pavementControls].filter(([, input]) => input.checked).map(([kind]) => kind);
  if (pavementPilot) {
    const text = pavementText(pavementLanguage);
    const controls = document.querySelector("#pavement-controls");
    controls.hidden = false;
    Object.entries(pavementKinds).forEach(([kind, definition], index) => {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.id = pavementLayerId(kind);
      const swatch = document.createElement("span");
      swatch.className = "sample";
      swatch.style.color = definition.color;
      swatch.setAttribute("aria-hidden", "true");
      label.append(input, swatch, `${text.kinds[index]} (${pavementPilot.pilot.year})`);
      controls.append(label);
      pavementControls.set(kind, input);
    });
    const note = document.querySelector("#pavement-note");
    note.hidden = false;
    note.textContent = `${text.note} Väylävirasto · CC BY 4.0 · ${pavementPilot.pilot.year} · ${pavementPilot.pilot.retrieved_utc}`;
  }
  const style = () => addPavementStyle(addBarrierPilotStyle(addDigiroadStyle(
    addTerrainStyle(addReliefStyle(addHillshadeStyle(mapStyle(archiveUrl, dark.checked, gates.checked, contextLayers),
      hillshade, dark.checked, document.querySelector("#hillshade").checked), relief, dark.checked),
      terrain, dark.checked, document.querySelector("#contours").checked),
    digiroad, dark.checked, digiroadOptions()), barrierPilot, dark.checked), pavementPilot, dark.checked, selectedPavement());
  const schemaVersion = String(metadata.version ?? "unknown");
  status.dataset.schemaVersion = schemaVersion;
  // Fixed public test locations, never write the viewed position to the URL.
  const countryViews = {
    "#finland": { center: [header.centerLon, header.centerLat], zoom: header.minZoom },
    "#helsinki": { center: [24.9384, 60.1699], zoom: 12 },
    "#tervakoski": { center: [24.63, 60.81], zoom: 12.5 },
    "#nuuksio": { center: [24.56, 60.29], zoom: 12 },
    "#inari": { center: [27.0270, 68.9060], zoom: 12 },
  };
  const regionalBounds = (hillshade?.status === "regional-preview" ? hillshade.bounds : null) ?? barrierPilot?.pilot.bounds;
  const initialView = regionalBounds ? {
    bounds: [regionalBounds.slice(0, 2), regionalBounds.slice(2)],
    fitBoundsOptions: {padding: 25},
  } : countryViews[location.hash] ?? {
    center: [header.centerLon, header.centerLat],
    zoom: Math.min(header.maxZoom, Math.max(header.centerZoom, 12)),
  };
  loadingStage = "initializing map renderer";
  const map = new maplibregl.Map({
    container: "map",
    ...initialView,
    // Vector tiles are not rendered below the archive's minimum zoom.
    minZoom: header.minZoom,
    style: style(),
    transformRequest(url) {
      if (isDigiroadArchiveRequest(url, location.origin, digiroad)) return { url };
      if (isHillshadeArchiveRequest(url, location.origin, hillshade)) return { url };
      if (isReliefArchiveRequest(url, location.origin, relief)) return { url };
      if (isTerrainArchiveRequest(url, location.origin, terrain)) return { url };
      // The registered protocol converts this local archive URL into range requests.
      if (url === "pmtiles://" + archiveUrl) return { url };
      if (url.startsWith("pmtiles://" + archiveUrl + "/")) return { url };
      return localMapRequest(url, location.origin);
    },
  });
  bindBarrierIcons(map);
  renderBarrierLegend(document.querySelector("#barrier-legend"), Boolean(barrierPilot));
  bindTerrainControl(map, terrain);
  bindHillshadeControl(map, hillshade);
  bindDigiroadControls(map, digiroad);
  map.addControl(new maplibregl.NavigationControl());
  let mapFailed = false;
  map.on("error", event => {
    mapFailed = true;
    showLoadError("rendering map resources", event.error);
  });
  let initialLoadMs;
  map.on("idle", () => {
    if (mapFailed) return;
    reportTerrain(map, terrain, status);
    if (hillshade) status.dataset.hillshade = String(document.querySelector("#hillshade").checked);
    reportDigiroad(map, digiroad, status);
    initialLoadMs ??= Math.round(performance.now() - start);
    const roadFeatures = map.queryRenderedFeatures({
      layers: ["roads", "better-tracks", "other-tracks", "paths"],
    }).length;
    const barrierFeatures = gates.checked
      ? map.queryRenderedFeatures({ layers: barrierPointLayers.filter(id => map.getLayer(id)) }).length : 0;
    const barrierClusters = gates.checked && map.getLayer("barrier-clusters")
      ? map.queryRenderedFeatures({ layers: ["barrier-clusters"] }).length : 0;
    status.dataset.barrierClusters = String(barrierClusters);
    status.dataset.roadFeatures = String(roadFeatures);
    status.dataset.barrierFeatures = String(barrierFeatures);
    status.dataset.gates = String(gates.checked);
    status.dataset.dark = String(dark.checked);
    status.dataset.zoom = String(map.getZoom());
    status.dataset.minZoom = String(map.getMinZoom());
    status.dataset.schemaVersion = schemaVersion;
    status.dataset.placeFeatures = contextLayers.includes("places")
      ? String(map.queryRenderedFeatures({ layers: ["place-names"] }).length) : "0";
    status.dataset.boundaryFeatures = contextLayers.includes("country_boundaries")
      ? String(map.queryRenderedFeatures({ layers: ["country-boundaries"] }).length) : "0";
    status.dataset.waterFeatures = String(map.queryRenderedFeatures({ layers: ["water"] }).length);
    status.dataset.landFeatures = String(map.queryRenderedFeatures({ layers: ["land"] }).length);
    status.textContent = `Local map ready in ${initialLoadMs} ms. ` +
      `${roadFeatures} road features, ${barrierFeatures} barrier features, ${barrierClusters} barrier groups in view. Zoom ${map.getZoom().toFixed(1)}. Schema ${schemaVersion} (z${header.minZoom}–${header.maxZoom}).` +
      (digiroad ? ` Digiroad: ${status.dataset.digiroadFeatures} matched features; ${status.dataset.conditionFeatures} condition features.` +
        (status.dataset.coverage === "true" ? ` Coverage: ${status.dataset.coverageFeatures} surface features.` : "") : "");
  });

  function updateLegend() {
    const legend = document.querySelector("#surfaces");
    legend.replaceChildren();
    for (const surface of roadLegend) {
      const row = document.createElement("li");
      const sample = document.createElement("span");
      sample.className = "sample " + (surface.pattern ?? "");
      sample.style.color = surface[dark.checked ? "dark" : "light"];
      row.append(sample, surface.label);
      legend.append(row);
    }
    // Keep dark-mode swatches readable outside the map.
    legend.style.backgroundColor = dark.checked ? "#1c252c" : "";
    legend.style.color = dark.checked ? "#ffffff" : "";
    updateDigiroadLegend(dark.checked);
  }
  gates.addEventListener("change", () => setBarrierVisibility(map, gates.checked));
  for (const [kind, input] of pavementControls) {
    input.addEventListener("change", () => {
      const layer = pavementLayerId(kind);
      if (map.getLayer(layer)) map.setLayoutProperty(layer, "visibility", input.checked ? "visible" : "none");
    });
  }
  dark.addEventListener("change", () => {
    updateLegend();
    for (const [kind, input] of pavementControls) {
      input.parentElement.querySelector(".sample").style.color = pavementKinds[kind][dark.checked ? "dark" : "color"];
    }
    map.setStyle(style());
  });
  map.on("styledata", () => setBarrierVisibility(map, gates.checked));
  map.on("click", event => {
    if (!map.isStyleLoaded()) return;
    const pavementLayers = selectedPavement().map(pavementLayerId).filter(id => map.getLayer(id));
    const pavementHits = pavementLayers.length ? map.queryRenderedFeatures(
      [[event.point.x - 4, event.point.y - 4], [event.point.x + 4, event.point.y + 4]], {layers: pavementLayers}) : [];
    if (pavementHits.length) {
      const details = document.createElement("div");
      appendPavementDetails(details, pavementHits, pavementPilot, pavementLanguage);
      new maplibregl.Popup().setLngLat(event.lngLat).setDOMContent(details).addTo(map);
      return;
    }
    const visibleLayers = ["roads", "better-tracks", "other-tracks", "paths"];
    if (gates.checked && expandBarrierCluster(map, event.point)) return;
    const gateHits = gates.checked ? barrierHits(map, event.point) : [];
    const gate = gateHits[0];
    const base = map.queryRenderedFeatures(event.point, { layers: visibleLayers })[0];
    const hit = digiroadDetailLayer(map, digiroad);
    const supplemental = hit && map.queryRenderedFeatures(event.point, { layers: [hit] })[0];
    const feature = gate || supplemental || base;
    if (!feature) return;
    const details = document.createElement("div");
    if (barrierPilot && gate) {
      appendBarrierPilotDetails(details, gateHits);
      new maplibregl.Popup().setLngLat(event.lngLat).setDOMContent(details).addTo(map);
      return;
    }
    for (const [name, value] of Object.entries(feature.properties)) {
      const row = document.createElement("div");
      if (feature.source === "digiroad" && (value === "" || value === 0)) continue;
      row.textContent = `${name}: ${value}`;
      details.append(row);
    }
    if (feature.source === "condition-overview") {
      const heading = document.createElement("strong");
      heading.textContent = "Road condition overview – zoom in for details";
      details.prepend(heading);
    }
    if (feature.source === "digiroad") {
      const heading = document.createElement("strong");
      heading.textContent = "Digiroad – matched candidate";
      details.prepend(heading);
    }
    new maplibregl.Popup().setLngLat(event.lngLat).setDOMContent(details).addTo(map);
  });
  updateLegend();
}

openMap().catch(error => {
  showLoadError(loadingStage, error);
});
