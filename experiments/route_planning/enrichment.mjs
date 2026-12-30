import { bindBarrierIcons, setBarrierVisibility, barrierHits, expandBarrierCluster } from "./barriers.mjs";
import { loadTerrain, addTerrainStyle, bindTerrainControl, reportTerrain, isTerrainArchiveRequest } from "./terrain.mjs";
import { localMapRequest, roadLegend } from "./style.mjs";
import { enrichmentStyle, matchLegend, conditionLegend, conflictColor, pilotBounds } from "./enrichment-style.mjs";

const element = id => document.getElementById(id);
const status = element("status");
const details = element("details");
const archiveUrl = new URL("/sample.pmtiles", location.origin).href;
const options = () => ({ mode: element("mode").value, condition: element("condition").checked,
  raw: element("raw").checked });
const showError = error => {
  status.dataset.error = "true";
  status.textContent = `Local QA map failed: ${error?.message ?? String(error)}`;
  console.error(error);
};

function renderLegend() {
  const theme = element("dark").checked ? "dark" : "light";
  document.body.classList.toggle("dark", theme === "dark");
  const { mode, condition, raw } = options();
  element("legend-title").textContent = mode === "matching" ? "Surface match quality" : "Roads and tracks";
  const entries = mode === "matching" ? matchLegend : [...roadLegend];
  if (mode === "enriched") entries.push({ label: "Conflicting surfaces (unresolved)", ...conflictColor });
  const fill = (target, items) => {
    target.replaceChildren();
    for (const item of items) {
      const li = document.createElement("li");
      const sample = document.createElement("span");
      sample.className = "sample " + (item.pattern ?? "");
      sample.style.color = item[theme];
      li.append(sample, item.label);
      target.append(li);
    }
  };
  fill(element("legend"), entries);
  fill(element("conditions"), conditionLegend);
  element("condition-legend").hidden = !condition;
  element("raw-note").hidden = !raw;
}

function describeRoad(properties) {
  const present = value => value === undefined || value === null || value === "" ? "Unknown" : value;
  const width = properties.width_arvo;
  const widthLabel = typeof width === "number" && Number.isFinite(width) && width > 0
    ? `${(width / 100).toFixed(2)} m (${width} cm)` : "Unknown";
  const rows = [
    `${present(properties.name)} · ${present(properties.highway)}`,
    `OSM ID: ${present(properties.osm_id)}`,
    `OSM surface: ${present(properties.osm_surface)}`,
    `Candidate: ${present(properties.candidate_surface)} (${present(properties.surface_change)})`,
    `Surface match: ${present(properties.surface_status)}`,
    `Digiroad code: ${present(properties.surface_arvo)}`,
    `Digiroad source ID: ${present(properties.surface_id)}`,
    `Source edited: ${present(properties.surface_muokkauspv)}`,
    `Width: ${widthLabel} · ${present(properties.width_status)}`,
    `Width source ID: ${present(properties.width_id)}`,
    `Width source edited: ${present(properties.width_muokkauspv)}`,
    `Pavement condition: ${present(properties.condition_kunto_lk)} · ${present(properties.condition_status)}`,
    `Condition source ID: ${present(properties.condition_id)}`,
    `Condition snapshot: 2025-12-31; measurement date unknown`,
  ];
  return rows.join("\n");
}

async function openMap() {
  const protocol = new pmtiles.Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  const archive = new pmtiles.PMTiles(archiveUrl);
  protocol.add(archive);
  const header = await archive.getHeader();
  const metadata = await archive.getMetadata();
  const contextLayers = (metadata.vector_layers ?? []).map(layer => layer.id);
  const terrain = await loadTerrain();
  const style = () => addTerrainStyle(enrichmentStyle(archiveUrl, element("dark").checked,
    element("gates").checked, contextLayers, options()), terrain, element("dark").checked, element("contours").checked);
  const map = new maplibregl.Map({ container: "map", center: [24.63, 60.81], zoom: 12,
    minZoom: header.minZoom, style: style(),
    transformRequest(url) {
      if (isTerrainArchiveRequest(url, location.origin, terrain)) return { url };
      if (url === "pmtiles://" + archiveUrl || url.startsWith("pmtiles://" + archiveUrl + "/")) return { url };
      return localMapRequest(url, location.origin);
    },
  });
  bindBarrierIcons(map);
  bindTerrainControl(map, terrain);
  map.addControl(new maplibregl.NavigationControl());
  map.on("error", event => showError(event.error));
  const fit = () => map.fitBounds(pilotBounds, { padding: 30, duration: 0 });
  element("fit").addEventListener("click", fit);
  map.once("load", fit);

  function updateVisibility() {
    const { mode, condition, raw } = options();
    const layers = { "qa-additions": mode === "enriched", "qa-conflicts": mode === "enriched",
      "qa-additions-better-tracks": mode === "enriched", "qa-additions-other-tracks": mode === "enriched",
      "qa-matches": mode === "matching", "qa-condition": condition, "qa-source": raw,
    };
    setBarrierVisibility(map, element("gates").checked);
    for (const [layer, show] of Object.entries(layers)) {
      const visibility = show ? "visible" : "none";
      if (map.getLayer(layer) && map.getLayoutProperty(layer, "visibility") !== visibility) {
        map.setLayoutProperty(layer, "visibility", visibility);
      }
    }
  }
  for (const id of ["mode", "condition", "raw", "gates"]) {
    element(id).addEventListener("change", () => { renderLegend(); updateVisibility(); });
  }
  element("dark").addEventListener("change", () => { renderLegend(); map.setStyle(style()); });
  map.on("idle", () => {
    if (status.dataset.error) return;
    reportTerrain(map, terrain, status);
    updateVisibility();
    const count = map.queryRenderedFeatures({ layers: ["qa-hit"] }).length;
    status.dataset.qaFeatures = String(count);
    status.dataset.mode = options().mode;
    status.dataset.condition = String(options().condition);
    status.dataset.raw = String(options().raw);
    status.dataset.dark = String(element("dark").checked);
    status.dataset.gates = String(element("gates").checked);
    status.dataset.zoom = String(map.getZoom());
    status.dataset.center = `${map.getCenter().lng},${map.getCenter().lat}`;
    status.dataset.conditionFeatures = String(options().condition ? map.queryRenderedFeatures({ layers: ["qa-condition"] }).length : 0);
    status.textContent = `Local QA map ready. ${count} diagnostic lines in view. Zoom ${map.getZoom().toFixed(1)}.`;
  });
  map.on("click", event => {
    if (!map.isStyleLoaded()) return;
    if (element("gates").checked && expandBarrierCluster(map, event.point)) return;
    const gate = element("gates").checked && barrierHits(map, event.point)[0];
    if (gate) {
      details.textContent = Object.entries(gate.properties).map(([key, value]) => `${key}: ${value}`).join("\n");
      return;
    }
    const hits = map.queryRenderedFeatures(event.point, { layers: ["qa-hit"] });
    if (hits.length) {
      const properties = hits[0].properties;
      const distinct = new Set(hits.map(hit => JSON.stringify(hit.properties)));
      details.textContent = describeRoad(properties) + (distinct.size > 1 ? "\nMultiple observations near this point; zoom in to distinguish." : "");
    } else if (options().raw) {
      const source = map.queryRenderedFeatures(event.point, { layers: ["qa-source"] })[0];
      details.textContent = source ? `Raw Digiroad surface\n${Object.entries(source.properties).map(([key, value]) => `${key}: ${value}`).join("\n")}` : "No pilot road at this point.";
    } else details.textContent = "No pilot road at this point.";
  });
  renderLegend();
}

openMap().catch(showError);
