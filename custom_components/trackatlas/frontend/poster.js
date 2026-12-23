/** @typedef {[number, number]} Coordinate */
/** @typedef {{gain_m: number, loss_m: number, distance_m: number | null,
 * profile: [number, number][][]}} Elevation */
/** @typedef {{start_us: number | null, start_date: string | null, end_date: string | null,
 * start: Coordinate, end: Coordinate,
 * paths: Coordinate[][], distance_m: number | null, moving_average_kmh: number | null,
 * moving_time_s: number, elevation: Elevation | null}} PosterData */
/** @typedef {{id: string, name: string, date: string | null, equipment: string[],
 * data: PosterData}} PosterActivity */

/** @param {Coordinate} first @param {Coordinate} second */
export function distanceBetween(first, second) {
  const radians = Math.PI / 180;
  const major = 6378137;
  const flattening = 1 / 298.257223563;
  const minor = major * (1 - flattening);
  const u1 = Math.atan((1 - flattening) * Math.tan(first[0] * radians));
  const u2 = Math.atan((1 - flattening) * Math.tan(second[0] * radians));
  const [sin1, cos1, sin2, cos2] = [Math.sin(u1), Math.cos(u1), Math.sin(u2), Math.cos(u2)];
  const longitude = ((second[1] - first[1] + 540) % 360 - 180) * radians;
  let lambda = longitude;
  let sinSigma = 0, cosSigma = 0, sigma = 0, cosSquaredAlpha = 0, cosDoubleSigma = 0;
  let converged = false;
  for (let iteration = 0; iteration < 100; iteration++) {
    const sinLambda = Math.sin(lambda);
    const cosLambda = Math.cos(lambda);
    sinSigma = Math.hypot(cos2 * sinLambda, cos1 * sin2 - sin1 * cos2 * cosLambda);
    if (sinSigma === 0) return 0;
    cosSigma = sin1 * sin2 + cos1 * cos2 * cosLambda;
    sigma = Math.atan2(sinSigma, cosSigma);
    const sinAlpha = cos1 * cos2 * sinLambda / sinSigma;
    cosSquaredAlpha = 1 - sinAlpha * sinAlpha;
    cosDoubleSigma = cosSquaredAlpha > 1e-15 ? cosSigma - 2 * sin1 * sin2 / cosSquaredAlpha : 0;
    const c = flattening / 16 * cosSquaredAlpha * (4 + flattening * (4 - 3 * cosSquaredAlpha));
    const previous = lambda;
    lambda = longitude + (1 - c) * flattening * sinAlpha *
      (sigma + c * sinSigma * (cosDoubleSigma + c * cosSigma * (-1 + 2 * cosDoubleSigma ** 2)));
    if (Math.abs(lambda - previous) < 1e-12) {
      converged = true;
      break;
    }
  }
  if (!converged) {
    // Near-antipodal points cannot be within the 500 m chaining tolerance.
    const latitude = (second[0] - first[0]) * radians;
    const haversine = Math.sin(latitude / 2) ** 2 + Math.cos(first[0] * radians) *
      Math.cos(second[0] * radians) * Math.sin(longitude / 2) ** 2;
    return 2 * 6371008.8 * Math.asin(Math.sqrt(Math.min(1, haversine)));
  }
  const uSquared = cosSquaredAlpha * (major ** 2 - minor ** 2) / minor ** 2;
  const a = 1 + uSquared / 16384 * (4096 + uSquared * (-768 + uSquared * (320 - 175 * uSquared)));
  const b = uSquared / 1024 * (256 + uSquared * (-128 + uSquared * (74 - 47 * uSquared)));
  const delta = b * sinSigma * (cosDoubleSigma + b / 4 *
    (cosSigma * (-1 + 2 * cosDoubleSigma ** 2) - b / 6 * cosDoubleSigma *
      (-3 + 4 * sinSigma ** 2) * (-3 + 4 * cosDoubleSigma ** 2)));
  return minor * a * (sigma - delta);
}

/** @param {PosterActivity[]} activities */
export function orderAndCheckActivities(activities) {
  // Undated recordings retain their selection order rather than inventing dates.
  const ordered = [...activities];
  if (ordered.every((activity) => activity.data.start_us !== null)) {
    ordered.sort((first, second) => /** @type {number} */ (first.data.start_us) -
      /** @type {number} */ (second.data.start_us));
  }
  for (let index = 1; index < ordered.length; index++) {
    const first = ordered[index - 1];
    const second = ordered[index];
    const distance = distanceBetween(first.data.end, second.data.start);
    if (distance > 500.00001) return {ordered, failure: {first: first.name, second: second.name, distance}};
  }
  return {ordered, failure: null};
}

/** @param {PosterActivity[]} activities */
export function combinedStatistics(activities) {
  const distances = activities.map((activity) => activity.data.distance_m);
  const elevations = activities.map((activity) => activity.data.elevation);
  const hasSpeed = activities.every((activity) =>
    activity.data.moving_average_kmh !== null && activity.data.moving_time_s > 0);
  const movingTime = activities.reduce((sum, activity) => sum + activity.data.moving_time_s, 0);
  return {
    distance_m: distances.every((distance) => distance !== null)
      ? distances.reduce((sum, distance) => /** @type {number} */ (sum) + /** @type {number} */ (distance), 0)
      : null,
    gain_m: elevations.every((elevation) => elevation !== null)
      ? elevations.reduce((sum, elevation) => sum + /** @type {Elevation} */ (elevation).gain_m, 0)
      : null,
    speed_kmh: hasSpeed && movingTime
      ? activities.reduce((sum, activity) => sum +
        /** @type {number} */ (activity.data.moving_average_kmh) * activity.data.moving_time_s, 0) / movingTime
      : null,
    equipment: [...new Set(activities.flatMap((activity) => activity.equipment))],
  };
}

/** @param {number} longSide @param {number} ratio @param {"portrait" | "landscape"} orientation */
export function posterDimensions(longSide, ratio, orientation) {
  const shortSide = Math.round(longSide / ratio);
  return orientation === "portrait" ? [shortSide, longSide] : [longSide, shortSide];
}

/** @param {Coordinate} coordinate */
function mercator([latitude, longitude]) {
  const lat = Math.max(-85.05112878, Math.min(85.05112878, latitude)) * Math.PI / 180;
  return [(longitude + 180) / 360, (1 - Math.asinh(Math.tan(lat)) / Math.PI) / 2];
}

/** @param {Coordinate[][]} paths @param {number} width @param {number} height */
export function fitRoute(paths, width, height) {
  const projected = paths.map((path) => path.map(mercator));
  const points = projected.flat();
  if (!points.length) return null;
  const longitudes = points.map((point) => point[0]).sort((a, b) => a - b);
  let gap = -1;
  let beginning = longitudes[0];
  for (let index = 0; index < longitudes.length; index++) {
    const next = index + 1 < longitudes.length ? longitudes[index + 1] : longitudes[0] + 1;
    if (next - longitudes[index] > gap) {
      gap = next - longitudes[index];
      // Reuse the original value: wrapping via modulo can round it upward,
      // incorrectly moving the first route point into the next world copy.
      beginning = longitudes[(index + 1) % longitudes.length];
    }
  }
  for (const point of points) if (point[0] < beginning) point[0] += 1;
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const [x, y] of points) {
    minX = Math.min(minX, x);
    maxX = Math.max(maxX, x);
    minY = Math.min(minY, y);
    maxY = Math.max(maxY, y);
  }
  const scale = Math.min(width * 0.8 / Math.max(maxX - minX, 1e-7),
    height * 0.8 / Math.max(maxY - minY, 1e-7));
  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;
  return {paths: projected, scale, centerX, centerY};
}

/** @param {string[]} dates @param {string} language */
export function formatPosterPeriod(dates, language) {
  const sorted = dates.filter((value) => /^\d{4}-\d{2}-\d{2}$/.test(value)).sort();
  if (!sorted.length) return "";
  const first = sorted[0];
  const last = sorted[sorted.length - 1];
  const [firstYear, firstMonth, firstDay] = first.split("-").map(Number);
  const [lastYear, lastMonth, lastDay] = last.split("-").map(Number);
  if (language.toLowerCase().startsWith("fi")) {
    if (first === last) return `${firstDay}.${firstMonth}.${firstYear}`;
    if (firstYear === lastYear && firstMonth === lastMonth) {
      return `${firstDay}.-${lastDay}.${lastMonth}.${lastYear}`;
    }
    if (firstYear === lastYear) {
      return `${firstDay}.${firstMonth}.-${lastDay}.${lastMonth}.${lastYear}`;
    }
    return `${firstDay}.${firstMonth}.${firstYear}–${lastDay}.${lastMonth}.${lastYear}`;
  }
  const format = new Intl.DateTimeFormat(language, {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});
  const asDate = (/** @type {string} */ value) => new Date(value + "T00:00:00Z");
  return first === last ? format.format(asDate(first))
    : format.formatRange(asDate(first), asDate(last));
}

/** @typedef {{title: string, period: boolean, distance: boolean, gain: boolean,
 * speed: boolean, equipment: string[], grayscale: boolean, osm: boolean,
 * width: number, height: number, language: string}} PosterOptions */

/** @param {string} url @param {AbortSignal} signal */
function loadTile(url, signal) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.referrerPolicy = "origin";
    const abort = () => {
      image.src = "";
      reject(new DOMException("Aborted", "AbortError"));
    };
    image.onload = () => {
      signal.removeEventListener("abort", abort);
      resolve(image);
    };
    image.onerror = () => {
      signal.removeEventListener("abort", abort);
      reject(new Error("tile_failed"));
    };
    signal.addEventListener("abort", abort, {once: true});
    if (signal.aborted) abort();
    else image.src = url;
  });
}

/**
 * Draw a transient image. Only the already-authorized OSM basemap may make
 * network requests; route geometry is never included in tile URLs.
 * @param {PosterActivity[]} activities @param {PosterOptions} options @param {AbortSignal} signal
 */
export async function drawPoster(activities, options, signal) {
  const {width, height} = options;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("canvas_failed");
  const paths = activities.flatMap((activity) => activity.data.paths);
  const hasElevation = activities.some((activity) => activity.data.elevation?.profile.length);
  const margin = width * 0.045;
  const mapWidth = width - 2 * margin;
  const mapHeight = height * (hasElevation ? 0.76 : 0.82);
  const fit = fitRoute(paths, mapWidth, mapHeight);
  if (!fit) throw new Error("no_geometry");
  const {centerX, centerY, scale} = fit;
  const x = (/** @type {number} */ value) => margin + mapWidth / 2 + (value - centerX) * scale;
  const y = (/** @type {number} */ value) => margin + mapHeight / 2 + (value - centerY) * scale;
  context.fillStyle = "#fff";
  context.fillRect(0, 0, width, height);
  context.fillStyle = "#f3f5ef";
  context.fillRect(margin, margin, mapWidth, mapHeight);
  context.save();
  context.beginPath();
  context.rect(margin, margin, mapWidth, mapHeight);
  context.clip();
  if (options.osm) {
    let zoom = Math.max(0, Math.min(19, Math.floor(Math.log2(scale / 256))));
    /** @type {{x: number, y: number, count: number}[]} */
    let tiles = [];
    do {
      const count = 2 ** zoom;
      const minX = Math.floor((centerX - mapWidth / (2 * scale)) * count);
      const maxX = Math.floor((centerX + mapWidth / (2 * scale)) * count);
      const minY = Math.max(0, Math.floor((centerY - mapHeight / (2 * scale)) * count));
      const maxY = Math.min(count - 1, Math.floor((centerY + mapHeight / (2 * scale)) * count));
      tiles = [];
      for (let tileY = minY; tileY <= maxY; tileY++) {
        for (let tileX = minX; tileX <= maxX; tileX++) {
          tiles.push({x: tileX, y: tileY, count});
        }
      }
      if (tiles.length <= 100 || zoom === 0) break;
      zoom--;
    } while (true);
    const images = await Promise.all(tiles.map((tile) => loadTile(
      `https://tile.openstreetmap.org/${zoom}/${((tile.x % tile.count) + tile.count) % tile.count}/${tile.y}.png`,
      signal,
    )));
    if (signal.aborted) throw new DOMException("Aborted", "AbortError");
    context.filter = options.grayscale ? "grayscale(100%)" : "none";
    tiles.forEach((tile, index) => {
      const size = scale / tile.count;
      context.drawImage(/** @type {HTMLImageElement} */ (images[index]),
        x(tile.x / tile.count), y(tile.y / tile.count), size + 1, size + 1);
    });
    context.filter = "none";
  }
  context.strokeStyle = "#314c56";
  context.lineWidth = Math.max(1.5, width * 0.0015);
  context.lineCap = "round";
  context.lineJoin = "round";
  for (const path of fit.paths) {
    if (!path.length) continue;
    context.beginPath();
    if (path.length === 1) {
      context.arc(x(path[0][0]), y(path[0][1]), context.lineWidth / 2, 0, 2 * Math.PI);
      context.fillStyle = context.strokeStyle;
      context.fill();
      continue;
    }
    context.moveTo(x(path[0][0]), y(path[0][1]));
    for (const point of path.slice(1)) context.lineTo(x(point[0]), y(point[1]));
    context.stroke();
  }
  if (options.osm) {
    context.font = `${Math.max(9, width * 0.009)}px sans-serif`;
    context.fillStyle = "#243b45";
    context.textAlign = "right";
    context.fillText("© OpenStreetMap contributors", margin + mapWidth - 4, margin + mapHeight - 4);
  }
  context.restore();

  const profileTop = margin + mapHeight + height * 0.025;
  const profileHeight = hasElevation ? height * 0.065 : 0;
  const elevations = activities.flatMap((activity) => activity.data.elevation?.profile.flat() ?? []);
  if (elevations.length) {
    let minimum = Infinity, maximum = -Infinity;
    for (const [, value] of elevations) {
      minimum = Math.min(minimum, value);
      maximum = Math.max(maximum, value);
    }
    const lengths = activities.map((activity) =>
      activity.data.elevation?.distance_m ?? activity.data.distance_m ?? 0);
    const total = lengths.reduce((sum, length) => sum + length, 0);
    let offset = 0;
    context.fillStyle = "#314c56";
    activities.forEach((activity, index) => {
      const profile = activity.data.elevation?.profile ?? [];
      const localMax = activity.data.elevation?.distance_m ??
        Math.max(0, ...profile.flat().map((point) => point[0]));
      for (const path of profile) {
        if (!path.length || !total || !localMax) continue;
        const px = (/** @type {number} */ value) =>
          margin + mapWidth * (offset + lengths[index] * value / localMax) / total;
        const py = (/** @type {number} */ value) =>
          profileTop + profileHeight * (1 - (value - minimum) / Math.max(1, maximum - minimum));
        context.beginPath();
        context.moveTo(px(path[0][0]), profileTop + profileHeight);
        for (const [position, value] of path) context.lineTo(px(position), py(value));
        context.lineTo(px(path[path.length - 1][0]), profileTop + profileHeight);
        context.closePath();
        context.fill();
      }
      offset += lengths[index];
    });
  }
  const stats = combinedStatistics(activities);
  const number = new Intl.NumberFormat(options.language, {maximumFractionDigits: 2});
  const speedNumber = new Intl.NumberFormat(options.language, {maximumFractionDigits: 1});
  const integer = new Intl.NumberFormat(options.language, {maximumFractionDigits: 0});
  const unknown = "–";
  const values = [
    options.distance ? stats.distance_m === null ? unknown : `${number.format(stats.distance_m / 1000)} km` : "",
    options.gain ? stats.gain_m === null ? unknown : `${integer.format(stats.gain_m)} m` : "",
    options.speed ? stats.speed_kmh === null ? unknown : `${speedNumber.format(stats.speed_kmh)} km/h` : "",
  ].filter(Boolean);
  const footerY = profileTop + profileHeight + height * 0.027;
  const fontSize = Math.max(12, Math.min(width * 0.028, height * 0.028));
  context.fillStyle = "#314c56";
  context.textAlign = "left";
  context.font = `500 ${fontSize}px sans-serif`;
  context.fillText(options.title.toLocaleUpperCase(options.language), margin, footerY, mapWidth * 0.5);
  context.font = `${fontSize * 0.52}px sans-serif`;
  if (options.period) {
    const date = activities.every((activity) => activity.date)
      ? formatPosterPeriod(activities.flatMap((activity) => [
        ...(activity.date ? [activity.date] : []),
        ...(activity.data.end_date && activity.date === activity.data.start_date ? [activity.data.end_date] : []),
      ]), options.language)
      : unknown;
    context.fillText(date, margin, footerY + fontSize * 0.7, mapWidth * 0.48);
  }
  context.textAlign = "right";
  context.font = `${fontSize * 0.57}px sans-serif`;
  context.fillText(values.join("  |  "), margin + mapWidth, footerY, mapWidth * 0.48);
  if (options.equipment.length) {
    context.font = `${fontSize * 0.5}px sans-serif`;
    const padding = fontSize * 0.3;
    const gap = fontSize * 0.2;
    const badgeHeight = fontSize * 0.8;
    const widths = options.equipment.map((name) => context.measureText(name).width + 2 * padding);
    const totalWidth = widths.reduce((sum, badgeWidth) => sum + badgeWidth, 0) +
      gap * (widths.length - 1);
    const horizontalScale = Math.min(1, mapWidth * 0.48 / totalWidth);
    context.save();
    context.translate(margin + mapWidth, footerY + fontSize * 0.25);
    context.scale(horizontalScale, 1);
    let right = 0;
    options.equipment.forEach((name, index) => {
      const badgeWidth = widths[index];
      context.beginPath();
      context.roundRect(right - badgeWidth, 0, badgeWidth, badgeHeight, badgeHeight / 2);
      context.fillStyle = "#eef2f1";
      context.fill();
      context.strokeStyle = "#a9b8b8";
      context.lineWidth = Math.max(1, width * 0.0005);
      context.stroke();
      context.fillStyle = "#314c56";
      context.textAlign = "center";
      context.textBaseline = "middle";
      context.fillText(name, right - badgeWidth / 2, badgeHeight / 2);
      right -= badgeWidth + gap;
    });
    context.restore();
  }
  return canvas;
}

/**
 * @param {ShadowRoot} root
 * @param {Omit<PosterActivity, "data">[]} selected
 * @param {string[]} equipment
 * @param {(id: string, signal: AbortSignal) => Promise<PosterData>} load
 * @param {string} language @param {boolean} osm @param {AbortSignal} sessionSignal
 * @param {() => void} onClose
 */
export function openPosterDialog(root, selected, equipment, load, language, osm, sessionSignal, onClose) {
  const fi = language.toLowerCase().startsWith("fi");
  const text = fi ? {
    title: "Luo juliste", name: "Otsikko", style: "Karttatyyli", normal: "Normaali",
    gray: "Harmaasävy", portrait: "Pysty", landscape: "Vaaka", orientation: "Orientaatio",
    ratio: "Kuvasuhde", resolution: "Resoluutio", date: "Ajanjakso", distance: "Matka",
    gain: "Nousumetrit", speed: "Keskituntinopeus", gear: "Varusteet", close: "Sulje",
    download: "Lataa PNG", loading: "Ladataan reittejä…", drawing: "Luodaan kuvaa…",
    failed: "Julisteen luonti epäonnistui.", tiles: "Karttatiiliä ei voitu ladata.",
    geometry: "Reitiltä ei löytynyt piirrettävää geometriaa.", limit: "Valituissa reiteissä on liikaa pisteitä.",
    mismatch: "Reitit eivät yhdisty", gap: "Etäisyys", unknown: "Tuntematon virhe",
    notice: "Ladattava kuva sisältää yksityisiä reittitietoja.",
    noMap: "Karttapohja ei ole käytössä; julisteessa käytetään paikallista tyhjää taustaa.",
  } : {
    title: "Create poster", name: "Title", style: "Map style", normal: "Normal",
    gray: "Grayscale", portrait: "Portrait", landscape: "Landscape", orientation: "Orientation",
    ratio: "Aspect ratio", resolution: "Resolution", date: "Date range", distance: "Distance",
    gain: "Elevation gain", speed: "Average speed", gear: "Equipment", close: "Close",
    download: "Download PNG", loading: "Loading activities…", drawing: "Creating image…",
    failed: "Could not create poster.", tiles: "Could not load map tiles.",
    geometry: "No drawable route geometry was found.", limit: "The selected routes have too many points.",
    mismatch: "Activities do not connect", gap: "Distance", unknown: "Unknown error",
    notice: "The downloaded image contains private route information.",
    noMap: "The basemap is disabled; the poster uses a local blank background.",
  };
  const dialog = document.createElement("dialog");
  dialog.className = "poster-dialog";
  dialog.innerHTML = `<style>
    .poster-dialog { width: min(94vw, 1100px); max-height: 92dvh; box-sizing: border-box;
      border: 0; border-radius: 12px; overflow: auto; color: var(--primary-text-color, #222);
      background: var(--card-background-color, #fff); box-shadow: 0 12px 40px rgb(0 0 0 / 35%); }
    .poster-dialog::backdrop { background: rgb(0 0 0 / 65%); }
    .poster-dialog .poster-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px; }
    .poster-dialog .poster-fields { display: grid; gap: 10px; align-content: start; }
    .poster-dialog label { display: grid; gap: 4px; }
    .poster-dialog label.check { display: flex; align-items: center; min-height: 32px; }
    .poster-dialog input, .poster-dialog select, .poster-dialog button { font: inherit; }
    .poster-dialog input[type=text], .poster-dialog select { min-height: 40px; box-sizing: border-box; width: 100%; }
    .poster-dialog button { min-height: 44px; padding: 8px 16px; }
    .poster-dialog fieldset { display: grid; gap: 4px; }
    .poster-dialog canvas { width: 100%; height: auto; box-shadow: 0 2px 12px rgb(0 0 0 / 20%); }
    .poster-dialog .poster-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
    @media (max-width: 700px) { .poster-dialog .poster-layout { grid-template-columns: 1fr; } }
  </style>`;
  const heading = document.createElement("h2");
  heading.id = "poster-heading";
  heading.textContent = text.title;
  dialog.setAttribute("aria-labelledby", heading.id);
  dialog.append(heading);
  const layout = document.createElement("div");
  layout.className = "poster-layout";
  const fields = document.createElement("div");
  fields.className = "poster-fields";
  const preview = document.createElement("canvas");
  preview.setAttribute("aria-label", text.title);
  layout.append(fields, preview);
  dialog.append(layout);
  const notice = document.createElement("p");
  notice.textContent = osm ? text.notice : `${text.notice} ${text.noMap}`;
  dialog.append(notice);
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  dialog.append(status);
  const actions = document.createElement("div");
  actions.className = "poster-actions";
  const download = document.createElement("button");
  download.type = "button";
  download.textContent = text.download;
  download.disabled = true;
  const close = document.createElement("button");
  close.type = "button";
  close.textContent = text.close;
  actions.append(download, close);
  dialog.append(actions);

  /** @param {string} name @param {HTMLElement} input */
  const field = (name, input) => {
    const label = document.createElement("label");
    const caption = document.createElement("span");
    caption.textContent = name;
    label.append(caption, input);
    fields.append(label);
  };
  /** @param {string} name @param {string[][]} choices */
  const select = (name, choices) => {
    const input = document.createElement("select");
    for (const [value, caption] of choices) input.add(new Option(caption, value));
    field(name, input);
    return input;
  };
  /** @param {string} name @param {boolean} checked @param {HTMLElement} target */
  const check = (name, checked, target) => {
    const label = document.createElement("label");
    label.className = "check";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = checked;
    const caption = document.createElement("span");
    caption.textContent = name;
    label.append(input, caption);
    target.append(label);
    return input;
  };
  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.maxLength = 100;
  nameInput.value = selected.length === 1 ? selected[0].name : "";
  field(text.name, nameInput);
  const style = select(text.style, [["normal", text.normal], ["gray", text.gray]]);
  const orientation = select(text.orientation, [["portrait", text.portrait], ["landscape", text.landscape]]);
  const ratio = select(text.ratio, [["1", "1:1"], ["1.3333333333333333", "4:3"], ["1.5", "3:2"],
    ["1.7777777777777777", "16:9"], ["2", "2:1"]]);
  ratio.value = "1.5";
  const resolution = select(text.resolution, [["1000", "1k (1000 px)"], ["2000", "2k (2000 px)"], ["4000", "4k (4000 px)"]]);
  resolution.value = "2000";
  const period = check(text.date, true, fields);
  const distance = check(text.distance, true, fields);
  const gain = check(text.gain, true, fields);
  const speed = check(text.speed, true, fields);
  const gearGroup = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.textContent = text.gear;
  gearGroup.append(legend);
  /** @type {Map<string, HTMLInputElement>} */
  const gearInputs = new Map();
  for (const name of [...new Set(equipment)]) gearInputs.set(name, check(name, false, gearGroup));
  if (gearInputs.size) fields.append(gearGroup);
  root.append(dialog);
  dialog.showModal();
  close.focus();

  const controller = new AbortController();
  let drawController = new AbortController();
  /** @type {PosterActivity[]} */
  let activities = [];
  let drawVersion = 0;
  let timer = 0;
  let exporting = false;
  const cleanup = () => {
    controller.abort();
    drawController.abort();
    window.clearTimeout(timer);
    preview.width = preview.height = 0;
    activities = [];
    sessionSignal.removeEventListener("abort", cancel);
    dialog.remove();
    onClose();
  };
  const cancel = () => {
    if (dialog.open) dialog.close();
    else cleanup();
  };
  dialog.addEventListener("close", cleanup, {once: true});
  close.addEventListener("click", cancel);
  sessionSignal.addEventListener("abort", cancel, {once: true});
  if (sessionSignal.aborted) {
    cancel();
    return;
  }
  /** @param {number} size @returns {PosterOptions} */
  const options = (size) => {
    const [width, height] = posterDimensions(size, Number(ratio.value),
      orientation.value === "landscape" ? "landscape" : "portrait");
    return {
      title: nameInput.value, period: period.checked, distance: distance.checked,
      gain: gain.checked, speed: speed.checked,
      equipment: [...gearInputs].filter(([, input]) => input.checked).map(([name]) => name),
      grayscale: style.value === "gray", osm, width, height, language,
    };
  };
  /** @param {unknown} error */
  const showError = (error) => {
    const code = error instanceof Error ? error.message : "";
    status.textContent = code === "tile_failed" ? text.tiles : code === "no_geometry" ? text.geometry
      : code === "too_many_points" ? text.limit : `${text.failed} ${text.unknown}`;
  };
  const updatePreview = async () => {
    if (!activities.length || controller.signal.aborted) return;
    drawController.abort();
    drawController = new AbortController();
    const current = ++drawVersion;
    status.textContent = text.drawing;
    download.disabled = true;
    try {
      const image = await drawPoster(activities, options(700), drawController.signal);
      if (current !== drawVersion || controller.signal.aborted) return;
      preview.width = image.width;
      preview.height = image.height;
      const context = preview.getContext("2d");
      if (!context) throw new Error("canvas_failed");
      context.drawImage(image, 0, 0);
      image.width = image.height = 0;
      status.textContent = "";
      download.disabled = false;
    } catch (error) {
      if (current === drawVersion && !drawController.signal.aborted) showError(error);
    }
  };
  fields.addEventListener("input", () => {
    if (exporting) return;
    window.clearTimeout(timer);
    drawController.abort();
    drawVersion++;
    download.disabled = true;
    timer = window.setTimeout(() => void updatePreview(), 150);
  });
  download.addEventListener("click", async () => {
    window.clearTimeout(timer);
    exporting = true;
    fields.inert = true;
    download.disabled = true;
    status.textContent = text.drawing;
    drawController.abort();
    drawController = new AbortController();
    const signal = drawController.signal;
    try {
      const image = await drawPoster(activities, options(Number(resolution.value)), signal);
      const blob = await new Promise((resolve) => image.toBlob(resolve, "image/png"));
      image.width = image.height = 0;
      if (signal.aborted || controller.signal.aborted) return;
      if (!(blob instanceof Blob)) throw new Error("export_failed");
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "trackatlas-poster.png";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      status.textContent = "";
      download.disabled = false;
    } catch (error) {
      if (!signal.aborted) {
        showError(error);
        download.disabled = false;
      }
    } finally {
      exporting = false;
      fields.inert = false;
    }
  });
  void (async () => {
    status.textContent = text.loading;
    try {
      let totalPoints = 0;
      for (const item of selected) {
        const data = await load(item.id, controller.signal);
        if (controller.signal.aborted) return;
        totalPoints += data.paths.reduce((sum, path) => sum + path.length, 0);
        if (totalPoints > 1_000_000) throw new Error("too_many_points");
        activities.push({...item, data});
      }
      const result = orderAndCheckActivities(activities);
      if (result.failure) {
        const gap = new Intl.NumberFormat(language, {maximumFractionDigits: 0}).format(result.failure.distance);
        status.textContent = `${text.mismatch}: ${result.failure.first} → ${result.failure.second}. ${text.gap}: ${gap} m.`;
        activities = [];
        return;
      }
      activities = result.ordered;
      await updatePreview();
    } catch (error) {
      if (!controller.signal.aborted) {
        activities = [];
        download.disabled = true;
        showError(error);
      }
    }
  })();
}
