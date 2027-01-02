import { routeColor } from "./route-colors.js";
import { alignSpeedLegs, SPEED_GRADIENT_GREEN, speedGradientColor } from "./speed-gradient.js";

/** @typedef {[number, number]} Coordinate Latitude and longitude in degrees. */
/** @typedef {[number, number]} Point East and north in kilometers. */
/** @typedef {Record<string, Coordinate[][]>} Routes Separate segments for each activity. */
/** @typedef {Coordinate[][][]} HeatTracks Display paths grouped by activity. */
/** @typedef {[number, number, number, number]} MapDetail Center, buffered radius in km, tolerance in m. */
/** @typedef {{left?: number, right?: number}} MapInsets */

const DEFAULT_RANGE_KM = 300;
const MIN_RANGE_KM = 0.1;
const ROUTE_OUTLINE_WIDTH = 6;
const ROUTE_WIDTH = 4;
/** @typedef {Array<[number, number, number, number, number, number]>} SpeedGradientLegs */
const EARTH_RADIUS_KM = 6371;
const RAD = Math.PI / 180;
const defaultHeatPalette = [
  [204, 209, 209],
  [217, 157, 157],
  [230, 105, 105],
  [242, 52, 52],
  [255, 0, 0],
];
const HEAT_LINE_WIDTH = 3;
export const DEFAULT_HEATMAP_STYLE = {start: null, end: null, steps: 3};
export const DEFAULT_HEATMAP_START = "#CCD1D1";
export const DEFAULT_HEATMAP_END = "#FF0000";

/** @typedef {{start: string | null, end: string | null, steps: number}} HeatmapStyle */

/** @param {HeatmapStyle} style */
export function heatmapPalette({start, end, steps}) {
  if (start === null && end === null && steps === DEFAULT_HEATMAP_STYLE.steps) {
    return defaultHeatPalette;
  }
  const startColor = start ?? DEFAULT_HEATMAP_START;
  const endColor = end ?? DEFAULT_HEATMAP_END;
  const startChannels = [1, 3, 5].map((index) => parseInt(startColor.slice(index, index + 2), 16));
  const endChannels = [1, 3, 5].map((index) => parseInt(endColor.slice(index, index + 2), 16));
  return Array.from({length: steps + 2}, (_, level) => startChannels.map((channel, index) =>
    Math.round(channel + (endChannels[index] - channel) * level / (steps + 1))
  ));
}


/** @param {Coordinate} coordinate @param {Coordinate} home @returns {Point} */
export function projectFromHome([latitude, longitude], [homeLatitude, homeLongitude]) {
  const phi = latitude * RAD;
  const origin = homeLatitude * RAD;
  const delta = (longitude - homeLongitude) * RAD;
  const east = Math.cos(phi) * Math.sin(delta);
  const north = Math.cos(origin) * Math.sin(phi) -
    Math.sin(origin) * Math.cos(phi) * Math.cos(delta);
  const dot = Math.sin(origin) * Math.sin(phi) + Math.cos(origin) * Math.cos(phi) * Math.cos(delta);
  const length = Math.hypot(east, north);
  const distance = EARTH_RADIUS_KM * Math.atan2(length, dot);
  // Azimuthal equidistant projection: distance from the origin is preserved.
  return length ? [east * distance / length, north * distance / length] : [0, 0];
}

const MERCATOR_LATITUDE_LIMIT = 85.05112878;
const WORLD_KM = 2 * Math.PI * EARTH_RADIUS_KM;

/** @param {Coordinate} coordinate @returns {Point} Normalized Web Mercator world position. */
export function mercatorWorld([latitude, longitude]) {
  const phi = Math.max(-MERCATOR_LATITUDE_LIMIT, Math.min(MERCATOR_LATITUDE_LIMIT, latitude)) * RAD;
  return [(longitude + 180) / 360, 0.5 - Math.asinh(Math.tan(phi)) / (2 * Math.PI)];
}

/** @param {Point} point @param {Coordinate} home @returns {Coordinate} */
function unprojectFromHome([east, north], [latitude, longitude]) {
  const distance = Math.hypot(east, north) / EARTH_RADIUS_KM;
  if (!distance) return [latitude, longitude];
  const origin = latitude * RAD;
  const bearing = Math.atan2(east, north);
  const sinDistance = Math.sin(distance);
  const cosDistance = Math.cos(distance);
  const sinPhi = Math.sin(origin) * cosDistance + Math.cos(origin) * sinDistance * Math.cos(bearing);
  const phi = Math.asin(Math.max(-1, Math.min(1, sinPhi)));
  const delta = Math.atan2(Math.sin(bearing) * sinDistance * Math.cos(origin),
    cosDistance - Math.sin(origin) * Math.sin(phi));
  return [phi / RAD, longitude + delta / RAD];
}

/** @param {Point} point @param {Coordinate} home @param {Point} center @param {number} worldSize @returns {Point} */
function projectForTiles(point, home, center, worldSize) {
  const [x, y] = mercatorWorld(unprojectFromHome(point, home));
  return [(x - center[0]) * worldSize, (center[1] - y) * worldSize];
}

/** @param {Coordinate | undefined} home */
export function supportsBasemap(home) {
  return Boolean(home && Math.abs(home[0]) < MERCATOR_LATITUDE_LIMIT && Math.abs(home[1]) <= 180);
}

export class ActivityMap {
  #canvas;
  #context;
  #observer;
  /** @type {Map<string, {path: Path2D, minX: number, minY: number, maxX: number, maxY: number}>} */
  #drawn = new Map();
  #pathScale = 0;
  #drawCenterX = 0;
  #drawCenterY = 0;
  /** @type {string | undefined} */
  #selection;
  /** @type {{id: string, legs: SpeedGradientLegs} | undefined} */
  #speedGradient;
  /** @type {{id: string, coordinate: Coordinate} | undefined} */
  #profileMarker;
  /** @type {HTMLElement | undefined} */
  #profileMarkerElement;
  /** @type {Array<[number, number, number, number, number, number]>} */
  #displaySpeedLegs = [];
  #speedTooltip;
  #formatSpeed;
  #tiles;
  #attribution;
  /** @type {Map<string, HTMLImageElement>} */
  #tileImages = new Map();
  #osmEnabled = false;
  /** @type {Coordinate | undefined} */
  #home;
  /** @type {Coordinate | undefined} */
  #origin;
  /** @type {{center: Point, worldSize: number, scaleAdjustment: number, routes: Record<string, Point[][]>, heat: Point[][][] } | undefined} */
  #mercator;
  /** @type {Record<string, Point[][]>} */
  #routes = {};
  /** @type {Record<string, string>} */
  #routeColors = {};
  /** @type {Point[][][]} */
  #heat = [];
  /** @type {Array<{path: Path2D, minX: number, minY: number, maxX: number, maxY: number}>} */
  #heatDrawn = [];
  #heatPathScale = 0;
  #heatPalette = defaultHeatPalette;
  #heatCanvas = document.createElement("canvas");
  #backgroundCanvas = document.createElement("canvas");
  #frame = 0;
  #hoverFrame = 0;
  /** @type {[number, number] | undefined} */
  #hoverPoint;
  #range = DEFAULT_RANGE_KM;
  #defaultRange = DEFAULT_RANGE_KM;
  #fitTracks = false;
  #east = 0;
  #north = 0;
  #palette;
  #select;
  #viewChanged;
  /** @type {{id: number, x: number, y: number, moved: boolean} | undefined} */
  #drag;
  /** @type {Map<number, {x: number, y: number}>} */
  #touches = new Map();

  /**
   * @param {HTMLCanvasElement} canvas
   * @param {HTMLElement} tiles
   * @param {HTMLElement} attribution
   * @param {(id?: string) => void} select
   * @param {() => void} viewChanged
   * @param {HTMLElement} [profileMarker]
   * @param {HTMLElement} [speedTooltip]
   * @param {(speed: number) => string} [formatSpeed]
   */
  constructor(canvas, tiles, attribution, select, viewChanged, profileMarker, speedTooltip, formatSpeed) {
    this.#backgroundCanvas.width = this.#backgroundCanvas.height = 1;
    this.#tiles = tiles;
    this.#attribution = attribution;
    this.#canvas = canvas;
    this.#context = canvas.getContext("2d");
    this.#select = select;
    this.#viewChanged = viewChanged;
    this.#profileMarkerElement = profileMarker;
    this.#speedTooltip = speedTooltip;
    this.#formatSpeed = formatSpeed;
    this.#observer = new ResizeObserver(() => this.draw());
    this.#palette = getComputedStyle(canvas);
    canvas.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      if (event.pointerType === "touch") {
        this.#touches.set(event.pointerId, {x: event.offsetX, y: event.offsetY});
        if (this.#touches.size > 1) {
          canvas.setPointerCapture(event.pointerId);
          this.#drag = undefined;
          this.#clearHover();
          return;
        }
      } else if (!event.isPrimary) return;
      this.#clearHover();
      this.#drag = {id: event.pointerId, x: event.offsetX, y: event.offsetY, moved: false};
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (event.pointerType === "touch" && this.#touches.has(event.pointerId)) {
        const previous = [...this.#touches.values()];
        this.#touches.set(event.pointerId, {x: event.offsetX, y: event.offsetY});
        if (previous.length === 2) {
          const [oldFirst, oldSecond] = previous;
          const [first, second] = this.#touches.values();
          const scale = this.#scale();
          const oldDistance = Math.hypot(oldFirst.x - oldSecond.x, oldFirst.y - oldSecond.y);
          const distance = Math.hypot(first.x - second.x, first.y - second.y);
          if (!scale || !oldDistance || !distance) return;
          this.#changeRange(oldDistance / distance);
          const newScale = this.#scale();
          // Preserve the geographic point beneath the moving pinch midpoint.
          const oldX = (oldFirst.x + oldSecond.x - canvas.clientWidth) / 2;
          const oldY = (oldFirst.y + oldSecond.y - canvas.clientHeight) / 2;
          const x = (first.x + second.x - canvas.clientWidth) / 2;
          const y = (first.y + second.y - canvas.clientHeight) / 2;
          this.#moveCenter(this.#east + oldX / scale - x / newScale,
            this.#north - oldY / scale + y / newScale);
          this.#scheduleDraw();
          return;
        }
        // Three or more fingers, or a remaining finger after a pinch, must
        // not resume a drag or accidentally select an activity.
        if (previous.length !== 1 || !this.#drag) return;
      }
      const drag = this.#drag;
      if (!drag) {
        if (event.pointerType !== "touch") {
          this.#hoverPoint = [event.offsetX, event.offsetY];
          this.#scheduleHover();
        }
        return;
      }
      if (drag.id !== event.pointerId) return;
      // offsetX/Y can start fractional. Ignore pointer jitter before a drag.
      if (!drag.moved && Math.hypot(event.offsetX - drag.x, event.offsetY - drag.y) < 4) return;
      drag.moved = true;
      const scale = this.#scale();
      if (!scale) return;
      this.#moveCenter(this.#east - (event.offsetX - drag.x) / scale,
        this.#north + (event.offsetY - drag.y) / scale);
      drag.x = event.offsetX;
      drag.y = event.offsetY;
      this.#scheduleDraw();
    });
    canvas.addEventListener("pointerup", (event) => {
      this.#touches.delete(event.pointerId);
      const drag = this.#drag;
      if (!drag || drag.id !== event.pointerId) return;
      this.#drag = undefined;
      if (!drag.moved) this.#select(this.#routeAt(event.offsetX, event.offsetY));
      if (event.pointerType !== "touch") {
        this.#hoverPoint = [event.offsetX, event.offsetY];
        this.#scheduleHover();
      }
    });
    canvas.addEventListener("pointerleave", () => this.#clearHover());
    /** @param {PointerEvent} event */
    const cancelPointer = (event) => {
      this.#touches.delete(event.pointerId);
      if (this.#drag?.id === event.pointerId) this.#drag = undefined;
    };
    canvas.addEventListener("pointercancel", cancelPointer);
    canvas.addEventListener("lostpointercapture", cancelPointer);
    canvas.addEventListener("wheel", (event) => {
      const mode = event.deltaMode;
      if (event.ctrlKey || event.metaKey || !event.deltaY) return;
      const scale = this.#scale();
      if (!scale) return;
      event.preventDefault();
      this.#clearHover();
      const unit = mode === WheelEvent.DOM_DELTA_LINE ? 16
        : mode === WheelEvent.DOM_DELTA_PAGE ? canvas.clientHeight : 1;
      const delta = Math.max(-300, Math.min(300, event.deltaY * unit));
      this.#changeRange(Math.exp(delta * 0.0025));
      // Keep the map location under the cursor in place through the zoom.
      const offset = 1 / scale - 1 / this.#scale();
      this.#moveCenter(this.#east + (event.offsetX - canvas.clientWidth / 2) * offset,
        this.#north - (event.offsetY - canvas.clientHeight / 2) * offset);
      this.#scheduleDraw();
    }, {passive: false});
  }

  #scheduleDraw() {
    if (this.#frame) return;
    this.#frame = requestAnimationFrame(() => {
      this.#frame = 0;
      this.draw();
    });
  }

  #scheduleHover() {
    if (!this.#hoverPoint || this.#hoverFrame) return;
    this.#hoverFrame = requestAnimationFrame(() => {
      this.#hoverFrame = 0;
      const hovered = this.#hoverPoint && this.#routeAt(...this.#hoverPoint);
      this.#canvas.classList.toggle("route-hover", Boolean(hovered));
      this.#showSpeedTooltip();
    });
  }

  #showSpeedTooltip() {
    const tooltip = this.#speedTooltip;
    const point = this.#hoverPoint;
    if (!tooltip) return;
    tooltip.hidden = true;
    if (!point || !this.#selection || !this.#drawn.has(this.#selection) ||
        this.#speedGradient?.id !== this.#selection || !this.#formatSpeed) return;
    const scale = this.#scale();
    let nearest = 7 * 7;
    let speed;
    for (const [x1, y1, x2, y2, , kmh] of this.#displaySpeedLegs) {
      if (this.#mercator && Math.abs(x2 - x1) > this.#mercator.worldSize / 2) continue;
      const startX = this.#drawCenterX + x1 * scale;
      const startY = this.#drawCenterY - y1 * scale;
      const dx = (x2 - x1) * scale;
      const dy = (y1 - y2) * scale;
      const length = dx * dx + dy * dy;
      const fraction = length
        ? Math.max(0, Math.min(1, ((point[0] - startX) * dx + (point[1] - startY) * dy) / length))
        : 0;
      const distance = (point[0] - startX - fraction * dx) ** 2 +
        (point[1] - startY - fraction * dy) ** 2;
      if (distance < nearest) {
        nearest = distance;
        speed = kmh;
      }
    }
    if (speed === undefined) return;
    tooltip.textContent = this.#formatSpeed(speed);
    tooltip.hidden = false;
    tooltip.style.left = `${Math.max(0, Math.min(point[0] + 14, this.#canvas.clientWidth - tooltip.offsetWidth))}px`;
    tooltip.style.top = `${Math.max(0, Math.min(point[1] + 14, this.#canvas.clientHeight - tooltip.offsetHeight))}px`;
  }

  #clearHover() {
    cancelAnimationFrame(this.#hoverFrame);
    this.#hoverFrame = 0;
    this.#hoverPoint = undefined;
    this.#canvas.classList.remove("route-hover");
    if (this.#speedTooltip) this.#speedTooltip.hidden = true;
  }

  connect() {
    this.#observer.observe(this.#canvas);
  }

  disconnect() {
    this.#observer.disconnect();
    this.clear(true);
  }

  /** @param {Routes} routes @param {Coordinate | undefined} home
   * @param {Record<string, string>} colors */
  setRoutes(routes, home, colors = {}) {
    this.#clearHover();
    this.#routeColors = colors;
    const origin = home ?? this.#origin ?? Object.values(routes).find((route) => route.length)?.[0]?.[0];
    this.#origin = origin;
    this.#home = home;
    this.#heat = [];
    if (this.#selection && !Object.hasOwn(routes, this.#selection)) this.#selection = undefined;
    this.#routes = origin ? Object.fromEntries(Object.entries(routes).map(([id, segments]) =>
      [id, segments.map((segment) => segment.map((point) => projectFromHome(point, origin)))]
    )) : {};
    this.#updateProjection();
    this.draw();
  }

  /** @param {Record<string, string>} colors */
  setRouteColors(colors) {
    this.#routeColors = colors;
    this.draw();
  }

  /** @param {string | undefined} id @param {SpeedGradientLegs} legs */
  setSpeedGradient(id, legs) {
    if (id && this.#speedGradient?.id === id &&
        (this.#speedGradient.legs === legs || (!this.#speedGradient.legs.length && !legs.length))) return;
    this.#clearHover();
    if (!id) {
      if (!this.#speedGradient) return;
      this.#speedGradient = undefined;
      this.#displaySpeedLegs = [];
      this.draw();
      return;
    }
    this.#speedGradient = {id, legs};
    this.#displaySpeedLegs = this.#alignSpeedGradient();
    this.draw();
  }

  /** @param {HeatTracks} tracks @param {Coordinate | undefined} home */
  setHeat(tracks, home) {
    this.#clearHover();
    const origin = home ?? this.#origin ?? tracks[0]?.[0]?.[0];
    this.#origin = origin;
    this.#home = home;
    this.#routes = {};
    this.#routeColors = {};
    this.#selection = undefined;
    this.#speedGradient = undefined;
    this.#displaySpeedLegs = [];
    this.#heat = origin ? tracks.map((activity) =>
      activity.map((segment) => segment.map((point) => projectFromHome(point, origin)))
    ) : [];
    this.#updateProjection();
    this.draw();
  }

  /** @param {number[][]} palette */
  setHeatPalette(palette) {
    this.#heatPalette = palette;
    if (this.#heat.length) this.draw();
  }

  /** @param {boolean} enabled */
  setBasemap(enabled) {
    if (enabled === this.#osmEnabled) return;
    this.#osmEnabled = enabled;
    this.#updateProjection();
    this.resetView();
  }

  #updateProjection() {
    this.#pathScale = 0;
    this.#heatPathScale = 0;
    this.#heatDrawn = [];
    this.#mercator = undefined;
    const home = this.#home;
    if (!this.#osmEnabled || !home || !supportsBasemap(home)) {
      this.#clearTiles();
      this.#displaySpeedLegs = this.#alignSpeedGradient();
      return;
    }
    const center = mercatorWorld(home);
    const worldSize = WORLD_KM * Math.cos(home[0] * RAD);
    /** @param {Point} point */
    const project = (point) => projectForTiles(point, home, center, worldSize);
    // Keep the starting radius visible despite Mercator's latitude distortion.
    const radius = this.#defaultRange;
    const north = project([0, radius])[1];
    const south = project([0, -radius])[1];
    const scaleAdjustment = Math.max(radius, north, -south) / radius;
    this.#mercator = {
      center, worldSize, scaleAdjustment,
      routes: Object.fromEntries(Object.entries(this.#routes).map(([id, segments]) =>
        [id, segments.map((segment) => segment.map(project))]
      )),
      heat: this.#heat.map((activity) => activity.map((segment) => segment.map(project))),
    };
    this.#displaySpeedLegs = this.#alignSpeedGradient();
  }

  /** @returns {SpeedGradientLegs} */
  #alignSpeedGradient() {
    const origin = this.#origin;
    const gradient = this.#speedGradient;
    if (!origin || !gradient?.legs.length) return [];
    const home = this.#home ?? origin;
    const mercator = this.#mercator;
    const routes = mercator?.routes ?? this.#routes;
    const path = routes[gradient.id];
    if (!path) return [];
    /** @type {(point: Point) => Point} */
    const project = mercator
      ? (point) => projectForTiles(point, home, mercator.center, mercator.worldSize)
      : (point) => point;
    /** @type {Array<[number, number, number, number, number, number]>} */
    const projectedLegs = [];
    for (const [firstLat, firstLon, secondLat, secondLon, ratio, speed] of gradient.legs) {
      const first = projectFromHome([firstLat, firstLon], origin);
      const second = projectFromHome([secondLat, secondLon], origin);
      const start = project(first);
      const end = project(second);
      projectedLegs.push([start[0], start[1], end[0], end[1], ratio, speed]);
    }
    return alignSpeedLegs(path, projectedLegs, mercator ? mercator.worldSize / 2 : Infinity);
  }

  #clearTiles() {
    this.#tiles.replaceChildren();
    this.#tileImages.clear();
    this.#attribution.hidden = true;
  }

  clear(resetBasemap = false) {
    this.setProfileMarker(undefined);
    if (resetBasemap) {
      this.#osmEnabled = false;
      this.#selection = undefined;
      this.#speedGradient = undefined;
      this.#displaySpeedLegs = [];
      this.#range = DEFAULT_RANGE_KM;
      this.#east = this.#north = 0;
    }
    cancelAnimationFrame(this.#frame);
    this.#frame = 0;
    this.#routes = {};
    this.#routeColors = {};
    this.#heat = [];
    this.#heatDrawn = [];
    this.#heatPathScale = 0;
    this.#drawn.clear();
    this.#pathScale = 0;
    this.#drag = undefined;
    this.#touches.clear();
    this.#clearHover();
    this.#heatCanvas.width = this.#heatCanvas.height = 0;
    if (!resetBasemap) {
      // Repaint without the overlays while retaining the visible basemap tiles.
      this.#updateProjection();
      this.draw();
      return;
    }
    this.#origin = undefined;
    this.#home = undefined;
    this.#mercator = undefined;
    this.#clearTiles();
    this.#canvas.width = this.#canvas.height = 0;
  }

  get selection() {
    return this.#selection;
  }

  /** @param {string | undefined} id */
  selectRoute(id) {
    if (id === this.#selection) return;
    this.#clearHover();
    this.#selection = id;
    this.setProfileMarker(undefined);
    if (this.#speedGradient?.id !== id) this.#setSpeedGradient(undefined, []);
    this.draw();
  }

  /** @param {string | undefined} id @param {Coordinate} [coordinate] */
  setProfileMarker(id, coordinate) {
    this.#profileMarker = id && coordinate && id === this.#selection
      ? {id, coordinate} : undefined;
    this.#positionProfileMarker();
  }

  #positionProfileMarker() {
    const marker = this.#profileMarkerElement;
    const profile = this.#profileMarker;
    const origin = this.#origin;
    if (!marker) return;
    if (!profile || profile.id !== this.#selection || !origin) {
      marker.hidden = true;
      return;
    }
    let point = projectFromHome(profile.coordinate, origin);
    if (this.#mercator) {
      point = projectForTiles(point, this.#home ?? origin,
        this.#mercator.center, this.#mercator.worldSize);
    }
    const width = this.#canvas.clientWidth;
    const height = this.#canvas.clientHeight;
    const scale = this.#scale();
    const x = width / 2 + (point[0] - this.#east) * scale;
    const y = height / 2 - (point[1] - this.#north) * scale;
    marker.hidden = !width || !height || x < 0 || y < 0 || x > width || y > height;
    if (!marker.hidden) {
      marker.style.left = `${x}px`;
      marker.style.top = `${y}px`;
    }
  }

  /** @param {string | undefined} id @param {SpeedGradientLegs} legs */
  #setSpeedGradient(id, legs) {
    this.#speedGradient = id ? {id, legs} : undefined;
    this.#displaySpeedLegs = this.#alignSpeedGradient();
  }

  /** @returns {Coordinate | undefined} */
  get center() {
    if (!this.#origin) return;
    let latitude, longitude;
    if (this.#mercator) {
      const {center, worldSize} = this.#mercator;
      const x = center[0] + this.#east / worldSize;
      const y = center[1] - this.#north / worldSize;
      latitude = Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) / RAD;
      longitude = x * 360 - 180;
    } else {
      [latitude, longitude] = unprojectFromHome([this.#east, this.#north], this.#origin);
    }
    const normalized = ((longitude + 180) % 360 + 360) % 360 - 180;
    return [latitude, normalized];
  }

  /** @param {MapDetail | undefined} previous @returns {MapDetail | undefined} */
  detail(previous) {
    const center = this.center;
    const size = Math.min(this.#canvas.clientWidth, this.#canvas.clientHeight);
    if (!center || !size) return;
    const [latitude, longitude] = center;
    const aspect = Math.max(this.#canvas.clientWidth, this.#canvas.clientHeight) / size;
    const scale = this.#mercator ? Math.cos(latitude * RAD) / Math.cos((this.#home?.[0] ?? 0) * RAD) : 1;
    // Buffer the visible area and quantize its center so small pans reuse it.
    const radius = Math.max(.25, this.#range * aspect * scale * 1.65);
    const bucket = Math.min(40000, 2 ** Math.ceil(Math.log2(radius)));
    const latStep = bucket / 555;
    const lonStep = latStep / Math.max(.01, Math.cos(latitude * RAD));
    const lat = Math.max(-90, Math.min(90, Math.round(latitude / latStep) * latStep));
    const lon = ((Math.round(longitude / lonStep) * lonStep + 540) % 360) - 180;
    // Target at most about half a CSS pixel of ground-space error. Quantizing
    // downward gives stable detail levels while retaining bends as zoom grows.
    const metersPerPixel = 1000 * scale / this.#scale();
    const tolerance = Math.max(.01, Math.min(100000,
      2 ** Math.floor(Math.log2(metersPerPixel / 2))));
    if (previous && previous[2] === bucket && previous[3] === tolerance) {
      // Reuse the buffered result while the new viewport stays well inside it.
      // Compare longitude across the seam and use the same local scale as the
      // center quantization. Leave half the spare radius for projection error.
      const longitudeDelta = ((longitude - previous[1] + 540) % 360) - 180;
      const latitudeKm = Math.abs(latitude - previous[0]) * 111;
      const longitudeKm = Math.abs(longitudeDelta) * Math.cos(latitude * RAD) * 111;
      if (Math.max(latitudeKm, longitudeKm) <= (bucket - radius / 1.65) / 2) {
        return previous;
      }
    }
    return [lat, lon, bucket, tolerance];
  }

  /** @param {number} east @param {number} north */
  #moveCenter(east, north) {
    if (this.#mercator) {
      const {center, worldSize} = this.#mercator;
      this.#east = east;
      this.#north = Math.max((center[1] - 1) * worldSize, Math.min(center[1] * worldSize, north));
    } else {
      const factor = Math.min(1, WORLD_KM / 2 / Math.hypot(east, north));
      this.#east = east * factor;
      this.#north = north * factor;
    }
  }

  /** @param {number} radius @param {boolean} fit */
  setFraming(radius, fit) {
    if (radius === this.#defaultRange && fit === this.#fitTracks) return;
    this.#defaultRange = radius;
    this.#fitTracks = fit;
    this.#updateProjection();
  }

  /** @param {string} id @param {MapInsets} [insets] @returns {boolean} */
  fitRoute(id, insets = {}) {
    const route = (this.#mercator?.routes ?? this.#routes)[id];
    if (!route || !this.#fitGeometry([route], insets)) return false;
    this.draw();
    return true;
  }

  /** @param {Point[][][]} tracks @param {MapInsets} [insets] */
  #fitGeometry(tracks, insets = {}) {
    const width = this.#canvas.clientWidth;
    const height = this.#canvas.clientHeight;
    if (!width || !height) return false;
    const leftInset = Math.max(0, Math.min(width, insets.left ?? 0));
    const rightInset = Math.max(0, Math.min(width - leftInset, insets.right ?? 0));
    const visibleWidth = width - leftInset - rightInset;
    if (!visibleWidth) return false;

    let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity;
    for (const track of tracks) {
      for (const segment of track) {
        for (const [x, y] of segment) {
          west = Math.min(west, x);
          east = Math.max(east, x);
          south = Math.min(south, y);
          north = Math.max(north, y);
        }
      }
    }
    if (!Number.isFinite(west)) return false;

    const span = Math.max((east - west) / visibleWidth, (north - south) / height);
    const range = span * Math.min(width, height) * 0.6 /
      (this.#mercator?.scaleAdjustment ?? 1);
    this.#range = Math.max(MIN_RANGE_KM, Math.min(WORLD_KM / 2, range));
    const centerOffset = (rightInset - leftInset) / (2 * this.#scale());
    this.#moveCenter((west + east) / 2 + centerOffset, (south + north) / 2);
    return true;
  }

  resetView() {
    this.#range = this.#defaultRange;
    if (this.#fitTracks && this.#fitVisibleTracks()) {
      this.draw();
    } else {
      this.centerHome();
    }
  }

  /** @param {MapInsets} [insets] */
  fitTracks(insets) {
    if (this.#fitVisibleTracks(insets)) this.draw();
  }

  /** @param {MapInsets} [insets] */
  #fitVisibleTracks(insets) {
    const routes = this.#mercator?.routes ?? this.#routes;
    const heat = this.#mercator?.heat ?? this.#heat;
    const tracks = heat.length ? heat : Object.values(routes);
    return this.#fitGeometry(tracks, insets);
  }

  centerHome() {
    this.#east = this.#north = 0;
    this.draw();
  }

  /** @param {number} factor */
  zoom(factor) {
    this.#changeRange(factor);
    this.draw();
  }

  /** @param {number} factor */
  #changeRange(factor) {
    this.#range = Math.max(MIN_RANGE_KM, Math.min(WORLD_KM / 2, this.#range * factor));
  }

  #scale() {
    const radius = this.#range * (this.#mercator?.scaleAdjustment ?? 1);
    return Math.min(this.#canvas.clientWidth, this.#canvas.clientHeight) / (2 * radius);
  }

  /** @param {number} x @param {number} y */
  #routeAt(x, y) {
    const ctx = this.#context;
    if (!ctx || !this.#drawn.size) return;
    const relativeX = x - this.#drawCenterX;
    const relativeY = y - this.#drawCenterY;
    ctx.save();
    ctx.resetTransform();
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    let picked;
    const selected = this.#selection;
    const ids = [...this.#drawn.keys()].reverse();
    if (selected && this.#drawn.has(selected)) {
      ids.splice(ids.indexOf(selected), 1);
      ids.unshift(selected);
    }
    for (const id of ids) {
      const route = this.#drawn.get(id);
      if (!route) continue;
      const width = ROUTE_OUTLINE_WIDTH;
      // Include the single-point marker radius before testing the actual stroke.
      const margin = width / 2 + 2.5;
      if (relativeX < route.minX - margin || relativeX > route.maxX + margin ||
          relativeY < route.minY - margin || relativeY > route.maxY + margin) continue;
      ctx.lineWidth = width;
      if (ctx.isPointInStroke(route.path, relativeX, relativeY)) {
        picked = id;
        break;
      }
    }
    ctx.restore();
    return picked;
  }

  /**
   * Accumulate one contribution per activity, then color the resulting overlap.
   * @param {CanvasRenderingContext2D} ctx @param {number} centerX
   * @param {number} centerY @param {number} scale @param {number} width @param {number} height
   */
  #drawHeat(ctx, centerX, centerY, scale, width, height) {
    const heat = this.#mercator?.heat ?? this.#heat;
    const maximumStep = (this.#mercator?.worldSize ?? WORLD_KM) / 2;
    if (this.#heatPathScale !== scale) {
      // Paths are relative to the origin, so panning only changes the translation.
      this.#heatPathScale = scale;
      this.#heatDrawn = heat.map((activity) => {
        const path = new Path2D();
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        for (const segment of activity) {
          for (const [index, [east, north]] of segment.entries()) {
            const x = east * scale;
            const y = -north * scale;
            if (index === 0 || Math.abs(east - segment[index - 1][0]) > maximumStep) path.moveTo(x, y);
            else path.lineTo(x, y);
            minX = Math.min(minX, x);
            minY = Math.min(minY, y);
            maxX = Math.max(maxX, x);
            maxY = Math.max(maxY, y);
          }
        }
        return {path, minX, minY, maxX, maxY};
      });
    }
    const buffer = this.#heatCanvas;
    const density = buffer.getContext("2d", {willReadFrequently: true});
    if (!density) return;
    if (buffer.width !== width || buffer.height !== height) {
      buffer.width = width;
      buffer.height = height;
    }
    density.clearRect(0, 0, width, height);
    density.globalCompositeOperation = "lighter";
    density.lineJoin = "round";
    density.lineCap = "round";
    density.lineWidth = HEAT_LINE_WIDTH;
    const palette = this.#heatPalette;
    const activityAlpha = Math.floor(255 / palette.length);
    density.strokeStyle = `rgba(255, 255, 255, ${activityAlpha / 255})`;
    let left = width;
    let top = height;
    let right = 0;
    let bottom = 0;
    const padding = Math.ceil(HEAT_LINE_WIDTH / 2 + 1);
    density.save();
    density.translate(centerX, centerY);
    for (const {path, minX, minY, maxX, maxY} of this.#heatDrawn) {
      if (centerX + maxX < -padding || centerX + minX > width + padding ||
          centerY + maxY < -padding || centerY + minY > height + padding) continue;
      left = Math.min(left, centerX + minX);
      top = Math.min(top, centerY + minY);
      right = Math.max(right, centerX + maxX);
      bottom = Math.max(bottom, centerY + maxY);
      density.stroke(path);
    }
    density.restore();

    // Read only the visible bounds of the strokes at CSS pixel resolution.
    left = Math.max(0, Math.floor(left) - padding);
    top = Math.max(0, Math.floor(top) - padding);
    right = Math.min(width, Math.ceil(right) + padding);
    bottom = Math.min(height, Math.ceil(bottom) + padding);
    if (right <= left || bottom <= top) return;
    const frame = density.getImageData(left, top, right - left, bottom - top);
    const pixels = frame.data;
    for (let index = 0; index < pixels.length; index += 4) {
      const coverage = pixels[index + 3];
      if (!coverage) continue;
      const level = Math.min(palette.length, Math.max(1, Math.round(coverage / activityAlpha)));
      const [red, green, blue] = palette[level - 1];
      pixels[index] = red;
      pixels[index + 1] = green;
      pixels[index + 2] = blue;
      pixels[index + 3] = 255 * Math.min(1, coverage / activityAlpha);
    }
    density.putImageData(frame, left, top);
    ctx.drawImage(buffer, left, top, frame.width, frame.height,
      left, top, frame.width, frame.height);
  }

  /** @param {number} width @param {number} height @param {number} centerX
   * @param {number} centerY @param {number} scale */
  #drawTiles(width, height, centerX, centerY, scale) {
    if (!this.#mercator) return;
    const {center, worldSize} = this.#mercator;
    const worldPixels = worldSize * scale;
    // Load only visible tiles. Use coarser imagery for unusually large viewports.
    const desiredSize = Math.max(256, Math.max(width, height) / 12);
    const zoom = Math.max(0, Math.min(19, Math.round(Math.log2(worldPixels / desiredSize))));
    const tilesAcross = 2 ** zoom;
    const size = worldPixels / tilesAcross;
    const left = centerX - center[0] * worldPixels;
    const top = centerY - center[1] * worldPixels;
    const visible = new Set();
    if (Number.isFinite(size) && size > 0) {
      const centralWorld = Math.floor((width / 2 - left) / worldPixels);
      const firstX = Math.max((centralWorld - 1) * tilesAcross, Math.floor(-left / size));
      const lastX = Math.min((centralWorld + 2) * tilesAcross - 1, Math.ceil((width - left) / size) - 1);
      const firstY = Math.max(0, Math.floor(-top / size));
      const lastY = Math.min(tilesAcross - 1, Math.ceil((height - top) / size) - 1);
      for (let y = firstY; y <= lastY; y++) {
        for (let x = firstX; x <= lastX; x++) {
          const key = `${zoom}/${x}/${y}`;
          visible.add(key);
          let tile = this.#tileImages.get(key);
          if (!tile) {
            const wrappedX = ((x % tilesAcross) + tilesAcross) % tilesAcross;
            tile = document.createElement("img");
            tile.alt = "";
            tile.referrerPolicy = "origin";
            tile.addEventListener("error", (event) => {
              if (event.currentTarget instanceof HTMLImageElement) event.currentTarget.hidden = true;
            }, {once: true});
            tile.src = `https://tile.openstreetmap.org/${zoom}/${wrappedX}/${y}.png`;
            this.#tileImages.set(key, tile);
            this.#tiles.append(tile);
          }
          tile.style.width = tile.style.height = `${size}px`;
          tile.style.left = `${left + x * size}px`;
          tile.style.top = `${top + y * size}px`;
        }
      }
    }
    for (const [key, tile] of this.#tileImages) {
      if (visible.has(key)) continue;
      tile.remove();
      this.#tileImages.delete(key);
    }
    this.#attribution.hidden = !visible.size;
  }

  draw() {
    const canvas = this.#canvas;
    const ctx = this.#context;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!ctx || !width || !height) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const pixelWidth = Math.round(width * ratio);
    const pixelHeight = Math.round(height * ratio);
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
    }
    ctx.resetTransform();
    ctx.clearRect(0, 0, pixelWidth, pixelHeight);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const scale = this.#scale();
    const centerX = width / 2 - this.#east * scale;
    const centerY = height / 2 + this.#north * scale;
    this.#drawTiles(width, height, centerX, centerY, scale);
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    // OSM route tiles stay light even when the Home Assistant theme is dark.
    // For the local grid, sample its actual CSS background (including color-mix).
    let darkMap = this.#tiles.parentElement?.dataset.mode === "heatmap";
    const background = this.#backgroundCanvas.getContext("2d", {willReadFrequently: true});
    if (!this.#mercator && this.#canvas.parentElement && background) {
      background.fillStyle = getComputedStyle(this.#canvas.parentElement).backgroundColor;
      background.fillRect(0, 0, 1, 1);
      const [red, green, blue] = background.getImageData(0, 0, 1, 1).data;
      darkMap = red * 0.2126 + green * 0.7152 + blue * 0.0722 < 128;
    }
    if (this.#heat.length) this.#drawHeat(ctx, centerX, centerY, scale, width, height);
    if (this.#pathScale !== scale) {
      // Paths stay relative to the projection origin, so pans can reuse them.
      this.#pathScale = scale;
      this.#drawn.clear();
      const routes = this.#mercator?.routes ?? this.#routes;
      for (const [id, segments] of Object.entries(routes)) {
        const path = new Path2D();
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        for (const segment of segments) {
          for (const [index, [east, north]] of segment.entries()) {
            const x = east * scale;
            const y = -north * scale;
            minX = Math.min(minX, x);
            minY = Math.min(minY, y);
            maxX = Math.max(maxX, x);
            maxY = Math.max(maxY, y);
            if (segment.length === 1) {
              path.moveTo(x + 2.5, y);
              path.arc(x, y, 2.5, 0, Math.PI * 2);
            } else if (index === 0 || (this.#mercator &&
              Math.abs(east - segment[index - 1][0]) > this.#mercator.worldSize / 2)) path.moveTo(x, y);
            else path.lineTo(x, y);
          }
        }
        this.#drawn.set(id, {path, minX, minY, maxX, maxY});
      }
    }
    this.#drawCenterX = centerX;
    this.#drawCenterY = centerY;
    const routeIds = [...this.#drawn.keys()];
    const selected = this.#selection;
    if (selected && this.#drawn.has(selected)) {
      routeIds.splice(routeIds.indexOf(selected), 1);
      routeIds.push(selected);
    }
    ctx.save();
    ctx.translate(centerX, centerY);
    const outlineColor = darkMap ? "#161B22" : "#FFFFFF";
    for (const id of routeIds) {
      const route = this.#drawn.get(id);
      if (!route) continue;
      const {path} = route;
      const color = routeColor(this.#routeColors[id]);
      if (id === selected) {
        const selectedLineWidth = ROUTE_WIDTH * 1.5;
        ctx.save();
        ctx.strokeStyle = "#000000";
        ctx.lineWidth = selectedLineWidth + 4;
        ctx.shadowColor = "rgba(0, 0, 0, 0.65)";
        ctx.shadowBlur = 3;
        ctx.stroke(path);
        ctx.restore();
        ctx.globalAlpha = 1;
        ctx.strokeStyle = SPEED_GRADIENT_GREEN;
        ctx.lineWidth = selectedLineWidth;
        ctx.stroke(path);
        if (this.#speedGradient?.id === id) {
          for (const [firstX, firstY, secondX, secondY, speedRatio] of this.#displaySpeedLegs) {
            const x1 = firstX * scale;
            const y1 = -firstY * scale;
            const x2 = secondX * scale;
            const y2 = -secondY * scale;
            if (centerX + Math.max(x1, x2) < -selectedLineWidth ||
                centerX + Math.min(x1, x2) > width + selectedLineWidth ||
                centerY + Math.max(y1, y2) < -selectedLineWidth ||
                centerY + Math.min(y1, y2) > height + selectedLineWidth) continue;
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.strokeStyle = speedGradientColor(speedRatio);
            ctx.lineWidth = selectedLineWidth;
            ctx.stroke();
          }
        }
        continue;
      }
      const margin = ROUTE_OUTLINE_WIDTH / 2 + 2.5;
      if (centerX + route.maxX < -margin || centerX + route.minX > width + margin ||
          centerY + route.maxY < -margin || centerY + route.minY > height + margin) continue;
      ctx.strokeStyle = outlineColor;
      ctx.lineWidth = ROUTE_OUTLINE_WIDTH;
      ctx.globalAlpha = 0.9;
      ctx.stroke(path);
      ctx.globalAlpha = 1;
      ctx.lineWidth = ROUTE_WIDTH;
      ctx.strokeStyle = color;
      ctx.stroke(path);
    }
    ctx.restore();
    this.#positionProfileMarker();
    if (this.#home) {
      ctx.beginPath();
      ctx.arc(centerX, centerY, 6, 0, Math.PI * 2);
      ctx.fillStyle = this.#palette.getPropertyValue("--primary-color").trim() || "#146e5e";
      ctx.fill();
    }
    this.#scheduleHover();
    this.#viewChanged();
  }
}
