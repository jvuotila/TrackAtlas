export const SPEED_GRADIENT_GREEN = "#1B8A2A";
export const SPEED_GRADIENT_BACKGROUND = `linear-gradient(to right,
  #0000FF 0%, #0000FF 12.5%, ${SPEED_GRADIENT_GREEN} 25%,
  ${SPEED_GRADIENT_GREEN} 50%, #E6D625 62.5%, #F59E0B 75%,
  #DC2626 87.5%, #8B0000 87.51%, #8B0000 100%)`;

const BLUE = "#0000FF";
const YELLOW = "#E6D625";
const ORANGE = "#F59E0B";
const RED = "#DC2626";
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
  if (ratio <= 2) return interpolate(ORANGE, RED, (ratio - 1.75) / 0.25);
  return DARK_RED;
}

/** @param {number} position Normalized horizontal position from 0 to 1. */
export function speedRatioAtPosition(position) {
  if (position < 0.125) return null;
  if (position > 0.875) return Infinity;
  return 0.5 + (position - 0.125) * 2;
}
