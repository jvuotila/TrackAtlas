// Original high-contrast barrier pictograms; no external sprite or font.
export const barrierLegend = [
  { id: "gate", label: "Gate", color: "#b52b36" },
  { id: "lift", label: "Lift / swing gate", color: "#a9500d" },
  { id: "block", label: "Bollard / block", color: "#653b98" },
];
const pilotLegend = [
  { id: "unknown", label: "Mapped road barrier (type unspecified)", color: "#465f72" },
  { id: "opening", label: "Fence opening (may be permanently open)", color: "#29786d" },
];
export const barrierLayerIds = ["barrier-clusters", "barrier-cluster-labels", "barrier-overview", "barriers"];
export const barrierPointLayers = ["barriers", "barrier-overview"];

function drawBadge(entry) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 56;
  const ctx = canvas.getContext("2d");
  ctx.scale(2, 2);
  ctx.beginPath();
  ctx.arc(14, 14, 12, 0, Math.PI * 2);
  ctx.fillStyle = entry.color;
  ctx.fill();
  ctx.strokeStyle = "#18232b";
  ctx.lineWidth = 3;
  ctx.stroke();
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  if (entry.id === "block") {
    ctx.moveTo(6, 19); ctx.lineTo(22, 19);
    for (const x of [9, 14, 19]) { ctx.moveTo(x, 19); ctx.lineTo(x, 10); }
  } else if (entry.id === "unknown") {
    ctx.moveTo(10, 10); ctx.quadraticCurveTo(14, 5, 18, 10);
    ctx.quadraticCurveTo(20, 13, 14, 16); ctx.moveTo(14, 20); ctx.lineTo(14, 20.5);
  } else if (entry.id === "opening") {
    ctx.moveTo(5, 8); ctx.lineTo(5, 20); ctx.moveTo(23, 8); ctx.lineTo(23, 20);
    ctx.moveTo(5, 13); ctx.lineTo(10, 13); ctx.moveTo(18, 13); ctx.lineTo(23, 13);
  } else {
    ctx.moveTo(7, 19); ctx.lineTo(7, 9);
    ctx.moveTo(21, 19); ctx.lineTo(21, 9);
    ctx.moveTo(7, 13); ctx.lineTo(21, entry.id === "lift" ? 8 : 13);
    if (entry.id === "gate") { ctx.moveTo(7, 17); ctx.lineTo(21, 17); }
  }
  ctx.stroke();
  return canvas;
}

export function bindBarrierIcons(map) {
  map.on("styleimagemissing", ({ id }) => {
    const entry = [...barrierLegend, ...pilotLegend].find(item => id === "barrier-" + item.id);
    if (!entry || map.hasImage(id)) return;
    const canvas = drawBadge(entry);
    map.addImage(id, canvas.getContext("2d").getImageData(0, 0, 56, 56), { pixelRatio: 2 });
  });
}

export function renderBarrierLegend(target, pilot = false) {
  target.replaceChildren();
  for (const entry of pilot ? [...barrierLegend, ...pilotLegend] : barrierLegend) {
    const li = document.createElement("li");
    const canvas = drawBadge(entry);
    canvas.className = "barrier-swatch";
    li.append(canvas, entry.label);
    target.append(li);
  }
  const li = document.createElement("li");
  const cluster = document.createElement("span");
  cluster.className = "barrier-cluster-swatch";
  cluster.textContent = "12";
  li.append(cluster, "Grouped barriers (count)");
  target.append(li);
}

export function barrierLayers(gates, overview) {
  const visible = gates ? "visible" : "none";
  const point = (id, source, minzoom, extra = {}) => ({
    id, type: "symbol", source, minzoom, ...extra,
    layout: { visibility: visible,
      "icon-image": ["match", ["get", "barrier"], "gate", "barrier-gate",
        ["lift_gate", "swing_gate"], "barrier-lift", "barrier-block"],
      "icon-size": ["interpolate", ["linear"], ["zoom"], 8, 0.72, 12, 0.95, 17, 1.25],
      "icon-allow-overlap": true, "icon-ignore-placement": true },
  });
  return [
    ...(overview ? [
      { id: "barrier-clusters", type: "circle", source: "barrier-overview", minzoom: 8, maxzoom: 12,
        filter: ["has", "point_count"], layout: { visibility: visible },
        paint: { "circle-color": "#263e51", "circle-radius": ["step", ["get", "point_count"], 13, 30, 17, 100, 21],
          "circle-stroke-width": 2, "circle-stroke-color": "#ffffff" } },
      { id: "barrier-cluster-labels", type: "symbol", source: "barrier-overview", minzoom: 8, maxzoom: 12,
        filter: ["has", "point_count"], layout: { visibility: visible,
          "text-field": ["to-string", ["get", "point_count_abbreviated"]], "text-font": ["sans-serif"],
          "text-size": 12, "text-allow-overlap": true, "text-ignore-placement": true },
        paint: { "text-color": "#ffffff" } },
      point("barrier-overview", "barrier-overview", 8, { maxzoom: 12, filter: ["!", ["has", "point_count"]] }),
    ] : []),
    point("barriers", "osm", 12, { "source-layer": "barriers" }),
  ];
}

export function setBarrierVisibility(map, visible) {
  const value = visible ? "visible" : "none";
  for (const id of barrierLayerIds) {
    if (map.getLayer(id) && map.getLayoutProperty(id, "visibility") !== value) {
      map.setLayoutProperty(id, "visibility", value);
    }
  }
}

export function barrierHits(map, point) {
  const layers = barrierPointLayers.filter(id => map.getLayer(id));
  return map.queryRenderedFeatures(point, { layers });
}

export function expandBarrierCluster(map, point) {
  if (!map.getLayer("barrier-clusters")) return false;
  const cluster = map.queryRenderedFeatures(point, { layers: ["barrier-clusters"] })[0];
  if (!cluster) return false;
  map.easeTo({ center: cluster.geometry.coordinates, zoom: Math.min(12, map.getZoom() + 2) });
  return true;
}
