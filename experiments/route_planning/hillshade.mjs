// Public grayscale imagery, not elevation data. Only an explicit local pilot.
const license = "https://creativecommons.org/licenses/by/4.0/";
const finlandBounds = [19.0, 59.4, 31.7, 70.2];
const maxZoomByResolution = {8: 13, 32: 11};

export function validateHillshadeManifest(data) {
  const national = data?.status === "finland-preview";
  if (data?.schema !== 1 || (!national && data.status !== "regional-preview") ||
      (national && data.resolution_m !== 32) ||
      data.format !== "pmtiles" || data.source !== "Maanmittauslaitos Rinnevarjoste" ||
      data.license !== license ||
      ![8, 32].includes(data.resolution_m) || data.tile_size !== 256 ||
      data.min_zoom !== 8 || data.max_zoom !== maxZoomByResolution[data.resolution_m] ||
      typeof data.delivered !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(data.delivered) ||
      !Array.isArray(data.bounds) || data.bounds.length !== 4 || !data.bounds.every(Number.isFinite) ||
      !Number.isSafeInteger(data.archive?.bytes) || data.archive.bytes <= 127 ||
      data.archive.bytes > (national ? 2 * 1024 ** 3 : 256 * 1024 ** 2) || !/^[a-f0-9]{64}$/.test(data.archive.sha256)) {
    throw new Error("Invalid regional hillshade manifest");
  }
  if (national) {
    if (!data.bounds.every((coordinate, index) => coordinate === finlandBounds[index])) {
      throw new Error("Invalid Finland hillshade candidate bounds");
    }
    return data;
  }
  const [west, south, east, north] = data.bounds;
  if (!(19 <= west && west < east && east <= 32 && east - west <= 1 &&
      59 <= south && south < north && north <= 71 && north - south <= 1)) {
    throw new Error("Invalid regional hillshade bounds");
  }
  return data;
}

export async function loadHillshade() {
  const response = await fetch("/hillshade.json");
  if (!response.ok) throw new Error("Could not read local hillshade manifest");
  const data = await response.json();
  if (!data) return null;
  const hillshade = validateHillshadeManifest(data);
  document.querySelector("#hillshade-control").hidden = false;
  const note = document.querySelector("#hillshade-note");
  note.hidden = false;
  note.textContent = `MML hillshade · ${hillshade.resolution_m} m source pixels · delivered ${hillshade.delivered} · ${hillshade.status === "finland-preview" ? "Finland development candidate" : "regional pilot only"}, missing coverage is unshaded. Not an elevation measurement.`;
  return hillshade;
}

function archiveURL(origin) {
  return "pmtiles://" + new URL("/hillshade.pmtiles", origin).href;
}

export function addHillshadeStyle(style, hillshade, dark, visible) {
  if (!hillshade) return style;
  style.sources.hillshade = {
    type: "raster", url: archiveURL(style.sources.osm.url.slice("pmtiles://".length)),
    tileSize: hillshade.tile_size, bounds: hillshade.bounds,
    minzoom: hillshade.min_zoom, maxzoom: hillshade.max_zoom,
    attribution: `© Maanmittauslaitos – Rinnevarjoste ${hillshade.resolution_m} m (${hillshade.delivered}), <a href="${license}">CC BY 4.0</a>, mosaicked, cropped, reprojected and resampled`,
  };
  // Overlay the land tint; leave water, contours, roads, labels and barriers above it.
  const index = style.layers.findIndex(layer => layer.id === "land") + 1;
  style.layers.splice(index, 0, {
    id: "hillshade", type: "raster", source: "hillshade", minzoom: hillshade.min_zoom,
    layout: { visibility: visible ? "visible" : "none" },
    paint: {
      "raster-opacity": dark ? 0.24 : 0.36,
      "raster-brightness-max": dark ? 0.52 : 1,
      "raster-resampling": "linear",
    },
  });
  return style;
}

export function bindHillshadeControl(map, hillshade) {
  if (!hillshade) return;
  const checkbox = document.querySelector("#hillshade");
  checkbox.addEventListener("change", () => {
    if (map.getLayer("hillshade")) {
      map.setLayoutProperty("hillshade", "visibility", checkbox.checked ? "visible" : "none");
    }
  });
}

export function isHillshadeArchiveRequest(url, origin, hillshade) {
  if (!hillshade) return false;
  const archive = archiveURL(origin);
  return url === archive || url.startsWith(archive + "/");
}
