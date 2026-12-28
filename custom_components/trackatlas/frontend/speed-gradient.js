export const SPEED_GRADIENT_GREEN = "#1B8A2A";
export const SPEED_GRADIENT_BACKGROUND = `linear-gradient(to right,
  #0000FF 0%, #0000FF 12.5%, ${SPEED_GRADIENT_GREEN} 25%,
  ${SPEED_GRADIENT_GREEN} 50%, #E6D625 62.5%, #F59E0B 75%,
  #8B0000 87.5%, #8B0000 100%)`;

const BLUE = "#0000FF";
const YELLOW = "#E6D625";
const ORANGE = "#F59E0B";
const DARK_RED = "#8B0000";

/** @param {string} first @param {string} second @param {number} amount */
function interpolate(first, second, amount) {
  const channels = [1, 3, 5].map((index) => {
    const start = Number.parseInt(first.slice(index, index + 2), 16);
    const end = Number.parseInt(second.slice(index, index + 2), 16);
    return Math.round(start + (end - start) * amount).toString(16).padStart(2, "0");
  });
  return `#${channels.join("")}`.toUpperCase();
}

/** @param {number | null | undefined} ratio */
export function speedGradientColor(ratio) {
  if (typeof ratio !== "number" || !Number.isFinite(ratio)) return SPEED_GRADIENT_GREEN;
  if (ratio < 0.5) return BLUE;
  if (ratio < 0.75) return interpolate(BLUE, SPEED_GRADIENT_GREEN, (ratio - 0.5) / 0.25);
  if (ratio <= 1.25) return SPEED_GRADIENT_GREEN;
  if (ratio < 1.5) return interpolate(SPEED_GRADIENT_GREEN, YELLOW, (ratio - 1.25) / 0.25);
  if (ratio < 1.75) return interpolate(YELLOW, ORANGE, (ratio - 1.5) / 0.25);
  if (ratio < 2) return interpolate(ORANGE, DARK_RED, (ratio - 1.75) / 0.25);
  return DARK_RED;
}

/** @param {number} position Normalized horizontal position from 0 to 1. */
export function speedRatioAtPosition(position) {
  if (position < 0.125) return null;
  if (position > 0.875) return Infinity;
  return 0.5 + (position - 0.125) * 2;
}

/** @typedef {[number, number]} MapPoint */
/** @typedef {[number, number, number, number, number, number]} ProjectedSpeedLeg */
/** @typedef {{start: MapPoint, end: MapPoint, index: number, run: RouteEdge[], offset: number, length: number}} RouteEdge */
/** @typedef {{minX: number, minY: number, maxX: number, maxY: number, edge?: RouteEdge, children?: [EdgeBounds, EdgeBounds]}} EdgeBounds */

const MAX_COLOR_SNAP_KM = 0.06;

/** @param {RouteEdge[]} edges @param {number} first @param {number} end @returns {EdgeBounds} */
function indexRouteEdges(edges, first, end) {
  if (end - first === 1) {
    const edge = edges[first];
    const {start: [x1, y1], end: [x2, y2]} = edge;
    return {minX: Math.min(x1, x2), minY: Math.min(y1, y2),
      maxX: Math.max(x1, x2), maxY: Math.max(y1, y2), edge};
  }
  const middle = Math.floor((first + end) / 2);
  const left = indexRouteEdges(edges, first, middle);
  const right = indexRouteEdges(edges, middle, end);
  return {minX: Math.min(left.minX, right.minX), minY: Math.min(left.minY, right.minY),
    maxX: Math.max(left.maxX, right.maxX), maxY: Math.max(left.maxY, right.maxY),
    children: [left, right]};
}

/** @param {EdgeBounds} index @param {number} x @param {number} y */
function snapToRoute(index, x, y) {
  let nearest = MAX_COLOR_SNAP_KM ** 2;
  /** @type {{edge: RouteEdge, fraction: number, offset: number} | undefined} */
  let match;
  /** @param {EdgeBounds} node */
  function visit(node) {
    const dx = Math.max(node.minX - x, 0, x - node.maxX);
    const dy = Math.max(node.minY - y, 0, y - node.maxY);
    if (dx ** 2 + dy ** 2 >= nearest) return;
    if (node.children) {
      for (const child of node.children) visit(child);
      return;
    }
    const edge = node.edge;
    if (!edge) return;
    const [startX, startY] = edge.start;
    const edgeX = edge.end[0] - startX;
    const edgeY = edge.end[1] - startY;
    const fraction = Math.max(0, Math.min(1,
      ((x - startX) * edgeX + (y - startY) * edgeY) / (edge.length ** 2)));
    const distance = (x - startX - fraction * edgeX) ** 2 + (y - startY - fraction * edgeY) ** 2;
    if (distance < nearest) {
      nearest = distance;
      match = {edge, fraction, offset: edge.offset + fraction * edge.length};
    }
  }
  visit(index);
  return match;
}

/**
 * Transfer measured speed to the displayed route, including its bends.
 * Leave a gap when the endpoints cannot be associated with one continuous run.
 * @param {MapPoint[][]} paths @param {ProjectedSpeedLeg[]} legs
 * @param {number} maxEastSpan @returns {ProjectedSpeedLeg[]}
 */
export function alignSpeedLegs(paths, legs, maxEastSpan = Infinity) {
  if (!legs.length) return [];
  /** @type {RouteEdge[]} */
  const edges = [];
  for (const path of paths) {
    /** @type {RouteEdge[]} */
    let run = [];
    let offset = 0;
    for (let point = 1; point < path.length; point++) {
      const start = path[point - 1];
      const end = path[point];
      const east = end[0] - start[0];
      if (Math.abs(east) > maxEastSpan) {
        run = [];
        offset = 0;
        continue;
      }
      const length = Math.hypot(east, end[1] - start[1]);
      if (!length) continue;
      const edge = {start, end, index: run.length, run, offset, length};
      run.push(edge);
      edges.push(edge);
      offset += length;
    }
  }
  if (!edges.length) return [];
  const index = indexRouteEdges(edges, 0, edges.length);
  /** @type {ProjectedSpeedLeg[]} */
  const aligned = [];
  let previousX = NaN;
  let previousY = NaN;
  /** @type {ReturnType<typeof snapToRoute>} */
  let previousMatch;
  for (const [x1, y1, x2, y2, ratio, speed] of legs) {
    const start = x1 === previousX && y1 === previousY ? previousMatch : snapToRoute(index, x1, y1);
    const end = snapToRoute(index, x2, y2);
    previousX = x2;
    previousY = y2;
    previousMatch = end;
    if (!start || !end || start.edge.run !== end.edge.run) continue;
    const distance = end.offset - start.offset;
    // A close crossing can snap to a distant point along the route.
    const originalLength = Math.hypot(x2 - x1, y2 - y1);
    if (distance <= 0 || distance > originalLength * 3 + MAX_COLOR_SNAP_KM) continue;
    for (let edgeIndex = start.edge.index; edgeIndex <= end.edge.index; edgeIndex++) {
      const edge = start.edge.run[edgeIndex];
      const from = edge === start.edge ? start.fraction : 0;
      const to = edge === end.edge ? end.fraction : 1;
      if (to <= from) continue;
      const [edgeX, edgeY] = edge.start;
      const dx = edge.end[0] - edgeX;
      const dy = edge.end[1] - edgeY;
      aligned.push([edgeX + from * dx, edgeY + from * dy, edgeX + to * dx, edgeY + to * dy, ratio, speed]);
    }
  }
  return aligned;
}
