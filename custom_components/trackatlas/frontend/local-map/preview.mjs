import { mapStyle } from "./style.mjs";
import { bindBarrierIcons, setBarrierVisibility } from "./barriers.mjs";

const base = "/trackatlas-assets/local-map/";
const endpoint = "/api/trackatlas/public-map/";
const scripts = new Map();

// Load the bundled renderer only if the experimental view is opened.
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

function loadStyles(dialog) {
  if (dialog.querySelector("link[data-local-map]")) return Promise.resolve();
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
    dialog.prepend(link);
  });
}

export async function openPreview(dialog, hass, signal, text) {
  const status = dialog.querySelector(".local-map-status");
  const container = dialog.querySelector(".local-map-canvas");
  const gates = dialog.querySelector(".local-map-gates");
  const dark = dialog.querySelector(".local-map-dark");
  const start = performance.now();
  let map;
  let registered = false;
  const close = () => {
    map?.remove();
    map = undefined;
    if (registered) window.maplibregl.removeProtocol("pmtiles");
    registered = false;
  };
  signal.addEventListener("abort", close, { once: true });
  const active = () => !signal.aborted;
  try {
    status.textContent = text.localMapLoading;
    const response = await hass.fetchWithAuth(endpoint + "status", { signal });
    if (response.status === 404) {
      status.textContent = text.localMapMissing;
      return;
    }
    if (!response.ok) throw new Error("Local map service unavailable");
    if (!active()) return;
    const info = await response.json();
    if (info.region !== "finland" || info.schema !== 5 || !Number.isSafeInteger(info.bytes) || info.bytes < 127) {
      throw new Error("Incompatible map package");
    }
    if (!active()) return;
    await Promise.all([loadScript("maplibre-gl.js"), loadScript("pmtiles.js"), loadStyles(dialog)]);
    if (!active()) return;
    const archiveUrl = location.origin + endpoint + "finland.pmtiles";
    const source = {
      getKey: () => archiveUrl,
      async getBytes(offset, length, tileSignal) {
        const end = offset + length - 1;
        if (!active() || !Number.isSafeInteger(offset) || !Number.isSafeInteger(length) ||
            offset < 0 || length < 1 || length > 8 * 1024 * 1024 || end >= info.bytes) {
          throw new Error("Invalid local map byte range");
        }
        const result = await hass.fetchWithAuth(endpoint + "finland.pmtiles", {
          signal: tileSignal ? AbortSignal.any([signal, tileSignal]) : signal,
          headers: { Range: `bytes=${offset}-${end}` },
          cache: "no-store",
        });
        if (result.status !== 206 ||
            result.headers.get("Content-Range") !== `bytes ${offset}-${end}/${info.bytes}`) {
          throw new Error("Invalid local map response");
        }
        const data = await result.arrayBuffer();
        if (data.byteLength !== length) throw new Error("Incomplete local map range");
        return { data, etag: info.sha256 };
      },
    };
    const archive = new window.pmtiles.PMTiles(source);
    const header = await archive.getHeader();
    const metadata = await archive.getMetadata();
    if (!active()) return;
    if (header.specVersion !== 3 || !Array.isArray(metadata.vector_layers)) {
      throw new Error("Unsupported archive");
    }
    const layers = metadata.vector_layers.map(layer => layer.id).filter(id => id !== "barriers");
    const protocol = new window.pmtiles.Protocol();
    protocol.add(archive);
    window.maplibregl.addProtocol("pmtiles", protocol.tile);
    registered = true;
    const style = () => mapStyle(archiveUrl, dark.checked, gates.checked, layers);
    map = new window.maplibregl.Map({
      container,
      center: [24.63, 60.81],
      zoom: 12,
      minZoom: header.minZoom,
      maxZoom: 18,
      style: style(),
      transformRequest(url) {
        // No external tiles, glyphs, fonts, sprites, or fallback.
        if (url === "pmtiles://" + archiveUrl || url.startsWith("pmtiles://" + archiveUrl + "/")) {
          return { url };
        }
        throw new Error("Unexpected map resource blocked");
      },
    });
    bindBarrierIcons(map);
    map.addControl(new window.maplibregl.NavigationControl());
    gates.addEventListener("change", () => { if (map) setBarrierVisibility(map, gates.checked); }, { signal });
    dark.addEventListener("change", () => map?.setStyle(style()), { signal });
    let loadMs;
    let failed = false;
    map.on("error", () => {
      failed = true;
      status.textContent = text.localMapFailed;
    });
    map.on("idle", () => {
      if (!active() || failed || !map) return;
      loadMs ??= Math.round(performance.now() - start);
      const roads = map.queryRenderedFeatures({ layers: ["roads", "better-tracks", "other-tracks", "paths"] }).length;
      status.textContent = text.localMapReady.replace("{ms}", String(loadMs))
        .replace("{zoom}", map.getZoom().toFixed(1)).replace("{roads}", String(roads));
    });
  } catch {
    close();
    if (active()) status.textContent = text.localMapFailed;
  }
}
