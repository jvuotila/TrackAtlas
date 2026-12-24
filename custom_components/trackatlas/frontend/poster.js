import {SPEED_GRADIENT_GREEN, speedGradientColor} from "./speed-gradient.js";

const POSTER_MAP_STYLES = [
  {id: "normal", en: "Normal", fi: "Normaali", filter: "none", dark: false},
  {id: "parchment", en: "Parchment", fi: "Pergamentti", filter: "grayscale(1) sepia(0.65) saturate(0.7)", dark: false},
  {id: "ocean", en: "Ocean", fi: "Meri", filter: "grayscale(1) sepia(0.6) saturate(1.3) hue-rotate(155deg)", dark: false},
  {id: "graphite", en: "Graphite", fi: "Grafiitti", filter: "grayscale(1) contrast(1.2) brightness(1.03)", dark: false},
  {id: "gray", en: "Grayscale", fi: "Harmaasävy", filter: "grayscale(1)", dark: false},
  {id: "light-monochrome", en: "Light monochrome", fi: "Vaalea yksivärinen", filter: "grayscale(1) contrast(0.7) brightness(1.18)", dark: false},
  {id: "midnight", en: "Midnight", fi: "Yö", filter: "grayscale(1) invert(1) sepia(0.5) saturate(1.5) hue-rotate(155deg) brightness(0.7)", dark: true},
  {id: "propia", en: "Propia", fi: "Propia", filter: "invert(0.8) hue-rotate(180deg) saturate(2) sepia(0.5) hue-rotate(160deg)", dark: true},
  {id: "camilo", en: "Camilo", fi: "Camilo", filter: "saturate(0.9) hue-rotate(65deg) brightness(1.04)", dark: false},
  {id: "fantic", en: "Fantic", fi: "Fantic", filter: "saturate(0.5) contrast(0.9) brightness(1.05)", dark: false},
];

/** @typedef {[number, number]} Coordinate */
/** @typedef {{gain_m: number, loss_m: number, distance_m: number | null,
 * profile: [number, number][][]}} Elevation */
/** @typedef {{start_us: number | null, start_date: string | null, end_date: string | null,
 * end_us: number | null, start: Coordinate, end: Coordinate,
 * paths: Coordinate[][], distance_m: number | null, elapsed_us: number | null, moving_average_kmh: number | null,
 * top_speed_kmh: number | null, speed_legs: [number, number, number, number, number, number][],
 * pause_candidates?: [number, number, number, number, number][],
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
  const durations = activities.map((activity) => activity.data.elapsed_us);
  const elevations = activities.map((activity) => activity.data.elevation);
  const hasSpeed = activities.every((activity) =>
    activity.data.moving_average_kmh !== null && activity.data.moving_time_s > 0);
  const movingTime = activities.reduce((sum, activity) => sum + activity.data.moving_time_s, 0);
  return {
    distance_m: distances.every((distance) => distance !== null)
      ? distances.reduce((sum, distance) => /** @type {number} */ (sum) + /** @type {number} */ (distance), 0)
      : null,
    elapsed_us: durations.every((duration) => duration !== null)
      ? durations.reduce((sum, duration) => /** @type {number} */ (sum) + /** @type {number} */ (duration), 0)
      : null,
    gain_m: elevations.every((elevation) => elevation !== null)
      ? elevations.reduce((sum, elevation) => sum + /** @type {Elevation} */ (elevation).gain_m, 0)
      : null,
    speed_kmh: hasSpeed && movingTime
      ? activities.reduce((sum, activity) => sum +
        /** @type {number} */ (activity.data.moving_average_kmh) * activity.data.moving_time_s, 0) / movingTime
      : null,
    top_speed_kmh: activities.length && activities.every((activity) => activity.data.top_speed_kmh !== null)
      ? activities.reduce((maximum, activity) => Math.max(maximum, /** @type {number} */ (activity.data.top_speed_kmh)), 0)
      : null,
    equipment: [...new Set(activities.flatMap((activity) => activity.equipment))],
  };
}

/** @param {number} microseconds @param {string} language */
export function formatMapDuration(microseconds, language) {
  const totalMinutes = Math.floor(microseconds / 60e6);
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor(totalMinutes / 60) % 24;
  const minutes = totalMinutes % 60;
  /** @param {number} value @param {string} unit */
  const formatUnit = (value, unit) => new Intl.NumberFormat(language, {style: "unit", unit}).format(value);
  return [
    days ? formatUnit(days, "day") : "",
    hours ? formatUnit(hours, "hour") : "",
    minutes || !totalMinutes ? formatUnit(minutes, "minute") : "",
  ].filter(Boolean).join(" ");
}

/** @param {PosterActivity[]} activities @param {number} minimumHours */
export function pauseStops(activities, minimumHours = 6) {
  /** @type {Coordinate[]} */
  const stops = [];
  const minimumPause = minimumHours * 60 * 60 * 1_000_000;
  for (let index = 0; index < activities.length; index++) {
    const current = activities[index].data;
    for (const [pauseUs, latitude, longitude] of current.pause_candidates ?? []) {
      if (pauseUs >= minimumPause) stops.push([latitude, longitude]);
    }
    const next = activities[index + 1]?.data;
    if (next && current.end_us !== null && next.start_us !== null &&
        next.start_us - current.end_us >= minimumPause) {
      stops.push(current.end);
    }
  }
  return stops;
}

/**
 * @typedef {{pathIndex: number, pointIndex: number}} RoutePosition
 */

/**
 * @param {Coordinate[][]} paths @param {Coordinate} coordinate
 * @param {RoutePosition} start
 * @returns {RoutePosition | null}
 */
function findRoutePosition(paths, coordinate, start) {
  for (let pathIndex = start.pathIndex; pathIndex < paths.length; pathIndex++) {
    const path = paths[pathIndex];
    const firstPoint = pathIndex === start.pathIndex ? start.pointIndex : 0;
    for (let pointIndex = firstPoint; pointIndex < path.length; pointIndex++) {
      if (path[pointIndex][0] === coordinate[0] && path[pointIndex][1] === coordinate[1]) {
        return {pathIndex, pointIndex};
      }
    }
  }
  return null;
}

/**
 * Slice a route section without connecting separate source paths.
 * @param {Coordinate[][]} paths @param {RoutePosition} start @param {RoutePosition} end
 * @returns {Coordinate[][]}
 */
function routePathsBetween(paths, start, end) {
  /** @type {Coordinate[][]} */
  const section = [];
  for (let pathIndex = start.pathIndex; pathIndex <= end.pathIndex; pathIndex++) {
    const path = paths[pathIndex];
    const firstPoint = pathIndex === start.pathIndex ? start.pointIndex : 0;
    const lastPoint = pathIndex === end.pathIndex ? end.pointIndex : path.length - 1;
    if (lastPoint - firstPoint < 1) continue;
    section.push(path.slice(firstPoint, lastPoint + 1));
  }
  return section;
}

/**
 * Place one direction arrow at a relative position along a section, ignoring gaps.
 * @param {Coordinate[][]} paths @param {number} position
 * @returns {{first: Coordinate, second: Coordinate, progress: number} | null}
 */
function arrowAtPosition(paths, position) {
  const legs = [];
  let totalLength = 0;
  for (const path of paths) {
    for (let index = 1; index < path.length; index++) {
      const length = distanceBetween(path[index - 1], path[index]);
      if (length <= 0) continue;
      legs.push({first: path[index - 1], second: path[index], length});
      totalLength += length;
    }
  }
  if (totalLength === 0) return null;

  const target = totalLength * position;
  let distance = 0;
  for (const leg of legs) {
    if (distance + leg.length >= target) {
      return {
        first: leg.first,
        second: leg.second,
        progress: (target - distance) / leg.length,
      };
    }
    distance += leg.length;
  }
  return null;
}

/**
 * Place one arrow per selected chain or pause-delimited section.
 * @param {PosterActivity[]} activities @param {number} minimumHours
 * @param {boolean} splitAtPauses @param {Map<string, number>} positions
 * @returns {{first: Coordinate, second: Coordinate, progress: number, sectionKey: string}[]}
 */
export function routeDirectionArrows(activities, minimumHours, splitAtPauses, positions = new Map()) {
  if (!activities.length) return [];
  const paths = activities.flatMap((activity) => activity.data.paths);
  const pathStarts = [];
  let pathOffset = 0;
  for (const activity of activities) {
    pathStarts.push(pathOffset);
    pathOffset += activity.data.paths.length;
  }

  /** @type {{first: Coordinate, second: Coordinate, progress: number, sectionKey: string}[]} */
  const arrows = [];
  /** @param {RoutePosition} from @param {RoutePosition} to */
  const addArrow = (from, to) => {
    const sectionKey = `${from.pathIndex}:${from.pointIndex}-${to.pathIndex}:${to.pointIndex}`;
    const arrow = arrowAtPosition(routePathsBetween(paths, from, to), positions.get(sectionKey) ?? 0.33);
    if (arrow) arrows.push({...arrow, sectionKey});
  };
  const minimumPause = minimumHours * 60 * 60 * 1_000_000;
  let start = {pathIndex: 0, pointIndex: 0};
  for (let activityIndex = 0; activityIndex < activities.length; activityIndex++) {
    const activity = activities[activityIndex];
    if (!splitAtPauses) continue;

    const pauses = (activity.data.pause_candidates ?? [])
      .filter(([pauseUs]) => pauseUs >= minimumPause);
    for (const [, beforeLat, beforeLon, afterLat, afterLon] of pauses) {
      const before = findRoutePosition(paths, [beforeLat, beforeLon], start);
      if (!before) continue;
      const after = findRoutePosition(paths, [afterLat, afterLon], {
        pathIndex: before.pathIndex,
        pointIndex: before.pointIndex + 1,
      });
      if (!after) continue;
      addArrow(start, before);
      start = after;
    }

    const next = activities[activityIndex + 1]?.data;
    const endUs = activity.data.end_us;
    const nextStartUs = next?.start_us;
    if (typeof endUs !== "number" || !Number.isFinite(endUs) ||
        typeof nextStartUs !== "number" || !Number.isFinite(nextStartUs) ||
        nextStartUs - endUs < minimumPause) continue;

    const lastPathIndex = pathStarts[activityIndex] + activity.data.paths.length - 1;
    const nextPathIndex = pathStarts[activityIndex + 1];
    const lastPath = paths[lastPathIndex];
    const nextPath = paths[nextPathIndex];
    if (!lastPath?.length || !nextPath?.length) continue;
    const before = {pathIndex: lastPathIndex, pointIndex: lastPath.length - 1};
    const after = {pathIndex: nextPathIndex, pointIndex: 0};
    addArrow(start, before);
    start = after;
  }

  const lastPathIndex = paths.length - 1;
  if (lastPathIndex >= start.pathIndex) {
    addArrow(start, {
      pathIndex: lastPathIndex,
      pointIndex: paths[lastPathIndex].length - 1,
    });
  }
  return arrows;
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

/**
 * @param {number} width @param {number} height @param {number} marginPerThousand
 */
function posterMapLayout(width, height, marginPerThousand) {
  const margin = width * marginPerThousand / 1000;
  const mapWidth = width - 2 * margin;
  const contentHeight = height - 2 * margin;
  const fontSize = Math.min(width * 0.028, height * 0.028);
  const profileHeight = contentHeight * 0.065;
  const footerY = height - margin - fontSize * 1.2;
  const profileGap = contentHeight * 0.025;
  const footerGap = Math.max(contentHeight * 0.027, fontSize * 1.1);
  const mapHeight = footerY - margin - profileHeight - profileGap - footerGap;
  const profileTop = margin + mapHeight + profileGap;
  return {margin, mapWidth, mapHeight, profileTop, profileHeight, footerY, fontSize};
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

/** @typedef {{title: string, period: boolean, distance: boolean, duration: boolean, gain: boolean,
 * speed: boolean, topSpeed: boolean, showIcons: boolean,
 * equipment: string[], mapStyle: {filter: string, dark: boolean}, osm: boolean,
 * attributionOrientation: "horizontal" | "vertical",
 * posterMargin: number, mapPan: {x: number, y: number},
 * showPauses: boolean, showAttribution?: boolean,
 * fontColor: string, routeColor: string, routeWidth: number, routeStyle: string,
 * showFrame: boolean, frameColor: string, frameWidth: number, frameShadow: boolean,
 * frameLighten?: number,
 * minimumPauseHours: number, routeDirection: boolean, routeDirectionPositions: Map<string, number>,
 * routeDirectionOffset: number, routeDirectionSide: "left" | "right",
 * width: number, height: number, language: string}} PosterOptions */

/** @param {string} color @param {number} percentage */
export function lightenFrameColor(color, percentage = 10) {
  const channels = [1, 3, 5].map((offset) => Number.parseInt(color.slice(offset, offset + 2), 16));
  return `#${channels.map((channel) =>
    Math.round(channel + (255 - channel) * percentage / 100).toString(16).padStart(2, "0")
  ).join("")}`;
}

/**
 * Draw the frame over the poster map, with a top-left light source.
 * @param {CanvasRenderingContext2D} context @param {PosterOptions} options
 * @param {number} margin @param {number} mapWidth @param {number} mapHeight
 * @param {number} outputWidth
 */
function drawMapFrame(context, options, margin, mapWidth, mapHeight, outputWidth) {
  const frameWidth = outputWidth * options.frameWidth / 1000;
  const outerRight = margin + mapWidth;
  const outerBottom = margin + mapHeight;
  const innerLeft = margin + frameWidth;
  const innerTop = margin + frameWidth;
  const innerRight = outerRight - frameWidth;
  const innerBottom = outerBottom - frameWidth;

  context.save();
  context.strokeStyle = options.frameColor;
  context.lineWidth = frameWidth;
  context.lineJoin = "miter";
  context.strokeRect(
    margin + frameWidth / 2, margin + frameWidth / 2,
    mapWidth - frameWidth, mapHeight - frameWidth,
  );
  if (options.frameShadow) {
    context.fillStyle = lightenFrameColor(options.frameColor, options.frameLighten ?? 10);
    context.beginPath();
    context.moveTo(outerRight, margin);
    context.lineTo(outerRight, outerBottom);
    context.lineTo(innerRight, innerBottom);
    context.lineTo(innerRight, innerTop);
    context.closePath();
    context.fill();

    context.beginPath();
    context.moveTo(margin, outerBottom);
    context.lineTo(outerRight, outerBottom);
    context.lineTo(innerRight, innerBottom);
    context.lineTo(innerLeft, innerBottom);
    context.closePath();
    context.fill();
  }
  context.restore();
}

/**
 * Keep map attribution inside the map area and clear of the frame.
 * @param {CanvasRenderingContext2D} context @param {PosterOptions} options
 * @param {number} margin @param {number} mapWidth @param {number} mapHeight
 * @param {number} outputWidth
 */
function drawMapAttribution(context, options, margin, mapWidth, mapHeight, outputWidth) {
  if (!options.osm || options.showAttribution === false) return;
  const frameInset = options.showFrame ? outputWidth * options.frameWidth / 1000 : 0;
  const padding = Math.max(4, outputWidth * 0.008);
  const attribution = "© OpenStreetMap contributors";
  context.save();
  context.font = `${Math.max(9, outputWidth * 0.009)}px sans-serif`;
  context.fillStyle = "#fff";
  context.strokeStyle = "#000";
  context.lineWidth = Math.max(2, outputWidth * 0.0015);
  context.lineJoin = "round";
  context.textAlign = "right";
  const metrics = context.measureText(attribution);
  const vertical = options.attributionOrientation === "vertical";
  const strokeInset = context.lineWidth / 2;
  const x = margin + mapWidth - frameInset - padding - strokeInset
    - Math.max(0, vertical ? metrics.actualBoundingBoxAscent : metrics.actualBoundingBoxRight);
  const y = margin + mapHeight - frameInset - padding - strokeInset
    - Math.max(0, vertical ? metrics.actualBoundingBoxRight : metrics.actualBoundingBoxDescent);
  if (vertical) {
    context.translate(x, y);
    context.rotate(Math.PI / 2);
    context.strokeText(attribution, 0, 0);
    context.fillText(attribution, 0, 0);
  } else {
    context.strokeText(attribution, x, y);
    context.fillText(attribution, x, y);
  }
  context.restore();
}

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
  const {margin, mapWidth, mapHeight, profileTop, profileHeight, footerY, fontSize} =
    posterMapLayout(width, height, options.posterMargin);
  const fit = fitRoute(paths, mapWidth, mapHeight);
  if (!fit) throw new Error("no_geometry");
  const {scale} = fit;
  const centerX = fit.centerX - options.mapPan.x * mapWidth / scale;
  const centerY = fit.centerY - options.mapPan.y * mapHeight / scale;
  const x = (/** @type {number} */ value) => margin + mapWidth / 2 + (value - centerX) * scale;
  const y = (/** @type {number} */ value) => margin + mapHeight / 2 + (value - centerY) * scale;
  context.fillStyle = "#fff";
  context.fillRect(0, 0, width, height);
  context.filter = options.mapStyle.filter;
  context.fillStyle = "#f3f5ef";
  context.fillRect(margin, margin, mapWidth, mapHeight);
  context.filter = "none";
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
    context.filter = options.mapStyle.filter;
    tiles.forEach((tile, index) => {
      const size = scale / tile.count;
      context.drawImage(/** @type {HTMLImageElement} */ (images[index]),
        x(tile.x / tile.count), y(tile.y / tile.count), size + 1, size + 1);
    });
    context.filter = "none";
  }
  context.strokeStyle = options.routeStyle === "speed" ? SPEED_GRADIENT_GREEN : options.routeColor;
  context.lineWidth = width * options.routeWidth / 1000;
  context.lineCap = "round";
  context.lineJoin = "round";
  if (options.mapStyle.dark) {
    context.save();
    context.strokeStyle = "#fff";
    context.fillStyle = "#fff";
    context.lineWidth += Math.max(2, width * 0.003);
    for (const path of fit.paths) {
      if (!path.length) continue;
      context.beginPath();
      if (path.length === 1) {
        context.arc(x(path[0][0]), y(path[0][1]), context.lineWidth / 2, 0, 2 * Math.PI);
        context.fill();
      } else {
        context.moveTo(x(path[0][0]), y(path[0][1]));
        for (const point of path.slice(1)) context.lineTo(x(point[0]), y(point[1]));
        context.stroke();
      }
    }
    context.restore();
  }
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
  if (options.routeStyle === "speed") {
    for (const activity of activities) {
      for (const [lat1, lon1, lat2, lon2, ratio] of activity.data.speed_legs) {
        const first = mercator([lat1, lon1]);
        const second = mercator([lat2, lon2]);
        first[0] += Math.round(centerX - first[0]);
        second[0] += Math.round(centerX - second[0]);
        context.beginPath();
        context.moveTo(x(first[0]), y(first[1]));
        context.lineTo(x(second[0]), y(second[1]));
        context.strokeStyle = speedGradientColor(ratio);
        context.stroke();
      }
    }
  }
  if (options.showPauses) {
    const markerSize = Math.max(12, width * 0.012) * 1.5;
    context.save();
    context.fillStyle = options.fontColor;
    context.strokeStyle = "#fff";
    context.lineWidth = Math.max(1.5, markerSize * 0.12);
    context.shadowBlur = markerSize * 0.2;
    for (const coordinate of pauseStops(activities, options.minimumPauseHours)) {
      context.shadowColor = "rgb(0 0 0 / 45%)";
      const point = mercator(coordinate);
      point[0] += Math.round(centerX - point[0]);
      const centerXOnCanvas = x(point[0]);
      const centerYOnCanvas = y(point[1]);
      context.beginPath();
      context.moveTo(centerXOnCanvas, centerYOnCanvas + markerSize * 0.72);
      context.bezierCurveTo(
        centerXOnCanvas + markerSize * 0.08, centerYOnCanvas + markerSize * 0.45,
        centerXOnCanvas + markerSize * 0.48, centerYOnCanvas - markerSize * 0.02,
        centerXOnCanvas + markerSize * 0.48, centerYOnCanvas - markerSize * 0.2,
      );
      context.bezierCurveTo(
        centerXOnCanvas + markerSize * 0.48, centerYOnCanvas - markerSize * 0.86,
        centerXOnCanvas - markerSize * 0.48, centerYOnCanvas - markerSize * 0.86,
        centerXOnCanvas - markerSize * 0.48, centerYOnCanvas - markerSize * 0.2,
      );
      context.bezierCurveTo(
        centerXOnCanvas - markerSize * 0.48, centerYOnCanvas - markerSize * 0.02,
        centerXOnCanvas - markerSize * 0.08, centerYOnCanvas + markerSize * 0.45,
        centerXOnCanvas, centerYOnCanvas + markerSize * 0.72,
      );
      context.closePath();
      context.fill();
      context.stroke();
      context.shadowColor = "transparent";
      context.beginPath();
      context.arc(centerXOnCanvas, centerYOnCanvas - markerSize * 0.25,
        markerSize * 0.13, 0, 2 * Math.PI);
      context.fillStyle = "#fff";
      context.fill();
      context.fillStyle = options.fontColor;
    }
    context.restore();
  }
  if (options.routeDirection) {
    const arrowSize = Math.max(12, width * 0.015);
    const arrowOffset = width * options.routeDirectionOffset / 1000
      * (options.routeDirectionSide === "left" ? -1 : 1);
    for (const arrow of routeDirectionArrows(
      activities, options.minimumPauseHours, options.showPauses,
      options.routeDirectionPositions,
    )) {
      const first = mercator(arrow.first);
      const second = mercator(arrow.second);
      first[0] += Math.round(centerX - first[0]);
      second[0] += Math.round(first[0] - second[0]);
      const firstX = x(first[0]);
      const firstY = y(first[1]);
      const secondX = x(second[0]);
      const secondY = y(second[1]);
      const deltaX = secondX - firstX;
      const deltaY = secondY - firstY;
      const length = Math.hypot(deltaX, deltaY);
      if (!length) continue;
      const directionX = deltaX / length;
      const directionY = deltaY / length;
      const arrowX = firstX + deltaX * arrow.progress - directionY * arrowOffset;
      const arrowY = firstY + deltaY * arrow.progress + directionX * arrowOffset;
      context.save();
      context.translate(arrowX, arrowY);
      context.rotate(Math.atan2(deltaY, deltaX));
      context.beginPath();
      context.moveTo(arrowSize * 0.65, 0);
      context.lineTo(arrowSize * 0.12, -arrowSize * 0.42);
      context.lineTo(arrowSize * 0.12, -arrowSize * 0.16);
      context.lineTo(-arrowSize * 0.55, -arrowSize * 0.16);
      context.lineTo(-arrowSize * 0.55, arrowSize * 0.16);
      context.lineTo(arrowSize * 0.12, arrowSize * 0.16);
      context.lineTo(arrowSize * 0.12, arrowSize * 0.42);
      context.closePath();
      context.fillStyle = options.fontColor;
      context.strokeStyle = "#fff";
      context.lineWidth = Math.max(1.5, arrowSize * 0.12);
      context.shadowColor = "rgb(0 0 0 / 55%)";
      context.shadowBlur = arrowSize * 0.2;
      context.stroke();
      context.fill();
      context.restore();
    }
  }
  drawMapAttribution(context, options, margin, mapWidth, mapHeight, width);
  if (options.showFrame) drawMapFrame(context, options, margin, mapWidth, mapHeight, width);
  context.restore();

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
    context.fillStyle = options.fontColor;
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
    {
      show: options.distance,
      value: stats.distance_m === null ? unknown : `${number.format(stats.distance_m / 1000)} km`,
      icon: options.showIcons ? "route" : null, needle: null,
    },
    {
      show: options.duration,
      value: stats.elapsed_us === null ? unknown : formatMapDuration(stats.elapsed_us, options.language),
      icon: options.showIcons ? "clock" : null, needle: null,
    },
    {
      show: options.gain,
      value: stats.gain_m === null ? unknown : `${integer.format(stats.gain_m)} m`,
      icon: options.showIcons ? "elevation" : null, needle: null,
    },
    {
      show: options.speed,
      value: stats.speed_kmh === null ? unknown : `${speedNumber.format(stats.speed_kmh)} km/h`,
      icon: null, needle: options.showIcons ? 0 : null,
    },
    {
      show: options.topSpeed,
      value: stats.top_speed_kmh === null ? unknown : `${speedNumber.format(stats.top_speed_kmh)} km/h`,
      icon: null, needle: options.showIcons ? 1 : null,
    },
  ].filter((item) => item.show);
  context.fillStyle = options.fontColor;
  context.textAlign = "left";
  context.font = `500 ${fontSize}px sans-serif`;
  const title = options.title.toLocaleUpperCase(options.language);
  const titleWidth = Math.min(context.measureText(title).width, mapWidth * 0.5);
  context.fillText(title, margin, footerY, mapWidth * 0.5);
  if (options.equipment.length) {
    context.textAlign = "right";
    context.fillText(options.equipment.join("  |  "), margin + mapWidth, footerY, mapWidth * 0.48);
  }
  context.textAlign = "left";
  context.font = `${fontSize * 0.57}px sans-serif`;
  let dateWidth = 0;
  if (options.period) {
    const date = activities.every((activity) => activity.date)
      ? formatPosterPeriod(activities.flatMap((activity) => [
        ...(activity.date ? [activity.date] : []),
        ...(activity.data.end_date && activity.date === activity.data.start_date ? [activity.data.end_date] : []),
      ]), options.language)
      : unknown;
    dateWidth = Math.min(context.measureText(date).width, mapWidth * 0.48);
    context.fillText(date, margin, footerY + fontSize * 0.7, mapWidth * 0.48);
  }
  const iconSize = fontSize * 0.6;
  const separator = "  |  ";
  const widths = values.map((item) => context.measureText(item.value).width +
    (item.icon === null && item.needle === null ? 0 : iconSize * 1.3));
  const totalStatsWidth = widths.reduce((sum, item) => sum + item, 0) +
    Math.max(0, values.length - 1) * context.measureText(separator).width;
  const leftWidth = options.equipment.length ? dateWidth : titleWidth;
  const availableStatsWidth = Math.max(0, mapWidth - leftWidth - (leftWidth ? fontSize * 0.5 : 0));
  const statsScale = totalStatsWidth ? Math.min(1, availableStatsWidth / totalStatsWidth) : 1;
  context.save();
  context.translate(margin + mapWidth, footerY + (options.equipment.length ? fontSize * 0.85 : 0));
  context.scale(statsScale, statsScale);
  context.textAlign = "left";
  let statX = -totalStatsWidth;
  values.forEach((item, index) => {
    if (index) {
      context.fillText(separator, statX, 0);
      statX += context.measureText(separator).width;
    }
    const textMetrics = context.measureText(item.value);
    if (item.icon !== null) {
      context.save();
      const textCenter = (textMetrics.actualBoundingBoxDescent - textMetrics.actualBoundingBoxAscent) / 2;
      context.translate(statX, textCenter - iconSize / 2);
      context.scale(iconSize / 24, iconSize / 24);
      context.strokeStyle = options.fontColor;
      context.lineWidth = 1.65;
      context.lineCap = "round";
      context.lineJoin = "round";
      context.beginPath();
      if (item.icon === "route") {
        context.arc(6, 6, 2, 0, 2 * Math.PI);
        context.arc(18, 18, 2, 0, 2 * Math.PI);
        context.moveTo(8, 6);
        context.lineTo(16, 6);
        context.bezierCurveTo(20.7, 6, 20.7, 13, 16, 13);
        context.lineTo(8, 13);
        context.bezierCurveTo(4.7, 13, 4.7, 18, 8, 18);
        context.lineTo(16, 18);
      } else if (item.icon === "clock") {
        context.arc(12, 12, 9, 0, 2 * Math.PI);
        context.moveTo(12, 7);
        context.lineTo(12, 12);
        context.lineTo(15, 14);
      } else {
        context.moveTo(12, 19);
        context.lineTo(12, 5);
        context.moveTo(6, 11);
        context.lineTo(12, 5);
        context.lineTo(18, 11);
      }
      context.stroke();
      context.restore();
      statX += iconSize * 1.3;
    }
    if (item.needle !== null) {
      const cx = statX + iconSize / 2;
      const cy = -iconSize * 0.2;
      context.strokeStyle = options.fontColor;
      context.lineWidth = Math.max(1, fontSize * 0.045);
      context.beginPath();
      context.arc(cx, cy, iconSize * 0.42, Math.PI * 0.15, Math.PI * 0.85, true);
      context.moveTo(cx, cy);
      context.lineTo(cx + (item.needle ? iconSize * 0.27 : 0),
        cy + (item.needle ? iconSize * 0.32 : -iconSize * 0.32));
      context.stroke();
      statX += iconSize * 1.3;
    }
    context.fillText(item.value, statX, 0);
    statX += textMetrics.width;
  });
  context.restore();
  return canvas;
}

export function createPosterIcon() {
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("viewBox", "0 0 16 16");
  icon.setAttribute("fill", "none");
  icon.setAttribute("stroke", "currentColor");
  icon.setAttribute("stroke-width", "1.5");
  icon.setAttribute("stroke-linecap", "round");
  icon.setAttribute("stroke-linejoin", "round");
  icon.setAttribute("aria-hidden", "true");
  const outline = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  outline.setAttribute("x", "2");
  outline.setAttribute("y", "2");
  outline.setAttribute("width", "12");
  outline.setAttribute("height", "12");
  outline.setAttribute("rx", "1.5");
  const contents = document.createElementNS("http://www.w3.org/2000/svg", "path");
  contents.setAttribute("d", "m3.5 11 3-3 2.1 2.1 1.5-1.5 2.4 2.9");
  const sun = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  sun.setAttribute("cx", "5.5");
  sun.setAttribute("cy", "5.5");
  sun.setAttribute("r", "1");
  icon.append(outline, contents, sun);
  return icon;
}

/**
 * @param {ShadowRoot} root
 * @param {Omit<PosterActivity, "data">[]} selected
 * @param {(id: string, signal: AbortSignal) => Promise<PosterData>} load
 * @param {(data: {action: string, name?: string, settings?: Record<string, string | number | boolean>, overwrite?: boolean}, signal: AbortSignal) => Promise<{name: string, settings: Record<string, unknown>}[]>} styleRequest
 * @param {string} language @param {boolean} osm @param {AbortSignal} sessionSignal
 * @param {() => void} onClose
 */
export function openPosterDialog(root, selected, load, styleRequest, language, osm, sessionSignal, onClose) {
  const fi = language.toLowerCase().startsWith("fi");
  const text = fi ? {
    title: "Luo juliste", name: "Otsikko", style: "Karttatyyli",
    portrait: "Pysty", landscape: "Vaaka", orientation: "Orientaatio",
    ratio: "Kuvasuhde", resolution: "Resoluutio", date: "Päivämäärät", distance: "Matka",
    duration: "Kokonaiskesto",
    gain: "Nousumetrit", speed: "Keskituntinopeus", gear: "Varusteet", close: "Sulje",
    unlockColors: "Avaa värien lukitus", lockColors: "Lukitse värit",
    unlockFrameColor: "Avaa kehyksen värin lukitus", lockFrameColor: "Lukitse kehyksen väri",
    addIcon: "Lisää ikonit",
    topSpeed: "Huippunopeus", fontColor: "Fontin väri", routeColor: "Reitin väri",
    routeWidth: "Reittiviivan leveys", routeStyle: "Reitin tyyli",
    addFrame: "Lisää kehys", frameColor: "Kehyksen väri", frameWidth: "Kehyksen leveys",
    margin: "Marginaali", attributionOrientation: "OSM-tekijämerkinnän suunta",
    horizontalAttribution: "Alareunassa vaakasuunnassa",
    verticalAttribution: "Oikeassa reunassa pystysuunnassa",
    panMap: "Siirrä karttaa",
    panMapInstructions: "Vedä karttaa tai liikuta nuolinäppäimillä. Esc palauttaa keskelle.",
    frameShadow: "Varjo", frameLighten: "Kehyksen vaalennus",
    direction: "Ajosuunta",
    directionPosition: (/** @type {number} */ number) => `${number}. nuolen sijainti (%)`,
    directionOffset: "Nuolen etäisyys reitistä", directionSide: "Nuolen puoli",
    directionRight: "Oikealla ajosuuntaan nähden", directionLeft: "Vasemmalla ajosuuntaan nähden",
    pauses: "Lisää tauot", pauseDuration: "Tauon pituus (h)",
    importStyle: "Tuo tyylit", exportStyle: "Vie tyylit",
    savedStyles: "Tallennetut tyylit", defaultStyle: "Oletusasetukset",
    saveStyle: "Tallenna tyyli", styleName: "Tyylin nimi", cancel: "Peruuta",
    deleteStyle: "Poista tyyli", confirmDelete: "Poistetaanko valittu tyyli?",
    confirmOverwrite: "Samanniminen tyyli on jo olemassa. Korvataanko se?",
    confirm: "Vahvista", styleSaved: "Tyyli tallennettu.", styleDeleted: "Tyyli poistettu.",
    styleNameRequired: "Anna tyylille nimi.",
    styleFailed: "Tyylien käsittely epäonnistui.", styleLimit: "Tallennettujen tyylien enimmäismäärä on saavutettu.",
    styleImported: "Tyylit tuotu. Puuttuvat tai tuntemattomat asetukset käyttävät oletuksia.",
    styleImportFailed: "Tyylitiedostoa ei voitu lukea. Tarkista tiedoston muoto ja koko.",
    styleExportFailed: "Tyylejä ei voitu viedä. Tarkista asetusten arvot.",
    solid: "Yksivärinen", gradient: "Nopeuden mukaan", format: "Julisteen asetukset",
    include: "Näytä julisteessa", preview: "Julisteen esikatselu",
    invalidFrameWidth: "Valitse kehyksen leveydeksi 10–80 pikseliä kymmenen pikselin välein.",
    invalidPauseDuration: "Anna tauon pituudeksi vähintään 0,25 h varttitunnin välein.",
    styleSamples: "Tyylikuvat ja värisävyt ovat suuntaa antavia; kartan kohteita ei voi värittää erikseen.",
    download: "Luo juliste", loading: "Ladataan reittejä…", drawing: "Luodaan kuvaa…",
    failed: "Julisteen luonti epäonnistui.", tiles: "Karttatiiliä ei voitu ladata.",
    geometry: "Reitiltä ei löytynyt piirrettävää geometriaa.", limit: "Valituissa reiteissä on liikaa pisteitä.",
    mismatch: "Reitit eivät yhdisty", gap: "Etäisyys", unknown: "Tuntematon virhe",
    notice: "Ladattava kuva sisältää yksityisiä reittitietoja.",
    noMap: "Karttapohja ei ole käytössä; kartalla näkyvät vain reitti ja tausta.",
  } : {
    title: "Create poster", name: "Title", style: "Map style",
    portrait: "Portrait", landscape: "Landscape", orientation: "Orientation",
    ratio: "Aspect ratio", resolution: "Resolution", date: "Dates", distance: "Distance",
    duration: "Total duration",
    gain: "Elevation gain", speed: "Average speed", gear: "Equipment", close: "Close",
    unlockColors: "Unlock colors", lockColors: "Lock colors",
    unlockFrameColor: "Unlock frame color", lockFrameColor: "Lock frame color",
    addIcon: "Add icons",
    topSpeed: "Top speed", fontColor: "Font color", routeColor: "Route color",
    routeWidth: "Route line width", routeStyle: "Route style",
    addFrame: "Add frame", frameColor: "Frame color", frameWidth: "Frame width",
    margin: "Poster margin", attributionOrientation: "OSM attribution orientation",
    horizontalAttribution: "Bottom, horizontal", verticalAttribution: "Right edge, vertical",
    panMap: "Move map",
    panMapInstructions: "Drag the map or move it with the arrow keys. Escape resets the position.",
    frameShadow: "Shadow", frameLighten: "Frame lightening",
    direction: "Driving direction",
    directionPosition: (/** @type {number} */ number) => `Arrow ${number} position (%)`,
    directionOffset: "Arrow distance from route", directionSide: "Arrow side",
    directionRight: "Right of travel direction", directionLeft: "Left of travel direction",
    pauses: "Add pauses", pauseDuration: "Pause duration (hours)",
    importStyle: "Import styles", exportStyle: "Export styles",
    savedStyles: "Saved styles", defaultStyle: "Default settings",
    saveStyle: "Save style", styleName: "Style name", cancel: "Cancel",
    deleteStyle: "Delete style", confirmDelete: "Delete the selected style?",
    confirmOverwrite: "A style with this name already exists. Replace it?",
    confirm: "Confirm", styleSaved: "Style saved.", styleDeleted: "Style deleted.",
    styleNameRequired: "Enter a style name.",
    styleFailed: "Could not manage styles.", styleLimit: "The maximum number of saved styles has been reached.",
    styleImported: "Styles imported. Missing or unknown settings use their defaults.",
    styleImportFailed: "Could not read the style file. Check its format and size.",
    styleExportFailed: "Could not export styles. Check the setting values.",
    solid: "Solid color", gradient: "Speed gradient", format: "Poster format",
    include: "Include on poster", preview: "Poster preview",
    invalidFrameWidth: "Choose a frame width from 10 to 80 pixels in 10-pixel steps.",
    invalidPauseDuration: "Enter a pause duration of at least 0.25 hours in quarter-hour steps.",
    styleSamples: "Style thumbnails and colors are illustrative; map features cannot be colored separately.",
    download: "Create poster", loading: "Loading activities…", drawing: "Creating image…",
    failed: "Could not create poster.", tiles: "Could not load map tiles.",
    geometry: "No drawable route geometry was found.", limit: "The selected routes have too many points.",
    mismatch: "Activities do not connect", gap: "Distance", unknown: "Unknown error",
    notice: "The downloaded image contains private route information.",
    noMap: "The basemap is disabled; only the route and background are shown.",
  };
  const dialog = document.createElement("dialog");
  dialog.className = "poster-dialog";
  dialog.innerHTML = `<style>
    .poster-dialog { width: min(98vw, 1440px); max-width: none; max-height: 94dvh;
      padding: 0; box-sizing: border-box;
      border: 0; border-radius: 12px; overflow: auto; color: var(--primary-text-color, #222);
      background: var(--card-background-color, #fff); box-shadow: 0 12px 40px rgb(0 0 0 / 35%); }
    .poster-dialog::backdrop { background: rgb(0 0 0 / 65%); }
    .poster-dialog .poster-header { display: flex; align-items: center; gap: 12px;
      padding: 12px 16px 12px 24px; border-bottom: 1px solid var(--divider-color, #ddd); }
    .poster-dialog .poster-header h2 { flex: 1; min-width: 0; margin: 0; padding: 0; }
    .poster-dialog .poster-header-close {
      display: grid; place-items: center; flex: none; width: 44px; height: 44px; padding: 0;
      border-color: transparent; border-radius: 9px; background: transparent;
      color: var(--secondary-text-color, GrayText); font-size: 28px; line-height: 1; }
    @media (hover: hover) {
      .poster-dialog .poster-header-close:enabled:hover {
        background: var(--secondary-background-color, #f1f3f2);
        color: var(--primary-text-color, CanvasText); }
    }
    .poster-dialog .poster-header-close:enabled:active {
      background: var(--secondary-background-color, #f1f3f2);
      color: var(--primary-text-color, CanvasText); }
    .poster-dialog .poster-header-close:focus-visible {
      outline: 2px solid var(--primary-color, #087832); outline-offset: 2px; }
    .poster-dialog h3 { font-size: 1em; margin: 12px 0 4px; }
    .poster-dialog .poster-settings > h3,
    .poster-dialog .poster-settings > fieldset > legend { margin-bottom: 8px; }
    .poster-dialog .poster-layout { display: grid; grid-template-columns: minmax(590px, 672px) minmax(0, 1fr); }
    .poster-dialog .poster-fields { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, .9fr);
      gap: 16px; align-content: start; padding: 20px 24px;
      border-right: 1px solid var(--divider-color, #ddd); }
    .poster-dialog .poster-settings, .poster-dialog .poster-inclusions {
      display: grid; gap: 12px; align-content: start; min-width: 0; }
    .poster-dialog .poster-inclusions { border-left: 1px solid var(--divider-color, #ddd);
      padding-left: 16px; gap: 0; }
    .poster-dialog .poster-preview { padding: 20px 24px; background: var(--secondary-background-color, #f1f3f2);
      min-width: 0; text-align: center; }
    .poster-dialog label { display: grid; gap: 4px; }
    .poster-dialog label.check { display: flex; flex-direction: row; justify-content: flex-start;
      align-items: center; min-height: 44px; gap: 12px; cursor: pointer; }
    .poster-dialog .poster-inclusions > label.check { min-height: 36px; }
    .poster-dialog .poster-inclusions > label.poster-icons-switch { margin-top: 12px; }
    .poster-dialog input, .poster-dialog select, .poster-dialog button { font: inherit; }
    .poster-dialog input[type=text], .poster-dialog input[type=number], .poster-dialog select {
      min-height: 44px; box-sizing: border-box; width: 100%; padding: 8px; border-radius: 8px;
      color: var(--primary-text-color, #222); background: var(--card-background-color, #fff);
      border: 1px solid var(--divider-color, #aaa); }
    .poster-dialog .poster-color-control { position: relative; display: flex; align-items: center;
      box-sizing: border-box; width: 100%; min-height: 44px; padding: 0 12px;
      border: 1px solid var(--divider-color, #aaa); border-radius: 8px; overflow: hidden; }
    .poster-dialog .poster-color-control input[type=color] {
      position: absolute; inset: 0; width: 100%; height: 100%; padding: 0; border: 0;
      opacity: 0; cursor: pointer; }
    .poster-dialog .poster-color-control:focus-within {
      outline: 2px solid var(--primary-color, #087832); outline-offset: 2px; }
    .poster-dialog .poster-color-value { pointer-events: none; font-variant-numeric: tabular-nums; }
    .poster-dialog select { appearance: none; padding-right: 32px;
      background-image: linear-gradient(45deg, transparent 50%, var(--secondary-text-color, #555) 50%),
        linear-gradient(135deg, var(--secondary-text-color, #555) 50%, transparent 50%);
      background-repeat: no-repeat; background-size: 4px 4px;
      background-position: right 13px center, right 9px center; }
    .poster-dialog button { min-height: 44px; padding: 8px 16px; }
    .poster-dialog .poster-create {
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      border: 1px solid color-mix(in srgb, var(--primary-color, #087832) 30%, var(--divider-color, #ccc));
      border-radius: 12px; color: var(--primary-text-color, #202820);
      background: color-mix(in srgb, var(--primary-color, #087832) 8%, var(--card-background-color, #fff));
      font-weight: 500; cursor: pointer; }
    .poster-dialog .poster-create svg { flex: none; width: 16px; height: 16px; }
    @media (hover: hover) {
      .poster-dialog .poster-create:enabled:hover {
        background: color-mix(in srgb, var(--primary-color, #087832) 18%, var(--card-background-color, #fff)); }
    }
    .poster-dialog .poster-create:enabled:active {
      background: color-mix(in srgb, var(--primary-color, #087832) 24%, var(--card-background-color, #fff)); }
    .poster-dialog .poster-create:focus-visible {
      outline: 2px solid var(--primary-color, #087832); outline-offset: 2px; }
    .poster-dialog .poster-create:disabled { cursor: not-allowed; opacity: .6; }
    .poster-dialog fieldset { border: 0; padding: 0; margin: 0; }
    .poster-dialog .poster-row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    .poster-dialog .poster-position-fields { display: grid; gap: 12px; }
    .poster-dialog .poster-row[hidden], .poster-dialog .poster-indented[hidden] { display: none; }
    .poster-dialog .poster-indented { margin-inline-start: 16px; }
    .poster-dialog input[type=range] { width: 100%; min-height: 32px;
      accent-color: var(--primary-color, #087832); }
    .poster-dialog .poster-range-value { color: var(--secondary-text-color, #555);
      font-size: .8em; text-align: end; font-variant-numeric: tabular-nums; }
    .poster-dialog .poster-color-row {
      grid-template-columns: minmax(0, 1fr) 44px minmax(0, 1fr); align-items: end; gap: 8px; }
    .poster-dialog .poster-frame-color-row {
      display: grid; grid-column: 1 / -1; grid-template-columns: 44px minmax(0, 1fr);
      align-items: end; gap: 8px; }
    .poster-dialog .poster-color-lock {
      display: grid; place-items: center; width: 44px; height: 44px; padding: 0;
      border: 1px solid var(--divider-color, #aaa); border-radius: 8px;
      background: var(--card-background-color, #fff); color: var(--secondary-text-color, #555);
      cursor: pointer; }
    .poster-dialog .poster-color-lock svg { width: 22px; height: 22px; }
    .poster-dialog .poster-color-lock:focus-visible {
      outline: 2px solid var(--primary-color, #087832); outline-offset: 2px; }
    .poster-dialog .poster-color-lock:hover {
      background: var(--secondary-background-color, #f1f3f2);
      color: var(--primary-text-color, #222); }
    .poster-dialog .poster-color-control.is-disabled:not(.is-locked) { opacity: .55; }
    .poster-dialog .poster-color-control.is-locked,
    .poster-dialog .poster-color-control.is-locked input[type=color] { cursor: not-allowed; }
    .poster-dialog .poster-map-styles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 6px; }
    .poster-dialog .poster-map-styles label { display: grid; justify-items: center; align-content: start; gap: 4px;
      position: relative; text-align: center; font-size: .75em; overflow-wrap: anywhere; cursor: pointer; }
    .poster-dialog .poster-map-styles input { position: absolute; inset: 0; width: 100%; height: 100%;
      margin: 0; opacity: 0; cursor: pointer; z-index: 1; }
    .poster-dialog .poster-map-swatch { display: block; width: min(100%, 72px); aspect-ratio: 1;
      box-sizing: border-box; border: 2px solid var(--divider-color, #ccc); border-radius: 50%; overflow: hidden; }
    .poster-dialog .poster-map-swatch svg { display: block; width: 100%; height: 100%; }
    .poster-dialog .poster-map-styles input:checked + .poster-map-swatch {
      outline: 3px solid var(--primary-color, #087832); outline-offset: 2px; }
    .poster-dialog .poster-map-styles input:focus-visible + .poster-map-swatch {
      outline: 3px solid var(--primary-color, #087832); outline-offset: 4px; }
    .poster-dialog .poster-style-note { font-size: .75em; margin: 8px 0 0; color: var(--secondary-text-color, #555); }
    .poster-dialog .poster-separator {
      width: 100%; margin: 8px 0; border: 0; border-top: 1px solid var(--divider-color, #ddd); }
    .poster-dialog .check input {
      appearance: none; flex: 0 0 42px; width: 42px; height: 24px; margin: 0;
      border: 1px solid var(--divider-color, #777); border-radius: 12px;
      background: var(--disabled-color, #aab5ac); cursor: pointer; }
    .poster-dialog .check input::before {
      content: ""; display: block; width: 18px; height: 18px; margin: 2px;
      border-radius: 50%; background: #fff; }
    .poster-dialog .check input:checked { background: var(--primary-color, #087832); }
    .poster-dialog .poster-icons-switch input:checked { background: #1b8a2a; }
    .poster-dialog .check input:checked::before { transform: translateX(18px); }
    .poster-dialog .check input:focus-visible { outline: 2px solid var(--primary-color, #087832); outline-offset: 3px; }
    .poster-dialog .check input:disabled { opacity: .5; cursor: not-allowed; }
    @media (forced-colors: active) {
      .poster-dialog .check input { appearance: auto; }
      .poster-dialog .check input::before { display: none; }
    }
    .poster-dialog .poster-orientation { display: flex; gap: 8px; }
    .poster-dialog .poster-orientation label { flex: 1; position: relative; aspect-ratio: 1; }
    .poster-dialog .poster-orientation input { position: absolute; opacity: 0; }
    .poster-dialog .poster-orientation span { display: flex; flex-direction: column; align-items: center;
      justify-content: center; gap: 8px; box-sizing: border-box; width: 100%; height: 100%;
      border: 1px solid var(--divider-color, #ccc); border-radius: 8px; cursor: pointer; }
    .poster-dialog .poster-orientation-portrait span::before,
    .poster-dialog .poster-orientation-landscape span::before {
      content: ""; display: block; box-sizing: border-box; border: 1px solid currentColor; border-radius: 2px; }
    .poster-dialog .poster-orientation-portrait span::before { width: 30%; aspect-ratio: 3 / 4; }
    .poster-dialog .poster-orientation-landscape span::before { width: 40%; aspect-ratio: 4 / 3; }
    .poster-dialog .poster-orientation input:checked + span {
      border-color: var(--primary-color, #087832); background: var(--primary-color, #087832);
      color: var(--text-primary-color, #fff); }
    .poster-dialog .poster-orientation input:focus-visible + span { outline: 2px solid var(--primary-color, #087832); outline-offset: 2px; }
    .poster-dialog .poster-preview-image { position: relative; width: min(100%, 960px); margin: 0 auto; }
    .poster-dialog .poster-preview-image > canvas { display: block; width: 100%; max-height: 70dvh;
      height: auto; object-fit: contain; box-shadow: 0 2px 12px rgb(0 0 0 / 20%); }
    .poster-dialog .poster-preview-image > .poster-map-overlay { position: absolute; inset: 0;
      width: 100%; height: 100%; z-index: 1000 !important; pointer-events: none;
      max-height: none; box-shadow: none; }
    .poster-dialog .poster-map-pan-target {
      position: absolute; z-index: 1001; min-height: 0; padding: 0; border: 0;
      border-radius: 0; background: transparent; touch-action: none; cursor: grab;
      user-select: none; }
    .poster-dialog .poster-map-pan-target:active,
    .poster-dialog .poster-map-pan-target.is-dragging { cursor: grabbing; }
    .poster-dialog .poster-map-pan-target:focus-visible {
      outline: 2px solid var(--primary-color, #087832); outline-offset: -3px; }
    .poster-dialog .poster-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px;
      padding: 16px 24px; border-top: 1px solid var(--divider-color, #ddd); }
    .poster-dialog .poster-style-actions { display: flex; flex-wrap: wrap; gap: 8px; }
    .poster-dialog .poster-actions > .poster-create { margin-left: auto; }
    .poster-dialog .poster-style-status { flex-basis: 100%; margin: 0; }
    .poster-dialog .poster-saved-styles { display: flex; gap: 8px; align-items: end; }
    .poster-dialog .poster-saved-styles label { flex: 1; min-width: 0; }
    .poster-dialog .poster-style-modal {
      width: min(90vw, 400px); padding: 20px; box-sizing: border-box;
      border: 0; border-radius: 12px; color: var(--primary-text-color, #222);
      background: var(--card-background-color, #fff); }
    .poster-dialog .poster-style-modal::backdrop { background: rgb(0 0 0 / 65%); }
    .poster-dialog .poster-style-modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
    .poster-dialog .poster-notice, .poster-dialog [role=status] { font-size: .85em; }
    @media (max-width: 1100px) {
      .poster-dialog .poster-layout { grid-template-columns: 1fr; }
      .poster-dialog .poster-fields { border-right: 0; }
      .poster-dialog .poster-style-actions { flex: 1; }
      .poster-dialog .poster-style-actions button { flex: 1; }
    }
    @media (max-width: 600px) {
      .poster-dialog .poster-fields { grid-template-columns: 1fr; }
      .poster-dialog .poster-inclusions { border-left: 0; border-top: 1px solid var(--divider-color, #ddd);
        padding: 16px 0 0; }
    }
    @media (pointer: coarse) {
      .poster-dialog .poster-inclusions > label.check { min-height: 44px; }
    }
  </style>`;
  const heading = document.createElement("h2");
  heading.id = "poster-heading";
  heading.tabIndex = -1;
  heading.textContent = text.title;
  dialog.setAttribute("aria-labelledby", heading.id);
  const header = document.createElement("header");
  header.className = "poster-header";
  const headerClose = document.createElement("button");
  headerClose.type = "button";
  headerClose.className = "poster-header-close";
  headerClose.setAttribute("aria-label", text.close);
  headerClose.textContent = "×";
  header.append(heading, headerClose);
  dialog.append(header);
  const layout = document.createElement("div");
  layout.className = "poster-layout";
  const fieldsLayout = document.createElement("div");
  fieldsLayout.className = "poster-fields";
  const fields = document.createElement("div");
  fields.className = "poster-settings";
  const inclusionFields = document.createElement("div");
  inclusionFields.className = "poster-inclusions";
  fieldsLayout.append(fields, inclusionFields);
  const preview = document.createElement("canvas");
  preview.setAttribute("aria-label", text.preview);
  const previewOverlay = document.createElement("canvas");
  previewOverlay.className = "poster-map-overlay";
  previewOverlay.setAttribute("aria-hidden", "true");
  const mapPanTarget = document.createElement("div");
  mapPanTarget.className = "poster-map-pan-target";
  mapPanTarget.setAttribute("role", "group");
  mapPanTarget.setAttribute("aria-label", text.panMap);
  mapPanTarget.setAttribute("aria-description", text.panMapInstructions);
  mapPanTarget.setAttribute("title", text.panMapInstructions);
  mapPanTarget.tabIndex = 0;
  mapPanTarget.hidden = true;
  const previewImage = document.createElement("div");
  previewImage.className = "poster-preview-image";
  previewImage.append(preview, previewOverlay, mapPanTarget);
  const previewArea = document.createElement("div");
  previewArea.className = "poster-preview";
  previewArea.append(previewImage);
  layout.append(fieldsLayout, previewArea);
  dialog.append(layout);
  const notice = document.createElement("p");
  notice.textContent = osm ? text.notice : `${text.notice} ${text.noMap}`;
  notice.className = "poster-notice";
  previewArea.append(notice);
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  previewArea.append(status);
  const actions = document.createElement("div");
  actions.className = "poster-actions";
  const styleActions = document.createElement("div");
  styleActions.className = "poster-style-actions";
  const styleFile = document.createElement("input");
  styleFile.type = "file";
  styleFile.accept = ".json,application/json";
  styleFile.hidden = true;
  const styleSave = document.createElement("button");
  styleSave.type = "button";
  styleSave.className = "poster-create";
  styleSave.disabled = true;
  const saveIcon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  saveIcon.setAttribute("viewBox", "0 0 24 24");
  saveIcon.setAttribute("fill", "none");
  saveIcon.setAttribute("stroke", "currentColor");
  saveIcon.setAttribute("stroke-width", "2");
  saveIcon.setAttribute("aria-hidden", "true");
  saveIcon.innerHTML = '<path d="M4 3h13l3 3v15H4z M7 3v6h9V3 M7 21v-8h10v8"/>';
  styleSave.append(saveIcon, document.createTextNode(text.saveStyle));
  const styleImport = document.createElement("button");
  styleImport.type = "button";
  styleImport.className = "poster-create";
  styleImport.disabled = true;
  const styleExport = document.createElement("button");
  styleExport.type = "button";
  styleExport.className = "poster-create";
  styleExport.disabled = true;
  /** @param {"import" | "export"} direction */
  const styleIcon = (direction) => {
    const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("fill", "none");
    icon.setAttribute("stroke", "currentColor");
    icon.setAttribute("stroke-width", "2");
    icon.setAttribute("stroke-linecap", "round");
    icon.setAttribute("stroke-linejoin", "round");
    icon.setAttribute("aria-hidden", "true");
    icon.innerHTML = direction === "import"
      ? '<path d="M12 3v12m-4-4 4 4 4-4M4 17v3h16v-3"/>'
      : '<path d="M12 15V3m-4 4 4-4 4 4M4 17v3h16v-3"/>';
    return icon;
  };
  styleImport.append(styleIcon("import"), document.createTextNode(text.importStyle));
  styleExport.append(styleIcon("export"), document.createTextNode(text.exportStyle));
  styleActions.append(styleSave, styleImport, styleExport, styleFile);
  const download = document.createElement("button");
  download.type = "button";
  download.className = "poster-create";
  download.append(createPosterIcon(), document.createTextNode(text.download));
  download.disabled = true;
  const styleStatus = document.createElement("p");
  styleStatus.className = "poster-style-status";
  styleStatus.setAttribute("role", "status");
  styleStatus.setAttribute("aria-live", "polite");
  styleStatus.hidden = true;
  actions.append(styleActions, download, styleStatus);
  dialog.append(actions);

  /** @param {string} name @param {HTMLElement} input @param {HTMLElement} [target] */
  const field = (name, input, target = fields) => {
    const label = document.createElement("label");
    const caption = document.createElement("span");
    caption.textContent = name;
    label.append(caption, input);
    target.append(label);
  };
  /**
   * @param {string} name @param {number} minimum @param {number} maximum
   * @param {number} step @param {number} value @param {string} unit
   * @param {HTMLElement} [target]
   */
  const rangeField = (name, minimum, maximum, step, value, unit, target = fields) => {
    const input = document.createElement("input");
    input.type = "range";
    input.min = String(minimum);
    input.max = String(maximum);
    input.step = String(step);
    input.value = String(value);
    const label = document.createElement("label");
    const caption = document.createElement("span");
    caption.textContent = name;
    const output = document.createElement("output");
    output.className = "poster-range-value";
    output.setAttribute("aria-hidden", "true");
    const updateValue = () => {
      output.textContent = `${input.value} ${unit}`;
    };
    input.addEventListener("input", updateValue);
    updateValue();
    label.append(caption, input, output);
    target.append(label);
    return input;
  };
  /** @param {string} name @param {string[][]} choices @param {HTMLElement} [target] */
  const select = (name, choices, target = fields) => {
    const input = document.createElement("select");
    for (const [value, caption] of choices) input.add(new Option(caption, value));
    field(name, input, target);
    return input;
  };
  /** @param {string} name @param {boolean} checked @param {HTMLElement} target */
  const check = (name, checked, target) => {
    const label = document.createElement("label");
    label.className = "check";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.setAttribute("role", "switch");
    input.checked = checked;
    const caption = document.createElement("span");
    caption.textContent = name;
    label.append(input, caption);
    target.append(label);
    return input;
  };
  /** @param {string} value */
  const section = (value, target = fields) => {
    const heading = document.createElement("h3");
    heading.textContent = value;
    target.append(heading);
  };
  section(text.format);
  const savedStyleRow = document.createElement("div");
  savedStyleRow.className = "poster-saved-styles";
  fields.append(savedStyleRow);
  const savedStyle = select(text.savedStyles, [["", text.defaultStyle]], savedStyleRow);
  savedStyle.disabled = true;
  const deleteStyle = document.createElement("button");
  deleteStyle.type = "button";
  deleteStyle.className = "poster-create";
  deleteStyle.textContent = text.deleteStyle;
  deleteStyle.disabled = true;
  savedStyleRow.append(deleteStyle);
  const styleModal = document.createElement("dialog");
  styleModal.className = "poster-style-modal";
  styleModal.setAttribute("aria-label", text.saveStyle);
  const styleForm = document.createElement("form");
  styleForm.noValidate = true;
  const styleName = document.createElement("input");
  styleName.type = "text";
  styleName.maxLength = 80;
  styleName.required = true;
  const styleNameLabel = document.createElement("label");
  styleNameLabel.append(document.createTextNode(text.styleName), styleName);
  const styleMessage = document.createElement("p");
  styleMessage.setAttribute("role", "status");
  const styleModalActions = document.createElement("div");
  styleModalActions.className = "poster-style-modal-actions";
  const styleCancel = document.createElement("button");
  styleCancel.type = "button";
  styleCancel.textContent = text.cancel;
  const styleConfirm = document.createElement("button");
  styleConfirm.type = "submit";
  styleConfirm.className = "poster-create";
  styleModalActions.append(styleCancel, styleConfirm);
  styleForm.append(styleNameLabel, styleMessage, styleModalActions);
  styleModal.append(styleForm);
  dialog.append(styleModal);
  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.maxLength = 100;
  nameInput.value = selected[0]?.name ?? "";
  field(text.name, nameInput);
  const mapStyles = document.createElement("fieldset");
  const mapStylesLegend = document.createElement("legend");
  mapStylesLegend.textContent = text.style;
  const mapStyleChoices = document.createElement("div");
  mapStyleChoices.className = "poster-map-styles";
  const mapStyleInputs = POSTER_MAP_STYLES.map((mapStyle) => {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "poster-map-style";
    input.value = mapStyle.id;
    input.checked = mapStyle.id === "normal";
    const swatch = document.createElement("span");
    swatch.className = "poster-map-swatch";
    swatch.setAttribute("aria-hidden", "true");
    swatch.innerHTML = `<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
      <rect width="64" height="64" fill="#f3f5ef"/>
      <path d="M0 10L20 0h18L30 20 9 27 0 22zM33 36L64 25v39H40z" fill="#d8e9d2"/>
      <path d="M47 0C37 13 42 21 51 31S51 51 36 64h12C61 52 62 39 55 29S49 13 58 0z" fill="#aad3df"/>
      <g fill="none" stroke="#fff" stroke-width="2.5">
        <path d="M-4 42C12 33 21 30 39 35S58 44 68 39"/>
        <path d="M11 -4C18 12 23 25 25 38S23 55 18 68"/>
        <path d="M-3 15C18 19 34 9 67 18"/>
      </g>
      <g fill="none" stroke="#c9b9a2" stroke-width=".8">
        <path d="M-4 42C12 33 21 30 39 35S58 44 68 39"/>
        <path d="M11 -4C18 12 23 25 25 38S23 55 18 68"/>
        <path d="M-3 15C18 19 34 9 67 18"/>
      </g>
    </svg>`;
    const sample = swatch.querySelector("svg");
    if (sample) sample.style.filter = mapStyle.filter;
    const caption = document.createElement("span");
    caption.textContent = fi ? mapStyle.fi : mapStyle.en;
    label.append(input, swatch, caption);
    mapStyleChoices.append(label);
    return {mapStyle, input};
  });
  const styleNote = document.createElement("p");
  styleNote.className = "poster-style-note";
  styleNote.textContent = text.styleSamples;
  mapStyles.append(mapStylesLegend, mapStyleChoices, styleNote);
  fields.append(mapStyles);
  /** @type {HTMLSelectElement | null} */
  let attributionOrientation = null;
  if (osm) {
    attributionOrientation = select(text.attributionOrientation, [
      ["vertical", text.verticalAttribution],
      ["horizontal", text.horizontalAttribution],
    ]);
    attributionOrientation.value = "vertical";
  }
  const orientation = document.createElement("fieldset");
  const orientationLegend = document.createElement("legend");
  orientationLegend.textContent = text.orientation;
  const orientationChoices = document.createElement("div");
  orientationChoices.className = "poster-orientation";
  for (const [value, caption] of [["portrait", text.portrait], ["landscape", text.landscape]]) {
    const label = document.createElement("label");
    label.className = `poster-orientation-${value}`;
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "poster-orientation";
    input.value = value;
    input.checked = value === "portrait";
    const span = document.createElement("span");
    span.textContent = caption;
    label.append(input, span);
    orientationChoices.append(label);
  }
  orientation.append(orientationLegend, orientationChoices);
  fields.append(orientation);
  const dimensions = document.createElement("div");
  dimensions.className = "poster-row";
  fields.append(dimensions);
  const ratio = select(text.ratio, [["1", "1:1"], ["1.3333333333333333", "4:3"], ["1.5", "3:2"],
    ["1.7777777777777777", "16:9"], ["2", "2:1"]], dimensions);
  ratio.value = "1.5";
  const resolution = select(text.resolution, [
    ["1000", "1k (1000 px)"], ["2000", "2k (2000 px)"], ["4000", "4k (4000 px)"],
    ["8000", "8k (8000 px)"],
  ], dimensions);
  resolution.value = "2000";
  const posterMargin = rangeField(
    text.margin, 10, 200, 10, 50, "px / 1000 px",
  );
  const colors = document.createElement("div");
  colors.className = "poster-row poster-color-row";
  fields.append(colors);
  /** @param {string} name */
  const colorPicker = (name, target = colors) => {
    const control = document.createElement("span");
    control.className = "poster-color-control";
    const input = document.createElement("input");
    input.type = "color";
    input.value = "#314c56";
    input.setAttribute("aria-label", name);
    const value = document.createElement("span");
    value.className = "poster-color-value";
    const updateSwatch = () => {
      const hex = input.value.slice(1);
      const red = Number.parseInt(hex.slice(0, 2), 16);
      const green = Number.parseInt(hex.slice(2, 4), 16);
      const blue = Number.parseInt(hex.slice(4, 6), 16);
      const brightness = (red * 299 + green * 587 + blue * 114) / 1000;
      control.style.backgroundColor = input.value;
      value.style.color = brightness > 150 ? "#202020" : "#ffffff";
      value.textContent = input.value.toUpperCase();
    };
    input.addEventListener("input", updateSwatch);
    updateSwatch();
    control.append(input, value);
    field(name, control, target);
    return input;
  };
  const fontColor = colorPicker(text.fontColor);
  const routeColor = colorPicker(text.routeColor);
  const colorLock = document.createElement("button");
  colorLock.type = "button";
  colorLock.className = "poster-color-lock";
  colorLock.setAttribute("aria-pressed", "true");
  colorLock.setAttribute("aria-label", text.unlockColors);
  const routeColorLabel = routeColor.closest("label");
  if (routeColorLabel) colors.insertBefore(colorLock, routeColorLabel);
  const routeStyle = select(text.routeStyle, [["solid", text.solid], ["speed", text.gradient]]);
  let colorsLocked = true;
  /** @param {HTMLButtonElement} button @param {boolean} locked @param {string} label */
  const renderColorLock = (button, locked, label) => {
    button.setAttribute("aria-label", label);
    button.setAttribute("title", label);
    button.setAttribute("aria-pressed", String(locked));
    button.innerHTML = locked
      ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <rect x="4" y="10" width="16" height="11" rx="2"/>
          <path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>`
      : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <rect x="4" y="10" width="16" height="11" rx="2"/>
          <path d="M8 10V7a4 4 0 0 1 7.8-1"/></svg>`;
  };
  const updateColorLock = () => {
    renderColorLock(colorLock, colorsLocked, colorsLocked ? text.unlockColors : text.lockColors);
    routeColor.disabled = colorsLocked || routeStyle.value === "speed";
    routeColor.parentElement?.classList.toggle("is-disabled", routeColor.disabled && !colorsLocked);
    routeColor.parentElement?.classList.toggle("is-locked", colorsLocked);
  };
  const syncRouteColor = () => {
    routeColor.value = fontColor.value;
    routeColor.dispatchEvent(new Event("input", {bubbles: true}));
  };
  fontColor.addEventListener("input", () => {
    if (colorsLocked) syncRouteColor();
  });
  colorLock.addEventListener("click", () => {
    colorsLocked = !colorsLocked;
    if (colorsLocked) syncRouteColor();
    else updateColorLock();
  });
  updateColorLock();
  const routeWidth = rangeField(text.routeWidth, 1, 10, 1, 3, "px / 1000 px");
  const addFrame = check(text.addFrame, false, fields);
  const frameSettings = document.createElement("div");
  frameSettings.className = "poster-row";
  fields.append(frameSettings);
  const frameColorGroup = document.createElement("div");
  frameColorGroup.className = "poster-frame-color-row";
  frameSettings.append(frameColorGroup);
  const frameColorLock = document.createElement("button");
  frameColorLock.type = "button";
  frameColorLock.className = "poster-color-lock";
  frameColorGroup.append(frameColorLock);
  const frameColor = colorPicker(text.frameColor, frameColorGroup);
  const frameWidth = rangeField(
    text.frameWidth, 10, 80, 10, 30, "px / 1000 px", frameSettings,
  );
  const frameLighten = rangeField(
    text.frameLighten, 10, 50, 5, 10, "%", frameSettings,
  );
  const frameShadow = check(text.frameShadow, false, frameSettings);
  let frameColorLocked = true;
  const updateFrameControls = () => {
    frameSettings.hidden = !addFrame.checked;
    renderColorLock(frameColorLock, frameColorLocked,
      frameColorLocked ? text.unlockFrameColor : text.lockFrameColor);
    frameColorLock.disabled = !addFrame.checked;
    frameColor.disabled = !addFrame.checked || frameColorLocked;
    frameWidth.disabled = !addFrame.checked;
    frameShadow.disabled = !addFrame.checked;
    frameLighten.disabled = !addFrame.checked || !frameShadow.checked;
    frameColor.parentElement?.classList.toggle("is-disabled", frameColor.disabled && !frameColorLocked);
    frameColor.parentElement?.classList.toggle("is-locked", frameColorLocked);
  };
  const syncFrameColor = () => {
    frameColor.value = fontColor.value;
    frameColor.dispatchEvent(new Event("input", {bubbles: true}));
  };
  fontColor.addEventListener("input", () => {
    if (frameColorLocked) syncFrameColor();
  });
  frameColorLock.addEventListener("click", () => {
    frameColorLocked = !frameColorLocked;
    if (frameColorLocked) syncFrameColor();
    updateFrameControls();
  });
  addFrame.addEventListener("change", updateFrameControls);
  frameShadow.addEventListener("change", updateFrameControls);
  updateFrameControls();
  section(text.include, inclusionFields);
  const period = check(text.date, true, inclusionFields);
  const gear = check(text.gear, false, inclusionFields);
  const detailsSeparator = document.createElement("hr");
  detailsSeparator.className = "poster-separator";
  inclusionFields.append(detailsSeparator);
  const distance = check(text.distance, false, inclusionFields);
  const duration = check(text.duration, false, inclusionFields);
  const gain = check(text.gain, false, inclusionFields);
  const speed = check(text.speed, false, inclusionFields);
  const topSpeed = check(text.topSpeed, false, inclusionFields);
  const showIcons = check(text.addIcon, false, inclusionFields);
  showIcons.disabled = true;
  showIcons.parentElement?.classList.add("poster-icons-switch");
  /** @type {HTMLInputElement | null} */
  let routeDirection = null;
  /** @type {Map<string, number>} */
  const routeDirectionPositions = new Map();
  /** @type {HTMLInputElement | null} */
  let routeDirectionOffset = null;
  /** @type {HTMLSelectElement | null} */
  let routeDirectionSide = null;
  /** @type {HTMLLabelElement | null} */
  let routeDirectionOffsetField = null;
  /** @type {HTMLLabelElement | null} */
  let routeDirectionSideField = null;
  /** @type {HTMLInputElement | null} */
  let pauses = null;
  /** @type {HTMLInputElement | null} */
  let pauseDuration = null;
  /** @type {HTMLLabelElement | null} */
  let pauseDurationField = null;
  root.append(dialog);
  dialog.showModal();
  heading.focus({preventScroll: true});
  dialog.scrollTop = 0;

  const controller = new AbortController();
  let drawController = new AbortController();
  /** @type {PosterActivity[]} */
  let activities = [];
  let drawVersion = 0;
  let timer = 0;
  let exporting = false;
  let importing = false;
  let ready = false;
  let mapPan = {x: 0, y: 0};
  /** @type {{left: number, top: number, width: number, height: number} | null} */
  let previewMapBounds = null;
  /** @type {{pointerId: number, clientX: number, clientY: number, panX: number, panY: number} | null} */
  let activePan = null;
  const cleanup = () => {
    controller.abort();
    drawController.abort();
    window.clearTimeout(timer);
    preview.width = preview.height = 0;
    previewOverlay.width = previewOverlay.height = 0;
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
  headerClose.addEventListener("click", cancel);
  sessionSignal.addEventListener("abort", cancel, {once: true});
  if (sessionSignal.aborted) {
    cancel();
    return;
  }
  /** @param {number} size @returns {PosterOptions} */
  const options = (size) => {
    const selectedStyle = mapStyleInputs.find(({input}) => input.checked);
    if (!selectedStyle) throw new Error("map_style_missing");
    const [width, height] = posterDimensions(size, Number(ratio.value),
      /** @type {HTMLInputElement} */ (orientation.querySelector("input:checked")).value === "landscape"
        ? "landscape" : "portrait");
    return {
      title: nameInput.value, period: period.checked, distance: distance.checked, duration: duration.checked,
      gain: gain.checked, speed: speed.checked, topSpeed: topSpeed.checked,
      showIcons: showIcons.checked,
      fontColor: fontColor.value, routeColor: routeColor.value,
      routeWidth: Number(routeWidth.value), routeStyle: routeStyle.value,
      showFrame: addFrame.checked, frameColor: frameColor.value,
      frameWidth: Number(frameWidth.value), frameShadow: frameShadow.checked,
      frameLighten: Number(frameLighten.value),
      posterMargin: Number(posterMargin.value),
      attributionOrientation: attributionOrientation?.value === "horizontal" ? "horizontal" : "vertical",
      mapPan: {...mapPan},
      routeDirection: routeDirection?.checked ?? false,
      routeDirectionPositions: new Map(routeDirectionPositions),
      routeDirectionOffset: Number(routeDirectionOffset?.value ?? "15"),
      routeDirectionSide: routeDirectionSide?.value === "left" ? "left" : "right",
      equipment: gear.checked ? combinedStatistics(activities).equipment : [],
      mapStyle: selectedStyle.mapStyle, osm,
      showPauses: pauses?.checked ?? false,
      minimumPauseHours: Number(pauseDuration?.value ?? "6"),
      width, height, language,
    };
  };
  /** @param {unknown} error */
  const showError = (error) => {
    const code = error instanceof Error ? error.message : "";
    status.textContent = code === "tile_failed" ? text.tiles : code === "no_geometry" ? text.geometry
      : code === "too_many_points" ? text.limit : `${text.failed} ${text.unknown}`;
  };
  const updatePreview = async () => {
    if (!ready || controller.signal.aborted) return;
    if (addFrame.checked && (!frameWidth.validity.valid || !frameWidth.value)) {
      status.textContent = text.invalidFrameWidth;
      download.disabled = true;
      return;
    }
    if (pauses?.checked && pauseDuration &&
        (!pauseDuration.validity.valid || !pauseDuration.value)) {
      status.textContent = text.invalidPauseDuration;
      download.disabled = true;
      return;
    }
    drawController.abort();
    drawController = new AbortController();
    const current = ++drawVersion;
    status.textContent = text.drawing;
    download.disabled = true;
    try {
      const frameOptions = options(700);
      const hasFrame = frameOptions.showFrame;
      frameOptions.showFrame = false;
      frameOptions.showAttribution = false;
      const image = await drawPoster(activities, frameOptions, drawController.signal);
      if (current !== drawVersion || controller.signal.aborted) return;
      preview.width = image.width;
      preview.height = image.height;
      previewOverlay.width = image.width;
      previewOverlay.height = image.height;
      previewOverlay.hidden = !hasFrame && !frameOptions.osm;
      const context = preview.getContext("2d");
      const overlayContext = previewOverlay.getContext("2d");
      if (!context || !overlayContext) throw new Error("canvas_failed");
      context.drawImage(image, 0, 0);
      overlayContext.clearRect(0, 0, previewOverlay.width, previewOverlay.height);
      const {margin, mapWidth, mapHeight} = posterMapLayout(
        image.width, image.height, frameOptions.posterMargin,
      );
      previewMapBounds = {left: margin, top: margin, width: mapWidth, height: mapHeight};
      mapPanTarget.style.left = `${margin / image.width * 100}%`;
      mapPanTarget.style.top = `${margin / image.height * 100}%`;
      mapPanTarget.style.width = `${mapWidth / image.width * 100}%`;
      mapPanTarget.style.height = `${mapHeight / image.height * 100}%`;
      mapPanTarget.hidden = false;
      drawMapAttribution(
        overlayContext, {...frameOptions, showFrame: hasFrame, showAttribution: true},
        margin, mapWidth, mapHeight, image.width,
      );
      if (hasFrame) {
        drawMapFrame(
          overlayContext, frameOptions, margin, mapWidth, mapHeight, image.width,
        );
      }
      image.width = image.height = 0;
      status.textContent = "";
      download.disabled = false;
    } catch (error) {
      if (current === drawVersion && !drawController.signal.aborted) showError(error);
    }
  };
  const schedulePreviewUpdate = () => {
    if (exporting) return;
    window.clearTimeout(timer);
    drawController.abort();
    drawVersion++;
    download.disabled = true;
    timer = window.setTimeout(() => void updatePreview(), 150);
  };
  /** @type {Map<string, string | number | boolean>} */
  const unavailableStyleValues = new Map();
  /**
   * @typedef {{key: string, input: HTMLInputElement | HTMLSelectElement | null,
   * fallback: string | number | boolean, choices?: string[], color?: boolean,
   * min?: number, max?: number, step?: number}} PosterStyleField
   */
  /** @returns {PosterStyleField[]} */
  const styleFields = () => [
    {key: "attributionOrientation", input: attributionOrientation, fallback: "vertical",
      choices: ["vertical", "horizontal"]},
    {key: "aspectRatio", input: ratio, fallback: "1.5",
      choices: Array.from(ratio.options, (option) => option.value)},
    {key: "resolution", input: resolution, fallback: "2000",
      choices: Array.from(resolution.options, (option) => option.value)},
    {key: "margin", input: posterMargin, fallback: 50, min: 10, max: 200, step: 10},
    {key: "fontColor", input: fontColor, fallback: "#314c56", color: true},
    {key: "routeColor", input: routeColor, fallback: "#314c56", color: true},
    {key: "routeStyle", input: routeStyle, fallback: "solid", choices: ["solid", "speed"]},
    {key: "routeWidth", input: routeWidth, fallback: 3, min: 1, max: 10, step: 1},
    {key: "showFrame", input: addFrame, fallback: false},
    {key: "frameColor", input: frameColor, fallback: "#314c56", color: true},
    {key: "frameWidth", input: frameWidth, fallback: 30, min: 10, max: 80, step: 10},
    {key: "frameShadow", input: frameShadow, fallback: false},
    {key: "frameLighten", input: frameLighten, fallback: 10, min: 10, max: 50, step: 5},
    {key: "dates", input: period, fallback: true},
    {key: "equipment", input: gear, fallback: false},
    {key: "distance", input: distance, fallback: false},
    {key: "duration", input: duration, fallback: false},
    {key: "elevationGain", input: gain, fallback: false},
    {key: "averageSpeed", input: speed, fallback: false},
    {key: "topSpeed", input: topSpeed, fallback: false},
    {key: "showIcons", input: showIcons, fallback: false},
    {key: "direction", input: routeDirection, fallback: false},
    {key: "directionOffset", input: routeDirectionOffset, fallback: 15, min: 0, max: 50, step: 5},
    {key: "directionSide", input: routeDirectionSide, fallback: "right", choices: ["right", "left"]},
    {key: "showPauses", input: pauses, fallback: false},
    {key: "pauseDuration", input: pauseDuration, fallback: 6, min: 0.25, step: 0.25},
  ];
  /** @param {PosterStyleField} field @param {unknown} value */
  const validStyleValue = (field, value) => {
    if (typeof field.fallback === "boolean") return typeof value === "boolean";
    if (typeof field.fallback === "number") {
      if (typeof value !== "number" || !Number.isFinite(value) ||
          value < (field.min ?? -Infinity) || value > (field.max ?? Infinity)) return false;
      const steps = (value - (field.min ?? 0)) / (field.step ?? 1);
      return Math.abs(steps - Math.round(steps)) < 1e-8;
    }
    if (typeof value !== "string") return false;
    if (field.color) return /^#[0-9a-f]{6}$/i.test(value);
    return field.choices?.includes(value) ?? false;
  };
  const readStyle = () => {
    /** @type {Record<string, string | number | boolean>} */
    const values = {
      mapStyle: mapStyleInputs.find(({input}) => input.checked)?.mapStyle.id ?? "normal",
      orientation: /** @type {HTMLInputElement} */ (orientation.querySelector("input:checked")).value,
      colorsLocked,
      frameColorLocked,
    };
    for (const field of styleFields()) {
      let value = unavailableStyleValues.get(field.key) ?? field.fallback;
      if (field.input instanceof HTMLInputElement && field.input.type === "checkbox") {
        value = field.input.checked;
      } else if (field.input) {
        value = typeof field.fallback === "number"
          ? Number(field.input.value) : field.input.value;
        if (typeof field.fallback === "number" && !field.input.value) {
          throw new Error("invalid_style_value");
        }
      }
      if (!validStyleValue(field, value)) throw new Error("invalid_style_value");
      values[field.key] = value;
    }
    return values;
  };
  /** @param {Record<string, unknown>} values */
  const applyStyle = (values) => {
    const styleId = typeof values.mapStyle === "string" &&
      mapStyleInputs.some(({mapStyle}) => mapStyle.id === values.mapStyle)
      ? values.mapStyle : "normal";
    for (const {mapStyle, input} of mapStyleInputs) input.checked = mapStyle.id === styleId;
    const orientationValue = values.orientation === "landscape" ? "landscape" : "portrait";
    const orientationInput = orientationChoices.querySelector(`input[value="${orientationValue}"]`);
    if (orientationInput instanceof HTMLInputElement) orientationInput.checked = true;
    colorsLocked = typeof values.colorsLocked === "boolean" ? values.colorsLocked : true;
    frameColorLocked = typeof values.frameColorLocked === "boolean" ? values.frameColorLocked : true;
    for (const field of styleFields()) {
      const candidate = values[field.key];
      const value = validStyleValue(field, candidate)
        ? /** @type {string | number | boolean} */ (candidate) : field.fallback;
      if (!field.input) {
        unavailableStyleValues.set(field.key, value);
      } else if (field.input instanceof HTMLInputElement && field.input.type === "checkbox") {
        field.input.checked = /** @type {boolean} */ (value);
      } else {
        field.input.value = String(value);
      }
    }
    for (const field of styleFields()) {
      field.input?.dispatchEvent(new Event("input"));
    }
    addFrame.dispatchEvent(new Event("change"));
    pauses?.dispatchEvent(new Event("change"));
    routeDirection?.dispatchEvent(new Event("change"));
    updateColorLock();
    showIcons.disabled = !distance.checked && !duration.checked && !gain.checked && !speed.checked && !topSpeed.checked;
  };
  /** @type {{name: string, settings: Record<string, unknown>}[]} */
  let savedStyles = [];
  let styleMode = "save";
  let overwriteStyle = false;
  const refreshStyles = async (selectedName = "") => {
    savedStyles = await styleRequest({action: "list"}, controller.signal);
    if (controller.signal.aborted) return;
    savedStyle.replaceChildren(new Option(text.defaultStyle, ""));
    for (const style of savedStyles) savedStyle.add(new Option(style.name, style.name));
    savedStyle.value = savedStyles.some((style) => style.name === selectedName) ? selectedName : "";
    savedStyle.disabled = false;
    deleteStyle.disabled = !savedStyle.value;
    styleSave.disabled = exporting || importing;
  };
  savedStyle.addEventListener("change", () => {
    const style = savedStyles.find((item) => item.name === savedStyle.value);
    applyStyle(style?.settings ?? {});
    deleteStyle.disabled = !style;
    schedulePreviewUpdate();
  });
  styleSave.addEventListener("click", () => {
    styleMode = "save";
    styleModal.setAttribute("aria-label", text.saveStyle);
    overwriteStyle = false;
    styleName.value = savedStyle.value;
    styleNameLabel.hidden = false;
    styleMessage.textContent = "";
    styleConfirm.textContent = text.saveStyle;
    styleModal.showModal();
    styleName.focus();
  });
  deleteStyle.addEventListener("click", () => {
    styleMode = "delete";
    styleModal.setAttribute("aria-label", text.deleteStyle);
    styleNameLabel.hidden = true;
    styleMessage.textContent = text.confirmDelete;
    styleConfirm.textContent = text.confirm;
    styleModal.showModal();
    styleConfirm.focus();
  });
  styleCancel.addEventListener("click", () => styleModal.close());
  styleName.addEventListener("input", () => {
    overwriteStyle = false;
    styleMessage.textContent = "";
    styleConfirm.textContent = text.saveStyle;
  });
  styleForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = styleMode === "delete" ? savedStyle.value : styleName.value.trim();
    if (!name) {
      styleMessage.textContent = text.styleNameRequired;
      styleName.focus();
      return;
    }
    styleConfirm.disabled = true;
    styleCancel.disabled = true;
    styleName.disabled = true;
    try {
      if (styleMode === "delete") {
        await styleRequest({action: "delete", name}, controller.signal);
        await refreshStyles();
        styleStatus.textContent = text.styleDeleted;
      } else {
        await styleRequest({action: "save", name, settings: readStyle(), overwrite: overwriteStyle}, controller.signal);
        await refreshStyles(name);
        styleStatus.textContent = text.styleSaved;
      }
      if (!controller.signal.aborted) {
        styleStatus.hidden = false;
        styleModal.close();
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof Error && error.message === "style_exists") {
        overwriteStyle = true;
        styleMessage.textContent = text.confirmOverwrite;
        styleConfirm.textContent = text.confirm;
      } else {
        styleMessage.textContent = error instanceof Error && error.message === "style_limit"
          ? text.styleLimit : text.styleFailed;
      }
    } finally {
      styleConfirm.disabled = false;
      styleCancel.disabled = false;
      styleName.disabled = false;
    }
  });
  styleImport.addEventListener("click", () => styleFile.click());
  styleFile.addEventListener("change", async () => {
    const file = styleFile.files?.[0];
    if (!file) return;
    importing = true;
    styleImport.disabled = true;
    styleExport.disabled = true;
    styleSave.disabled = true;
    fieldsLayout.inert = true;
    download.disabled = true;
    window.clearTimeout(timer);
    drawController.abort();
    drawVersion++;
    styleStatus.hidden = true;
    try {
      if (file.size > 64 * 1024) throw new Error("style_too_large");
      const data = JSON.parse(await file.text());
      if (controller.signal.aborted) return;
      if (!data || typeof data !== "object" || Array.isArray(data) ||
          data.format !== "trackatlas-poster-style" || data.version !== 1 ||
          !data.settings || typeof data.settings !== "object" || Array.isArray(data.settings)) {
        throw new Error("invalid_style_file");
      }
      applyStyle(data.settings);
      styleStatus.textContent = text.styleImported;
    } catch {
      if (!controller.signal.aborted) styleStatus.textContent = text.styleImportFailed;
    } finally {
      importing = false;
      styleFile.value = "";
      if (!controller.signal.aborted) {
        styleStatus.hidden = false;
        fieldsLayout.inert = false;
        styleImport.disabled = false;
        styleExport.disabled = false;
        styleSave.disabled = savedStyle.disabled;
        schedulePreviewUpdate();
      }
    }
  });
  styleExport.addEventListener("click", () => {
    try {
      const data = {format: "trackatlas-poster-style", version: 1, settings: readStyle()};
      const blob = new Blob([JSON.stringify(data, null, 2)], {type: "application/json"});
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "trackatlas-poster-style.json";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      styleStatus.hidden = true;
    } catch {
      styleStatus.textContent = text.styleExportFailed;
      styleStatus.hidden = false;
    }
  });
  mapPanTarget.addEventListener("pointerdown", (event) => {
    if (!previewMapBounds || exporting) return;
    activePan = {
      pointerId: event.pointerId, clientX: event.clientX, clientY: event.clientY,
      panX: mapPan.x, panY: mapPan.y,
    };
    mapPanTarget.setPointerCapture(event.pointerId);
    mapPanTarget.classList.add("is-dragging");
    event.preventDefault();
  });
  mapPanTarget.addEventListener("pointermove", (event) => {
    if (activePan?.pointerId !== event.pointerId || !previewMapBounds) return;
    const bounds = preview.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    const imageDeltaX = (event.clientX - activePan.clientX) * preview.width / bounds.width;
    const imageDeltaY = (event.clientY - activePan.clientY) * preview.height / bounds.height;
    mapPan.x = activePan.panX + imageDeltaX / previewMapBounds.width;
    mapPan.y = activePan.panY + imageDeltaY / previewMapBounds.height;
    schedulePreviewUpdate();
    event.preventDefault();
  });
  /** @param {PointerEvent} event */
  const stopMapPan = (event) => {
    if (activePan?.pointerId !== event.pointerId) return;
    activePan = null;
    mapPanTarget.classList.remove("is-dragging");
  };
  mapPanTarget.addEventListener("pointerup", stopMapPan);
  mapPanTarget.addEventListener("pointercancel", stopMapPan);
  mapPanTarget.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (mapPan.x || mapPan.y) {
        mapPan = {x: 0, y: 0};
        schedulePreviewUpdate();
      }
      event.preventDefault();
      return;
    }
    const step = event.shiftKey ? 0.05 : 0.01;
    if (event.key === "ArrowLeft") mapPan.x -= step;
    else if (event.key === "ArrowRight") mapPan.x += step;
    else if (event.key === "ArrowUp") mapPan.y -= step;
    else if (event.key === "ArrowDown") mapPan.y += step;
    else return;
    schedulePreviewUpdate();
    event.preventDefault();
  });
  fieldsLayout.addEventListener("input", () => {
    if (exporting) return;
    updateColorLock();
    showIcons.disabled = !distance.checked && !duration.checked && !gain.checked && !speed.checked && !topSpeed.checked;
    schedulePreviewUpdate();
  });
  download.addEventListener("click", async () => {
    window.clearTimeout(timer);
    exporting = true;
    fieldsLayout.inert = true;
    styleImport.disabled = true;
    styleExport.disabled = true;
    styleSave.disabled = true;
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
      fieldsLayout.inert = false;
      if (!controller.signal.aborted) {
        styleImport.disabled = false;
        styleExport.disabled = false;
        styleSave.disabled = savedStyle.disabled;
      }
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
      const multipleActivities = activities.length > 1;
      if (!multipleActivities) {
        routeDirection = check(text.direction, false, inclusionFields);
      }
      if (pauseStops(activities, 0.25).length) {
        const pauseSeparator = document.createElement("hr");
        pauseSeparator.className = "poster-separator";
        inclusionFields.append(pauseSeparator);
        pauses = check(text.pauses, false, inclusionFields);
        pauseDuration = document.createElement("input");
        pauseDuration.type = "number";
        pauseDuration.min = "0.25";
        pauseDuration.step = "0.25";
        pauseDuration.value = "6.0";
        field(text.pauseDuration, pauseDuration, inclusionFields);
        const durationLabel = inclusionFields.lastElementChild;
        if (durationLabel instanceof HTMLLabelElement) pauseDurationField = durationLabel;
        if (pauseDurationField) {
          pauseDurationField.classList.add("poster-indented");
          pauseDurationField.hidden = true;
        }
        pauses.addEventListener("change", () => {
          if (pauseDurationField) pauseDurationField.hidden = !pauses?.checked;
        });
      }
      if (multipleActivities) {
        routeDirection = check(text.direction, false, inclusionFields);
        routeDirection.parentElement?.classList.add("poster-indented");
      }
      if (routeDirection) {
        const positionFields = document.createElement("div");
        positionFields.classList.add("poster-indented", "poster-position-fields");
        positionFields.hidden = true;
        inclusionFields.append(positionFields);
        const updatePositionFields = () => {
          if (pauses?.checked && pauseDuration &&
              (!pauseDuration.validity.valid || !pauseDuration.value)) return;
          const arrows = routeDirectionArrows(
            activities, Number(pauseDuration?.value ?? "6"), pauses?.checked ?? false,
          );
          const sectionKeys = arrows.map((arrow) => arrow.sectionKey);
          const existingKeys = Array.from(positionFields.querySelectorAll("input"),
            (input) => input.dataset.sectionKey);
          if (sectionKeys.length === existingKeys.length &&
              sectionKeys.every((key, index) => key === existingKeys[index])) return;
          positionFields.replaceChildren();
          arrows.forEach((arrow, index) => {
            const position = routeDirectionPositions.get(arrow.sectionKey) ?? 0.33;
            const input = rangeField(
              text.directionPosition(index + 1), 5, 95, 1, Math.round(position * 100),
              "%", positionFields,
            );
            input.dataset.sectionKey = arrow.sectionKey;
            input.addEventListener("input", () => {
              routeDirectionPositions.set(arrow.sectionKey, Number(input.value) / 100);
            });
          });
        };
        pauses?.addEventListener("change", updatePositionFields);
        pauseDuration?.addEventListener("input", updatePositionFields);
        updatePositionFields();
        routeDirectionOffset = rangeField(
          text.directionOffset, 0, 50, 5, 15, "px / 1000 px", inclusionFields,
        );
        routeDirectionSide = select(text.directionSide, [
          ["right", text.directionRight], ["left", text.directionLeft],
        ], inclusionFields);
        const offsetLabel = routeDirectionOffset.parentElement;
        const sideLabel = routeDirectionSide.parentElement;
        if (offsetLabel instanceof HTMLLabelElement) {
          routeDirectionOffsetField = offsetLabel;
          routeDirectionOffsetField.classList.add("poster-indented");
          routeDirectionOffsetField.hidden = true;
        }
        if (sideLabel instanceof HTMLLabelElement) {
          routeDirectionSideField = sideLabel;
          routeDirectionSideField.classList.add("poster-indented");
          routeDirectionSideField.hidden = true;
        }
        routeDirection.addEventListener("change", () => {
          positionFields.hidden = !routeDirection?.checked;
          if (routeDirectionOffsetField) {
            routeDirectionOffsetField.hidden = !routeDirection?.checked;
          }
          if (routeDirectionSideField) {
            routeDirectionSideField.hidden = !routeDirection?.checked;
          }
        });
      }
      ready = true;
      styleImport.disabled = false;
      styleExport.disabled = false;
      void refreshStyles().catch(() => {
        if (!controller.signal.aborted) {
          styleStatus.textContent = text.styleFailed;
          styleStatus.hidden = false;
        }
      });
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
