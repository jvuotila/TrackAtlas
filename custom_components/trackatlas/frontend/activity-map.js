/** @typedef {[number, number]} Coordinate Latitude and longitude in degrees. */
/** @typedef {[number, number]} Point East and north in kilometers. */
/** @typedef {Record<string, Coordinate[][]>} Routes Separate segments for each activity. */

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
      this.draw();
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

  /** @param {Routes} routes @param {Coordinate | undefined} home */
  setRoutes(routes, home) {
    const origin = home ?? Object.values(routes).find((route) => route.length)?.[0]?.[0];
    this.#hasHome = Boolean(home);
    this.#routes = origin ? Object.fromEntries(Object.entries(routes).map(([id, segments]) =>
      [id, segments.map((segment) => segment.map((point) => projectFromHome(point, origin)))]
    )) : {};
    this.fit();
  }

  clear() {
    this.#routes = {};
    this.#drawn.clear();
    this.#drag = undefined;
    this.#hasHome = false;
    this.#canvas.width = 0;
    this.#canvas.height = 0;
  }

  fit() {
    this.#east = this.#north = 0;
    this.#range = fitRange(Object.values(this.#routes));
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
