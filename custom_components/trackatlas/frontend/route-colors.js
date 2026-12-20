/** Shared route palette. Existing six-digit colors remain valid. */
export const RED_ROUTE_COLOR = "#E53935";
export const routeColors = Object.freeze([
  "#2563EB", RED_ROUTE_COLOR, "#F57C00", "#9333EA", "#16A34A", "#EC4899",
  "#06B6D4", "#EAB308", "#4338CA", "#00897B", "#84CC16", "#B45329",
]);
export const DEFAULT_ROUTE_COLOR = routeColors[0];

/** @param {unknown} color @returns {string} */
export function routeColor(color) {
  return typeof color === "string" && /^#[0-9a-f]{6}$/i.test(color)
    ? color : DEFAULT_ROUTE_COLOR;
}
