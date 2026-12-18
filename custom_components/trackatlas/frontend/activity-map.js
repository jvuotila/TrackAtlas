/** @typedef {[number, number]} Coordinate Latitude and longitude in degrees. */
/** @typedef {[number, number]} Point East and north in kilometers. */
/** @typedef {Record<string, Coordinate[][]>} Routes Separate segments for each activity. */
/** @typedef {[number, number, number]} HeatSample Latitude, longitude and traveled meters. */

const MAX_RANGE_KM = 500;
const MIN_RANGE_KM = 0.1;
const EARTH_RADIUS_KM = 6371;
const RAD = Math.PI / 180;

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

/** @param {Point} a @param {Point} b */
function segmentDistance([x, y], [endX, endY]) {
  const dx = endX - x;
  const dy = endY - y;
  const length = dx * dx + dy * dy;
  const fraction = length ? Math.max(0, Math.min(1, -(x * dx + y * dy) / length)) : 0;
  return Math.hypot(x + dx * fraction, y + dy * fraction);
}

/** @param {Point[][][]} routes */
export function fitRange(routes) {
  let range = 0;
  for (const route of routes) {
    for (const segment of route) {
      /** @type {Point | undefined} */
      let previous;
      for (const point of segment) {
        const distance = Math.hypot(...point);
        if (distance <= MAX_RANGE_KM) range = Math.max(range, distance);
        if (previous && (distance > MAX_RANGE_KM || Math.hypot(...previous) > MAX_RANGE_KM) &&
            segmentDistance(previous, point) <= MAX_RANGE_KM) return MAX_RANGE_KM;
        previous = point;
      }
    }
  }
  return range ? Math.max(range, MIN_RANGE_KM) : 5;
}

export class ActivityMap {
  #canvas;
  #context;
  #observer;
  #drawn = new Map();
  /** @type {Record<string, Point[][]>} */
  #routes = {};
  /** @type {[number, number, number][]} */
  #heat = [];
  #frame = 0;
  #range = 5;
  #east = 0;
  #north = 0;
  #hasHome = false;
  #palette;
  #select;
  /** @type {{id: number, x: number, y: number, moved: boolean} | undefined} */
  #drag;

  /**
   * @param {HTMLCanvasElement} canvas
   * @param {(id?: string) => void} select
   */
  constructor(canvas, select) {
    this.#canvas = canvas;
    this.#context = canvas.getContext("2d");
    this.#select = select;
    this.#observer = new ResizeObserver(() => this.draw());
    this.#palette = getComputedStyle(canvas);
    canvas.addEventListener("pointerdown", (event) => {
      if (!event.isPrimary || event.button !== 0) return;
      this.#drag = {id: event.pointerId, x: event.offsetX, y: event.offsetY, moved: false};
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
      const drag = this.#drag;
      if (!drag || drag.id !== event.pointerId) return;
      // offsetX/Y can start fractional. Ignore pointer jitter before a drag.
      if (!drag.moved && Math.hypot(event.offsetX - drag.x, event.offsetY - drag.y) < 4) return;
      drag.moved = true;
      const scale = this.#scale();
      this.#east -= (event.offsetX - drag.x) / scale;
      this.#north += (event.offsetY - drag.y) / scale;
      drag.x = event.offsetX;
      drag.y = event.offsetY;
      if (!this.#frame) this.#frame = requestAnimationFrame(() => {
        this.#frame = 0;
        this.draw();
      });
    });
    canvas.addEventListener("pointerup", (event) => {
      const drag = this.#drag;
      if (!drag || drag.id !== event.pointerId) return;
      this.#drag = undefined;
      if (!drag.moved) this.#pick(event.offsetX, event.offsetY);
    });
    canvas.addEventListener("lostpointercapture", () => { this.#drag = undefined; });
  }

  connect() {
    this.#observer.observe(this.#canvas);
  }

  disconnect() {
    this.#observer.disconnect();
    this.clear();
  }

  /** @param {Routes} routes @param {Coordinate | undefined} home @param {boolean} refit */
  setRoutes(routes, home, refit) {
    const origin = home ?? Object.values(routes).find((route) => route.length)?.[0]?.[0];
    this.#hasHome = Boolean(home);
    this.#heat = [];
    this.#routes = origin ? Object.fromEntries(Object.entries(routes).map(([id, segments]) =>
      [id, segments.map((segment) => segment.map((point) => projectFromHome(point, origin)))]
    )) : {};
    if (refit) this.fit();
    else this.draw();
  }

  /** @param {HeatSample[]} samples @param {Coordinate | undefined} home @param {boolean} refit */
  setHeat(samples, home, refit) {
    /** @type {Coordinate | undefined} */
    const origin = home ?? (samples.length ? [samples[0][0], samples[0][1]] : undefined);
    this.#hasHome = Boolean(home);
    this.#routes = {};
    this.#heat = origin ? samples.map(([latitude, longitude, meters]) =>
      [...projectFromHome([latitude, longitude], origin), meters]
    ) : [];
    if (refit) this.fit();
    else this.draw();
  }

  clear() {
    cancelAnimationFrame(this.#frame);
    this.#frame = 0;
    this.#routes = {};
    this.#heat = [];
    this.#drawn.clear();
    this.#drag = undefined;
    this.#hasHome = false;
    this.#canvas.width = 0;
    this.#canvas.height = 0;
  }

  fit() {
    this.#east = this.#north = 0;
    let heatRange = 0;
    for (const [east, north] of this.#heat) {
      const distance = Math.hypot(east, north);
      if (distance <= MAX_RANGE_KM) heatRange = Math.max(heatRange, distance);
    }
    this.#range = this.#heat.length ? (heatRange ? Math.max(MIN_RANGE_KM, heatRange) : 5)
      : fitRange(Object.values(this.#routes));
    this.draw();
  }

  /** @param {number} factor */
  zoom(factor) {
    this.#range = Math.max(MIN_RANGE_KM, Math.min(MAX_RANGE_KM, this.#range * factor));
    this.draw();
  }

  #scale() {
    return Math.min(this.#canvas.clientWidth, this.#canvas.clientHeight) * 0.38 / this.#range;
  }

  /** @param {number} x @param {number} y */
  #pick(x, y) {
    const ctx = this.#context;
    if (!ctx) return;
    ctx.save();
    ctx.resetTransform();
    ctx.lineWidth = 14;
    const centerX = this.#canvas.clientWidth / 2 - this.#east * this.#scale();
    const centerY = this.#canvas.clientHeight / 2 + this.#north * this.#scale();
    const inside = Math.hypot(x - centerX, y - centerY) <= MAX_RANGE_KM * this.#scale();
    let picked;
    for (const [id, path] of this.#drawn) {
      if (inside && ctx.isPointInStroke(path, x, y)) {
        picked = id;
        break;
      }
    }
    ctx.restore();
    this.#select(picked);
  }

  /**
   * Bin visible meters on screen before painting. Normalize to the strongest
   * bin in the current viewport, including the current zoom and filters.
   * @param {CanvasRenderingContext2D} ctx @param {number} centerX
   * @param {number} centerY @param {number} scale @param {number} width @param {number} height
   */
  #drawHeat(ctx, centerX, centerY, scale, width, height) {
    const cellSize = 18;
    const radius = 23;
    /** @type {Map<string, {x: number, y: number, meters: number}>} */
    const bins = new Map();
    let maximum = 0;
    for (const [east, north, meters] of this.#heat) {
      if (Math.hypot(east, north) > MAX_RANGE_KM) continue;
      const x = centerX + east * scale;
      const y = centerY - north * scale;
      if (x < -radius || y < -radius || x > width + radius || y > height + radius) continue;
      const key = `${Math.floor(x / cellSize)}:${Math.floor(y / cellSize)}`;
      const bin = bins.get(key) ?? {x: 0, y: 0, meters: 0};
      bin.x += x * meters;
      bin.y += y * meters;
      bin.meters += meters;
      bins.set(key, bin);
      maximum = Math.max(maximum, bin.meters);
    }
    const ordered = [...bins.values()].sort((a, b) => a.meters - b.meters);
    for (const bin of ordered) {
      if (!bin.meters) continue;
      const x = bin.x / bin.meters;
      const y = bin.y / bin.meters;
      const intensity = Math.sqrt(bin.meters / maximum);
      const hue = 205 * (1 - intensity);
      const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius);
      gradient.addColorStop(0, `hsla(${hue}, 92%, 49%, ${0.25 + 0.6 * intensity})`);
      gradient.addColorStop(1, `hsla(${hue}, 92%, 49%, 0)`);
      ctx.fillStyle = gradient;
      ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
    }
  }

  draw() {
    const canvas = this.#canvas;
    const ctx = this.#context;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!ctx || !width || !height) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const scale = this.#scale();
    const centerX = width / 2 - this.#east * scale;
    const centerY = height / 2 + this.#north * scale;
    this.#drawn.clear();
    ctx.save();
    ctx.beginPath();
    ctx.arc(centerX, centerY, MAX_RANGE_KM * scale, 0, Math.PI * 2);
    ctx.clip();
    if (this.#heat.length) this.#drawHeat(ctx, centerX, centerY, scale, width, height);
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    for (const [id, segments] of Object.entries(this.#routes)) {
      const path = new Path2D();
      for (const segment of segments) {
        for (const [index, [east, north]] of segment.entries()) {
          const x = centerX + east * scale;
          const y = centerY - north * scale;
          if (segment.length === 1) {
            path.moveTo(x + 2.5, y);
            path.arc(x, y, 2.5, 0, Math.PI * 2);
          } else if (index === 0) path.moveTo(x, y);
          else path.lineTo(x, y);
        }
      }
      this.#drawn.set(id, path);
      ctx.lineWidth = 6;
      ctx.strokeStyle = this.#palette.getPropertyValue("--card-background-color").trim() || "#fff";
      ctx.stroke(path);
      ctx.lineWidth = 3;
      ctx.strokeStyle = this.#palette.getPropertyValue("--primary-color").trim() || "#146e5e";
      ctx.stroke(path);
    }
    ctx.restore();
    if (this.#hasHome) {
      ctx.beginPath();
      ctx.arc(centerX, centerY, 6, 0, Math.PI * 2);
      ctx.fillStyle = this.#palette.getPropertyValue("--primary-color").trim() || "#146e5e";
      ctx.fill();
    }
  }
}
