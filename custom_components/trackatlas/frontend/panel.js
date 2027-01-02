import { routeColors, DEFAULT_ROUTE_COLOR, routeColor } from "./route-colors.js";
import { ActivityMap, DEFAULT_HEATMAP_END, DEFAULT_HEATMAP_START, DEFAULT_HEATMAP_STYLE, heatmapPalette, supportsBasemap } from "./activity-map.js";
import { SPEED_GRADIENT_BACKGROUND, speedRatioAtPosition } from "./speed-gradient.js";
import { createPosterIcon, formatMapDuration, openPosterDialog } from "./poster.js";
import { PANEL_LAYOUT_STYLES } from "./panel-layout.js";

/** @typedef {{language: string, user?: {id: string, is_admin?: boolean}, config?: {language?: string, latitude?: number, longitude?: number, location_name?: string}, fetchWithAuth(path: string, options?: RequestInit): Promise<Response>}} HomeAssistant */
/** @typedef {"loading" | "uninitialized" | "locked" | "unlocked" | "unavailable"} State */
/** @typedef {{activity_count: number, distance_m: number | null, distance_count: number,
 * moving_time_s: number | null, moving_time_count: number}} ReportAmounts */
/** @typedef {ReportAmounts & {id: string | null, name: string | null, value?: number | null,
 * activity_id?: string | null, activity_name?: string | null}} UsageReportRow */
/** @typedef {{categories: {id: string, name: string}[], tags: {id: string, name: string}[],
 * equipment_options: {id: string, name: string}[], category: string | null,
 * tag: string | null, equipment: string | null, years: string[], months: string[],
 * periods: string[], period: string | null,
 * undated_count: number, totals: ReportAmounts, rows: UsageReportRow[]}} UsageReport */
const MAX_GPX_BYTES = 16 * 1024 * 1024;
const MAX_BATCH_FILES = 500;
const MAX_ARCHIVE_BYTES = 64 * 1024 * 1024;
const VISIBLE_IMPORT_FILES = 3;
const NEUTRAL_IMPORT_OUTCOMES = new Set([
  "importWaiting", "importSkipped", "imported", "attached", "duplicate", "normalized_duplicate",
  "duplicate_check_pending",
]);
const SPEED_FILTER_STEP_KMH = 5;
const DEFAULT_TOP_SPEED_DISPLAY_LIMIT = 120;
const routeIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <circle cx="6" cy="6" r="2"/><circle cx="18" cy="18" r="2"/>
  <path d="M8 6h8a3.5 3.5 0 0 1 0 7h-8a2.5 2.5 0 0 0 0 5h8"/>
</svg>`;
const windingRoadIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="M4 22c0-7 12-5 12-10 0-3-8-2-8-5 0-2 2-3 5-5M10 22c0-4 12-4 12-10 0-5-8-5-8-6 0-1 2-2 5-4"/>
  <path d="M7 21c.2-1 .9-1.6 1.8-2.2m4.2-2.1 2.2-1.1m3.3-3.1c.3-1-.1-1.9-.8-2.4m-4.3-2.8c-1.4-.5-2.6-.9-2.4-1.9"/>
</svg>`;
const roadProfileLabels = /** @type {const} */ ({
  pending: "roadQueuePending", auto: "roadMatchAuto", motorcycle: "roadMatchMotorcycle",
  bicycle: "roadMatchBicycle", never: "roadQueueNever",
});
/** @typedef {keyof typeof roadProfileLabels} RoadProfile */
/** @typedef {{id: string, name: string, profile: RoadProfile, retry: boolean,
 * categories: {id: string, name: string}[]}} RoadCandidate */
const categoryIcons = /** @type {const} */ ({
  motorcycle: ['<circle cx="5" cy="17" r="3"/><circle cx="19" cy="17" r="3"/><path d="m5 17 4-6h5l-3 6H5m14 0L15 7h3m-9 4L7 9H4"/>'],
  running: ['<path d="M8 5h4l2 5 5 3c2 1 3 2 3 4H7v-4l1-8Zm-1 9h15m-10-6 2 2m-3 0 2 2M2 9h3m-4 4h4m-3 4h3"/>'],
  walking: ['<path d="M3 9h5l3-3 3 5 5 2c2 .7 3 1.8 3 4H2v-3l1-5Zm-1 5h18m-9-5 2 2m-4 0 2 2"/>'],
  hiking: ['<path d="M3 4h8v6l7 3c2 .5 4 2 4 4v2h-4v-1h-4v1h-4v-1H6v1H2v-4l1-11Zm-1 11h18M7 7h4m-4 3h4"/>'],
  cycle: ['<circle cx="5" cy="17" r="3.5"/><circle cx="19" cy="17" r="3.5"/><path d="M5 17l4-7 4 7H5m8 0 3-7H9m10 7L15 6h3M7 8h4"/>'],
  velomobile: ['<path d="M2 16c1-3 4-4 7-5l2-4h5l3 5c2 1 3 2 3 4H2Zm7-5h10m-7-4 1 4"/><circle cx="6" cy="17" r="2"/><circle cx="18" cy="17" r="2"/>'],
  canoe: ['<path d="M2 12c5 3 15 3 20 0l-2 4a3 3 0 0 1-3 2H7a3 3 0 0 1-3-2l-2-4Zm13-8-5 9m-3 3 2-4 3 2-2 4z"/>'],
  swim: ['<path d="M2 15c2-2 3-2 5 0s3 2 5 0 3-2 5 0 3 2 5 0M2 20c2-2 3-2 5 0s3 2 5 0 3-2 5 0 3 2 5 0M5 12l5-4 4 4m-4-4 3-4"/><circle cx="18" cy="8" r="2"/>'],
  ski: ['<path d="m4 20 13-9 3-3m-8 12 9-6M5 18l7-9m-2 2 4 2m-2-4-4 6m8-3 3 7"/><circle cx="14" cy="5" r="2"/>'],
  "ice-skate": ['<path d="M5 4h7v7l6 2c2 1 3 2 3 4H4v-4l1-9Zm3 13v3m8-3v3M2 20h17l3-2M9 7h3M9 10h3"/>'],
  snowshoe: ['<ellipse cx="12" cy="12" rx="5" ry="10" transform="rotate(24 12 12)"/><path d="m8 20 8-16M8 7l9 4M7 11l9 4m-10 0 8 4"/>'],
  golf: ['<path d="M11 18V3l8 3-8 3M5 21c-3-1-2-3 2-4m9 0c4 1 5 3 2 4H5"/><circle cx="7" cy="13" r="1"/>'],
  "disc-golf": ['<path d="M13 21h7m-3-1V5m-4 1h8m-7 1 1 6m5-6-1 6m-7 1h10l-2 4h-6z"/><ellipse cx="6" cy="10" rx="4" ry="1.5" transform="rotate(-20 6 10)"/>'],
});

/** @param {string | null | undefined} icon */
function categoryIconMarkup(icon) {
  if (!icon || !Object.hasOwn(categoryIcons, icon)) return routeIcon;
  const [drawing] = categoryIcons[/** @type {keyof typeof categoryIcons} */ (icon)];
  return `<svg viewBox="0 0 24 24" data-category-icon="${icon}" aria-hidden="true">${drawing}</svg>`;
}

/** @param {HTMLElement} target @param {string | null | undefined} icon */
function prependCategoryIcon(target, icon) {
  const symbol = document.createElement("span");
  symbol.className = "category-symbol";
  symbol.innerHTML = categoryIconMarkup(icon);
  target.prepend(symbol);
}

/** @param {number} rating */
function ratingStars(rating) {
  return "★".repeat(rating) + "☆".repeat(5 - rating);
}

/** @param {number} rating @param {typeof messages.en} text */
function ratingDescription(rating, text) {
  return rating ? text.ratingOutOfFive.replace("{rating}", String(rating)) : text.unrated;
}

/** @param {number} rating */
function starRow(rating) {
  const row = document.createElement("span");
  row.className = "rating-stars";
  row.textContent = ratingStars(rating);
  return row;
}

const uploadIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10z"/>
  <path d="M13 3v7h7m-8 7v-5m-2 2 2-2 2 2"/>
</svg>`;
const clockIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>
</svg>`;
const gearIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="m10 3-.8 2.4-2 .9-2.3-.9-1.6 2.8 1.7 1.9v2.3l-1.7 1.9 1.6 2.8 2.3-.8 2 .9.8 2.4h3.2l.8-2.4 2-.9 2.3.8 1.6-2.8-1.7-1.9v-2.3l1.7-1.9-1.6-2.8-2.3.9-2-.9L13.2 3z"
    transform="translate(.4 .7)"/><circle cx="12" cy="12" r="3"/>
</svg>`;
const speedometerIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="M4 19a9 9 0 1 1 16 0M12 14l4-4M7 14H6m6-6V7m5 7h1"/><circle cx="12" cy="15" r="1"/>
</svg>`;
const caloriesIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="M12 22c4 0 7-3 7-7 0-3-1-5-3-7 0 3-2 4-2 4 0-5-2-8-4-10 0 6-5 8-5 13 0 4 3 7 7 7z"/>
</svg>`;
const pulseIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="M2 12h5l3-7 4 14 3-7h5"/>
</svg>`;
const powerIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="M13 2 4 14h7l-1 8 10-12h-7l1-8z"/>
</svg>`;
const temperatureIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0zM12 9v8"/><circle cx="12" cy="17" r="1"/>
</svg>`;
const broomIcon = `<svg viewBox="0 0 24 24" aria-hidden="true">
  <path d="m18 3-7 9m-3 0 4 3m-4-3c-2 0-4 3-6 7l7 2c2-2 4-5 3-6ZM5 20l2-4m1 5 2-3"/>
</svg>`;

/** @typedef {{id: string, filename: string, name?: string, revision: number, metrics_ready: boolean,
 * distance_m: number | null, elapsed_us: number | null, gpx_date?: string | null, effective_date?: string | null,
 * effective_order?: [number, string, string],
 * rating?: number | null, favorite?: boolean, category_icon?: string, category_icons?: Record<string, string>, route_color?: string,
 * labels?: Record<ClassificationKind, string[]>}} GPXFile */
/** @typedef {[number, number, number, number, number, number]} SpeedGradientLeg */
/** @typedef {[number, number]} ElevationProfilePoint */
/** @typedef {ElevationProfilePoint[]} ElevationProfilePath */
/** @typedef {{gain_m: number, loss_m: number, distance_m: number | null,
 * profile: ElevationProfilePath[], coordinates?: [number, number][][],
 * times?: ([number, number] | null)[][]}} ElevationResult */
/** @typedef {{average?: number, maximum?: number, paths: [number, number][][], coordinates?: ([number, number] | null)[][], timing?: ProfileTiming}} TCXSensor */
/** @typedef {{position: number, value: number, coordinate?: [number, number], instant?: number, timeRun?: number}} ProfileSample */
/** @typedef {{number: number, distance_m?: number, elapsed_us?: number, averages?: Record<string, number>}} TCXLap */
/** @typedef {{duration_s: number, sensors: Record<string, TCXSensor>, laps: TCXLap[],
 * reported_top_speed_mps?: number,
 * active_calories?: number, estimated_active_calories?: number, total_calories?: number, average_temperature_c?: number, device_name?: string, time_origin_us?: number, timer_intervals_us?: [number, number][], timer_duration_s?: number, chart_intervals_us?: [number, number][]}} TCXDetails */
/** @typedef {TCXSensor & {time_origin_us: number, duration_s: number, chart_intervals_us?: [number, number][]}} SpeedProfile */
/** @typedef {Pick<TCXDetails, "time_origin_us" | "duration_s" | "timer_intervals_us" | "timer_duration_s" | "chart_intervals_us">} ProfileTiming */
/** @typedef {Pick<ProfileTiming, "timer_intervals_us" | "timer_duration_s">} ChartTimeline */
/** @typedef {{id: string, filename: string}} AttachedSource */
/** @typedef {{moving_average_kmh: number | null, top_speed_kmh: number | null,
 * moving_time_s?: number, fit_elapsed_s?: number, speed_legs?: SpeedGradientLeg[], speed_profile?: SpeedProfile | null, elevation?: ElevationResult | null, tcx?: TCXDetails, attached_sources?: AttachedSource[]}} ActivitySpeeds */
/** @typedef {"routes" | "heatmap"} MapMode */
/** @typedef {{files: GPXFile[], activity_count: number, library_count?: number, activities_limited: boolean,
 * distance_m: number | null, elapsed_us: number | null, truncated: boolean,
 * routes?: import("./activity-map.js").Routes, route_colors?: Record<string, string>,
 * heat?: import("./activity-map.js").HeatTracks, month_bounds?: [string, string] | null,
 * road_status?: Record<string, Record<string, string>>}} LibraryMap */
/** @typedef {{name: string | null, tracks: number, segments: number, points: number,
 * distance_m: number | null, elapsed_us: number | null, gpx_year: string | null,
 * possible_matches?: {id: string, name: string, format: string, can_attach: boolean}[]}} GPXPreview */

/** @typedef {{name: string, notes: string | null, rating: number | null,
 * favorite: boolean, date_override: string | null, revision: number,
 * associations?: Record<ClassificationKind, string[]>}} ActivityMetadata */
/** @typedef {GPXPreview & {sport: string | null, laps: number,
 * measurements: string[], has_route: boolean}} TCXActivityPreview */
/** @typedef {{format: "tcx" | "fit", activities: TCXActivityPreview[]}} TCXPreview */
/** @typedef {{name: string, outcome: keyof typeof messages.en, preview?: GPXPreview | TCXPreview, file?: File}} ImportRow */

/** @typedef {{category?: string | null, profile?: RoadProfile}} ImportOverride */
/** @typedef {"category" | "equipment" | "tag"} ClassificationKind */
/** @typedef {{kind: ClassificationKind, id: string, name: string, usage_count: number, color?: string, icon?: string, last_used_date?: string | null}} Classification */
/** @typedef {{kind: ClassificationKind, id: string | null, name: string, color?: string | null, icon?: string | null} |
 * {kind: ClassificationKind, id: string, confirmed_usage: number}} ClassificationChange */
/** @typedef {"add" | "remove" | "replace"} BulkOperation */
/** @typedef {{activities: Record<string, number>,
 * operation: BulkOperation, labels_by_kind: Partial<Record<ClassificationKind, string[]>>, confirm: boolean}} BulkEdit */

/** @param {unknown} value @returns {value is SpeedGradientLeg} */
function isSpeedGradientLeg(value) {
  if (!Array.isArray(value) || value.length !== 6) return false;
  for (const part of /** @type {unknown[]} */ (value)) {
    if (typeof part !== "number" || !Number.isFinite(part)) return false;
  }
  return true;
}

/** @param {unknown} value @returns {value is ElevationResult} */
function isElevationResult(value) {
  if (!value || typeof value !== "object") return false;
  const result = /** @type {Record<string, unknown>} */ (value);
  if (!Number.isFinite(result.gain_m) || !Number.isFinite(result.loss_m)
    || (result.distance_m !== null && !Number.isFinite(result.distance_m))
    || !Array.isArray(result.profile) || result.profile.length === 0) return false;
  const profile = result.profile;
  const validProfile = profile.every((path) => Array.isArray(path) && path.length >= 2
    && path.every((point) => Array.isArray(point) && point.length === 2
      && point.every((coordinate) => typeof coordinate === "number" && Number.isFinite(coordinate))));
  if (!validProfile) return false;
  if (result.coordinates === undefined) return true;
  return Array.isArray(result.coordinates) && result.coordinates.length === profile.length
    && result.coordinates.every((path, index) => Array.isArray(path)
      && path.length === profile[index].length
      && path.every((point) => Array.isArray(point) && point.length === 2
        && typeof point[0] === "number" && Number.isFinite(point[0]) && Math.abs(point[0]) <= 90
        && typeof point[1] === "number" && Number.isFinite(point[1]) && Math.abs(point[1]) <= 180));
}

const classificationKinds = /** @type {const} */ (["category", "equipment", "tag"]);
const MAX_BULK_ACTIVITIES = 1_000;
const MAX_FILTER_LABELS = 50;
const addClassificationLabel = /** @type {const} */ ({
  category: "addCategory", equipment: "addEquipment", tag: "addTag",
});

/** @typedef {{search: string, period: string, anchor: string | null,
 * start: string | null, end: string | null, rating: number | "unrated" | null,
 * favorite: boolean, groups: Record<ClassificationKind, string[]>,
 * missing: ClassificationKind[], rating_range?: [number, number], speed_range?: [number, number]}} ActivityFilters */

const LANGUAGE_CHOICES = /** @type {const} */ ({
  en: "English",
  fi: "Suomi",
  sv: "Svenska",
});
/** @typedef {keyof typeof LANGUAGE_CHOICES} LanguageCode */
/** @param {string} language @returns {language is LanguageCode} */
function isLanguageCode(language) {
  return Object.hasOwn(LANGUAGE_CHOICES, language);
}

/** @param {LanguageCode} code */
function languageFlag(code) {
  const designs = {
    en: '<rect width="24" height="16" fill="#012169"/><path d="M0 0 24 16M24 0 0 16" stroke="#fff" stroke-width="4"/><path d="M0 0 24 16M24 0 0 16" stroke="#c8102e" stroke-width="1.5"/><path d="M12 0v16M0 8h24" stroke="#fff" stroke-width="5"/><path d="M12 0v16M0 8h24" stroke="#c8102e" stroke-width="2.5"/>',
    fi: '<rect width="24" height="16" fill="#fff"/><path d="M8 0v16M0 8h24" stroke="#003580" stroke-width="3"/>',
    sv: '<rect width="24" height="16" fill="#006aa7"/><path d="M8 0v16M0 8h24" stroke="#fecc00" stroke-width="3"/>',
  };
  return `<svg class="language-flag" viewBox="0 0 24 16" aria-hidden="true">${designs[code]}</svg>`;
}

/** @param {LanguageCode} name */
async function loadLanguage(name) {
  const response = await fetch(new URL(`./locales/${name}.json`, import.meta.url));
  if (!response.ok) throw new Error(`Could not load TrackAtlas language resource: ${name}`);
  return /** @type {typeof import("./locales/en.json")} */ (await response.json());
}

const languageCodes = /** @type {LanguageCode[]} */ (Object.keys(LANGUAGE_CHOICES));
const loadedLanguages = await Promise.all(languageCodes.map(loadLanguage))
  .catch((error) => {
    if (!customElements.get("trackatlas-panel")) {
      customElements.define("trackatlas-panel", class extends HTMLElement {
        constructor() {
          super();
          const message = document.createElement("p");
          message.setAttribute("role", "alert");
          message.textContent = "Could not load TrackAtlas language resources. Reload the page. / " +
            "TrackAtlasin kielitiedostoja ei voitu ladata. Lataa sivu uudelleen. / " +
            "Det gick inte att läsa in TrackAtlas språkfiler. Ladda om sidan.";
          this.attachShadow({mode: "open"}).append(message);
        }
      });
    }
    throw new Error("Could not load TrackAtlas language resources.", {cause: error});
  });
const languages = /** @type {Record<LanguageCode, typeof import("./locales/en.json")>} */ (
  Object.fromEntries(languageCodes.map((code, index) => [code, loadedLanguages[index]]))
);
const messages = /** @type {Record<LanguageCode, typeof import("./locales/en.json")["panel"]>} */ (
  Object.fromEntries(languageCodes.map((code) => [code, languages[code].panel]))
);
for (const text of Object.values(messages)) {
  text.gpxHelp = text.gpxHelp.replace("{max}", String(MAX_BATCH_FILES));
  text.import_batch_too_large = text.import_batch_too_large.replace("{max}", String(MAX_BATCH_FILES));
}

/** @param {string} filename @param {string} prefix */
function importDisplayName(filename, prefix) {
  let remaining = prefix.trim();
  if (!remaining) return;
  let stem = filename.replace(/\.(?:gpx|tcx|fit)$/i, "");
  const formats = /** @type {const} */ ([
    ["YYYY-MM-DD", /^\d{4}-\d{2}-\d{2}\s+/],
    ["DD.MM.YYYY", /^\d{2}\.\d{2}\.\d{4}\s+/],
  ]);
  const format = formats.find(([token]) => remaining === token || remaining.startsWith(token + " "));
  if (format) {
    const [token, pattern] = format;
    const date = pattern.exec(stem);
    if (!date) return;
    stem = stem.slice(date[0].length);
    remaining = remaining.slice(token.length).trimStart();
  }
  if (remaining && !stem.startsWith(remaining + " ")) return;
  return stem.slice(remaining.length).trim() || undefined;
}

/** @param {ActivitySpeeds | undefined} speeds @returns {ChartTimeline | undefined} */
function activityChartTimeline(speeds) {
  const recording = speeds?.tcx;
  const recordings = [recording, ...Object.values(recording?.sensors ?? {}).map(sensor => sensor.timing)];
  const explicit = recordings.find(timing => timing?.timer_intervals_us?.length);
  if (explicit) return explicit;
  const inferred = [speeds?.speed_profile, ...recordings].find(timing => timing?.chart_intervals_us?.length);
  return inferred ? {timer_intervals_us: inferred.chart_intervals_us} : undefined;
}

/** @param {ProfileSample[][]} paths @param {ChartTimeline | undefined} recording */
function timerProfile(paths, recording) {
  const intervals = recording?.timer_intervals_us;
  if (!intervals?.length || !paths.some(path => path.some(sample => sample.instant !== undefined))) return undefined;
  let elapsed = 0;
  const timer = intervals.map(([start, end]) => {
    const interval = {start, end, elapsed};
    elapsed += end - start;
    return interval;
  });
  /** @type {ProfileSample[][]} */
  const active = [];
  for (const path of paths) {
    let previousInterval = -1;
    let previousRun;
    /** @type {ProfileSample[]} */
    let run = [];
    for (const sample of path) {
      const instant = sample.instant;
      if (instant === undefined) {
        previousInterval = -1;
        continue;
      }
      let low = 0;
      let high = timer.length;
      while (low < high) {
        const middle = Math.floor((low + high) / 2);
        if (timer[middle].start <= instant) low = middle + 1;
        else high = middle;
      }
      const index = low - 1;
      const interval = timer[index];
      if (!interval || instant > interval.end) {
        previousInterval = -1;
        continue;
      }
      if (index !== previousInterval || sample.timeRun !== previousRun) {
        run = [];
        active.push(run);
      }
      run.push({...sample, position: (interval.elapsed + instant - interval.start) / 1e6});
      previousInterval = index;
      previousRun = sample.timeRun;
    }
  }
  return {paths: active, duration: Math.max(recording?.timer_duration_s ?? 0, elapsed / 1e6)};
}

/** @param {number} microseconds */
function formatDuration(microseconds) {
  const seconds = Math.floor(microseconds / 1e6);
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map((part) => String(part).padStart(2, "0")).join(":");
}

/** @param {number} meters @param {string} language @param {number} [maximumFractionDigits] */
function formatDistance(meters, language, maximumFractionDigits = 2) {
  return new Intl.NumberFormat(language, {
    style: "unit", unit: meters >= 1000 ? "kilometer" : "meter", maximumFractionDigits,
  }).format(meters >= 1000 ? meters / 1000 : meters);
}

/** @param {number | null | undefined} speed @param {typeof messages.en} text @param {string} language */
function formatActivitySpeed(speed, text, language) {
  if (speed === undefined) return text.speedCalculating;
  if (speed === null) return text.unknown;
  return new Intl.NumberFormat(language, {
    style: "unit", unit: "kilometer-per-hour", maximumFractionDigits: 1,
  }).format(speed);
}

/** @param {{distance_m: number | null, elapsed_us: number | null}} values
 * @param {typeof messages.en} text @param {string} language */
function formatMetrics(values, text, language) {
  const distance = values.distance_m === null ? text.unknown : formatDistance(values.distance_m, language);
  const duration = values.elapsed_us === null ? text.unknown : formatDuration(values.elapsed_us);
  return `${text.distance}: ${distance} · ${text.elapsedDuration}: ${duration}`;
}

/** @param {HTMLElement} parent @param {string} title
 * @param {HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement} control */
function addField(parent, title, control) {
  const label = document.createElement("label");
  if (control instanceof HTMLInputElement && control.type === "checkbox") {
    label.className = "consent";
  }
  const caption = document.createElement("span");
  caption.textContent = title;
  label.append(caption, control);
  parent.append(label);
}



/** @param {HTMLElement} parent @param {(ctx: CanvasRenderingContext2D, path: Path2D) => void} stroke */
function appearancePreview(parent, stroke) {
  const canvas = document.createElement("canvas");
  canvas.width = 240;
  canvas.height = 72;
  canvas.setAttribute("aria-hidden", "true");
  parent.append(canvas);
  const path = new Path2D();
  path.moveTo(22, 45);
  path.lineTo(66, 45);
  path.bezierCurveTo(93, 45, 98, 26, 124, 26);
  path.bezierCurveTo(157, 26, 160, 47, 187, 47);
  path.lineTo(218, 47);
  const ctx = canvas.getContext("2d");
  const draw = () => {
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    stroke(ctx, path);
  };
  draw();
  return draw;
}

/** @param {GPXFile | undefined} file */
function hasRecordingDetails(file) {
  return file !== undefined && /\.(?:tcx|fit)$/i.test(file.filename);
}

/** @param {string} template @param {string} filename */
function originalDownloadLabel(template, filename) {
  const format = filename.match(/\.(tcx|fit)$/i)?.[1].toUpperCase() ?? "GPX";
  return template.replace("{format}", format);
}

/** @returns {ActivityFilters} */
function emptyFilters() {
  return {
    search: "", period: "all", anchor: null, start: null, end: null, rating: null,
    favorite: false, groups: {category: [], equipment: [], tag: []}, missing: [],
  };
}

class TrackAtlasPanel extends HTMLElement {
  /** @type {HomeAssistant | undefined} */
  #hass;
  /** @type {State} */
  #state = "loading";
  #error = "";
  #idleMinutes = 15;
  /** @type {number | undefined} */
  #queuedIdleMinutes;
  #transport = "other_http";
  #localHttpEnabled = false;
  #setupLocalHttp = false;
  #request = 0;
  #archiveRequest = 0;
  /** @type {{id: string, modified: number}[]} */
  #archives = [];
  #archiveError = "";
  #archiveDeleting = false;
  #pending = false;
  #closingVault = false;
  /** @type {ImportRow[]} */
  #importResults = [];
  /** @type {number | undefined} */
  #importArchiveCount;
  /** @type {string | undefined} */
  #importRenderKey;
  /** @type {"preview" | "import" | undefined} */
  #batchMode;
  /** @type {File[]} */
  #previewFiles = [];
  /** @type {Set<File>} */
  #skippedImportFiles = new Set();
  /** @type {Map<File, string[]>} */
  #importAttachments = new Map();
  /** @type {Classification[]} */
  #importCategories = [];
  /** @type {Map<File, Record<number, ImportOverride>>} */
  #importOverrides = new Map();
  #importCategory;
  #importNewCategory;
  #importProfile;
  #importMatchNow;
  #importMatching = false;
  #importMatchFailed = false;
  #importList;
  #importOptions;
  /** @type {HTMLElement} */
  #importFooter;
  /** @type {HTMLElement} */
  #importReadyCount;
  #importMore;
  #prefixHelp;
  #confirmImport;
  #importYearTag;
  #importPrefix;
  #filesSection;
  #workspace;
  #mapSurface;
  #basemapConsent;
  #osmAllowed = false;
  #brand;
  #mapShortcuts;
  #mapToolbar;
  #toolbarObserver;
  #map;
  #mapMessages;
  #mapSummary;
  #mapLocation;
  #coordinateFormat = new Intl.NumberFormat("en", {maximumFractionDigits: 5, useGrouping: false});
  /** @type {"auto" | LanguageCode} */
  #languagePreference = "auto";
  /** @type {LanguageCode | undefined} */
  #settingsLanguage;
  #mapActions;
  /** @type {AbortController | undefined} */
  #plannerAbort;
  #plannerActive = false;
  /** @type {AbortController | undefined} */
  #packageInventoryAbort;
  /** @type {AbortController | undefined} */
  #packageUpdatesAbort;
  #packageUpdateCount = 0;
  #packageUpdatesLastCheck = 0;
  /** @type {AbortController | undefined} */
  #softwareVersionsAbort;
  #softwareVersionsTimer = 0;
  #mapClearFiltersButton;
  #mapClearFiltersCount;
  #drawerClose;
  /** @type {HTMLElement | undefined} */
  #drawerOpener;
  /** @type {"" | "left" | "right"} */
  #drawerSide = "";
  #mapLegend;
  /** @type {MapMode} */
  #mapMode = "routes";
  #historyRestorePending = false;
  /** @type {boolean | undefined} Explicit mode selection awaiting persistence. */
  #pendingPlannerPreference;
  #statusRetryPending = false;
  /** @type {LibraryMap | undefined} */
  #mapResult;
  /** @type {number | undefined} */
  /** @type {AbortController | undefined} */
  #mapAbort;
  /** @type {AbortController | undefined} */
  #focusRouteAbort;
  #mapDetailTimer = 0;
  #mapSpeedTimer = 0;
  /** @type {import("./activity-map.js").MapDetail | undefined} */
  #mapDetail;
  #initialRadius = 300;
  #fitTracks = false;
  #framingPending = false;
  /** @type {{radius: number, fit: boolean} | undefined} */
  #queuedFraming;
  /** @type {Map<string, () => Promise<void>>} */
  #queuedSettings = new Map();
  #topSpeedLimitForm;
  #topSpeedLimit = DEFAULT_TOP_SPEED_DISPLAY_LIMIT;
  #topSpeedLimitEnabled = true;
  #heatmapForm;
  /** @type {import("./activity-map.js").HeatmapStyle} */
  #heatmapStyle = DEFAULT_HEATMAP_STYLE;
  #framingSettings;
  #radiusInput;
  #fitInput;
  #mapQualityInput;
  #mapQuality = "balanced";
  #roadSettings;
  #roadUse;
  #roadArea;
  #roadHeading;
  /** @type {RoadCandidate[]} */
  #roadRows = [];
  #roadSelected = new Set(/** @type {string[]} */ ([]));
  /** @type {AbortController | undefined} */
  #roadQueueAbort;
  #roadQueueError = false;
  #roadSavedMatches = 0;
  #roadRemoteActive = false;
  #roadMessage;
  /** @type {boolean | undefined} */
  #roadEnabled;
  /** @type {AbortController | undefined} */
  #roadAbort;
  /** @type {{total: number, done: number, matched: number, unmatched: number, error?: keyof typeof messages.en} | undefined} */
  #roadProgress;
  #mapFailed = false;
  #lockButton;
  #lockPanel;
  #vaultHeading;
  #classificationArea;
  #classificationHeading;
  #reportsArea;
  #reportsHeading;
  /** @type {UsageReport | undefined} */
  #report;
  /** @type {AbortController | undefined} */
  #reportAbort;
  /** @type {"year" | "month"} */
  #reportMode = "year";
  /** @type {"equipment" | "tag" | "highlights"} */
  #reportKind = "equipment";
  /** @type {"distance" | "speed" | "duration" | "elevation"} */
  #reportMetric = "distance";
  /** @type {string | null} */
  #reportCategory = null;
  /** @type {string | null} */
  #reportTag = null;
  /** @type {string | null} */
  #reportEquipment = null;
  /** @type {string | null} */
  #reportPeriod = null;
  /** @type {"name" | "moving_time_s" | "distance_m" | "value"} */
  #reportSort = "distance_m";
  #reportDescending = true;
  #reportError = false;
  /** @type {GPXFile | undefined} */
  #reportTrack;
  /** @type {AbortController | undefined} */
  #reportTrackAbort;
  /** @type {HTMLElement | undefined} */
  #reportTrackOpener;
  #reportTrackError = false;
  /** @type {unknown[] | undefined} */
  #lastReportRender;
  #settingsArea;
  #settingsHeading;
  #settingsForm;
  #settingsControls;
  #changePassphraseForm;
  #recoveryConfigured = false;
  /** @type {string | undefined} */
  #recoverySetupId;
  #recoveryRequest = 0;
  #recoveryBusy = false;
  /** @type {"" | "recoveryEnabled" | "recoveryResetSuccess"} */
  #recoveryNotice = "";
  #recoveryExpired = false;
  #recoveryTimer = 0;
  #backupDialog;
  #backupForm;
  /** @type {AbortController | undefined} */
  #backupAbort;
  #importArea;
  #importHeading;
  #importControls;
  #importMessage;
  #detailHeading;
  #detailCategory;
  #detailDate;
  #mapTrackDetail;
  #mapTrackHeading;
  #mapTrackCategory;
  #mapTrackDate;
  #mapTrackFacts;
  /** @type {{id: string, controller: AbortController, revealed: boolean, values?: ActivitySpeeds} | undefined} */
  #detailSpeeds;
  /** @type {{id: string, revision: number, controller: AbortController, notes?: string | null, failed?: boolean} | undefined} */
  #detailNotes;
  /** @type {HTMLElement | undefined} */
  #profileHoverFigure;
  /** @type {WeakMap<Element, (instant?: number) => void>} */
  #profileCursors = new WeakMap();
  #mapTrackClose;
  #detailContent;
  #detailClose;
  /** @type {"activities" | "import" | "classifications" | "settings" | "reports" | "road-matching"} */
  #area = "activities";
  /** @type {string | undefined} */
  #selectedId;
  #filesHeading;
  #filesMessage;
  #fileList;
  #activitySearch;
  #selectAllControl;
  #selectAllCheckbox;
  #selectAllLabel;
  #clearSelectionsButton;
  /** @type {Set<string>} */
  #activitySelection = new Set();
  /** @type {Map<string, GPXFile>} */
  #selectedActivityFiles = new Map();
  #fileActionMessage;
  #deleteForm;
  #activityFilterAccordion;
  #filterSummary;
  #clearFilterButton;
  #activityFilterCounter;
  #activityFilterChoices;
  #mapFilters = emptyFilters();
  #searchRefreshDeferred = false;
  #filterPopover;
  /** @type {HTMLButtonElement | undefined} */
  #filterAnchor;
  /** @type {AbortController | undefined} */
  #mapChoicesAbort;
  /** @type {AbortController | undefined} */
  #filterAbort;
  #metadataForm;
  #classificationChoices;
  #bulkToolbar;
  #bulkActionLimit;
  #bulkButton;
  #posterButton;
  /** @type {AbortController | undefined} */
  #posterAbort;
  #bulkDeleteButton;
  #bulkDeleteCount;
  #bulkForm;
  /** @type {AbortController | undefined} */
  #bulkAbort;
  #labelForm;
  /** @type {AbortController | undefined} */
  #labelAbort;
  /** @type {AbortController | undefined} */
  #metadataAbort;
  /** @type {AbortController | undefined} */
  #fileActionAbort;
  /** @type {"" | keyof typeof messages.en} */
  #fileActionStatus = "";
  /** @type {GPXFile[]} */
  #files = [];
  /** @type {Set<string>} */
  /** @type {Map<string, boolean>} */
  #periodOverrides = new Map();
  /** @type {"" | "filesLoading" | "filesEmpty" | "filteredEmpty" | "list_failed" | "filters_invalid"} */
  #filesStatus = "";
  /** @type {AbortController | undefined} */
  #filesAbort;
  #refreshFilesPending = false;
  /** @type {AbortController | undefined} */
  #uploadAbort;
  #timer = 0;
  #message;
  #controls;
  #errorMessage;
  #form;
  #policy;

  constructor() {
    super();
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host {
          display: block;
          color: var(--primary-text-color, CanvasText);
          background: var(--primary-background-color, Canvas);
          min-height: 100%;
          font-family: var(--paper-font-body1_-_font-family, system-ui, sans-serif);
        }
        .map-brand { display: flex; align-items: center; flex: none; }
        .map-brand ha-menu-button[narrow] { margin-inline-end: 6px; }
        .brand-card {
          display: flex; align-items: center; gap: 10px; white-space: nowrap;
          box-sizing: border-box; padding-inline-end: 12px; overflow: hidden;
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, #dfe9df); border-radius: 15px;
          box-shadow: var(--ha-card-box-shadow, 0 5px 16px rgb(0 0 0 / 12%));
        }
        .brand-card h1 { font-size: 21px; line-height: 1.15; margin: 0; }
        .brand-icon { display: block; width: 58px; height: 58px; }
        main {
          position: relative; box-sizing: border-box; container: trackatlas-panel / inline-size;
          padding: 84px clamp(16px, 3vw, 40px) clamp(16px, 3vw, 40px);
          overflow-wrap: anywhere;
        }
        main > .map-brand { position: absolute; inset: 12px auto auto 12px; z-index: 1; }
        main:has(.vault-card[aria-labelledby]) {
          display: grid; place-items: center;
          min-block-size: 100dvh; padding-block-start: clamp(16px, 3vw, 40px);
          background: var(--secondary-background-color, Canvas);
        }
        @media (max-height: 650px) {
          main:has(.vault-card[aria-labelledby]) { padding-block-start: 78px; }
        }
        .vault-card[aria-labelledby] {
          box-sizing: border-box;
          padding: clamp(18px, 4vw, 32px);
          inline-size: min(100%, 28rem);
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 20px;
          box-shadow: var(--ha-card-box-shadow, 0 12px 40px rgb(0 0 0 / 12%));
        }
        .vault-card h2 { font-size: 1.5rem; line-height: 1.2; margin: 16px 0 0; }
        .vault-card[aria-labelledby] .vault-status { margin-block: 8px 18px; }
        .vault-icon {
          display: grid; place-items: center; inline-size: 48px; block-size: 48px;
          border-radius: 14px; background: var(--secondary-background-color, Canvas);
          color: var(--primary-color, LinkText);
        }
        .vault-icon svg {
          fill: none; stroke: currentColor; stroke-width: 1.7;
          stroke-linejoin: round; stroke-linecap: round;
        }
        .vault-card[aria-labelledby] #vault-entry input[type="password"] { border-radius: 12px; }
        .vault-card[aria-labelledby] #vault-entry button {
          border-radius: 12px; background: var(--primary-color, ButtonFace);
          color: var(--text-primary-color, ButtonText); font-weight: 650;
        }
        #vault-entry:not([hidden]) + .vault-restore-setup:has(.vault-restore:not([hidden])) {
          margin-block-start: 12px;
        }
        .vault-recovery-options { margin-block-start: 12px; }
        .vault-recovery-options > summary {
          display: flex; align-items: center; gap: 8px; min-block-size: 44px;
          cursor: pointer; color: var(--secondary-text-color, CanvasText);
        }
        .vault-recovery-options > summary::marker { content: ""; }
        .vault-recovery-options > summary::-webkit-details-marker { display: none; }
        .vault-recovery-options > summary::before {
          content: ""; inline-size: 8px; block-size: 8px;
          border-inline-end: 2px solid currentColor; border-block-end: 2px solid currentColor;
          transform: rotate(-45deg);
        }
        .vault-recovery-options[open] > summary::before { transform: rotate(45deg); }
        .vault-recovery-options > summary:focus-visible { outline: 2px solid currentColor; outline-offset: 2px; }
        .vault-recovery-options .vault-restore { display: block; }
        .vault-abandon, .vault-archives, .vault-recovery-reset { display: block; margin-block-start: 12px; }
        .vault-brand, .vault-help { display: none; }
        main:has(.vault-card[data-locked]) {
          background: color-mix(in srgb, var(--primary-background-color, Canvas) 72%, #b4c5a5);
          padding-block: clamp(24px, 5dvh, 48px);
        }
        main:has(> .map-brand > ha-menu-button[narrow]):has(.vault-card[data-locked]) {
          padding-block-start: max(64px, 5dvh);
        }
        main:has(.vault-card[data-locked]) > .map-brand .brand-card { display: none; }
        .vault-card[data-locked] {
          --vault-accent: #087135;
          --vault-input: color-mix(in srgb, var(--card-background-color, Canvas) 89%, #b4c5a5);
          --vault-border: color-mix(in srgb, currentColor 16%, transparent);
          --primary-color: var(--vault-accent);
          inline-size: min(100%, 26.25rem);
          padding: clamp(20px, 6vw, 32px);
          border-color: var(--vault-border);
          box-shadow: var(--ha-card-box-shadow, 0 10px 24px rgb(30 55 35 / 10%));
        }
        .vault-card[data-locked] .vault-icon { background: #e6eee6; color: var(--vault-accent); }
        .vault-card[data-locked] .vault-brand {
          display: block; margin: 24px 0 8px; font-size: .73rem;
          font-weight: 650; letter-spacing: .14em; text-transform: uppercase;
        }
        .vault-card[data-locked] h2 { margin: 0; letter-spacing: -.025em; }
        .vault-card[data-locked] h2:focus { outline: none; }
        .vault-card[data-locked]:has(#vault-entry:not([hidden])) .vault-help {
          display: block; margin: 8px 0 24px; color: var(--secondary-text-color, CanvasText);
        }
        .vault-card[data-locked] .vault-gate .settings-switch,
        .vault-card[data-locked] #vault-entry input[type="password"] {
          background: var(--vault-input); border-color: var(--vault-border); border-radius: 16px;
          min-block-size: 48px; padding-inline: 16px;
        }
        .vault-card[data-locked] #transport { margin-block-end: 22px; }
        .vault-card[data-locked] #vault-entry label { font-size: .875rem; font-weight: 600; gap: 7px; }
        .vault-card[data-locked] #vault-entry input[type="password"] { font-size: 1rem; font-weight: 400; }
        .vault-card[data-locked] #vault-entry input:focus-visible { outline-offset: 1px; }
        .vault-card[data-locked] #vault-entry .vault-unlock {
          display: flex; justify-content: center; align-items: center; gap: 8px;
          inline-size: 100%; min-block-size: 48px; border: 0; border-radius: 16px;
          background: var(--vault-accent); color: #fff;
        }
        .vault-unlock svg {
          inline-size: 16px; block-size: 16px; fill: none; stroke: currentColor;
          stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round;
        }
        .vault-status.quiet {
          position: absolute; inline-size: 1px; block-size: 1px; overflow: hidden;
          clip-path: inset(50%); white-space: nowrap;
        }
        main:has(.map-surface:not([hidden])) {
          padding: 0; min-block-size: 100dvh; container: trackatlas-panel / inline-size;
        }
        .map-surface {
          position: absolute; inset: 0;
          --map-background: color-mix(in srgb, var(--secondary-background-color, #e8eee8) 88%, #9abfa9);
          --map-grid: color-mix(in srgb, var(--primary-text-color, #18372d) 9%, transparent);
          background-color: var(--map-background, #e7eee8);
          background-image: linear-gradient(var(--map-grid, #d6e0d8) 1px, transparent 1px),
                            linear-gradient(90deg, var(--map-grid, #d6e0d8) 1px, transparent 1px);
          background-size: 48px 48px;
        }
        .map-tiles { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
        .map-tiles img { position: absolute; max-width: none; }
        .map-surface[data-mode="heatmap"] {
          --map-background: #172127;
          --map-grid: #27363d;
        }
        .map-surface[data-mode="heatmap"] .map-tiles {
          filter: invert(.88) hue-rotate(180deg) saturate(.68) brightness(.88);
        }
        .map-surface > canvas { position: relative; display: block; width: 100%; height: 100%; touch-action: none; cursor: grab; }
        .map-surface > canvas.route-hover { cursor: pointer; }
        .map-surface > canvas:active { cursor: grabbing; }
        .map-profile-marker {
          position: absolute; z-index: 1; width: 18px; height: 18px;
          box-sizing: border-box; border: 3px solid white; border-radius: 50%;
          background: #167c35; box-shadow: 0 0 0 2px #172127, 0 2px 6px #0008;
          transform: translate(-50%, -50%); pointer-events: none;
        }
        .map-speed-tooltip {
          position: absolute; z-index: 1; pointer-events: none; white-space: nowrap;
          padding: 4px 8px; border-radius: 6px;
          background: var(--card-background-color, Canvas);
          color: var(--primary-text-color, CanvasText);
          box-shadow: 0 2px 6px #0006;
        }
        .map-toolbar {
          position: absolute; inset: 12px 12px auto; z-index: 2;
          display: grid; grid-template-columns: minmax(max-content, 1fr) auto minmax(max-content, 1fr);
          align-items: start; gap: 8px; pointer-events: none;
        }
        .map-shortcuts, .map-ribbon, .map-zoom {
          display: flex; align-items: center; flex-wrap: wrap; gap: 5px;
        }
        .map-shortcuts button, .map-library-controls button, .map-legend-open, .map-ribbon, .map-zoom, .map-summary {
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, #c0d0cc);
          border-radius: 12px; box-shadow: var(--ha-card-box-shadow, 0 4px 16px rgb(0 0 0 / 12%));
        }
        .map-shortcuts { --map-shortcut-gap: 12px; gap: var(--map-shortcut-gap); justify-self: start; }
        .map-library-controls { display: flex; align-items: center; gap: 8px; justify-self: end; }
        .map-library-controls .map-icon-button, .map-legend-open { display: grid; place-items: center; width: 46px; padding: 0; }
        .map-legend-open { flex: none; }
        .map-legend-open[hidden] { display: none; }
        .map-toolbar button, .map-zoom button, .drawer-close, .detail-close { min-height: 44px; }
        .map-library-controls .map-icon-button svg, .map-legend-open svg { width: 22px; height: 22px; }
        .map-library-controls .activity-launcher {
          display: flex; align-items: center; gap: 8px; padding: 4px 11px;
          text-align: start; white-space: nowrap;
        }
        .activity-launcher svg { width: 16px; height: 16px; color: var(--workspace-accent); }
        .activity-launcher::before {
          content: ""; order: 1; width: 7px; height: 7px;
          border-radius: 50%; background: var(--workspace-accent);
        }
        .activity-launcher-label { order: 2; display: grid; gap: 3px; line-height: 1; }
        .activity-launcher-label strong { font-size: .82rem; font-weight: 700; }
        .activity-launcher-label small {
          color: var(--secondary-text-color, CanvasText); font: .6rem/1 ui-monospace, monospace;
          letter-spacing: .06em; text-transform: uppercase;
        }
        .map-toolbar button, .map-ribbon, .map-brand ha-menu-button { pointer-events: auto; }
        .map-ribbons {
          display: flex; justify-content: center; align-items: start;
          flex-wrap: wrap; gap: 8px; min-width: 0;
        }
        .map-mode-controls {
          display: flex; align-items: center; justify-content: center;
          flex-wrap: wrap; gap: 8px; max-width: 100%; min-width: 0;
        }
        .map-ribbon { padding: 4px; justify-content: center; box-sizing: border-box; max-width: 100%; }
        .map-ribbon button { display: flex; align-items: center; gap: 7px; border: 0; }
        .map-ribbon button[hidden] { display: none; }
        @media (max-width: 520px) {
          .map-layers { flex-wrap: nowrap; gap: 3px; }
          .map-layers button { min-width: 0; gap: 4px; padding-inline: 5px; font-size: .75rem; }
          .map-layers button svg { flex: 0 0 16px; width: 16px; height: 16px; }
          .map-layers button span { overflow-wrap: anywhere; }
        }
        .map-surface[data-mode="planner"] :is(.map-shortcuts > button, .map-filters,
          .activity-launcher, .map-information, .map-zoom, .map-attribution,
          .map-tiles, .map-profile-marker, .map-speed-tooltip) { display: none; }
        .map-surface[data-mode="planner"] > canvas { display: none; }
        .route-planner { position: absolute; inset: 0; overflow: hidden; z-index: 0; container-type: size; }
        /* MapLibre loads its own position: relative rule after these styles. */
        .route-planner > .local-map-canvas { position: absolute; inset: 0; }
        .local-map-canvas .maplibregl-canvas-container,
        .local-map-canvas .maplibregl-canvas { touch-action: none; }
        .local-map-panel {
          position: absolute; z-index: 1;
          inset: var(--map-panel-top, 86px) auto auto 12px;
          width: min(360px, calc(100% - 24px)); max-height: calc(100% - var(--map-panel-top, 86px) - 48px);
          overflow: auto; box-sizing: border-box; padding: 8px 12px;
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 12px;
          background: var(--card-background-color, Canvas); color: var(--primary-text-color, CanvasText);
          box-shadow: var(--ha-card-box-shadow, 0 4px 16px #0002);
        }
        .local-map-feature-details {
          color: #172127; max-height: 45vh; overflow: auto; overflow-wrap: anywhere;
        }
        .local-map-feature-details strong { display: block; margin-bottom: 6px; }
        .local-map-detail-row {
          display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
          gap: 8px; padding: 5px 0; border-top: 1px solid #dfe4e0;
        }
        .local-map-detail-row > span:first-child { color: #52605a; }
        .local-map-detail-note { color: #52605a; font-size: .75rem; line-height: 1.4; }

        .local-map-refresh { min-height: 44px; }
        .local-map-panel summary { cursor: pointer; min-height: 44px; align-content: center; }
        .local-map-panel label:not([hidden]) { display: flex; align-items: center; gap: 8px; min-height: 44px; }
        .local-map-panel input { accent-color: var(--primary-color, Highlight); }
        .local-map-panel p { margin: 4px 0; font-size: .8rem; }
        .route-planner {
          --planner-layer-bottom: max(44px, calc(var(--planner-attribution-space, 0px) + 12px),
            calc(env(safe-area-inset-bottom) + 12px));
        }
        .local-map-layer-controls {
          position: absolute; z-index: 2; inset: auto auto var(--planner-layer-bottom) 50%;
          transform: translateX(-50%); display: flex;
          align-items: center; gap: 4px; padding: 6px; box-sizing: border-box;
          max-width: calc(100% - 112px); border: 1px solid var(--workspace-border);
          border-radius: 16px; background: var(--workspace-surface); box-shadow: var(--workspace-shadow);
          color: var(--primary-text-color, CanvasText); font-size: .85rem;
        }
        .local-map-layer-controls > label, .local-map-layer-menu > summary {
          min-height: 44px; padding: 4px 10px; box-sizing: border-box;
          border-radius: 10px; font-weight: 600; cursor: pointer;
        }
        .local-map-layer-controls > label { position: relative; }
        .local-map-layer-controls > label::before {
          content: ""; position: absolute; inset: 10px auto 10px -2px;
          border-inline-start: 1px solid var(--workspace-border);
        }
        .local-map-layer-menu > summary {
          list-style: none; display: flex; align-items: center; gap: 8px;
        }
        .local-map-layer-menu > summary::-webkit-details-marker { display: none; }
        .local-map-layer-menu > summary svg {
          width: 17px; height: 17px; flex: none; fill: none; stroke: currentColor;
          stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round;
        }
        .local-map-layer-menu > summary .map-chevron { width: 12px; height: 12px; }
        .local-map-layer-menu[open] > summary {
          color: var(--workspace-accent); background: var(--workspace-selected);
        }
        .local-map-layer-menu[open] > summary .map-chevron { transform: rotate(180deg); }
        .local-map-layer-popup {
          position: absolute; inset: auto auto calc(100% + 8px) 0;
          width: min(300px, calc(100cqw - 24px));
          max-height: max(64px, calc(100cqh - var(--map-panel-top, 86px) -
            var(--planner-layer-bottom) - var(--planner-layer-height, 58px) - 8px));
          padding: 8px; overflow: auto; overscroll-behavior: contain; box-sizing: border-box;
          border: 1px solid var(--workspace-border); border-radius: 16px;
          background: var(--workspace-surface); box-shadow: var(--workspace-shadow);
        }
        .local-map-layer-controls[hidden], .local-map-layer-controls [hidden] { display: none; }
        .local-map-layer-popup section:not([hidden]) ~ section:not([hidden]) {
          border-top: 1px solid var(--workspace-border); margin-top: 6px; padding-top: 8px;
        }
        .local-map-layer-popup h3 {
          margin: 8px 10px 4px; font-size: .68rem; letter-spacing: .08em;
          text-transform: uppercase; color: var(--secondary-text-color, CanvasText);
        }
        .local-map-layer-controls label {
          display: flex; flex-direction: row-reverse; align-items: center; justify-content: space-between;
          gap: 10px; min-width: 0;
        }
        .local-map-layer-controls label > span { min-width: 0; overflow-wrap: anywhere; }
        .local-map-layer-popup label {
          min-height: 44px; padding: 4px 10px; box-sizing: border-box;
          border-radius: 10px; font-weight: 600; cursor: pointer;
        }
        .local-map-layer-controls input[type="checkbox"] {
          appearance: none; inline-size: 32px; block-size: 18px; flex: none; margin: 0;
          border: 0; border-radius: 999px;
          background: radial-gradient(circle, #fff 0 5px, transparent 6px) left center / 18px 18px no-repeat,
            light-dark(#c5cec5, #59665c);
          cursor: pointer;
        }
        .local-map-layer-controls input[type="checkbox"]:checked {
          background-position: right center; background-color: var(--workspace-action);
        }
        .local-map-layer-controls label:has(input:disabled) {
          color: var(--secondary-text-color, CanvasText); cursor: default;
        }
        .local-map-layer-controls input:disabled { opacity: .48; cursor: default; }
        .local-map-layer-controls input:disabled:checked { background-color: light-dark(#c5cec5, #59665c); }
        .local-map-layer-controls label:has(input:focus-visible) {
          outline: 2px solid var(--workspace-accent); outline-offset: -2px;
        }
        .local-map-layer-controls input:focus-visible { outline: none; }
        .local-map-layer-menu > summary:focus-visible { outline-color: var(--workspace-accent); }
        @media (hover: hover) {
          .local-map-layer-controls label:not(:has(input:disabled)):hover,
          .local-map-layer-menu:not([open]) > summary:hover {
            background: color-mix(in srgb, var(--workspace-surface) 82%, #879179);
          }
          .local-map-layer-menu[open] > summary:hover { background: var(--workspace-tint); }
        }
        @container (max-width: 760px) {
          .local-map-layer-controls {
            width: min(430px, calc(100% - 24px)); max-width: none;
            display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
          }
          .local-map-layer-controls > label::before { display: none; }
          /* Keep attribution at the map edge; raise only navigation above the toolbar. */
          .local-map-canvas .maplibregl-ctrl-bottom-right .maplibregl-ctrl-group {
            margin-bottom: calc(var(--planner-layer-height, 58px) + 32px);
          }
        }
        .local-map-canvas .maplibregl-ctrl-group button { width: 44px; height: 44px; }
        .map-ribbon svg { width: 16px; height: 16px; flex: none; }
        .map-filters .map-chevron { width: 12px; height: 12px; }
        .map-filter-popover {
          box-sizing: border-box; position: absolute; z-index: 2;
          width: min(420px, 100%); max-height: min(65dvh, 440px, var(--map-filter-space, 440px));
          overflow: auto; overscroll-behavior: contain; pointer-events: auto;
          border: 1px solid var(--divider-color, ButtonBorder);
        }
        .map-filter-header {
          position: sticky; inset-block-start: 0; z-index: 1;
          display: flex; align-items: center; gap: 4px; padding: 6px 12px 6px 16px;
          background: var(--workspace-surface); border-bottom: 1px solid var(--workspace-border);
        }
        .map-filter-header h2 { flex: 1; margin: 0; font-size: 1rem; }
        .map-filter-close {
          flex: none; width: 44px; min-height: 44px; padding: 0; display: grid; place-items: center;
          border-color: transparent; background: transparent; font-size: 1.25rem;
        }
        .map-filters .map-clear-filters { width: 44px; padding: 0; justify-content: center; }
        .map-clear-filters svg, .activity-clear-filters svg { width: 18px; height: 18px; }
        .map-filter-popover > div { padding: 14px 16px; min-width: 0; }
        .map-filter-footer {
          margin: 0; padding: 8px 16px; border-top: 1px solid var(--workspace-border);
          color: var(--secondary-text-color, CanvasText); font-size: .75rem;
        }
        .map-filter-popover[data-kind="badges"] {
          width: max-content; min-width: min(420px, 100%); max-width: min(920px, 100%);
        }
        .activity-filter-controls {
          position: relative; display: grid;
          grid-template-columns: minmax(0, 1fr); align-items: start; gap: 4px;
          margin-block: 4px 16px; padding: 4px;
          border: 1px solid var(--workspace-border); border-radius: 16px;
        }
        .activity-filter-controls:has(> .activity-clear-filters:not([hidden])) {
          grid-template-columns: minmax(0, 1fr) auto;
        }
        .activity-clear-filters {
          position: relative; display: grid; place-items: center;
          inline-size: 44px; block-size: 44px; min-block-size: 44px; padding: 0;
          border-radius: 12px; overflow: visible;
        }
        .activity-clear-filters[hidden] { display: none; }
        .activity-clear-filters svg {
          fill: none; stroke: currentColor; stroke-width: 1.8;
          stroke-linecap: round; stroke-linejoin: round;
        }
        .activity-filter-controls .activity-filter-count { inset-inline-end: 0; }
        #activity-filters { border: 0; border-radius: 0; }
        #activity-filters > summary {
          min-block-size: 44px; margin: 0; background: var(--workspace-inset);
          border-radius: 12px;
        }
        #activity-filters > summary[data-active] { background: var(--workspace-tint); }
        #filter-editor { margin-block: 8px 12px; padding-inline: 12px; }
        .activity-filter-choices > fieldset { gap: 12px; }
        .activity-filter-choices .assignment-group + .assignment-group { margin-block-start: 16px; }
        #filter-editor legend { font-weight: 600; margin-block-end: 8px; }
        .bulk-classification-group { margin-block: 8px; }
        .bulk-operation-options { display: flex; gap: 6px; }
        .bulk-operation-choice {
          display: flex; align-items: center; gap: 5px; cursor: pointer;
          min-height: 44px; padding-inline: 8px; border-radius: 999px;
          border: 1px solid var(--workspace-border); background: var(--workspace-inset);
        }
        .bulk-operation-choice:has(:checked) {
          background: var(--workspace-selected); border-color: var(--workspace-accent);
        }
        .bulk-operation-choice input { margin: 0; accent-color: var(--workspace-action); }
        .map-filter-badges { display: flex; flex-wrap: wrap; gap: 8px; }
        .map-filter-badges button {
          display: flex; align-items: center; gap: 8px;
          min-height: 36px; padding: 6px 12px; text-align: start;
          border: 1px solid var(--workspace-border); border-radius: 999px;
          overflow-wrap: anywhere; background: var(--workspace-inset);
        }
        .map-filter-badges button[hidden], label.activity-select-all[hidden] { display: none; }
        .activity-selection-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; }
        .activity-selection-controls .activity-select-all { flex: 1 1 auto; }
        .map-filter-badges[data-filter="category"],
        .map-filter-badges[data-filter="equipment"] {
          display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr));
        }
        .map-filter-badges[data-filter="category"] { grid-template-columns: 1fr; }
        .map-filter-badges[data-filter]:not([data-filter="tag"]) button {
          justify-content: space-between; border-radius: 10px; min-height: 40px;
        }
        .map-filter-choice svg { width: 14px; height: 14px; flex: none; }
        /* Decorations share the button's hit target, including the checkmark. */
        .map-filter-choice :is(svg, .category-symbol, .map-filter-choice-mark) {
          pointer-events: none;
        }
        .map-filter-choice-mark {
          display: grid; place-items: center; flex: none; width: 16px; height: 16px;
          margin-inline-start: auto; border: 1px solid var(--workspace-border); border-radius: 4px;
        }
        .map-filter-choice-mark svg { visibility: hidden; width: 12px; height: 12px; }
        .map-filter-choice[aria-pressed="true"] {
          background: var(--workspace-selected); border-color: var(--workspace-accent);
        }
        .map-filter-choice[aria-pressed="true"] .map-filter-choice-mark {
          color: white; background: var(--workspace-action); border-color: var(--workspace-action);
        }
        .map-filter-choice[aria-pressed="true"] .map-filter-choice-mark svg { visibility: visible; }
        @media (pointer: coarse) {
          .map-filter-badges button { min-height: 44px; }
        }
        .map-filters button[data-active],
        .map-filters button[aria-expanded="true"] {
          background: var(--workspace-tint);
        }
        .map-filter-range { display: grid; justify-items: center; gap: 5px; }
        .map-range-track {
          --range-accent: var(--primary-color, #467bf5);
          --range-start: 0%; --range-end: 100%; --thumb-radius: 10px;
          position: relative; width: 100%; height: 36px;
        }
        .map-range-rail {
          position: absolute; inset: 0 var(--thumb-radius);
          display: flex; align-items: center; cursor: pointer;
        }
        .map-range-rail::before {
          content: ""; width: 100%; height: 5px; border-radius: 5px;
          background: linear-gradient(to right, var(--divider-color, #cdd1d6) var(--range-start),
            var(--range-accent) var(--range-start) var(--range-end),
            var(--divider-color, #cdd1d6) var(--range-end));
        }
        .map-range-track input[type="range"] {
          appearance: none; position: absolute; inset: 0; width: 100%; height: 36px;
          padding: 0; min-height: 0; margin: 0; border: 0; background: transparent;
          outline: 0; pointer-events: none;
        }
        .map-range-track input::-webkit-slider-thumb {
          appearance: none; width: 20px; height: 20px; border-radius: 50%;
          background: var(--range-accent); border: 2px solid var(--card-background-color, Canvas);
          pointer-events: auto; cursor: grab;
        }
        .map-range-track input::-moz-range-thumb {
          box-sizing: border-box; width: 20px; height: 20px; border-radius: 50%;
          background: var(--range-accent); border: 2px solid var(--card-background-color, Canvas);
          pointer-events: auto; cursor: grab;
        }
        .map-range-track input:focus-visible { z-index: 1; }
        .map-range-track input:focus-visible::-webkit-slider-thumb { outline: 2px solid var(--range-accent); }
        .map-range-track input:focus-visible::-moz-range-thumb { outline: 2px solid var(--range-accent); }
        .map-filter-range output {
          border-radius: 6px; padding: 5px 10px; background: var(--secondary-background-color, #edf2fb);
          font-variant-numeric: tabular-nums; font-weight: 600;
        }
        .map-date-fields { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 6px; }
        .map-date-endpoint { display: flex; align-items: center; gap: 3px; }
        .map-date-endpoint input[type="text"] {
          flex: none; inline-size: calc(max(3ch, 1.8em) + 14px); max-inline-size: none;
          padding: 5px 6px; border-radius: 6px; text-align: center; font-variant-numeric: tabular-nums;
        }
        .map-date-endpoint input[type="text"][maxlength="4"] { inline-size: calc(max(5ch, 3.2em) + 14px); }
        .map-shortcuts button[hidden] { display: none; }
        .map-shortcuts button { display: grid; place-items: center; width: 46px; padding: 0; }
        .map-shortcuts svg { width: 22px; height: 22px; }
        .map-toolbar svg {
          fill: none; stroke: currentColor; stroke-width: 1.65;
          stroke-linejoin: round; stroke-linecap: round;
        }
        .map-toolbar button[aria-pressed="true"] { border-color: var(--primary-color, Highlight); }
        .map-zoom { position: absolute; inset: auto 12px 12px auto; padding: 4px; flex-direction: column; }
        .map-zoom button { width: 44px; padding: 0; border: 0; }
        .map-layers button[aria-pressed="true"] {
          background: color-mix(in srgb, var(--primary-color, Highlight) 15%, transparent);
        }
        .map-heat-legend { margin-top: 5px; font-size: .79rem; }
        .map-heat-legend .ramp {
          display: inline-block; width: 52px; height: 7px; margin-inline: 5px;
          border-radius: 8px; background-color: #172127;
          border: 1px solid #57646a;
        }
        .map-heat-legend small { display: block; }
        .map-information {
          position: absolute; inset: auto auto 12px 12px; z-index: 1;
          display: flex; flex-direction: column; align-items: flex-start; gap: 12px;
          width: min(420px, calc(100% - 24px)); max-height: calc(100% - 84px);
          pointer-events: none;
        }
        .map-information > * { pointer-events: auto; }
        .map-summary {
          box-sizing: border-box; flex: none; width: min(100%, calc(100cqw - 78px));
          border-radius: 16px; overflow: hidden;
        }
        .map-summary-home {
          display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 12px 14px;
          overflow-wrap: anywhere;
        }
        .map-summary-home small { color: var(--secondary-text-color, CanvasText); }
        .map-summary-home strong { display: block; margin-top: 2px; font-size: 1.05rem; }
        .map-summary-pin {
          display: grid; place-items: center; flex: none; width: 44px; height: 44px;
          padding: 0; border: 0; border-radius: 10px;
          background: color-mix(in srgb, var(--primary-color, #00796b) 12%, transparent);
        }
        .map-summary-pin svg {
          width: 20px; height: 20px; fill: none; stroke: currentColor;
          stroke-width: 1.65; stroke-linejoin: round; stroke-linecap: round;
        }
        .map-summary-metrics {
          display: grid; grid-template-columns: minmax(0, .75fr) minmax(0, 1fr) minmax(0, 1.65fr); margin: 0;
          padding: 12px 4px; border-top: 1px solid var(--divider-color, ButtonBorder);
        }
        .map-summary-metrics > div { padding: 0 9px; display: flex; flex-direction: column; gap: 4px; }
        .map-summary-metrics > div + div { border-inline-start: 1px solid var(--divider-color, ButtonBorder); }
        .map-summary-metrics dt { font-size: .75rem; color: var(--secondary-text-color, CanvasText); }
        .map-summary-metrics dd {
          order: -1; margin: 0; font-size: 1.05rem; font-weight: 700; font-variant-numeric: tabular-nums;
        }
        .map-summary-metrics dt, .map-summary-metrics dd { overflow-wrap: normal; }
        @container trackatlas-panel (max-width: 450px) {
          .map-summary-metrics { grid-template-columns: minmax(0, .54fr) minmax(0, 1.03fr) minmax(0, 1.68fr); }
          .map-summary-metrics dd { font-size: .77rem; }
          .map-summary-metrics dt { font-size: .65rem; overflow-wrap: anywhere; }
          .map-summary-metrics > div { padding-inline: 3px; }
        }
        .map-heat-legend { padding: 0 14px 10px; }
        .import-options {
          position: relative; display: grid; gap: 6px; margin-block: 14px;
          border-block: 1px solid var(--divider-color, ButtonBorder); padding-block: 12px;
        }
        .gpx-prefix-heading { display: flex; align-items: center; gap: 4px; }
        .gpx-prefix-help {
          display: grid; place-items: center; inline-size: 30px; min-height: 30px; padding: 0;
          border: 0; color: var(--secondary-text-color, CanvasText); background-color: transparent;
        }
        .gpx-prefix-help svg {
          width: 16px; height: 16px; fill: none; stroke: currentColor;
          stroke-width: 1.6; stroke-linecap: round;
        }
        #gpx-prefix-help {
          position: absolute; z-index: 1; inset: 42px 0 auto;
          inline-size: fit-content; max-inline-size: min(100%, 22rem); box-sizing: border-box;
          margin: 0; padding: 10px 12px; font-size: .85rem;
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 10px;
          box-shadow: var(--ha-card-box-shadow, 0 4px 16px rgb(0 0 0 / 16%));
        }
        .import-message { margin: 12px 0 8px; font-size: .875rem; }
        #import-results { display: grid; gap: 8px; padding: 0; margin: 0; list-style: none; }
        .import-file {
          display: grid; gap: 8px; min-width: 0; padding: 10px 11px;
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 10px;
          font-size: .875rem;
        }
        .import-file header { display: flex; align-items: start; justify-content: space-between; gap: 8px; }
        .import-file header small {
          display: block; margin-top: 3px; color: var(--secondary-text-color, CanvasText);
        }
        .import-file-status { margin: 0; font-size: .8125rem; }
        .import-file-badges { display: flex; flex-wrap: wrap; gap: 4px; justify-content: end; }
        .import-file-badges > span {
          padding: 3px 7px; border-radius: 6px; font-size: .75rem; white-space: nowrap;
          background: color-mix(in srgb, #21946a 15%, var(--card-background-color, Canvas));
        }
        .import-file-badges .import-file-year {
          background: color-mix(in srgb, #327fa9 15%, var(--card-background-color, Canvas));
          font-variant-numeric: tabular-nums;
        }
        .import-file-metrics {
          display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px 10px;
          margin: 0; padding-block-start: 7px; border-top: 1px solid var(--divider-color, ButtonBorder);
        }
        .import-file-metrics dt, .import-file-counts {
          font-size: .75rem; color: var(--secondary-text-color, CanvasText);
        }
        .import-file-metrics dd { margin: 2px 0 0; font-weight: 600; font-variant-numeric: tabular-nums; }
        .import-file-counts { margin: 0; }
        .import-more { margin-block-start: 10px; }
        @container (max-width: 330px) {
          .import-file header { flex-wrap: wrap; }
        }
        @media (pointer: coarse) {
          .gpx-prefix-help { inline-size: 44px; min-height: 44px; }
        }
        .map-status:not(:empty) { padding: 8px 14px 10px; }
        .map-attribution {
          position: absolute; inset: auto 12px 4px auto; z-index: 3; padding: 3px 4px;
          font-size: .75rem; text-align: center;
          color: var(--primary-text-color, LinkText); background: var(--card-background-color, Canvas);
        }
        .map-surface:has(.map-attribution:not([hidden])) :is(.map-zoom, .map-information) { bottom: 30px; }
        .basemap-consent {
          box-sizing: border-box; width: min(300px, 100%); padding: 12px;
          min-height: 0; overflow: auto;
          background: color-mix(in srgb, var(--card-background-color, Canvas) 92%, #d74646);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 12px;
          box-shadow: var(--ha-card-box-shadow, 0 4px 16px rgb(0 0 0 / 12%));
        }
        .basemap-consent p { margin: 0 0 8px; }
        .basemap-consent button { width: 100%; }
        .workspace {
          position: absolute; inset: var(--map-panel-top, 76px) 12px 12px auto; z-index: 2;
          box-sizing: border-box; width: min(940px, calc(100% - 24px)); padding: clamp(10px, 2vw, 20px);
          overflow: auto; overscroll-behavior: contain;
          background: var(--primary-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 14px;
          box-shadow: var(--ha-card-box-shadow, 0 8px 32px rgb(0 0 0 / 18%));
        }
        .workspace[data-side="left"] { inset-inline: 12px auto; width: min(520px, calc(100% - 24px)); }
        .workspace[data-area="road-matching"] { width: min(660px, calc(100% - 24px)); }
        .road-panel, .road-panel form, .road-queue-list { display: grid; gap: 12px; }
        .road-panel[hidden], .road-panel [hidden] { display: none; }
        .road-panel p { margin: 0; }
        .road-queue-list { padding: 0; margin: 0; list-style: none; }
        .road-queue-list li {
          display: grid; grid-template-columns: minmax(0, 1fr) minmax(120px, 42%);
          align-items: center; gap: 8px; padding: 8px;
          border: 1px solid var(--workspace-border); border-radius: 10px;
        }
        .road-queue-list label { display: flex; align-items: center; gap: 8px; overflow-wrap: anywhere; }
        .import-classification-options, .import-row-options { display: grid; gap: 8px; }
        .import-possible-matches { display: grid; gap: 6px; padding: 8px; border-radius: 8px; background: var(--ta-inset); }
        .import-possible-matches :is(p, ul) { margin: 0; overflow-wrap: anywhere; }
        .import-possible-matches ul { padding-inline-start: 1.25em; }
        .import-file > label select { width: 100%; }
        .import-possible-matches label { display: flex; align-items: center; gap: 6px; cursor: pointer; }
        .import-classification-options [hidden] { display: none; }
        .import-classification-options :is(input[type="text"], select), .import-row-options select { width: 100%; }
        .road-panel select { min-width: 0; max-width: 100%; }
        .road-queue-list select { width: 100%; }
        .road-queue-list small { display: block; color: var(--secondary-text-color); }
        @media (max-width: 415px) {
          .road-queue-list li { grid-template-columns: minmax(0, 1fr); }
        }
        .workspace[data-area="settings"] { width: min(520px, calc(100% - 24px)); }
        .map-track-detail {
          --map-detail-padding: 16px;
          position: absolute; inset: var(--map-panel-top, 76px) 12px auto auto; z-index: 2;
          box-sizing: border-box; width: min(var(--map-activity-detail-width), calc(100% - 24px));
          max-height: calc(100% - var(--map-panel-top, 76px) - 12px);
          overflow: auto; overscroll-behavior: contain;
          padding: 0 var(--map-detail-padding) var(--map-detail-padding);
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 14px;
          box-shadow: var(--ha-card-box-shadow, 0 8px 32px rgb(0 0 0 / 18%));
        }
        :is(.map-track-detail, .activity-detail) > header {
          position: sticky; inset-block-start: 0; z-index: 2;
          display: flex; align-items: start; gap: 10px; padding-block-end: 8px;
        }
        .map-track-detail > header {
          margin-inline: calc(-1 * var(--map-detail-padding));
          padding: var(--map-detail-padding) var(--map-detail-padding) 8px;
          background: var(--card-background-color, Canvas);
        }
        :is(.map-track-detail, .activity-detail) h2 {
          min-inline-size: 0; margin: 0; font-size: 1.25rem;
          overflow-wrap: anywhere; scroll-margin-block-start: 12px;
        }
        .detail-close { flex: none; width: 44px; padding: 0; }
        .map-track-detail .detail-data { margin-top: 8px; }
        .drawer-header { display: flex; align-items: center; gap: 12px; }
        .drawer-header h2 { flex: 1; min-inline-size: 0; margin: 0; font-size: 1.25rem; }
        .drawer-close { flex: none; margin-inline-start: auto; width: 44px; padding: 0; }
        @container trackatlas-panel (max-width: 1600px) {
          .map-toolbar { grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
          .map-ribbons { grid-column: 1 / -1; grid-row: 2; justify-self: center; }
        }
        @container trackatlas-panel (max-width: 420px) {
          .map-shortcuts { --map-shortcut-gap: 6px; }
          .brand-card { padding-inline-end: 8px; gap: 6px; }
          .brand-card h1 { font-size: 15px; }
          .brand-icon { width: 48px; height: 48px; }
          .map-toolbar { grid-template-columns: minmax(0, 1fr); }
          .map-library-controls { grid-column: 1; grid-row: 2; }
          .map-ribbons { grid-row: 3; }
          .map-ribbon button { padding-inline: 6px; }
        }
        .work-area { margin-block-start: 18px; }
        .work-area h2 { margin: 0 0 12px; font-size: 1.45rem; }
        .activity-grid { display: grid; gap: 16px; }
        .work-card {
          min-inline-size: 0; padding: clamp(12px, 2vw, 20px);
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 12px;
        }
        .activity-list, .activity-list ul {
          list-style: none; padding: 0; margin: 5px 0; display: grid; gap: 4px;
        }
        .activity-search { width: 100%; box-sizing: border-box; margin-block: 8px 4px; }
        :is(.activity-list details, #activity-filters) > summary {
          position: relative; display: block; align-content: center; cursor: pointer;
          box-sizing: border-box; min-block-size: 44px; padding: 8px 34px 8px 12px;
          font-weight: 600; overflow-wrap: anywhere;
        }
        :is(.activity-list details, #activity-filters) > summary::-webkit-details-marker { display: none; }
        :is(.activity-list details, #activity-filters) > summary::after {
          content: ""; position: absolute; inset-inline-end: 15px; inset-block-start: 50%;
          width: 6px; height: 6px;
          border: solid var(--secondary-text-color, CanvasText); border-width: 0 1.5px 1.5px 0;
          transform: translateY(-50%) rotate(-45deg);
        }
        :is(.activity-list details, #activity-filters)[open] > summary::after { transform: translateY(-50%) rotate(45deg); }
        #activity-filters > summary::after { transform: translateY(-50%) rotate(45deg); }
        #activity-filters[open] > summary::after { transform: translateY(-50%) rotate(225deg); }
        .activity-list li:has(> input[type="checkbox"]) {
          display: grid; grid-template-columns: 44px minmax(0, 1fr); align-items: center;
        }
        .activity-list li > input[type="checkbox"] { justify-self: center; width: 20px; height: 20px; }
        .bulk-delete-button {
          position: relative; display: grid; place-items: center;
          inline-size: 44px; min-block-size: 44px; padding: 0; overflow: visible;
          color: var(--error-color, #b42318);
        }
        .bulk-delete-button svg {
          width: 18px; height: 18px; fill: none; stroke: currentColor;
          stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round;
        }
        .bulk-delete-count, .map-filter-count, .activity-filter-count, .map-update-count {
          position: absolute; top: -1px; right: -1px; transform: translate(50%, -50%);
          display: grid; place-items: center; inline-size: 1.25rem; block-size: 1.25rem;
          border-radius: 50%;
          color: white; background: var(--error-color, #b42318);
          font-size: .68rem; font-weight: 600; line-height: 1;
        }
        .map-filters button { position: relative; overflow: visible; }
        .map-filter-count, .activity-filter-count, .map-update-count {
          background: var(--workspace-action); pointer-events: none; z-index: 1;
        }
        .map-clear-filters .map-filter-count { background: #f8c5bd; color: #6d2119; }
        .activity-month > summary { overflow-wrap: anywhere; }
        .activity-month > summary::first-letter { text-transform: uppercase; }
        .activity-group-totals { font-weight: normal; }
        .activity-row {
          display: grid; gap: 5px; text-align: start; inline-size: 100%; padding: 10px 12px;
          border-radius: 8px; overflow-wrap: anywhere; white-space: normal;
        }
        .activity-row[aria-current="true"] {
          border-color: var(--primary-color, Highlight);
          background: var(--secondary-background-color, Canvas);
        }
        .activity-row .row-name { font-weight: 600; }
        .activity-row small, .secondary { color: var(--secondary-text-color, CanvasText); }
        .row-meta { display: block; }
        .activity-detail { display: none; }
        .activity-grid[data-detail] .activity-index { display: none; }
        .activity-grid[data-detail] .activity-detail { display: block; }
        .activity-detail > header {
          padding-block-start: 12px; background: var(--workspace-surface, Canvas);
        }
        .activity-detail-heading { flex: 1; min-inline-size: 0; }
        .activity-detail-category {
          display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 4px;
          color: var(--workspace-accent); font-size: .72rem; font-weight: 700;
          letter-spacing: .12em; line-height: 1.4; text-transform: uppercase;
          overflow-wrap: anywhere;
        }
        .activity-detail-category > span { display: inline-flex; align-items: center; gap: 4px; }
        .activity-detail-date {
          display: block; margin-block-start: 5px;
          color: var(--secondary-text-color, CanvasText); font-size: .875rem;
        }
        .rating-stars { white-space: nowrap; letter-spacing: .06em; line-height: 1.2; }
        .detail-data {
          display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start;
          gap: 12px 16px; margin-block: 14px;
        }
        .detail-data > dl { margin: 0; min-width: 0; }
        .detail-data > :not(.detail-notes) { display: grid; gap: inherit; }
        .detail-data-wide, .detail-notes { grid-column: 1 / -1; }
        .detail-data dd { margin: 3px 0 0; }
        [data-attached-sources] ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
        .activity-source-filename {
          display: inline-flex; align-items: center; box-sizing: border-box; max-inline-size: 100%;
          min-height: 36px; padding: 5px 11px; border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 9px; background: var(--card-background-color, Canvas);
          font-size: .875rem; line-height: 1.25; text-align: start; overflow-wrap: anywhere;
        }
        @media (pointer: coarse) {
          .activity-source-filename { min-height: 44px; }
        }
        .detail-notes dd { white-space: pre-wrap; overflow-wrap: anywhere; }
        .detail-actions, .list-toolbar {
          display: flex; flex-wrap: wrap; gap: 8px;
        }
        .poster-button { display: inline-flex; align-items: center; gap: 8px; }
        .poster-button[hidden] { display: none; }
        .poster-button svg { flex: none; width: 16px; height: 16px; }
        .detail-actions .danger { color: var(--error-color, CanvasText); }
        .classifications-panel, .settings-panel { max-inline-size: 42rem; }
        .classification-collection[aria-pressed="true"] { border-color: var(--primary-color, Highlight); }
        .classification-list { display: grid; gap: 8px; padding: 0; margin: 0; list-style: none; }
        .classification-list li {
          display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
          gap: 8px; padding: 8px; border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 8px; overflow-wrap: anywhere;
        }
        .classification-name-editor { display: grid; gap: 8px; }
        .category-symbol { display: inline-flex; flex: none; vertical-align: middle; }
        .category-symbol svg {
          width: 18px; height: 18px; fill: none; stroke: currentColor;
          stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round;
        }
        .category-color-field { display: grid; gap: 5px; }
        .category-color-picker { position: relative; }
        .category-color-picker > summary {
          display: flex; align-items: center; gap: 8px; width: fit-content;
          min-height: 36px; box-sizing: border-box; padding: 5px 10px;
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 9px; cursor: pointer; font-size: .875rem;
        }
        .category-color-picker > summary::-webkit-details-marker { display: none; }
        .category-color-picker > summary::after {
          content: ""; width: 6px; height: 6px; margin-inline-start: 4px;
          border: solid currentColor; border-width: 0 1px 1px 0; transform: rotate(45deg);
        }
        .category-color-chip {
          display: inline-block; flex: none; box-sizing: border-box;
          inline-size: 15px; block-size: 15px; border-radius: 4px;
          background-color: ${DEFAULT_ROUTE_COLOR};
          border: 1px solid color-mix(in srgb, currentColor 20%, transparent);
        }
        .category-color-panel {
          position: absolute; z-index: 1; inset: calc(100% + 4px) auto auto 0;
          width: min(100%, 19rem); box-sizing: border-box; padding: 8px;
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 10px;
          box-shadow: var(--ha-card-box-shadow, 0 6px 20px rgb(0 0 0 / 18%));
        }
        .category-swatches {
          display: grid; grid-template-columns: repeat(6, minmax(0, 1fr));
          gap: 4px; margin-bottom: 8px;
        }
        .category-swatches button {
          min-height: 0; min-width: 0; aspect-ratio: 1; padding: 0; margin: 0; border-radius: 5px;
          border: 1px solid color-mix(in srgb, currentColor 18%, transparent);
        }
        .category-swatches button[aria-pressed="true"] {
          box-shadow: inset 0 0 0 2px var(--card-background-color, Canvas);
          border-color: currentColor;
        }
        .category-swatches button[aria-pressed="true"]::after {
          content: "✓"; color: white; font-size: 24px; font-weight: bold;
          text-shadow: 0 1px 2px black, 0 -1px 2px black, 1px 0 2px black, -1px 0 2px black;
        }
        .category-swatches button:focus-visible { outline-offset: 2px; }
        .classification-list li strong { display: flex; gap: 8px; align-items: center; }
        @media (pointer: coarse) {
          .category-swatches { grid-template-columns: repeat(6, minmax(0, 1fr)); }
          .category-color-picker > summary { min-height: 44px; }
        }
        .settings-panel:not([hidden]) { display: grid; gap: 12px; min-inline-size: 0; }
        .settings-section { border: 1px solid var(--workspace-border); border-radius: 15px; }
        .settings-section > summary {
          display: flex; align-items: center; gap: 10px; min-block-size: 46px;
          padding: 8px 14px; cursor: pointer; border-radius: inherit; font-weight: 600;
        }
        .settings-section > summary::-webkit-details-marker { display: none; }
        .settings-section > summary svg {
          width: 16px; height: 16px; flex: none; fill: none; stroke: var(--workspace-accent);
          stroke-width: 1.65; stroke-linecap: round; stroke-linejoin: round;
        }
        .settings-section > summary::after {
          content: ""; width: 6px; height: 6px; flex: none; margin-inline-start: auto;
          border: solid var(--secondary-text-color, CanvasText); border-width: 0 1.5px 1.5px 0;
          transform: rotate(45deg);
        }
        .settings-section[open] > summary::after { transform: rotate(225deg); }
        .settings-content { padding: 0 14px 14px; }
        :is(.backup-dialog, .abandon-dialog, .archives-dialog, .recovery-dialog, .recovery-reset-dialog) { width: min(30rem, calc(100vw - 32px)); max-height: 90vh; overflow: auto;
          color: var(--primary-text-color); background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color); border-radius: 15px; }
        :is(.backup-dialog, .abandon-dialog, .archives-dialog, .recovery-dialog, .recovery-reset-dialog)::backdrop { background: rgb(0 0 0 / 60%); }
        :is(.backup-dialog, .abandon-dialog, .archives-dialog, .recovery-dialog, .recovery-reset-dialog) label:not([hidden]) { display: grid; gap: 6px; margin-block: 12px; }
        :is(.backup-dialog, .abandon-dialog, .archives-dialog, .recovery-dialog, .recovery-reset-dialog) :is(input, select) { max-width: 100%; }
        .recovery-key-row { display: flex; align-items: flex-start; gap: 8px; min-inline-size: 0; }
        .recovery-key-value { flex: 1; min-inline-size: 0; overflow-wrap: anywhere; user-select: all; }
        .recovery-copy { display: grid; place-items: center; flex: none; inline-size: 44px; block-size: 44px; padding: 0; }
        .recovery-copy svg { inline-size: 20px; block-size: 20px; fill: none; stroke: currentColor;
          stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
        .recovery-dialog label.recovery-confirmation:not([hidden]) { display: flex; align-items: flex-start; }
        .recovery-confirmation input { flex: none; margin: 3px 0 0; }
        .recovery-setup { margin-block-start: 16px; }
        dialog.archives-dialog {
          box-sizing: border-box; inline-size: min(72rem, calc(100% - 24px));
          max-block-size: calc(100dvh - 24px); padding: 0;
          background: var(--workspace-inset);
          --archive-danger: var(--error-color, light-dark(#b3261e, #ff938b));
        }
        .archives-header {
          position: sticky; inset-block-start: 0; z-index: 1;
          display: flex; align-items: center; gap: 12px;
          justify-content: space-between; padding: 8px clamp(12px, 2vw, 24px);
          background: var(--workspace-surface); border-block-end: 1px solid var(--workspace-border);
        }
        .archives-header h2 { min-inline-size: 0; margin: 0; font-size: 1.2rem; }
        .archives-layout {
          display: grid; align-items: start; gap: clamp(12px, 2vw, 24px);
          padding: clamp(12px, 1.5vw, 20px) clamp(12px, 2vw, 24px);
        }
        @media (min-width: 760px) {
          .archives-layout { grid-template-columns: minmax(0, 1fr) minmax(0, 1.85fr); }
        }
        .archives-card, .archive-selection {
          min-inline-size: 0; padding: clamp(14px, 1.6vw, 20px) clamp(14px, 2vw, 24px);
          border: 1px solid var(--workspace-border); border-radius: 16px;
          background: var(--workspace-surface);
        }
        .archives-card { box-shadow: var(--workspace-shadow); }
        .archive-options {
          display: grid; gap: 8px; min-inline-size: 0; margin: 14px 0 0;
          padding: 0; border: 0;
        }
        .archives-dialog label.archive-option:not([hidden]) {
          display: flex; gap: 10px; align-items: center; margin: 0;
          min-block-size: 44px; padding: 10px;
          border: 1px solid var(--workspace-border); border-radius: 12px;
        }
        .archive-option:has(input:enabled) { cursor: pointer; }
        .archive-option:has(input:checked) {
          border-color: var(--workspace-accent); border-inline-start-width: 4px;
          padding-inline-start: 7px; background: var(--workspace-selected);
        }
        .archive-option:has(input:focus-visible) { outline: 2px solid var(--workspace-accent); outline-offset: 2px; }
        .archive-option input, .archive-confirm input {
          flex: none; inline-size: 18px; block-size: 18px; padding: 0; margin: 0;
          accent-color: var(--workspace-accent);
        }
        .archive-option input:focus-visible { outline: none; }
        .archive-option-body { display: grid; flex: 1; min-inline-size: 0; gap: 5px; }
        .archive-option-heading, .archive-selection-heading {
          display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 4px 8px;
        }
        .archive-option time, .archive-selection time { font-size: .85rem; font-weight: 650; }
        .archive-latest {
          padding: 2px 7px; border-radius: 999px;
          color: var(--workspace-accent); background: var(--workspace-surface); font-size: .7rem;
        }
        .archives-card code, .archive-selection code { font-size: .75rem; overflow-wrap: anywhere; }
        .archives-detail { display: grid; gap: 14px; min-inline-size: 0; }
        .archive-selection { display: grid; gap: 6px; background: var(--workspace-tint); }
        .archive-selection-heading span, .archives-intro {
          color: var(--secondary-text-color, CanvasText); font-size: .85rem;
        }
        .archives-intro { margin: 6px 0 0; }
        .archives-list-heading { margin: 0; font-size: 1rem; }
        .archive-action-heading { display: flex; align-items: center; gap: 10px; }
        .archive-action-heading h3 { margin: 0; font-size: 1.06rem; }
        .archive-action-icon {
          display: grid; place-items: center; flex: none; inline-size: 40px; block-size: 40px;
          border-radius: 12px; color: var(--workspace-accent); background: var(--workspace-tint);
        }
        .archive-action-icon svg, .archive-backup-reminder svg {
          flex: none; inline-size: 19px; block-size: 19px; fill: none; stroke: currentColor;
          stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round;
        }
        .archives-description, .archive-delete-warning {
          margin: 14px 0; color: var(--secondary-text-color, CanvasText); line-height: 1.5;
        }
        .archive-backup-reminder {
          display: flex; gap: 9px; align-items: center; margin: 0 0 18px; padding: 10px 12px;
          background: var(--workspace-tint); border-radius: 10px; font-size: .86rem;
        }
        .archive-backup-reminder svg { color: var(--workspace-accent); }
        .archive-restore-form input[type="password"] {
          box-sizing: border-box; inline-size: 100%; min-block-size: 46px; border-radius: 9px;
          background: var(--workspace-inset); border-color: var(--workspace-border);
        }
        .archives-dialog label.archive-confirm:not([hidden]) {
          display: flex; align-items: flex-start; gap: 9px; font-size: .86rem;
        }
        .archive-delete-form {
          border-color: color-mix(in srgb, var(--archive-danger) 32%, var(--workspace-surface));
        }
        .archive-delete-form :is(.archive-action-heading, .archive-action-icon) { color: var(--archive-danger); }
        .archive-delete-form .archive-action-icon, .archive-delete {
          background: color-mix(in srgb, var(--archive-danger) 9%, var(--workspace-surface));
        }
        .archives-actions {
          display: flex; justify-content: flex-end; margin-block-start: 16px; padding-block-start: 14px;
          border-block-start: 1px solid var(--workspace-border);
        }
        .archives-actions button { min-block-size: 44px; border-radius: 10px; font-weight: 650; }
        .archive-restore.activity-primary { background: var(--workspace-action); color: white; }
        .archive-delete { color: var(--archive-danger); border-color: currentColor; }
        .archives-actions button:disabled { opacity: .48; }
        .archives-status { margin: 0; color: var(--archive-danger); }
        dialog.backup-dialog {
          box-sizing: border-box; inline-size: min(32.5rem, calc(100% - 24px));
          max-block-size: calc(100dvh - 24px); padding: clamp(16px, 4vw, 26px);
          background: var(--workspace-surface); border: 1px solid var(--workspace-border);
          border-radius: 18px; box-shadow: var(--workspace-shadow);
          --primary-color: var(--workspace-accent);
        }
        .backup-dialog-heading {
          display: flex; justify-content: space-between; align-items: center;
          gap: 8px; margin-block-end: 16px;
        }
        .backup-dialog #backup-title { margin: 0; min-inline-size: 0; font-size: 1.4rem; line-height: 1.25; }
        :is(.backup-dialog, .backup-settings) .backup-description {
          margin: 0 0 18px; padding: 12px 14px; border: 1px solid var(--workspace-border);
          border-radius: 11px; background: var(--workspace-tint);
          color: var(--secondary-text-color, CanvasText); font-size: .85rem; line-height: 1.5;
        }
        .backup-dialog label:not([hidden]) {
          min-inline-size: 0; margin: 0 0 14px; gap: 7px;
          font-size: .85rem; font-weight: 600;
        }
        .backup-dialog :is(.backup-file-label, label:focus-within) > span { color: var(--workspace-accent); }
        .backup-dialog :is(input[type="password"], input[type="file"]) {
          box-sizing: border-box; inline-size: 100%; min-inline-size: 0; min-block-size: 46px;
          border: 1px solid var(--workspace-border); border-radius: 9px;
          background: var(--workspace-inset); color: var(--primary-text-color, CanvasText);
        }
        .backup-dialog input[type="file"] { padding: 5px; font: inherit; font-weight: 400; }
        .backup-dialog input[type="file"]::file-selector-button {
          min-block-size: 36px; border-color: transparent; padding: 5px 10px;
          background: var(--workspace-tint); font-weight: 650;
        }
        .backup-dialog input:focus-visible { outline-offset: 2px; }
        .backup-dialog label.backup-use-recovery:not([hidden]) {
          display: flex; align-items: flex-start; gap: 10px; min-block-size: 44px;
          box-sizing: border-box; margin-block: 0 14px; padding: 12px;
          border: 1px solid var(--workspace-border); border-radius: 10px;
          background: var(--workspace-inset);
        }
        .backup-use-recovery input {
          flex: none; inline-size: 18px; block-size: 18px; margin: 0; accent-color: var(--workspace-accent);
        }
        #backup-form [role="status"]:empty { margin: 0; }
        .backup-dialog .detail-actions {
          display: grid; grid-template-columns: minmax(0, max-content) minmax(0, 1fr);
          align-items: start; margin-block-start: 22px; padding-block-start: 16px;
          border-block-start: 1px solid var(--workspace-border);
        }
        .backup-dialog .detail-actions button {
          min-inline-size: 0; max-inline-size: 100%; overflow-wrap: anywhere;
        }
        .backup-dialog .detail-actions button[type="submit"] { justify-self: end; }
        :is(.backup-dialog, .backup-settings) .detail-actions button {
          min-block-size: 44px; padding-inline: 14px; font-weight: 650;
          border-color: var(--workspace-border); border-radius: 9px;
        }
        :is(.backup-dialog, .backup-settings) .detail-actions button.activity-primary {
          background: var(--workspace-action); color: white; border-color: transparent;
        }
        .backup-progress, .recovery-progress { width: 100%; accent-color: var(--primary-color); }
        .backup-progress-wrap:not([hidden]) { margin-block-end: 16px; }
        .map-settings > :not(:first-child) {
          margin-block-start: 14px; padding-block-start: 14px; border-block-start: 1px solid var(--workspace-border);
        }
        .map-settings h3 { margin: 0 0 8px; font-size: .92rem; }
        .settings-policy:has(#transport:not([hidden])) {
          margin-block-end: 14px; padding-block-end: 14px;
          border-block-end: 1px solid var(--workspace-border);
        }
        .settings-policy #transport { margin-block-end: 0; }
        .language-picker { position: relative; }
        .language-trigger {
          width: 100%; min-height: 44px; display: flex; align-items: center;
          justify-content: space-between; gap: 8px; text-align: start; font-size: 1rem;
        }
        .language-label { display: flex; align-items: center; gap: 8px; }
        .language-flag {
          width: 24px; height: 16px; flex: none;
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 2px;
        }
        .language-options {
          position: absolute; z-index: 20; inset-inline: 0; margin-top: 4px;
          box-sizing: border-box; max-height: 320px; overflow-y: auto; padding: 4px;
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 8px;
          box-shadow: 0 4px 12px rgb(0 0 0 / 20%);
        }
        .language-options[data-above] { bottom: calc(100% + 4px); margin-top: 0; }
        .language-options button {
          display: flex; align-items: center; gap: 8px; width: 100%;
          min-height: 44px; border: 0; text-align: start; font-size: 1rem;
        }
        .language-options button[aria-selected="true"] {
          background: var(--secondary-background-color, #e5e5e5);
        }
        #change-passphrase-form {
          margin-block-start: 18px; padding-block-start: 14px;
          border-block-start: 1px solid var(--workspace-border);
        }
        #change-passphrase-form h3 { margin: 0; font-size: .92rem; }
        #change-passphrase-form [role="status"][hidden] + button { margin-block-start: 12px; }
        #change-passphrase-form [role="status"]:not([hidden]) {
          display: flex; align-items: flex-start; gap: 10px; margin: 12px 0;
          padding: 12px; border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 10px; background: var(--secondary-background-color, Canvas);
          color: var(--primary-text-color, CanvasText); font-weight: 600;
        }
        #change-passphrase-form [role="status"]::before {
          flex: none; font-size: 1.15em; line-height: 1.3;
        }
        #change-passphrase-form [data-result="pending"]::before { content: "…"; }
        #change-passphrase-form [role="status"][data-result="success"] {
          border-color: #2e7d32; background: #e8f5e9; color: #145c29;
        }
        #change-passphrase-form [data-result="success"]::before { content: "✓"; }
        #change-passphrase-form [role="status"][data-result="error"] {
          border-color: #b3261e; background: #fce8e7; color: #8b1711;
        }
        #change-passphrase-form [data-result="error"]::before { content: "!"; }
        .vault-card [role="alert"][data-passphrase-uncertain]:not([hidden]) {
          padding: 12px; border: 1px solid #b3261e; border-radius: 10px;
          background: #fce8e7; color: #8b1711; font-weight: 600;
        }
        .map-quality-label { display: grid; gap: 4px; margin-top: 12px; }
        #map-quality-hint { color: var(--secondary-text-color, GrayText); }
        .heatmap-color-fields {
          position: relative; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px;
        }
        .heatmap-color-fields .category-color-picker { position: static; }
        .heatmap-color-fields > :last-child .category-color-panel { inset-inline: auto 0; }
        .appearance-settings [role="status"] { margin: 6px 0 0; }
        .appearance-settings canvas {
          display: block; max-inline-size: 100%; height: auto; border-radius: 9px;
          background: var(--secondary-background-color, Canvas);
        }
        .heatmap-settings canvas { background: #172127; }
        .road-settings p { margin: 6px 0; font-size: .875rem; }
        .road-setup { margin: 8px 0; }
        .road-setup summary { cursor: pointer; min-height: 44px; align-content: center; }
        .road-setup a { color: var(--link-text-color, LinkText); overflow-wrap: anywhere; }
        .road-setup pre { overflow: auto; white-space: pre-wrap; }
        .road-setup ol { padding-inline-start: 24px; }
        .road-setup li + li { margin-top: 8px; }
        .road-settings .detail-actions { align-items: end; margin-top: 8px; }

        @container activity-workspace (min-width: 860px) {
          .activity-grid[data-detail] {
            grid-template-columns: calc(var(--activity-list-width) - 2 * var(--workspace-padding) - 2px) minmax(0, 1fr);
            align-items: start;
          }
          .activity-grid[data-detail] .activity-index { display: block; }
        }
        p { line-height: 1.5; }
        fieldset { display: grid; gap: 12px; min-inline-size: 0; border: 0; padding: 0; }
        label { display: grid; gap: 4px; }
        label.consent { display: flex; align-items: center; min-height: 44px; }
        input:not([type=checkbox]), textarea, select, button {
          font: inherit; color: inherit; background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 6px; min-height: 44px; padding: 6px 12px;
          box-sizing: border-box; max-inline-size: 100%; min-inline-size: 0;
        }
        button {
          min-height: 36px; padding: 5px 11px; border-radius: 9px;
          font-size: .875rem; line-height: 1.25; cursor: pointer;
        }
        button:where(:disabled) { opacity: .6; cursor: default; }
        :is(summary, a[href], input:is([type="checkbox"], [type="radio"]):enabled,
          label:has(> input:is([type="checkbox"], [type="radio"]):enabled)) { cursor: pointer; }
        .workspace fieldset > button { justify-self: start; }
        @media (hover: hover) {
          button:where(:enabled:hover) {
            background-image: linear-gradient(rgb(127 127 127 / 9%), rgb(127 127 127 / 9%));
          }
        }
        @media (pointer: coarse) {
          button { min-height: 44px; }
        }
        input[type="file"]::file-selector-button {
          font: inherit; color: inherit; padding: 5px 9px; margin-inline-end: 8px;
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 7px;
          background: var(--secondary-background-color, Canvas); cursor: pointer;
        }
        :focus-visible { outline: 2px solid var(--primary-color, Highlight); }
        #saved-files-heading:focus-visible { outline: none; }
        #transport { margin: 0 0 16px; }
        #transport p { margin: 0; }
        #transport label.consent { gap: 10px; }
        .gpx-selection-error { margin: 0; color: var(--error-color, #b3261e); }
        .settings-switch {
          display: flex; align-items: center; justify-content: space-between;
          gap: 12px; text-align: start; border-radius: 12px;
          background: var(--secondary-background-color, Canvas);
        }
        .settings-switch:disabled, #transport:disabled .settings-switch { opacity: .6; }
        .settings-switch-track {
          display: flex; align-items: center; flex: none; box-sizing: border-box;
          inline-size: 40px; block-size: 24px; padding: 3px; border-radius: 999px;
          border: 1px solid currentColor;
        }
        .settings-switch-track::before {
          content: ""; inline-size: 16px; block-size: 16px;
          border-radius: 50%; background: currentColor;
        }
        .settings-switch[aria-checked="true"] .settings-switch-track {
          justify-content: flex-end; background: var(--primary-color, Highlight);
          border-color: var(--primary-color, Highlight); color: var(--text-primary-color, HighlightText);
        }
        #activity-editor, #classification-editor, #bulk-editor, #delete-editor, #filter-editor { margin-block: 16px; }
        #activity-editor { padding-inline: 4px; }
        .association-options { max-block-size: 15rem; overflow: auto; }
        .activity-toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-block: 12px; }
        .activity-primary {
          background: var(--primary-color, ButtonFace);
          color: var(--text-primary-color, ButtonText);
        }
        .activity-primary:disabled { opacity: 0.6; }
        .activity-dates {
          min-inline-size: 0; border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 6px; padding: 8px 12px;
        }
        .activity-dates p { margin: 0; }
        #activity-editor .assignment-group { gap: 6px; }
        #activity-editor .assignment-group legend { margin-bottom: 4px; }
        .activity-dates p strong { display: block; }
        #activity-editor .editor-actions { display: flex; flex-wrap: wrap; gap: 8px; }
        #activity-editor legend, #classification-editor legend, #bulk-editor legend, #delete-editor legend { font-weight: bold; margin-bottom: 8px; }
        .activity-name { display: block; }
        :is(.workspace, .map-ribbon, .map-filter-popover, .map-track-detail, .map-library-controls, .archives-dialog, .backup-dialog, .local-map-layer-controls) {
          --workspace-surface: var(--card-background-color, Canvas);
          --workspace-accent: light-dark(#087135, #8bdb9e);
          --workspace-action: #087135;
          --workspace-border: color-mix(in srgb, currentColor 16%, transparent);
          --workspace-inset: color-mix(in srgb, var(--workspace-surface) 94%, #879179);
          --workspace-tint: color-mix(in srgb, var(--workspace-surface) 89%, var(--workspace-accent));
          --workspace-selected: color-mix(in srgb, var(--workspace-surface) 78%, var(--workspace-accent));
          --workspace-shadow: 0 12px 30px -10px rgb(22 46 28 / 25%), 0 2px 6px rgb(0 0 0 / 8%);
        }
        :is(.map-filter-popover, .map-track-detail, .workspace) {
          background: var(--workspace-surface); border-color: var(--workspace-border);
          border-radius: 18px; box-shadow: var(--workspace-shadow);
        }
        .map-filters { border-radius: 16px; gap: max(12px, .75rem); }
        .map-filters button { border-radius: 11px; font-weight: 600; }
        .map-filters button[aria-expanded="true"] .map-chevron { transform: rotate(180deg); }
        .map-filter-range { --primary-color: var(--workspace-accent); }

        .workspace {
          --workspace-padding: clamp(12px, 2vw, 22px);
          padding: 0 var(--workspace-padding) var(--workspace-padding);
        }
        .workspace[data-area="import"] {
          bottom: auto; width: min(460px, calc(100% - 24px));
          max-height: calc(100% - var(--map-panel-top, 76px) - 12px);
        }
        .workspace[data-area="activities"] {
          --activity-list-width: 658px;
          --drawer-header-padding: 16px;
          container: activity-workspace / inline-size;
          width: min(var(--activity-list-width), calc(100% - 24px));
          scroll-padding-block-start: calc(var(--drawer-header-height, 77px) + var(--activity-controls-height, 0px));
        }
        .workspace[data-area="activities"]:has(.activity-grid[data-detail]) {
          width: min(calc(2 * var(--activity-list-width)), calc(100% - 24px));
        }
        @media (min-width: 1280px) {
          .workspace[data-area="activities"] {
            --activity-list-width: min(658px, 50vw);
            max-width: 1000px;
          }
          .workspace[data-area="activities"]:has(.activity-grid[data-detail]) {
            max-width: none;
          }
        }
        @media (prefers-reduced-motion: no-preference) {
          .workspace[data-area="activities"] { transition: width 320ms cubic-bezier(.22, 1, .36, 1); }
          .activity-grid[data-detail] .activity-detail {
            animation: activity-detail-in 240ms ease-out;
          }
          @keyframes activity-detail-in {
            from { opacity: 0; transform: translateX(10px); }
            to { opacity: 1; transform: translateX(0); }
          }
        }
        .workspace > .drawer-header {
          padding: var(--drawer-header-padding, 16px) var(--workspace-padding);
          margin-inline: calc(-1 * var(--workspace-padding));
          border-bottom: 1px solid var(--workspace-border);
        }
        .workspace[data-area="activities"] > .drawer-header {
          position: sticky; inset-block-start: 0; z-index: 3;
          background: var(--workspace-surface);
        }
        .activity-list-controls {
          position: sticky; inset-block-start: var(--drawer-header-height, 77px); z-index: 2;
          box-sizing: border-box;
          max-block-size: max(0px, min(
            calc((var(--drawer-height, 400px) - var(--drawer-header-height, 77px)) * .65),
            calc(var(--drawer-height, 400px) - var(--drawer-header-height, 77px) - 48px)
          ));
          overflow: auto; padding: 12px 12px 8px 4px;
          background: var(--workspace-surface);
          border-block-end: 1px solid var(--workspace-border);
        }
        .drawer-close, .detail-close, .archives-dismiss {
          display: grid; place-items: center; flex: none;
          width: 44px; height: 44px; padding: 0;
          border-color: transparent; border-radius: 9px; background: transparent;
          color: var(--secondary-text-color, GrayText); font-size: 28px; line-height: 1;
        }
        @media (hover: hover) {
          :is(.drawer-close, .detail-close, .archives-dismiss):enabled:hover {
            background: var(--workspace-tint); color: var(--primary-text-color, CanvasText);
          }
        }
        :is(.drawer-close, .detail-close, .archives-dismiss):enabled:active {
          background: var(--workspace-selected); color: var(--primary-text-color, CanvasText);
        }
        :is(.drawer-close, .detail-close, .archives-dismiss):focus-visible {
          outline: 2px solid var(--workspace-accent); outline-offset: 2px;
        }
        .workspace :is(.import-panel, .activity-index > .work-card, .activity-detail) {
          padding: 0; border: 0; background: transparent;
        }
        .workspace :is(.import-panel, .activity-grid) { margin-block-start: 16px; }
        :is(.workspace[data-area="import"], .workspace[data-area="activities"]) .activity-primary {
          background: var(--workspace-action); border-color: var(--workspace-action); color: white;
        }
        .workspace-icon {
          flex: none; display: grid; place-items: center; width: 36px; height: 36px;
          border-radius: 11px; color: var(--workspace-accent); background: var(--workspace-tint);
        }
        .workspace:not([data-area="activities"]) .drawer-activity-icon,
        .workspace:not([data-area="import"]) .drawer-import-icon { display: none; }
        .workspace-icon svg, .gpx-drop svg, .detail-metrics svg {
          width: 18px; height: 18px; fill: none; stroke: currentColor;
          stroke-width: 1.65; stroke-linecap: round; stroke-linejoin: round;
        }
        .gpx-drop {
          display: grid; justify-items: center; gap: 12px; padding: 22px 14px;
          border: 1px dashed var(--workspace-border); border-radius: 14px;
          background: var(--workspace-inset); text-align: center;
        }
        .gpx-drop[data-dragging] {
          border-color: var(--workspace-accent); background: var(--workspace-tint);
        }
        .gpx-drop .workspace-icon { width: 44px; height: 44px; }
        .gpx-drop input[type="file"] {
          position: absolute; width: 1px; min-height: 1px; height: 1px; padding: 0; border: 0;
          clip-path: inset(50%); overflow: hidden;
        }
        .gpx-drop button {
          border-color: var(--workspace-border); border-radius: 11px;
          background: var(--workspace-surface); font-weight: 600;
        }
        #gpx-help { color: var(--secondary-text-color, CanvasText); text-align: center; }
        .import-file {
          border-radius: 14px; border-color: var(--workspace-border); background: var(--workspace-inset);
        }
        .import-file-badges > span { background: var(--workspace-tint); }
        .import-more { border-color: transparent; color: var(--workspace-accent); }

        .activity-list > li > details { border: 1px solid var(--workspace-border); border-radius: 14px; }
        .activity-list > li > details > summary { border-radius: 13px; background: var(--workspace-inset); }
        .activity-list > li > details > ul { padding-inline: 8px; gap: 0; }
        .activity-list > li > details > ul > li + li:has(> .activity-month) {
          border-block-start: 1px solid var(--workspace-border);
        }
        .activity-month > ul { margin-block: 0 8px; }
        .activity-row {
          grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 10px;
          min-height: 44px; padding: 5px 12px; border-radius: 14px;
          background: var(--workspace-inset); border-color: var(--workspace-border);
        }
        .activity-row[aria-current="true"] {
          background: var(--workspace-selected); border-color: var(--workspace-accent);
        }
        .activity-row::after {
          content: ""; width: 6px; height: 6px;
          border-block-start: 1px solid; border-inline-end: 1px solid; transform: rotate(45deg);
        }
        .activity-row[aria-expanded="true"]::after { transform: rotate(225deg); }
        .row-text { display: grid; gap: 2px; min-width: 0; }
        .row-meta { font-size: .79rem; }
        .detail-data { margin-block: 16px; gap: 14px; overflow-wrap: anywhere; }
        .detail-metrics {
          display: grid; gap: 10px; margin-block: 10px 18px;
        }
        .detail-metric-row {
          display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 8rem), 1fr));
          gap: inherit; margin: 0;
        }
        .detail-metric-row:not(:has(> div:not([hidden]))) { display: none; }
        .detail-metric-row > div:not([hidden]) {
          display: grid; justify-items: start; gap: 5px; padding: 12px; min-width: 0;
          border-radius: 14px; background: var(--workspace-inset);
        }
        .detail-metrics dt { color: var(--secondary-text-color, CanvasText); font-size: .8rem; }
        .detail-metrics dd {
          margin: 0; font-size: 1.1rem; font-weight: 700; font-variant-numeric: tabular-nums;
        }
        .detail-metrics svg { color: var(--workspace-accent); }
        .speed-gradient-legend { grid-column: 1 / -1; display: grid; gap: 5px; min-width: 0; }
        .speed-gradient-bar {
          position: relative; block-size: 16px; border: 1px solid var(--workspace-border);
          border-radius: 999px; background-repeat: no-repeat;
        }
        .speed-gradient-bar:focus-visible { outline: 2px solid var(--primary-color, Highlight); outline-offset: 3px; }
        .speed-gradient-tooltip {
          position: absolute; inset-block-start: -30px; z-index: 1; transform: translateX(-50%);
          padding: 3px 7px; border-radius: 6px; background: var(--primary-text-color, CanvasText);
          color: var(--primary-background-color, Canvas); font-size: .75rem; white-space: nowrap;
          pointer-events: none;
        }
        .speed-gradient-labels {
          position: relative; display: flex; justify-content: space-between;
          color: var(--secondary-text-color, CanvasText); font-size: .68rem; font-variant-numeric: tabular-nums;
        }
        .speed-gradient-labels span { text-align: center; white-space: nowrap; }
        .speed-gradient-labels span:first-child { text-align: start; }
        .speed-gradient-labels span:nth-child(2) { position: absolute; left: 37.5%; transform: translateX(-50%); }
        .speed-gradient-labels span:last-child { text-align: end; }
        :is(.elevation-profile, .speed-profile, .tcx-sensor) { position: relative; grid-column: 1 / -1; min-width: 0; margin: 0; }
        :is(.elevation-profile, .speed-profile, .tcx-sensor) figcaption {
          margin-block-end: 6px;
        }
        :is(.elevation-profile, .speed-profile, .tcx-sensor) svg { display: block; inline-size: 100%; block-size: auto; overflow: visible; }
        :is(.elevation-profile, .speed-profile, .tcx-sensor) svg:focus-visible { outline: 2px solid var(--primary-color, Highlight); outline-offset: 3px; }
        .elevation-tooltip {
          position: absolute; inset-block-start: 0; inset-inline-end: 0; z-index: 1;
          padding: 3px 7px; border-radius: 6px; background: var(--primary-text-color, CanvasText);
          color: var(--primary-background-color, Canvas); font-size: .75rem; pointer-events: none;
        }
        .elevation-grid { stroke: var(--divider-color, #cdd1d6); stroke-dasharray: 3 4; }
        .elevation-axis-label {
          fill: var(--secondary-text-color, CanvasText); font-size: 11px;
          font-variant-numeric: tabular-nums;
        }
        .elevation-area { fill: var(--profile-fill, rgb(27 138 42 / 12%)); }
        .profile-average { stroke: #000; stroke-width: 1.5; stroke-dasharray: 6 4; vector-effect: non-scaling-stroke; }
        .elevation-dot { fill: var(--profile-line, #1b8a2a); }
        .elevation-line { fill: none; stroke: var(--profile-line, #1b8a2a); stroke-linecap: round; stroke-linejoin: round; stroke-width: 1.75; }
        .detail-metrics [data-speed="top"] { min-block-size: 1lh; }
        .detail-metric-row > .top-speed-interactive { position: relative; }
        .detail-metrics .top-speed-toggle {
          position: absolute; inset: 0; display: grid; place-items: center;
          padding: 0; border: 0; border-radius: inherit; background: transparent; cursor: pointer;
        }
        .detail-badges { display: flex; gap: 6px; flex-wrap: wrap; }
        .detail-badges > span {
          display: inline-flex; align-items: center; gap: 5px;
          padding: 4px 8px; border-radius: 999px; background: var(--workspace-tint);
        }
        :is(.activity-detail, .map-track-detail) #activity-editor :is(input:not([type="checkbox"]), select, textarea) {
          background: var(--workspace-inset); border-color: var(--workspace-border); border-radius: 10px;
        }
        @container activity-workspace (min-width: 860px) {
          .activity-grid[data-detail] .activity-detail {
            border-inline-start: 1px solid var(--workspace-border); padding-inline-start: 18px;
          }
        }
        [hidden] { display: none; }
      </style>
      <style>${PANEL_LAYOUT_STYLES}</style>
      <main>
        <header class="map-brand">
          <ha-menu-button></ha-menu-button>
          <div class="brand-card">
            <img class="brand-icon" src="${new URL("./trackatlas-icon.png", import.meta.url)}" alt="">
            <h1>TrackAtlas</h1>
          </div>
        </header>
        <section class="vault-card">
          <div class="vault-icon" aria-hidden="true" hidden>
            <svg width="25" height="25" viewBox="0 0 24 24">
              <rect x="4" y="10" width="16" height="11" rx="2"/>
              <path d="M7 10V7a5 5 0 0 1 10 0v3"/><circle cx="12" cy="15.5" r="1"/>
            </svg>
          </div>
          <p class="vault-brand">TrackAtlas</p>
          <h2 id="vault-heading" tabindex="-1" hidden></h2>
          <p role="status" class="vault-status"></p>
          <p class="vault-help"></p>
          <p role="alert" hidden></p>
          <div class="vault-gate">
            <div class="gate-policy"><fieldset id="transport" hidden></fieldset></div>
            <form id="vault-entry" hidden><fieldset></fieldset></form>
            <div class="vault-restore-setup"></div>
            <details class="vault-recovery-options" hidden>
              <summary></summary>
              <button type="button" class="vault-restore" hidden></button>
              <button type="button" class="vault-recovery-reset" hidden></button>
              <button type="button" class="vault-abandon" hidden></button>
              <button type="button" class="vault-archives" hidden></button>
            </details>
            <p class="archive-error" role="alert" hidden></p>
          </div>
        </section>
        <section class="map-surface" hidden>
          <div class="map-tiles" aria-hidden="true"></div>
          <canvas aria-hidden="true"></canvas>
          <section class="route-planner" hidden>
            <div class="local-map-canvas"></div>
            <div class="local-map-panel">
              <details class="local-map-options">
                <summary></summary>
                <details class="local-map-diagnostics" hidden>
                  <summary></summary>
                  <label><input class="local-map-digiroad-coverage" type="checkbox"><span></span></label>
                  <p class="local-map-coverage-note"></p>
                </details>
                <p class="local-map-digiroad-note" hidden></p>
                <p class="local-map-condition-date" hidden></p>
              </details>
              <p class="local-map-status" role="status"></p>
              <p class="local-map-preference-status" aria-live="polite" hidden></p>
              <button type="button" class="local-map-refresh" hidden></button>
            </div>
            <div class="local-map-layer-controls" hidden>
              <details class="local-map-layer-menu">
                <summary>
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 9 5-9 5-9-5 9-5ZM3 12l9 5 9-5M3 16l9 5 9-5"/></svg>
                  <span></span>
                  <svg class="map-chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 15 6-6 6 6"/></svg>
                </summary>
                <div class="local-map-layer-popup">
                  <section>
                    <label><input class="local-map-dark" role="switch" data-planner-layer="dark" type="checkbox"><span></span></label>
                  </section>
                  <section class="local-map-terrain-group" hidden>
                    <h3 class="local-map-terrain-heading"></h3>
                    <label hidden><input class="local-map-hillshade" role="switch" data-planner-layer="hillshade" type="checkbox" checked disabled><span></span></label>
                    <label hidden><input class="local-map-terrain" role="switch" data-planner-layer="terrain" type="checkbox" disabled><span></span></label>
                  </section>
                  <section class="local-map-pavement-group" hidden>
                    <h3 class="local-map-pavement-heading"></h3>
                    <label hidden><input class="local-map-pavement-roads" role="switch" data-planner-layer="pavement_roads" type="checkbox" disabled><span></span></label>
                    <label hidden><input class="local-map-pavement-cycling" role="switch" data-planner-layer="pavement_cycling" type="checkbox" disabled><span></span></label>
                    <label hidden><input class="local-map-pavement-gravel" role="switch" data-planner-layer="pavement_gravel" type="checkbox" disabled><span></span></label>
                  </section>
                  <section class="local-map-fuel-group" hidden>
                    <h3 class="local-map-fuel-heading"></h3>
                    <label><input role="switch" type="checkbox" disabled><span>ABC</span></label>
                    <label><input role="switch" type="checkbox" disabled><span>Neste</span></label>
                    <label><input role="switch" type="checkbox" disabled><span>SEO</span></label>
                    <label><input role="switch" type="checkbox" disabled><span>ST1</span></label>
                  </section>
                  <section class="local-map-outdoor-group" hidden>
                    <h3 class="local-map-outdoor-heading"></h3>
                    <label><input class="local-map-campsites" role="switch" type="checkbox" disabled><span></span></label>
                    <label><input class="local-map-shelters" role="switch" type="checkbox" disabled><span></span></label>
                    <label><input class="local-map-cabins" role="switch" type="checkbox" disabled><span></span></label>
                  </section>
                </div>
              </details>
              <label><input class="local-map-gates" role="switch" data-planner-layer="gates" type="checkbox"><span></span></label>
              <label hidden><input class="local-map-digiroad-condition" role="switch" data-planner-layer="condition" type="checkbox" disabled><span></span></label>
              <label hidden><input class="local-map-speed-limits" role="switch" type="checkbox" disabled><span></span></label>
            </div>
          </section>
          <div class="map-profile-marker" aria-hidden="true" hidden></div>
          <div class="map-speed-tooltip" aria-hidden="true" hidden></div>
          <div class="map-toolbar">
            <div class="map-shortcuts">
              <button type="button" data-map="import" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>
              </button>
              <button type="button" data-map="manage" aria-controls="activity-drawer">
                ${gearIcon}
              </button>
              <button type="button" data-map="road-matching" aria-controls="activity-drawer" hidden>
                ${windingRoadIcon}
              </button>
              <button type="button" data-map="reports" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V10h4v10M10 20V4h4v16M16 20v-7h4v7M2 20h20"/></svg>
              </button>
            </div>
            <div class="map-ribbons">
              <div class="map-ribbon map-filters" role="group">
                <button type="button" data-map="category" aria-controls="map-filter-popover">
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <rect x="3" y="3" width="7" height="7" rx="1.25"/>
                    <rect x="14" y="3" width="7" height="7" rx="1.25"/>
                    <rect x="3" y="14" width="7" height="7" rx="1.25"/>
                    <rect x="14" y="14" width="7" height="7" rx="1.25"/>
                    <path d="M17.5 16v3m-1.5-1.5h3"/>
                  </svg>
                  <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
                  <span class="map-filter-count" aria-hidden="true" hidden></span>
                </button>
                <button type="button" data-map="equipment" aria-controls="map-filter-popover">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="17" r="3.5"/><circle cx="19" cy="17" r="3.5"/><path d="m12 17-2-4 3-4 3 3h3"/><circle cx="15" cy="5" r="1.5"/></svg>
                  <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
                  <span class="map-filter-count" aria-hidden="true" hidden></span>
                </button>
                <button type="button" data-map="tag" aria-controls="map-filter-popover">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4h7l10 10-6 6L3 9z"/><circle cx="7" cy="8" r="1"/></svg>
                  <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
                  <span class="map-filter-count" aria-hidden="true" hidden></span>
                </button>
                <button type="button" data-map="rating" aria-controls="map-filter-popover">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/></svg>
                  <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
                  <span class="map-filter-count" aria-hidden="true" hidden></span>
                </button>
                <button type="button" data-map="date" aria-controls="map-filter-popover">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-14 4h2m3 0h2m3 0h1"/></svg>
                  <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
                  <span class="map-filter-count" aria-hidden="true" hidden></span>
                </button>
                <button type="button" data-map="speed" aria-controls="map-filter-popover">
                  ${speedometerIcon}
                  <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
                  <span class="map-filter-count" aria-hidden="true" hidden></span>
                </button>
                <button type="button" class="map-clear-filters" hidden>
                  ${broomIcon}
                  <span class="map-filter-count" aria-hidden="true"></span>
                </button>
              </div>
              <div class="map-mode-controls">
                <div class="map-ribbon map-layers" role="group">
                  <button type="button" data-map="routes">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <circle cx="6" cy="18" r="2"/><circle cx="18" cy="6" r="2"/>
                      <path d="M8 18h8a3 3 0 0 0 0-6H8a3 3 0 0 1 0-6h8"/>
                    </svg><span></span>
                  </button>
                  <button type="button" data-map="heatmap">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M12 22c-4 0-7-2.9-7-7 0-3.1 2-5.3 4-7 .2 2 1.3 3 2 3 1-2.1 1.4-5.2 1-9 4.7 3.2 7 8.3 7 13 0 4.1-3 7-7 7Z"/>
                      <path d="M12 22a3 3 0 0 1-3-3c0-1.6 1.4-3 3-4.5 1.6 1.5 3 2.9 3 4.5a3 3 0 0 1-3 3Z"/>
                    </svg><span></span>
                  </button>
                  <button type="button" data-map="planner" aria-pressed="false">
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2V5Zm6-2v16m6-14v16"/></svg><span></span>
                  </button>
                </div>
                <button type="button" class="map-icon-button map-legend-open" aria-haspopup="dialog" aria-controls="map-legend-dialog" hidden>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M3 5h5m4 0h9M3 12h5m4 0h9M3 19h5m4 0h9"/>
                    <path d="M3 5h5" stroke-width="3"/><path d="M3 12h5" stroke-width="2.4"/>
                  </svg>
                </button>
              </div>
            </div>
            <div class="map-library-controls">
              <button type="button" class="activity-launcher" data-map="activities" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M8 5h13M8 12h13M8 19h13M3 5h.1M3 12h.1M3 19h.1"/>
                </svg>
                <span class="activity-launcher-label"><strong></strong><small></small></span>
              </button>
              <button type="button" class="map-icon-button" data-map="settings" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M21 5a5 5 0 0 1-6.8 6.8L6 20a2 2 0 0 1-2.8-2.8l8.2-8.2A5 5 0 0 1 18 2.4l-3 3 .8 2.8 2.8.8L21 6Z"/>
                </svg><span class="map-update-count" aria-hidden="true" hidden></span>
              </button>
              <button type="button" class="map-icon-button map-about" aria-haspopup="dialog" aria-controls="map-about-dialog">
                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/></svg>
              </button>
              <button type="button" class="map-icon-button map-lock">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <rect x="4" y="10" width="16" height="11" rx="2"/>
                  <path d="M7 10V7a5 5 0 0 1 10 0v3"/><circle cx="12" cy="15.5" r="1"/>
                </svg>
              </button>
            </div>
            <section id="map-filter-popover" class="map-filter-popover" tabindex="-1" hidden></section>
          </div>
          <div class="map-information">
            <div class="basemap-consent" hidden>
              <p id="osm-privacy"></p>
              <button type="button" aria-describedby="osm-privacy"></button>
            </div>
            <div class="map-summary">
              <div class="map-summary-home">
                <div><small></small><strong></strong></div>
                <button type="button" class="map-summary-pin" data-map="home">
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M19 10c0 5-7 10-7 10s-7-5-7-10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.5"/>
                  </svg>
                </button>
              </div>
              <dl class="map-summary-metrics" hidden>
                <div><dt></dt><dd></dd></div>
                <div><dt></dt><dd></dd></div>
                <div><dt></dt><dd></dd></div>
              </dl>
              <div class="map-status" aria-live="polite"></div>
              <div class="map-heat-legend" hidden>
                <span></span><i class="ramp" aria-hidden="true"></i><span></span><small></small>
              </div>
            </div>
          </div>
          <a class="map-attribution" href="https://www.openstreetmap.org/copyright"
            target="_blank" rel="noopener noreferrer" hidden>© OpenStreetMap contributors</a>
          <div class="map-zoom">
            <button type="button" data-map="zoom-in">+</button>
            <button type="button" data-map="zoom-out">−</button>
            <button type="button" data-map="reset-view">↺</button>
          </div>
        </section>
        <section class="map-track-detail" role="dialog" aria-labelledby="map-track-heading" hidden>
          <header>
            <div class="activity-detail-heading">
              <div class="activity-detail-category"></div>
              <h2 id="map-track-heading"></h2>
              <time class="activity-detail-date"></time>
            </div>
            <button type="button" class="map-track-close detail-close">×</button>
          </header>
          <p class="map-track-status" aria-live="polite" hidden></p>
          <div class="map-track-facts"></div>
          <div class="detail-actions">
            <button type="button" class="map-track-edit activity-primary"></button>
            <button type="button" class="map-track-poster activity-primary poster-button"><span></span></button>
            <button type="button" class="map-track-export"></button>
          </div>
        </section>
        <div class="workspace" id="activity-drawer" hidden>
          <header class="drawer-header">
            <span class="workspace-icon drawer-activity-icon" aria-hidden="true">${routeIcon}</span>
            <span class="workspace-icon drawer-import-icon" aria-hidden="true">${uploadIcon}</span>
            <h2 id="saved-files-heading" tabindex="-1" hidden></h2>
            <h2 id="import-heading" tabindex="-1" hidden></h2>
            <h2 id="classification-heading" tabindex="-1" hidden></h2>
            <h2 id="settings-heading" tabindex="-1" hidden></h2>
            <h2 id="road-queue-heading" tabindex="-1" hidden></h2>
            <h2 id="reports-heading" tabindex="-1" hidden></h2>
            <button type="button" class="drawer-close">×</button>
          </header>
          <p class="file-action-message" aria-live="polite" hidden></p>
          <section class="work-area road-panel" aria-labelledby="road-queue-heading" hidden>
            <form>
              <label><span data-road-text="searchActivityNames"></span><input type="search"></label>
              <label><span data-road-text="category"></span><select class="road-categories"></select></label>
              <label><span data-road-text="roadQueueBulk"></span><select class="road-bulk"></select></label>
              <p class="road-summary"></p>
              <div class="detail-actions">
                <button type="submit" class="road-start activity-primary" data-road-text="roadQueueStart"></button>
              </div>
            </form>
            <p class="road-totals"></p>
            <p class="road-message" role="status"></p>
            <div class="activity-selection-controls road-selection-controls" hidden>
              <label class="consent activity-select-all">
                <input type="checkbox" class="road-select-all">
                <span></span>
              </label>
            </div>
            <ul class="road-queue-list"></ul>
          </section>
          <section class="work-area reports-panel" aria-labelledby="reports-heading" hidden>
            <div class="report-kinds">
              <button type="button" data-report-kind="equipment"></button>
              <button type="button" data-report-kind="tag"></button>
              <button type="button" data-report-kind="highlights"></button>
            </div>
            <h3></h3>
            <p class="report-description"></p>
            <div class="report-controls">
              <div class="report-dates">
                <label><span data-report-label="year"></span><select name="report-year"></select></label>
                <label class="report-month"><span data-report-label="month"></span><select name="report-month"></select></label>
                <label class="report-metric" hidden><span data-report-label="metric"></span><select name="report-metric"></select></label>
              </div>
              <div class="report-classifications">
                <span class="report-controls-divider" aria-hidden="true"></span>
                <label class="report-category"><span data-report-label="category"></span><select name="report-category"></select></label>
                <label class="report-tag"><span data-report-label="tag"></span><select name="report-tag"></select></label>
                <label class="report-equipment"><span data-report-label="equipment"></span><select name="report-equipment"></select></label>
              </div>
            </div>
            <p class="report-status" role="status"></p>
            <button type="button" class="report-retry" hidden></button>
            <div class="report-content"></div>
          </section>
          <section id="saved-files" class="work-area activity-grid" aria-labelledby="saved-files-heading">
            <div class="activity-index">
              <div class="work-card">
                <div class="activity-list-controls">
                  <div class="list-toolbar" hidden>
                    <button type="button" class="poster-button"><span></span></button>
                    <button type="button" class="bulk-classifications"></button>
                    <button type="button" class="bulk-delete-button">
                      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M8 6V3h8v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/></svg>
                      <span class="bulk-delete-count" aria-hidden="true"></span>
                    </button>
                  </div>
                  <p class="bulk-action-limit" role="status" hidden></p>
                  <form id="bulk-editor" autocomplete="off" hidden></form>
                  <input type="search" class="activity-search" autocomplete="off" maxlength="255">
                  <div class="activity-filter-controls">
                    <details id="activity-filters">
                      <summary id="activity-filter-heading"></summary>
                      <section id="filter-editor" aria-labelledby="activity-filter-heading">
                        <div class="activity-filter-choices"></div>
                      </section>
                    </details>
                    <button type="button" class="activity-clear-filters" hidden>
                      ${broomIcon}
                      <span class="activity-filter-count" aria-hidden="true"></span>
                    </button>
                  </div>
                  <div class="activity-selection-controls">
                    <label class="consent activity-select-all" hidden>
                      <input type="checkbox">
                      <span></span>
                    </label>
                    <button type="button" class="clear-activity-selections"></button>
                  </div>
                </div>
                <p class="files-message" aria-live="polite"></p>
                <ul class="activity-list" role="list" aria-labelledby="saved-files-heading"></ul>
              </div>
            </div>
            <section class="work-card activity-detail" aria-labelledby="detail-heading">
              <header>
                <div class="activity-detail-heading">
                  <div class="activity-detail-category"></div>
                  <h2 id="detail-heading" tabindex="-1"></h2>
                  <time class="activity-detail-date"></time>
                </div>
                <button type="button" class="detail-close">×</button>
              </header>
              <div class="detail-content"></div>
              <form id="activity-editor" autocomplete="off" hidden></form>
              <form id="delete-editor" autocomplete="off" hidden></form>
            </section>
          </section>
          <section class="work-area work-card import-panel" aria-labelledby="import-heading" hidden>
            <div class="import-scroll">
              <h3 class="import-section-heading" id="import-selection-heading"></h3>
              <fieldset id="import-controls" aria-labelledby="import-selection-heading"></fieldset>
              <div class="import-options" hidden>
                <h3 class="import-section-heading" id="import-options-heading"></h3>
                <div class="gpx-prefix-heading">
                  <label for="gpx-prefix"></label>
                  <button type="button" class="gpx-prefix-help" aria-describedby="gpx-prefix-help">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>
                    </svg>
                  </button>
                  <p id="gpx-prefix-help" role="tooltip" hidden></p>
                </div>
                <input id="gpx-prefix" type="text" maxlength="255" autocomplete="off">
                <div class="import-classification-options">
                  <label><span data-import-text="category"></span><select class="import-category"></select></label>
                  <label class="import-new-category" hidden><span data-import-text="addCategory"></span>
                    <input type="text" maxlength="100" autocomplete="off"></label>
                  <label><span data-import-text="roadMatchProfile"></span><select class="import-profile"></select></label>
                </div>
                <div class="import-toggles">
                  <label class="consent import-match-now" hidden><input type="checkbox">
                    <span data-import-text="importMatchAfter"></span></label>
                  <label class="consent gpx-year-option"><input type="checkbox"><span></span></label>
                </div>
                <p class="import-matching-summary" hidden></p>
              </div>
              <h3 class="import-section-heading" id="import-review-heading" hidden></h3>
              <p class="import-message" aria-live="polite" hidden></p>
              <ul id="import-results" role="list" hidden></ul>
              <button type="button" class="import-more" aria-controls="import-results" aria-expanded="false" hidden></button>
            </div>
            <div class="import-footer" hidden>
              <span class="import-ready-count" role="status"></span>
              <button id="confirm-import" class="activity-primary" type="button"></button>
            </div>
          </section>
          <section class="work-area work-card classifications-panel" aria-labelledby="classification-heading" hidden>
            <div class="activity-toolbar">
              <button type="button" class="classification-collection" data-kind="category"></button>
              <button type="button" class="classification-collection" data-kind="equipment"></button>
              <button type="button" class="classification-collection" data-kind="tag"></button>
            </div>
            <form id="classification-editor" autocomplete="off" hidden></form>
          </section>
          <section class="work-area settings-panel" aria-labelledby="settings-heading" hidden>
            <details class="settings-section" name="integration-settings" data-default-open open>
              <summary>
                ${gearIcon}
                <span data-settings-title="generalSettings"></span>
              </summary>
              <div class="settings-content">
                <div class="settings-policy"></div>
                <form id="settings-form"><fieldset></fieldset></form>
                <form id="change-passphrase-form" autocomplete="off">
                  <fieldset></fieldset>
                  <p role="status" aria-atomic="true" hidden></p>
                  <button type="submit" value="change_passphrase"></button>
                </form>
                <button type="button" class="recovery-setup" hidden></button>
              </div>
            </details>
            <details class="settings-section software-versions" name="integration-settings" hidden>
              <summary>${gearIcon}<span data-settings-title="softwareVersions"></span></summary>
              <div class="settings-content software-versions-content">
                <div class="software-version-list" aria-live="polite"></div>
                <button type="button" class="software-versions-refresh" data-settings-title="mapPackagesRefresh"></button>
              </div>
            </details>
            <details class="settings-section" name="integration-settings">
              <summary>
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3V6Zm6-3v15m6-12v15"/></svg>
                <span data-settings-title="mapSettings"></span>
                <span class="map-update-count" aria-hidden="true" hidden></span>
              </summary>
              <div class="settings-content map-settings">
                <button type="button" class="map-packages-open" aria-haspopup="dialog" aria-controls="map-packages-dialog" hidden>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>
                  </svg>
                  <span data-settings-title="mapPackages"></span>
                  <span class="map-update-count" aria-hidden="true" hidden></span>
                </button>
                <section class="framing-settings" aria-labelledby="framing-heading">
                  <h3 id="framing-heading" data-settings-title="mapFraming"></h3>
                  <label class="framing-radius-label">
                    <span></span><input type="range" min="1" max="1000" step="1" value="300">
                    <output></output>
                  </label>
                  <label class="consent framing-fit"><input type="checkbox"><span></span></label>
                  <label class="map-quality-label">
                    <span></span>
                    <select aria-describedby="map-quality-hint">
                      <option value="fast"></option>
                      <option value="balanced"></option>
                      <option value="high"></option>
                    </select>
                  </label>
                  <small id="map-quality-hint"></small>
                </section>
                <form class="appearance-settings heatmap-settings" aria-labelledby="heatmap-settings-heading">
                  <h3 id="heatmap-settings-heading" data-settings-title="heatmapColors"></h3>
                  <fieldset></fieldset>
                  <p role="status" hidden></p>
                </form>
              </div>
            </details>
            <details class="settings-section" name="integration-settings">
              <summary>${speedometerIcon}<span id="top-speed-limit-heading" data-settings-title="activityDetailSettings"></span></summary>
              <form class="settings-content appearance-settings top-speed-limit-settings" aria-labelledby="top-speed-limit-heading">
                <fieldset></fieldset>
                <p role="status" hidden></p>
              </form>
            </details>
            <details class="settings-section" name="integration-settings">
              <summary>${routeIcon}<span id="road-settings-heading" data-settings-title="roadMatchTitle"></span></summary>
              <section class="settings-content road-settings" aria-labelledby="road-settings-heading">
                <p class="road-settings-note"></p>
                <details class="road-setup">
                  <summary data-road-setup="roadSetup"></summary>
                  <p data-road-setup="roadSetupMigration"></p>
                  <ol>
                    <li><span data-road-setup="roadSetupAdd"></span>
                      <a href="https://github.com/jvuotila/TrackAtlas-Apps" target="_blank"
                        rel="noopener noreferrer">https://github.com/jvuotila/TrackAtlas-Apps</a></li>
                    <li data-road-setup="roadSetupInstall"></li>
                    <li><a href="https://github.com/jvuotila/TrackAtlas/blob/main/docs/VALHALLA_SETUP.md"
                      target="_blank" rel="noopener noreferrer" data-road-setup="roadSetupGuide"></a></li>
                    <li><span data-road-setup="roadSetupConfig"></span><pre>trackatlas:
  road_match_port: 8002</pre></li>
                  </ol>
                </details>
                <div class="road-settings-controls" hidden>
                  <label class="consent"><input type="checkbox" class="road-use"><span></span></label>
                </div>
              </section>
            </details>
            <details class="settings-section" name="integration-settings">
              <summary>${uploadIcon}<span data-settings-title="backupSettings"></span></summary>
              <div class="settings-content backup-settings">
                <p class="backup-description"></p>
                <div class="detail-actions">
                  <button type="button" class="backup-export activity-primary"></button>
                  <button type="button" class="backup-restore"></button>
                  <button type="button" class="settings-archives" hidden></button>
                </div>
                <p class="archive-error" role="alert" hidden></p>
              </div>
            </details>
          </section>
        </div>
        <dialog class="backup-dialog" aria-labelledby="backup-title">
          <form id="backup-form" autocomplete="off">
            <header class="backup-dialog-heading">
              <h2 id="backup-title"></h2>
              <button type="button" class="detail-close backup-dismiss">×</button>
            </header>
            <p class="backup-description"></p>
            <label class="backup-file-label"><span></span>
              <input name="backup" type="file" accept=".db,application/octet-stream">
            </label>
            <label><span class="backup-passphrase-label"></span>
              <input name="passphrase" type="password" required autocomplete="off">
            </label>
            <label class="backup-use-recovery" hidden><input name="recovery" type="checkbox"><span></span></label>
            <label class="backup-new-passphrase" hidden><span></span>
              <input name="new_passphrase" type="password" autocomplete="new-password">
            </label>
            <label class="backup-confirm-passphrase" hidden><span></span>
              <input name="confirm" type="password" autocomplete="new-password">
            </label>
            <p role="status" aria-live="polite"></p>
            <div class="backup-progress-wrap" hidden>
              <progress class="backup-progress"></progress>
              <span class="backup-percent" aria-hidden="true"></span>
            </div>
            <div class="detail-actions">
              <button type="button" class="backup-cancel"></button>
              <button type="submit" class="activity-primary"></button>
            </div>
          </form>
        </dialog>
        <dialog class="recovery-dialog" aria-labelledby="recovery-title">
          <form id="recovery-form" autocomplete="off">
            <h2 id="recovery-title"></h2>
            <p class="recovery-help"></p>
            <div class="recovery-key-row">
              <code class="recovery-key-value"></code>
              <button type="button" class="recovery-copy" disabled>
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <rect x="8" y="8" width="12" height="12" rx="2"/>
                  <path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>
                </svg>
              </button>
            </div>
            <p class="recovery-copy-status" role="status" hidden></p>
            <label class="recovery-confirmation"><input type="checkbox" name="confirm" required><span></span></label>
            <label><span class="recovery-current-label"></span>
              <input name="passphrase" type="password" required autocomplete="current-password">
            </label>
            <p class="recovery-status" role="alert" hidden></p>
            <div class="recovery-progress-wrap" hidden>
              <p class="recovery-progress-status" role="status"></p>
              <progress class="recovery-progress"></progress>
            </div>
            <div class="detail-actions">
              <button type="button" class="recovery-cancel"></button>
              <button type="submit" class="activity-primary"></button>
            </div>
          </form>
        </dialog>
        <dialog class="recovery-reset-dialog" aria-labelledby="recovery-reset-title">
          <form id="recovery-reset-form" autocomplete="off">
            <h2 id="recovery-reset-title"></h2>
            <label><span class="recovery-reset-key-label"></span>
              <input name="recovery_key" type="password" pattern="[0-9a-f]{64}" required autocomplete="off">
            </label>
            <label><span class="recovery-reset-new-label"></span>
              <input name="new" type="password" required autocomplete="new-password">
            </label>
            <label><span class="recovery-reset-confirm-label"></span>
              <input name="confirm" type="password" required autocomplete="new-password">
            </label>
            <div class="detail-actions">
              <button type="button" class="recovery-reset-cancel"></button>
              <button type="submit" class="activity-primary"></button>
            </div>
          </form>
        </dialog>
        <dialog class="abandon-dialog" aria-labelledby="abandon-title">
          <form id="abandon-form">
            <h2 id="abandon-title"></h2>
            <p class="abandon-description"></p>
            <label><input type="checkbox" name="confirm" required><span></span></label>
            <div class="detail-actions">
              <button type="button" class="abandon-cancel"></button>
              <button type="submit"></button>
            </div>
          </form>
        </dialog>
        <dialog class="archives-dialog" aria-labelledby="archives-title">
          <div class="archives-header">
            <h2 id="archives-title" data-archive-text="archiveManage"></h2>
            <button type="button" class="archives-dismiss">×</button>
          </div>
          <div class="archives-layout">
            <section class="archives-card" aria-labelledby="archive-list-title">
              <h3 id="archive-list-title" class="archives-list-heading"></h3>
              <p class="archives-intro" data-archive-text="archiveChoose"></p>
              <fieldset class="archive-options" aria-labelledby="archive-list-title"></fieldset>
            </section>
            <div class="archives-detail">
              <div class="archive-selection" aria-live="polite">
                <div class="archive-selection-heading">
                  <span data-archive-text="archiveSelected"></span><time></time>
                </div>
                <code></code>
              </div>
              <form class="archive-restore-form archives-card" aria-labelledby="archive-restore-title">
                <header class="archive-action-heading">
                  <span class="archive-action-icon"><svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M4 4v5h5m-5 0a8 8 0 1 1 1 8"/>
                  </svg></span>
                  <h3 id="archive-restore-title" data-archive-text="archiveRestoreSelected"></h3>
                </header>
                <p class="archives-description" data-archive-text="archiveDescription"></p>
                <p class="archive-backup-reminder"><svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M12 9v4m0 3h.01M10.3 4.8 3 18a1 1 0 0 0 1 1.5h16a1 1 0 0 0 1-1.5L13.7 4.8a2 2 0 0 0-3.4 0z"/>
                </svg><span data-archive-text="archiveBackupReminder"></span></p>
                <label><span data-archive-text="passphrase"></span>
                  <input name="passphrase" type="password" required autocomplete="off">
                </label>
                <label class="archive-confirm"><input type="checkbox" required>
                  <span data-archive-text="archiveConfirmRestore"></span>
                </label>
                <div class="archives-actions">
                  <button type="submit" class="archive-restore activity-primary" data-archive-text="backupRestore" disabled></button>
                </div>
              </form>
              <form class="archive-delete-form archives-card" aria-labelledby="archive-delete-title">
                <header class="archive-action-heading">
                  <span class="archive-action-icon"><svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M4 6h16M9 6V4h6v2m3 0-1 14H7L6 6m4 4v6m4-6v6"/>
                  </svg></span>
                  <h3 id="archive-delete-title" data-archive-text="archiveDelete"></h3>
                </header>
                <p class="archive-delete-warning" data-archive-text="archiveDeleteWarning"></p>
                <label class="archive-confirm"><input type="checkbox" required>
                  <span data-archive-text="archiveConfirmDelete"></span>
                </label>
                <div class="archives-actions">
                  <button type="submit" class="archive-delete" data-archive-text="archiveDelete" disabled></button>
                </div>
              </form>
              <p class="archives-status" role="alert" hidden></p>
            </div>
          </div>
        </dialog>
        <dialog class="map-legend-dialog" id="map-legend-dialog" aria-labelledby="map-legend-heading">
          <div class="map-legend-header">
            <h2 id="map-legend-heading"></h2>
            <button type="button" class="detail-close map-legend-close" autofocus>×</button>
          </div>
          <div class="map-legend-content"></div>
        </dialog>
        <dialog class="map-about-dialog" id="map-about-dialog" aria-labelledby="map-about-heading">
          <div class="map-about-header">
            <h2 id="map-about-heading"></h2>
            <button type="button" class="map-about-close"></button>
          </div>
          <div class="map-about-content">
            <h3 class="map-about-data"></h3>
            <ul>
              <li><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a> — ODbL 1.0; <span class="map-about-osm"></span></li>
              <li><a href="https://www.fintraffic.fi/fi/digitaalisetpalvelut-4" target="_blank" rel="noopener noreferrer">Digiroad / Fintraffic – Väylävirasto</a> — <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>; <span class="map-about-digiroad"></span></li>
              <li><a href="https://www.maanmittauslaitos.fi/avoindata-lisenssi-cc40" target="_blank" rel="noopener noreferrer">Maanmittauslaitos – Korkeusmalli 10 m, CSC/Paituli 2019</a> — CC BY 4.0; <span class="map-about-terrain"></span></li>
            </ul>
            <p class="map-about-versions"></p>
            <h3 class="map-about-software"></h3>
            <ul>
              <li>MapLibre GL JS — <a href="./local-map/MAPLIBRE-LICENSE.txt" data-local-license="MAPLIBRE-LICENSE.txt" target="_blank" rel="noopener noreferrer">BSD-3-Clause</a></li>
              <li>PMTiles — <a href="./local-map/PMTILES-LICENSE.txt" data-local-license="PMTILES-LICENSE.txt" target="_blank" rel="noopener noreferrer">BSD-3-Clause</a></li>
              <li>fflate — <a href="./local-map/FFLATE-LICENSE.txt" data-local-license="FFLATE-LICENSE.txt" target="_blank" rel="noopener noreferrer">MIT</a></li>
              <li>Valhalla — <a href="https://github.com/valhalla/valhalla/blob/master/COPYING" target="_blank" rel="noopener noreferrer">MIT</a></li>
              <li>Planetiler — <a href="https://github.com/onthegomap/planetiler/blob/main/LICENSE" target="_blank" rel="noopener noreferrer">Apache-2.0</a></li>
              <li><a href="https://github.com/coleifer/sqlcipher3" target="_blank" rel="noopener noreferrer">sqlcipher3 / SQLCipher</a>, <a href="https://github.com/polyvertex/fitdecode" target="_blank" rel="noopener noreferrer">fitdecode</a></li>
            </ul>
          </div>
        </dialog>
        <dialog class="map-packages-dialog" id="map-packages-dialog" aria-labelledby="map-packages-heading">
          <div class="map-packages-header">
            <h2 id="map-packages-heading"></h2>
            <div class="map-packages-header-actions">
              <button type="button" class="map-packages-refresh"></button>
              <button type="button" class="map-packages-close"></button>
            </div>
          </div>
          <div class="map-packages-inventory" aria-live="polite"></div>
        </dialog>
      </main>`;
    root.querySelector(".map-packages-open")?.addEventListener("click", () => void this.#openPackageInventory());
    root.querySelector(".software-versions")?.addEventListener("toggle", () => {
      const section = root.querySelector(".software-versions");
      if (section instanceof HTMLDetailsElement && section.open && !section.hidden) {
        void this.#loadSoftwareVersions();
      } else {
        this.#clearSoftwareVersions();
      }
    });
    root.querySelector(".software-versions-refresh")?.addEventListener("click", () => void this.#loadSoftwareVersions());

    this.#message = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="status"]'));
    this.#errorMessage = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="alert"]'));
    this.#form = /** @type {HTMLFormElement} */ (root.querySelector("#vault-entry"));
    this.#backupDialog = /** @type {HTMLDialogElement} */ (root.querySelector(".backup-dialog"));
    this.#backupForm = /** @type {HTMLFormElement} */ (root.querySelector("#backup-form"));
    root.querySelector(".backup-export")?.addEventListener("click", () => this.#openBackup("export"));
    root.querySelector(".backup-restore")?.addEventListener("click", () => this.#openBackup("restore"));
    root.querySelector(".vault-restore")?.addEventListener("click", () => this.#openBackup("restore"));
    root.querySelector(".recovery-setup")?.addEventListener("click", () => void this.#startRecoverySetup());
    const recoveryDialog = /** @type {HTMLDialogElement} */ (root.querySelector(".recovery-dialog"));
    const recoveryForm = /** @type {HTMLFormElement} */ (root.querySelector("#recovery-form"));
    root.querySelector(".recovery-copy")?.addEventListener("click", () => void this.#copyRecoveryKey());
    root.querySelector(".recovery-cancel")?.addEventListener("click", () => {
      if (!this.#recoveryBusy) void this.#clearRecoverySetup();
    });
    recoveryDialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      if (!this.#recoveryBusy) void this.#clearRecoverySetup();
    });
    recoveryForm.addEventListener("submit", (event) => {
      event.preventDefault();
      void this.#finishRecoverySetup();
    });
    const recoveryResetDialog = /** @type {HTMLDialogElement} */ (root.querySelector(".recovery-reset-dialog"));
    const recoveryResetForm = /** @type {HTMLFormElement} */ (root.querySelector("#recovery-reset-form"));
    root.querySelector(".vault-recovery-reset")?.addEventListener("click", () => {
      if (this.#pending || this.#state !== "locked" || !this.#recoveryConfigured || !this.#transportPermitted()) return;
      const text = messages[this.#language()];
      recoveryResetForm.reset();
      recoveryResetDialog.lang = this.#language();
      /** @type {HTMLElement} */ (root.querySelector("#recovery-reset-title")).textContent = text.recoveryResetTitle;
      /** @type {HTMLElement} */ (root.querySelector(".recovery-reset-key-label")).textContent = text.recoveryKeyLabel;
      /** @type {HTMLElement} */ (root.querySelector(".recovery-reset-new-label")).textContent = text.newPassphrase;
      /** @type {HTMLElement} */ (root.querySelector(".recovery-reset-confirm-label")).textContent = text.confirmNewPassphrase;
      /** @type {HTMLButtonElement} */ (root.querySelector(".recovery-reset-cancel")).textContent = text.cancelMetadata;
      /** @type {HTMLButtonElement} */ (recoveryResetForm.querySelector('button[type="submit"]')).textContent = text.recoveryResetTitle;
      recoveryResetDialog.showModal();
    });
    root.querySelector(".recovery-reset-cancel")?.addEventListener("click", () => recoveryResetDialog.close());
    recoveryResetDialog.addEventListener("close", () => recoveryResetForm.reset());
    recoveryResetForm.addEventListener("submit", (event) => {
      event.preventDefault();
      if (this.#pending || this.#state !== "locked" || !recoveryResetForm.reportValidity()) return;
      const fields = new FormData(recoveryResetForm);
      const recoveryKey = String(fields.get("recovery_key") ?? "");
      const password = String(fields.get("new") ?? "");
      const confirm = String(fields.get("confirm") ?? "");
      if (password !== confirm) {
        this.#error = "passphrase_mismatch";
        recoveryResetDialog.close();
        this.#render(false);
        return;
      }
      recoveryResetForm.reset();
      recoveryResetDialog.close();
      void this.#load({action: "reset_passphrase", recovery_key: recoveryKey, new: password, confirm});
    });
    this.#backupForm.querySelector('input[name="recovery"]')?.addEventListener("change", () => this.#renderBackupRecoveryFields());
    for (const button of root.querySelectorAll(".vault-archives, .settings-archives")) {
      button.addEventListener("click", () => this.#openArchives());
    }
    const archivesDialog = /** @type {HTMLDialogElement} */ (root.querySelector(".archives-dialog"));
    const archiveRestore = /** @type {HTMLFormElement} */ (root.querySelector(".archive-restore-form"));
    const archiveDelete = /** @type {HTMLFormElement} */ (root.querySelector(".archive-delete-form"));
    root.querySelector(".archives-dismiss")?.addEventListener("click", () => {
      if (!this.#archiveDeleting) archivesDialog.close();
    });
    archivesDialog.addEventListener("cancel", (event) => {
      if (this.#archiveDeleting) event.preventDefault();
    });
    const archiveOptions = /** @type {HTMLFieldSetElement} */ (archivesDialog.querySelector(".archive-options"));
    archivesDialog.addEventListener("close", () => {
      if (archivesDialog.open) return;
      archiveRestore.reset();
      archiveDelete.reset();
      archiveOptions.replaceChildren();
      this.#renderArchiveSelection(archivesDialog);
    });
    archiveOptions.addEventListener("change", () => {
      archiveRestore.reset();
      archiveDelete.reset();
      this.#renderArchiveSelection(archivesDialog);
    });
    for (const form of [archiveRestore, archiveDelete]) {
      form.addEventListener("input", () => this.#updateArchiveActions(archivesDialog));
    }
    archiveRestore.addEventListener("submit", (event) => {
      event.preventDefault();
      if (this.#pending || this.#archiveDeleting || !archiveRestore.reportValidity()) return;
      const id = this.#selectedArchive(archivesDialog)?.id;
      if (!id) return;
      const passphrase = String(new FormData(archiveRestore).get("passphrase") ?? "");
      archivesDialog.close();
      void this.#load({
        action: "restore_archive", id, passphrase,
        replace: this.#state !== "uninitialized",
        allow_local_http: this.#state === "uninitialized" && this.#setupLocalHttp,
      });
    });
    archiveDelete.addEventListener("submit", (event) => {
      event.preventDefault();
      if (this.#pending || this.#archiveDeleting || !archiveDelete.reportValidity() ||
          !/** @type {HTMLElement} */ (archivesDialog.querySelector(".archives-status")).hidden) return;
      const id = this.#selectedArchive(archivesDialog)?.id;
      if (id) void this.#deleteArchive(id);
    });
    const abandonDialog = /** @type {HTMLDialogElement} */ (root.querySelector(".abandon-dialog"));
    const abandonForm = /** @type {HTMLFormElement} */ (root.querySelector("#abandon-form"));
    root.querySelector(".vault-abandon")?.addEventListener("click", () => {
      if (this.#pending || this.#state !== "locked" || !this.#transportPermitted()) return;
      const text = messages[this.#language()];
      abandonForm.reset();
      abandonDialog.lang = this.#language();
      /** @type {HTMLElement} */ (abandonDialog.querySelector("#abandon-title")).textContent = text.abandonTitle;
      /** @type {HTMLElement} */ (abandonDialog.querySelector(".abandon-description")).textContent = text.abandonDescription;
      /** @type {HTMLElement} */ (abandonDialog.querySelector("label span")).textContent = text.abandonConfirm;
      /** @type {HTMLButtonElement} */ (abandonDialog.querySelector(".abandon-cancel")).textContent = text.cancelMetadata;
      /** @type {HTMLButtonElement} */ (abandonDialog.querySelector('button[type="submit"]')).textContent = text.abandonTitle;
      abandonDialog.showModal();
      /** @type {HTMLButtonElement} */ (abandonDialog.querySelector(".abandon-cancel")).focus();
    });
    root.querySelector(".abandon-cancel")?.addEventListener("click", () => abandonDialog.close());
    abandonForm.addEventListener("submit", (event) => {
      event.preventDefault();
      if (!abandonForm.reportValidity() || this.#pending || this.#state !== "locked") return;
      abandonDialog.close();
      void this.#load({action: "abandon", confirm: true});
    });
    this.#backupForm.addEventListener("submit", (event) => {
      event.preventDefault();
      void this.#runBackup();
    });
    for (const button of this.#backupDialog.querySelectorAll(".backup-cancel, .backup-dismiss")) {
      button.addEventListener("click", () => {
        if (!this.#backupAbort) this.#backupDialog.close();
      });
    }
    this.#backupDialog.addEventListener("cancel", (event) => {
      if (this.#backupAbort) event.preventDefault();
    });
    this.#backupDialog.addEventListener("close", () => {
      if (this.#backupDialog.open) return;
      this.#backupForm.reset();
      const label = this.#backupForm.querySelector(".backup-passphrase-label");
      if (label) label.textContent = "";
    });
    this.#controls = /** @type {HTMLFieldSetElement} */ (this.#form.querySelector("fieldset"));
    this.#policy = /** @type {HTMLFieldSetElement} */ (root.querySelector("#transport"));
    this.#importList = /** @type {HTMLUListElement} */ (root.querySelector("#import-results"));
    this.#confirmImport = /** @type {HTMLButtonElement} */ (root.querySelector("#confirm-import"));
    this.#importYearTag = /** @type {HTMLInputElement} */ (root.querySelector(".gpx-year-option input"));
    this.#importYearTag.addEventListener("change", () => this.#render(false));
    this.#importPrefix = /** @type {HTMLInputElement} */ (root.querySelector("#gpx-prefix"));
    this.#importOptions = /** @type {HTMLElement} */ (root.querySelector(".import-options"));
    this.#importCategory = /** @type {HTMLSelectElement} */ (this.#importOptions.querySelector(".import-category"));
    this.#importNewCategory = /** @type {HTMLInputElement} */ (this.#importOptions.querySelector(".import-new-category input"));
    this.#importProfile = /** @type {HTMLSelectElement} */ (this.#importOptions.querySelector(".import-profile"));
    this.#importMatchNow = /** @type {HTMLInputElement} */ (this.#importOptions.querySelector(".import-match-now input"));
    for (const control of [this.#importCategory, this.#importProfile, this.#importMatchNow]) {
      control.addEventListener("change", () => this.#render(false));
    }
    this.#importNewCategory.addEventListener("input", () => this.#updateImportConfirmation());
    this.#importFooter = /** @type {HTMLElement} */ (root.querySelector(".import-footer"));
    this.#importReadyCount = /** @type {HTMLElement} */ (root.querySelector(".import-ready-count"));
    this.#importMore = /** @type {HTMLButtonElement} */ (root.querySelector(".import-more"));
    this.#prefixHelp = /** @type {HTMLElement} */ (root.querySelector("#gpx-prefix-help"));
    const helpButton = /** @type {HTMLButtonElement} */ (root.querySelector(".gpx-prefix-help"));
    helpButton.addEventListener("pointerenter", (event) => {
      if (event.pointerType === "mouse") this.#prefixHelp.hidden = false;
    });
    helpButton.addEventListener("pointerleave", (event) => {
      if (event.pointerType === "mouse") this.#prefixHelp.hidden = true;
    });
    helpButton.addEventListener("focus", () => {
      if (helpButton.matches(":focus-visible")) this.#prefixHelp.hidden = false;
    });
    helpButton.addEventListener("blur", () => { this.#prefixHelp.hidden = true; });
    helpButton.addEventListener("click", (event) => {
      this.#prefixHelp.hidden = event.pointerType === "mouse" ? false : !this.#prefixHelp.hidden;
    });
    helpButton.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || this.#prefixHelp.hidden) return;
      this.#prefixHelp.hidden = true;
      event.stopPropagation();
    });
    this.#importMore.addEventListener("click", () => {
      const expanded = this.#importMore.getAttribute("aria-expanded") === "true";
      this.#importMore.setAttribute("aria-expanded", String(!expanded));
      this.#render(false);
    });
    this.#importPrefix.addEventListener("input", () => this.#render(false));
    this.#confirmImport.addEventListener("click", () => {
      if (this.#confirmImport.disabled || this.#batchMode !== "preview") return;
      const selected = this.#previewFiles.filter(file => !this.#skippedImportFiles.has(file));
      if (selected.length) void this.#processGPX(selected, "import", this.#importYearTag.checked);
    });
    this.#workspace = /** @type {HTMLElement} */ (root.querySelector(".workspace"));
    this.#lockButton = /** @type {HTMLButtonElement} */ (root.querySelector(".map-lock"));
    const legend = /** @type {HTMLDialogElement} */ (root.querySelector(".map-legend-dialog"));
    root.querySelector(".map-legend-open")?.addEventListener("click", async () => {
      if (legend.open || !this.#plannerActive || this.#state !== "unlocked" ||
          this.#closingVault || !this.#transportPermitted()) return;
      const text = messages[this.#language()];
      const content = /** @type {HTMLElement} */ (legend.querySelector(".map-legend-content"));
      const dark = root.querySelector(".local-map-dark");
      content.textContent = text.legendLoading;
      legend.showModal();
      try {
        const moduleUrl = new URL("./local-map/preview.mjs", import.meta.url).href;
        const { renderPlannerLegend } = await import(moduleUrl);
        if (legend.open && this.#plannerActive) {
          renderPlannerLegend(content, dark instanceof HTMLInputElement && dark.checked, text);
        }
      } catch {
        if (legend.open) content.textContent = text.legendUnavailable;
      }
    });
    legend.querySelector(".map-legend-close")?.addEventListener("click", () => legend.close());
    const about = /** @type {HTMLDialogElement} */ (root.querySelector(".map-about-dialog"));
    root.querySelector(".map-about")?.addEventListener("click", () => {
      if (!about.open) about.showModal();
    });
    about.querySelector(".map-about-close")?.addEventListener("click", () => about.close());
    for (const link of about.querySelectorAll("a[data-local-license]")) {
      if (link instanceof HTMLAnchorElement) link.href = new URL("./local-map/" + link.dataset.localLicense, import.meta.url).href;
    }
    this.#lockPanel = /** @type {HTMLElement} */ (root.querySelector(".vault-gate"));
    this.#vaultHeading = /** @type {HTMLElement} */ (root.querySelector("#vault-heading"));
    this.#classificationArea = /** @type {HTMLElement} */ (root.querySelector(".classifications-panel"));
    this.#classificationHeading = /** @type {HTMLElement} */ (root.querySelector("#classification-heading"));
    this.#reportsArea = /** @type {HTMLElement} */ (root.querySelector(".reports-panel"));
    this.#reportsHeading = /** @type {HTMLElement} */ (root.querySelector("#reports-heading"));
    this.#reportsArea.addEventListener("click", (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      if (target.closest(".report-retry")) {
        void this.#loadReport();
        return;
      }
      const kindButton = target.closest("button[data-report-kind]");
      if (kindButton instanceof HTMLButtonElement) {
        const kind = kindButton.dataset.reportKind;
        if ((kind === "equipment" || kind === "tag" || kind === "highlights") && kind !== this.#reportKind) {
          this.#reportTrackAbort?.abort();
          this.#reportTrackAbort = undefined;
          const changingHighlights = kind === "highlights" || this.#reportKind === "highlights";
          this.#reportKind = kind;
          if (changingHighlights) {
            this.#reportMode = "year";
            this.#reportPeriod = null;
            this.#reportCategory = null;
            this.#reportTag = null;
            this.#reportEquipment = null;
            this.#reportSort = kind === "highlights" ? "value" : "distance_m";
            this.#reportDescending = true;
          }
          void this.#loadReport();
        }
      }
      const activityButton = target.closest("button[data-report-activity]");
      if (activityButton instanceof HTMLButtonElement && activityButton.dataset.reportActivity) {
        void this.#openReportTrack(activityButton.dataset.reportActivity, activityButton);
        return;
      }
      const sortButton = target.closest("button[data-report-sort]");
      if (sortButton instanceof HTMLButtonElement) {
        const sort = sortButton.dataset.reportSort;
        if (sort === "name" || sort === "moving_time_s" || sort === "distance_m" || sort === "value") {
          this.#reportDescending = sort === this.#reportSort ? !this.#reportDescending : sort !== "name";
          this.#reportSort = sort;
          this.#render(false);
          const button = this.#reportsArea.querySelector(`button[data-report-sort="${sort}"]`);
          if (button instanceof HTMLButtonElement) button.focus();
        }
      }
    });
    this.#reportsArea.addEventListener("change", (event) => {
      const target = event.target;
      if (!(target instanceof HTMLSelectElement)) return;
      if (target.name === "report-metric") {
        if (!["distance", "speed", "duration", "elevation"].includes(target.value)) return;
        this.#reportMetric = /** @type {"distance" | "speed" | "duration" | "elevation"} */ (target.value);
        this.#reportSort = "value";
        this.#reportDescending = true;
      } else if (target.name === "report-category") {
        this.#reportCategory = target.value || null;
        this.#reportMode = "year";
        this.#reportPeriod = null;
      } else if (target.name === "report-tag") {
        this.#reportTag = target.value || null;
        this.#reportMode = "year";
        this.#reportPeriod = null;
      } else if (target.name === "report-equipment") {
        this.#reportEquipment = target.value || null;
        this.#reportMode = "year";
        this.#reportPeriod = null;
      } else if (target.name === "report-year") {
        this.#reportMode = "year";
        this.#reportPeriod = target.value || null;
      } else if (target.name === "report-month") {
        const year = this.#reportPeriod?.slice(0, 4);
        if (!year || year === "all") return;
        this.#reportMode = target.value ? "month" : "year";
        this.#reportPeriod = target.value ? `${year}-${target.value}` : year;
      } else return;
      void this.#loadReport();
    });
    this.#settingsArea = /** @type {HTMLElement} */ (root.querySelector(".settings-panel"));
    this.#settingsHeading = /** @type {HTMLElement} */ (root.querySelector("#settings-heading"));
    this.#settingsForm = /** @type {HTMLFormElement} */ (root.querySelector("#settings-form"));
    this.#settingsControls = /** @type {HTMLFieldSetElement} */ (this.#settingsForm.querySelector("fieldset"));
    root.addEventListener("pointerdown", (event) => {
      const picker = this.#settingsControls.querySelector(".language-picker");
      if (!picker || !(event.target instanceof Node) || picker.contains(event.target)) return;
      const options = picker.querySelector(".language-options");
      const trigger = picker.querySelector(".language-trigger");
      if (options instanceof HTMLElement && trigger instanceof HTMLButtonElement) {
        options.hidden = true;
        trigger.setAttribute("aria-expanded", "false");
      }
    });
    this.#changePassphraseForm = /** @type {HTMLFormElement} */ (root.querySelector("#change-passphrase-form"));
    this.#changePassphraseForm.addEventListener("input", () => {
      /** @type {HTMLElement} */ (this.#changePassphraseForm.querySelector('[role="status"]')).hidden = true;
    });
    this.#changePassphraseForm.closest("details")?.addEventListener("toggle", (event) => {
      if (event.currentTarget instanceof HTMLDetailsElement && !event.currentTarget.open) {
        this.#changePassphraseForm.reset();
        /** @type {HTMLElement} */ (this.#changePassphraseForm.querySelector('[role="status"]')).hidden = true;
      }
    });
    this.#heatmapForm = /** @type {HTMLFormElement} */ (root.querySelector(".heatmap-settings"));
    this.#topSpeedLimitForm = /** @type {HTMLFormElement} */ (root.querySelector(".top-speed-limit-settings"));
    this.#framingSettings = /** @type {HTMLElement} */ (root.querySelector(".framing-settings"));
    this.#radiusInput = /** @type {HTMLInputElement} */ (root.querySelector(".framing-radius-label input"));
    this.#fitInput = /** @type {HTMLInputElement} */ (root.querySelector(".framing-fit input"));
    this.#mapQualityInput = /** @type {HTMLSelectElement} */ (root.querySelector(".map-quality-label select"));
    this.#mapQualityInput.addEventListener("change", () => {
      this.#saveSetting({action: "set_map_quality", quality: this.#mapQualityInput.value});
    });
    const saveFraming = () => {
      const radius = Number(this.#radiusInput.value);
      const fit = this.#fitInput.checked;
      if (this.#pending) this.#queuedFraming = {radius, fit};
      else void this.#load({action: "set_map_framing", radius_km: radius, fit});
    };
    this.#radiusInput.addEventListener("input", () => this.#renderRadiusValue());
    this.#radiusInput.addEventListener("change", saveFraming);
    this.#fitInput.addEventListener("change", () => {
      this.#radiusInput.disabled = this.#fitInput.checked;
      saveFraming();
    });
    this.#roadSettings = /** @type {HTMLElement} */ (root.querySelector(".road-settings"));
    this.#roadUse = /** @type {HTMLInputElement} */ (root.querySelector(".road-use"));
    this.#roadArea = /** @type {HTMLElement} */ (root.querySelector(".road-panel"));
    this.#roadHeading = /** @type {HTMLElement} */ (root.querySelector("#road-queue-heading"));
    this.#roadMessage = /** @type {HTMLElement} */ (this.#roadArea.querySelector(".road-message"));
    this.#roadUse.addEventListener("change", () => {
      this.#roadUse.disabled = true;
      this.#saveSetting({action: "set_road_matching", enabled: this.#roadUse.checked});
    });
    this.#roadArea.querySelector("form")?.addEventListener("submit", (event) => {
      event.preventDefault();
      void this.#matchRoadQueue();
    });
    for (const selector of ['input[type="search"]', '.road-categories']) {
      this.#roadArea.querySelector(selector)?.addEventListener("input", () => this.#renderRoadQueue());
    }
    const roadSelectAll = /** @type {HTMLInputElement} */ (this.#roadArea.querySelector(".road-select-all"));
    roadSelectAll.addEventListener("change", () => {
      for (const row of this.#visibleRoadRows()) {
        if (roadSelectAll.checked) this.#roadSelected.add(row.id);
        else this.#roadSelected.delete(row.id);
      }
      this.#renderRoadQueue();
    });
    const roadBulk = /** @type {HTMLSelectElement} */ (this.#roadArea.querySelector(".road-bulk"));
    roadBulk.addEventListener("change", () => {
      const ids = this.#visibleRoadRows().filter(row => this.#roadSelected.has(row.id)).map(row => row.id);
      if (ids.length && roadBulk.value) {
        void this.#changeRoadProfiles(ids, /** @type {RoadProfile} */ (roadBulk.value));
      }
    });
    this.#importArea = /** @type {HTMLElement} */ (root.querySelector(".import-panel"));
    this.#importHeading = /** @type {HTMLElement} */ (root.querySelector("#import-heading"));
    this.#importControls = /** @type {HTMLFieldSetElement} */ (root.querySelector("#import-controls"));
    this.#importMessage = /** @type {HTMLElement} */ (root.querySelector(".import-message"));
    this.#detailHeading = /** @type {HTMLElement} */ (root.querySelector("#detail-heading"));
    this.#detailCategory = /** @type {HTMLElement} */ (root.querySelector(".activity-detail .activity-detail-category"));
    this.#detailDate = /** @type {HTMLTimeElement} */ (root.querySelector(".activity-detail .activity-detail-date"));
    this.#mapTrackDetail = /** @type {HTMLElement} */ (root.querySelector(".map-track-detail"));
    this.#mapTrackHeading = /** @type {HTMLElement} */ (root.querySelector("#map-track-heading"));
    this.#mapTrackCategory = /** @type {HTMLElement} */ (root.querySelector(".map-track-detail .activity-detail-category"));
    this.#mapTrackDate = /** @type {HTMLTimeElement} */ (root.querySelector(".map-track-detail .activity-detail-date"));
    this.#mapTrackFacts = /** @type {HTMLElement} */ (root.querySelector(".map-track-facts"));
    this.#mapTrackClose = /** @type {HTMLButtonElement} */ (root.querySelector(".map-track-close"));
    this.#mapTrackClose.addEventListener("click", () => this.#closeMapTrack(true));
    const mapTrackEdit = /** @type {HTMLButtonElement} */ (root.querySelector(".map-track-edit"));
    mapTrackEdit.addEventListener("click", () => {
      const file = this.#reportTrack ?? this.#findActivity(this.#map.selection);
      if (!file || !this.#metadataForm.hidden) return;
      this.#mapTrackDetail.append(this.#metadataForm);
      const language = this.#language();
      void this.#editMetadata(file, messages[language]);
    });
    const mapTrackPoster = /** @type {HTMLButtonElement} */ (root.querySelector(".map-track-poster"));
    mapTrackPoster.prepend(createPosterIcon());
    mapTrackPoster.addEventListener("click", () => {
      const file = this.#reportTrack ?? this.#findActivity(this.#map.selection);
      if (file && this.#metadataForm.hidden) this.#openPoster([file], mapTrackPoster);
    });
    const mapTrackExport = /** @type {HTMLButtonElement} */ (root.querySelector(".map-track-export"));
    mapTrackExport.addEventListener("click", () => {
      const file = this.#reportTrack ?? this.#findActivity(this.#map.selection);
      if (file && this.#metadataForm.hidden && window.confirm(messages[this.#language()].confirmExport)) {
        void this.#runFileAction(file, "export");
      }
    });
    root.addEventListener("pointerdown", (event) => {
      const path = event.composedPath();
      if (path.some((item) => item instanceof HTMLDialogElement && item.classList.contains("poster-dialog"))) return;
      if (this.#filterAnchor && !path.includes(this.#filterPopover) && !path.includes(this.#filterAnchor)) {
        this.#closeMapFilter();
      }
      const inReport = this.#area === "reports" && path.includes(this.#reportsArea);
      if (!inReport && !path.includes(this.#mapTrackDetail) && !(path[0] instanceof HTMLCanvasElement)) {
        this.#closeMapTrack(false);
      }
    });
    this.#detailContent = /** @type {HTMLElement} */ (root.querySelector(".detail-content"));
    this.#detailClose = /** @type {HTMLButtonElement} */ (root.querySelector(".activity-detail .detail-close"));
    this.#filesSection = /** @type {HTMLElement} */ (root.querySelector("#saved-files"));
    this.#filesHeading = /** @type {HTMLHeadingElement} */ (root.querySelector("#saved-files-heading"));
    this.#bulkToolbar = /** @type {HTMLElement} */ (root.querySelector(".list-toolbar"));
    this.#bulkActionLimit = /** @type {HTMLParagraphElement} */ (root.querySelector(".bulk-action-limit"));
    this.#bulkDeleteButton = /** @type {HTMLButtonElement} */ (root.querySelector(".bulk-delete-button"));
    this.#bulkDeleteCount = /** @type {HTMLSpanElement} */ (root.querySelector(".bulk-delete-count"));
    this.#bulkDeleteButton.addEventListener("click", () => void this.#requestBulkDelete());
    this.#activitySearch = /** @type {HTMLInputElement} */ (root.querySelector(".activity-search"));
    this.#activitySearch.addEventListener("input", () => {
      this.#render(false);
    });
    this.#selectAllControl = /** @type {HTMLLabelElement} */ (root.querySelector("#saved-files .activity-select-all"));
    this.#selectAllLabel = /** @type {HTMLSpanElement} */ (this.#selectAllControl.querySelector("span"));
    this.#selectAllCheckbox = /** @type {HTMLInputElement} */ (this.#selectAllControl.querySelector("input"));
    this.#selectAllCheckbox.addEventListener("change", () => {
      for (const file of this.#matchingActivityNames()) {
        if (this.#selectAllCheckbox.checked) {
          this.#activitySelection.add(file.id);
          this.#selectedActivityFiles.set(file.id, file);
        } else {
          this.#activitySelection.delete(file.id);
          this.#selectedActivityFiles.delete(file.id);
        }
      }
      this.#render(false);
    });
    this.#clearSelectionsButton = /** @type {HTMLButtonElement} */ (root.querySelector(".clear-activity-selections"));
    this.#clearSelectionsButton.addEventListener("click", () => {
      this.#activitySelection.clear();
      this.#selectedActivityFiles.clear();
      this.#render(false);
    });
    this.#filesMessage = /** @type {HTMLParagraphElement} */ (root.querySelector(".files-message"));
    this.#bulkButton = /** @type {HTMLButtonElement} */ (root.querySelector(".bulk-classifications"));
    this.#posterButton = /** @type {HTMLButtonElement} */ (root.querySelector(".list-toolbar .poster-button"));
    this.#posterButton.prepend(createPosterIcon());
    this.#posterButton.addEventListener("click", () => this.#openPoster());
    this.#bulkForm = /** @type {HTMLFormElement} */ (root.querySelector("#bulk-editor"));
    this.#bulkButton.addEventListener("click", () => void this.#bulkEdit());
    this.#activityFilterAccordion = /** @type {HTMLDetailsElement} */ (root.querySelector("#activity-filters"));
    this.#filterSummary = /** @type {HTMLElement} */ (root.querySelector("#activity-filter-heading"));
    this.#clearFilterButton = /** @type {HTMLButtonElement} */ (root.querySelector(".activity-clear-filters"));
    this.#activityFilterCounter = /** @type {HTMLElement} */ (root.querySelector(".activity-filter-count"));
    this.#activityFilterChoices = /** @type {HTMLElement} */ (root.querySelector(".activity-filter-choices"));
    this.#activityFilterAccordion.addEventListener("toggle", () => {
      if (this.#activityFilterAccordion.open && !this.#activityFilterChoices.firstElementChild) {
        void this.#openFilters();
      }
    });
    this.#activityFilterAccordion.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !this.#activityFilterAccordion.open) return;
      event.preventDefault();
      event.stopPropagation();
      this.#activityFilterAccordion.open = false;
      this.#filterSummary.focus();
    });
    this.#clearFilterButton.addEventListener("click", () => {
      this.#clearActivityFilters();
      this.#filterSummary.focus();
    });
    this.#classificationChoices = [...root.querySelectorAll("button.classification-collection")]
      .filter((element) => element instanceof HTMLButtonElement);
    this.#labelForm = /** @type {HTMLFormElement} */ (root.querySelector("#classification-editor"));
    this.#mapSurface = /** @type {HTMLElement} */ (root.querySelector(".map-surface"));
    this.#brand = /** @type {HTMLElement} */ (root.querySelector(".map-brand"));
    this.#mapShortcuts = /** @type {HTMLElement} */ (root.querySelector(".map-shortcuts"));
    this.#mapToolbar = /** @type {HTMLElement} */ (root.querySelector(".map-toolbar"));
    this.#filterPopover = /** @type {HTMLElement} */ (root.querySelector("#map-filter-popover"));
    this.#toolbarObserver = new ResizeObserver(() => {
      if (this.#mapToolbar.offsetHeight) {
        const top = this.#mapToolbar.offsetTop + this.#mapToolbar.offsetHeight + 10;
        this.#mapSurface.parentElement?.style.setProperty("--map-panel-top", `${top}px`);
        this.#positionMapFilter();
      }
      const header = /** @type {HTMLElement} */ (root.querySelector(".drawer-header"));
      const controls = /** @type {HTMLElement} */ (root.querySelector(".activity-list-controls"));
      const detailHeader = /** @type {HTMLElement} */ (root.querySelector(".activity-detail > header"));
      if (detailHeader.offsetHeight) {
        this.#workspace.style.setProperty("--activity-detail-header-height", `${detailHeader.offsetHeight}px`);
      }
      if (this.#workspace.clientHeight && header.offsetHeight) {
        this.#workspace.style.setProperty("--drawer-height", `${this.#workspace.clientHeight}px`);
        this.#workspace.style.setProperty("--drawer-header-height", `${header.offsetHeight}px`);
        this.#workspace.style.setProperty("--activity-controls-height", `${controls.offsetHeight}px`);
      }
    });
    this.#mapMessages = /** @type {HTMLElement} */ (root.querySelector(".map-status"));
    this.#mapLegend = /** @type {HTMLElement} */ (root.querySelector(".map-heat-legend"));
    this.#mapSummary = /** @type {HTMLElement} */ (root.querySelector(".map-summary"));
    this.#mapLocation = /** @type {HTMLElement} */ (root.querySelector(".map-summary-home strong"));
    this.#basemapConsent = /** @type {HTMLElement} */ (root.querySelector(".basemap-consent"));
    this.#basemapConsent.querySelector("button")?.addEventListener("click", () => {
      if (this.#state !== "unlocked" || !this.#transportPermitted() ||
          !supportsBasemap(this.#homeLocation())) return;
      void this.#load({ action: "set_osm_consent", allow_osm: true });
    });
    this.#map = new ActivityMap(/** @type {HTMLCanvasElement} */ (root.querySelector("canvas")),
      /** @type {HTMLElement} */ (root.querySelector(".map-tiles")),
      /** @type {HTMLElement} */ (root.querySelector(".map-attribution")),
      (id) => {
        if (this.#plannerActive) return;
        if (this.#drawerSide) {
          this.#closeDrawer(false);
          return;
        }
        if (this.#closeMapTrack(false) || !id || !this.#findActivity(id)) return;
        this.#map.selectRoute(id);
        this.#render(false);
        this.#mapTrackClose.focus();
        void this.#loadFocusedActivityRoute(id, true);
      },
      () => {
        const center = this.#map.center;
        if (!this.#plannerActive && center && this.#state === "unlocked" && this.#transportPermitted()) {
          this.#renderMapLocation(center, "");
          this.#queueMapDetail();
        }
      }, /** @type {HTMLElement} */ (root.querySelector(".map-profile-marker")),
      /** @type {HTMLElement} */ (root.querySelector(".map-speed-tooltip")), (speed) => {
        const language = this.#language();
        return formatActivitySpeed(speed, messages[language], language);
      });
    this.#workspace.addEventListener("transitionend", (event) => {
      if (event.target !== this.#workspace || event.propertyName !== "width" ||
          !this.#selectedId || this.#drawerSide !== "right" || this.#area !== "activities") return;
      this.#map.fitRoute(this.#selectedId, this.#mapOverlayInsets());
    });
    this.#applyHeatmapStyle(DEFAULT_HEATMAP_STYLE);
    this.#drawerClose = /** @type {HTMLButtonElement} */ (root.querySelector(".drawer-close"));
    this.#drawerClose.addEventListener("click", () => this.#closeDrawer(true));
    root.addEventListener("keydown", (event) => {
      if (!(event instanceof KeyboardEvent) || event.key !== "Escape") return;
      if (root.querySelector("dialog.map-packages-dialog[open], dialog.map-about-dialog[open], dialog.map-legend-dialog[open]")) return;
      if (event.composedPath().some((item) => item instanceof HTMLDialogElement &&
          (item.classList.contains("poster-dialog") || item.classList.contains("recovery-dialog") ||
           item.classList.contains("recovery-reset-dialog") || item.classList.contains("archives-dialog")))) return;
      if (this.#closeMapFilter(true) || this.#closeMapTrack(true) || this.#closeDrawer(true)) {
        event.preventDefault();
      }
    });
    this.#mapActions = [...root.querySelectorAll("button[data-map]")]
      .filter((button) => button instanceof HTMLButtonElement);
    this.#mapClearFiltersButton = /** @type {HTMLButtonElement} */ (root.querySelector(".map-clear-filters"));
    this.#mapClearFiltersCount = /** @type {HTMLElement} */ (this.#mapClearFiltersButton.querySelector(".map-filter-count"));
    this.#mapClearFiltersButton.addEventListener("click", () => {
      if (this.#plannerActive || (this.#metadataAbort && !this.#mapTrackDetail.hidden)) return;
      this.#closeMapFilter();
      this.#clearSharedFilters();
      this.#mapActions.find((button) => button.dataset.map === "date")?.focus();
    });
    for (const button of this.#mapActions) {
      button.addEventListener("click", () => {
        if (this.#metadataAbort && !this.#mapTrackDetail.hidden) return;
        const action = button.dataset.map;
        if (this.#plannerActive && action !== "planner" && action !== "routes" &&
            action !== "heatmap" && action !== "settings") return;
        if (action === "zoom-in") this.#map.zoom(2 / 3);
        else if (action === "zoom-out") this.#map.zoom(1.5);
        else if (action === "reset-view") {
          if (this.#fitTracks) {
            this.#framingPending = true;
            void this.#loadLibraryMap();
          } else this.#map.resetView();
        }
        else if (action === "home") this.#map.centerHome();
        else if (action === "planner") {
          if (!this.#plannerActive) void this.#openRoutePlanner(true);
        }
        else if (action === "routes" || action === "heatmap") {
          if (!this.#plannerActive && !this.#historyRestorePending && action === this.#mapMode && !this.#mapFailed) return;
          const leavingPlanner = this.#plannerActive;
          this.#closeRoutePlanner();
          this.#mapMode = action;
          if (leavingPlanner) this.#rememberPlannerMode(false);
          if (this.#historyRestorePending) void this.#loadLibraryMap("restore", false, action);
          else void this.#loadLibraryMap("remember");
        }
        else if (button.getAttribute("aria-controls") === "map-filter-popover") {
          void this.#openMapFilter(button);
        } else {
          const left = action === "import" || action === "manage" || action === "reports" || action === "road-matching";
          const area = action === "manage" ? "classifications"
            : action === "settings" || action === "import" || action === "reports" || action === "road-matching" ? action : "activities";
          this.#openDrawer(left ? "left" : "right", area, button);
          if (area === "classifications") void this.#manageClassifications("category");
          if (area === "reports" && this.#area === "reports") void this.#loadReport();
          if (area === "road-matching" && this.#area === area) {
            this.#roadSelected.clear();
            void this.#loadRoadQueue();
          }

        }
      });
    }
    for (const choice of this.#classificationChoices) {
      choice.addEventListener("click", () => {
        void this.#manageClassifications(/** @type {ClassificationKind} */ (choice.dataset.kind));
      });
    }
    this.#lockButton.addEventListener("click", () => this.#submit("lock", this.#form));
    this.#detailClose.addEventListener("click", () => this.#closeActivityDetail());
    this.#metadataForm = /** @type {HTMLFormElement} */ (root.querySelector("#activity-editor"));
    this.#deleteForm = /** @type {HTMLFormElement} */ (root.querySelector("#delete-editor"));
    this.#fileList = /** @type {HTMLUListElement} */ (root.querySelector(".activity-list"));
    this.#fileActionMessage = /** @type {HTMLParagraphElement} */ (root.querySelector(".file-action-message"));
    for (const form of [this.#form, this.#settingsForm, this.#changePassphraseForm]) {
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        if (event.submitter instanceof HTMLButtonElement) {
          this.#submit(event.submitter.value, form);
        }
      });
    }
    this.#render();
  }

  /** @param {boolean} value */
  set narrow(value) {
    this.shadowRoot?.querySelector("ha-menu-button")?.toggleAttribute("narrow", value);
  }

  /** @param {HomeAssistant} value */
  set hass(value) {
    const first = !this.#hass;
    const accountChanged = !first && value.user?.id !== this.#hass?.user?.id;
    const adminChanged = !first && value.user?.is_admin !== this.#hass?.user?.is_admin;
    const previousLanguage = this.#language();
    this.#hass = value;
    const languageChanged = previousLanguage !== this.#language();
    if (languageChanged || first) {
      this.#coordinateFormat = new Intl.NumberFormat(this.#language(), {maximumFractionDigits: 5, useGrouping: false});
    }
    const menuButton = this.shadowRoot?.querySelector("ha-menu-button");
    if (menuButton) Object.assign(menuButton, { hass: value });
    if (accountChanged) this.#resetSession();
    else {
      if (adminChanged && !value.user?.is_admin) {
        this.#closePackageInventory();
        this.#clearPackageUpdates();
      }
      if (adminChanged && value.user?.is_admin) void this.#checkPackageUpdates();
      if (languageChanged || adminChanged) this.#render();
    }
    if ((first || accountChanged) && this.isConnected) void this.#load();
  }

  /** @returns {LanguageCode} */
  #language() {
    const language = this.#languagePreference === "auto"
      ? this.#hass?.config?.language ?? this.#hass?.language ?? "en"
      : this.#languagePreference;
    const code = language.toLowerCase().split(/[-_]/)[0];
    return isLanguageCode(code) ? code : "en";
  }

  connectedCallback() {
    document.addEventListener("visibilitychange", this.#resumeStatus);
    window.addEventListener("online", this.#resumeStatus);
    window.addEventListener("pageshow", this.#resumeStatus);
    this.#toolbarObserver.observe(this.#mapToolbar);
    this.#toolbarObserver.observe(this.#mapSurface);
    this.#toolbarObserver.observe(this.#workspace);
    this.#toolbarObserver.observe(/** @type {HTMLElement} */ (this.shadowRoot?.querySelector(".drawer-header")));
    this.#toolbarObserver.observe(/** @type {HTMLElement} */ (this.shadowRoot?.querySelector(".activity-list-controls")));
    this.#toolbarObserver.observe(/** @type {HTMLElement} */ (this.shadowRoot?.querySelector(".activity-detail > header")));
    this.#map.connect();
    if (Object.hasOwn(this, "narrow")) {
      const narrow = Reflect.get(this, "narrow");
      Reflect.deleteProperty(this, "narrow");
      this.narrow = narrow;
    }
    if (Object.hasOwn(this, "hass")) {
      const hass = Reflect.get(this, "hass");
      Reflect.deleteProperty(this, "hass");
      this.hass = hass;
    } else if (this.#hass) void this.#load();
  }

  disconnectedCallback() {
    document.removeEventListener("visibilitychange", this.#resumeStatus);
    window.removeEventListener("online", this.#resumeStatus);
    window.removeEventListener("pageshow", this.#resumeStatus);
    this.#toolbarObserver.disconnect();
    this.#map.disconnect();
    this.#resetSession();
  }

  // Returning to a suspended tab must recheck authorization, not unlock the vault.
  #resumeStatus = () => {
    if (document.visibilityState === "visible" &&
        (this.#state === "unlocked" || this.#statusRetryPending)) {
      void this.#load();
    }
  };

  #clearSoftwareVersions() {
    window.clearTimeout(this.#softwareVersionsTimer);
    this.#softwareVersionsAbort?.abort();
    this.#softwareVersionsAbort = undefined;
    this.shadowRoot?.querySelector(".software-version-list")?.replaceChildren();
  }

  async #loadSoftwareVersions() {
    const hass = this.#hass;
    const section = this.shadowRoot?.querySelector(".software-versions");
    if (!hass?.user?.is_admin || this.#state !== "unlocked" || this.#closingVault ||
        !this.#transportPermitted() || !(section instanceof HTMLDetailsElement) ||
        section.hidden || !section.open || this.#area !== "settings" || !this.#drawerSide) return;
    this.#clearSoftwareVersions();
    const controller = new AbortController();
    this.#softwareVersionsAbort = controller;
    const container = /** @type {HTMLElement} */ (section.querySelector(".software-version-list"));
    const refresh = /** @type {HTMLButtonElement} */ (section.querySelector(".software-versions-refresh"));
    refresh.disabled = true;
    container.textContent = messages[this.#language()].softwareVersionsLoading;
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/software-versions", {signal: controller.signal});
      if (!response.ok) throw new Error("Software versions unavailable");
      /** @type {{trackatlas: {installed_version: string | null, latest_version: string | null, status: string}, valhalla: {installed_version: string | null, latest_version: string | null, status: string}, update_targets?: string[], operation?: {target: string, state: string} | null}} */
      const versions = await response.json();
      if (controller.signal.aborted) return;
      const text = messages[this.#language()];
      const labels = /** @type {Record<string, string>} */ ({
        up_to_date: text.softwareUpToDate,
        update_available: text.softwareUpdateAvailable,
        in_progress: text.softwareUpdating,
        ambiguous: text.softwareAmbiguous,
        unavailable: text.softwareVersionUnknown,
        unknown: text.softwareVersionUnknown,
      });
      container.replaceChildren();
      const operation = versions.operation;
      for (const [target, name, version] of /** @type {const} */ ([["trackatlas", "TrackAtlas", versions.trackatlas], ["valhalla", "Valhalla for TrackAtlas", versions.valhalla]])) {
        const row = document.createElement("section");
        row.className = "software-version-row";
        const heading = document.createElement("h3");
        heading.textContent = name;
        const installed = document.createElement("p");
        installed.textContent = text.mapPackageInstalled + ": " + (version.installed_version ?? text.softwareVersionUnknown);
        const status = document.createElement("span");
        status.className = "software-version-status";
        status.dataset.state = version.status;
        status.textContent = labels[version.status] ?? text.softwareVersionUnknown;
        const info = document.createElement("div");
        info.append(heading, installed);
        if (version.latest_version && version.latest_version !== version.installed_version) {
          const latest = document.createElement("p");
          latest.textContent = text.softwareLatest + ": " + version.latest_version;
          info.append(latest);
        }
        row.append(info);
        const installedVersion = version.installed_version;
        const latestVersion = version.latest_version;
        if (operation?.target === target && operation.state === "running") {
          status.textContent = text.softwareUpdating;
          row.append(status);
        } else if (versions.update_targets?.includes(target) && version.status === "update_available" && installedVersion && latestVersion) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "software-update-button";
          button.disabled = true;
          button.textContent = text.mapOperationUpdate;
          button.setAttribute("aria-label", text.mapOperationUpdate + " " + name);
          button.addEventListener("click", async () => {
            if (controller.signal.aborted || !this.#hass?.user?.is_admin || this.#state !== "unlocked" ||
                this.#closingVault || !this.#transportPermitted()) return;
            const notice = target === "valhalla" ? text.softwareConfirmSupervisor : text.softwareConfirmHacs;
            if (!window.confirm(name + "\n" + installedVersion + " → " + latestVersion + "\n\n" + notice)) return;
            for (const control of container.querySelectorAll("button")) control.disabled = true;
            refresh.disabled = true;
            status.textContent = text.softwareUpdating;
            button.replaceWith(status);
            status.tabIndex = -1;
            status.focus();
            try {
              const result = await hass.fetchWithAuth("/api/trackatlas/software-versions", {
                method: "POST", signal: controller.signal,
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({target, expected_current: installedVersion, expected_latest: latestVersion}),
              });
              if (controller.signal.aborted) return;
              if (result.status === 409) {
                status.textContent = text.softwareUpdateRejected;
                return;
              }
              if (result.status !== 202) throw new Error("Update not confirmed");
              await this.#loadSoftwareVersions();
            } catch {
              if (!controller.signal.aborted) status.textContent = text.mapOperationUnknown;
            } finally {
              if (!controller.signal.aborted) refresh.disabled = false;
            }
          });
          row.append(button);
        } else {
          row.append(status);
        }
        container.append(row);
      }
      if (operation && operation.state !== "running") {
        const result = document.createElement("p");
        result.className = "software-update-result";
        result.textContent = operation.state === "completed" ? text.softwareUpdateCompleted :
          operation.state === "rejected" ? text.softwareUpdateRejected : text.mapOperationUnknown;
        container.append(result);
      }
      // Version discovery does not depend on map availability. Show only
      // validated current archive sizes, never guesses or staged copies.
      const retention = document.createElement("aside");
      retention.className = "software-retention";
      const title = document.createElement("strong");
      title.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/></svg>';
      title.append(document.createTextNode(text.softwareMapRetention));
      const note = document.createElement("p");
      note.textContent = text.softwareMapRetentionNote;
      retention.append(title, note);
      container.append(retention);
      try {
        const inventoryResponse = await hass.fetchWithAuth("/api/trackatlas/public-map/package-inventory", {signal: controller.signal});
        if (inventoryResponse.ok) {
          const inventory = await inventoryResponse.json();
          if (controller.signal.aborted) return;
          /** @type {string[]} */
          const requiredKinds = ["base", "digiroad", "overview", "sea", "relief", "terrain"];
          /** @type {{kind: string, id: string, state: string, archive_bytes: number}[]} */
          const rows = inventory.packages;
          // Older companions return the original six rows without hillshade.
          if (inventory.inventory_version === 1 && Array.isArray(rows) &&
              requiredKinds.every(kind => rows.some(row => row?.kind === kind)) &&
              new Set(rows.map(row => row?.kind)).size === rows.length &&
              rows.every(row => (requiredKinds.includes(row?.kind) || row?.kind === "hillshade") &&
                row.id === "finland." + row.kind &&
                ["installed", "missing", "incompatible", "invalid"].includes(row.state))) {
            const installed = rows.filter(row => row.state === "installed");
            const bytes = installed.reduce((sum, row) => sum + row.archive_bytes, 0);
            if (installed.every(row => Number.isSafeInteger(row.archive_bytes) && row.archive_bytes >= 0) &&
                Number.isSafeInteger(bytes)) {
              const total = new Intl.NumberFormat(this.#language(), {maximumFractionDigits: 2}).format(bytes / 1e9) + " GB";
              const summary = document.createElement("p");
              summary.textContent = text.softwarePackageSummary.replace("{count}", String(installed.length)).replace("{size}", total);
              retention.insertBefore(summary, note);
            }
          }
        }
      } catch {
        // The separate software version status remains available.
      }
      if (!controller.signal.aborted) {
        for (const button of container.querySelectorAll("button")) button.disabled = false;
      }
      if (!controller.signal.aborted && (operation?.state === "running" ||
          [versions.trackatlas, versions.valhalla].some(version => version.status === "in_progress"))) {
        this.#softwareVersionsTimer = window.setTimeout(() => {
          if (!controller.signal.aborted) void this.#loadSoftwareVersions();
        }, 3000);
      }
    } catch {
      if (!controller.signal.aborted) container.textContent = messages[this.#language()].softwareVersionUnknown;
    } finally {
      if (!controller.signal.aborted) refresh.disabled = false;
    }
  }

  #renderPackageUpdateCount() {
    const count = this.#state === "unlocked" && !this.#closingVault &&
      this.#hass?.user?.is_admin && this.#transportPermitted() ? this.#packageUpdateCount : 0;
    const label = messages[this.#language()].mapUpdateCount.replace("{count}", String(count));
    for (const badge of this.shadowRoot?.querySelectorAll(".map-update-count") ?? []) {
      if (!(badge instanceof HTMLElement)) continue;
      badge.hidden = count === 0;
      badge.textContent = count ? String(count) : "";
      if (count) badge.parentElement?.setAttribute("aria-description", label);
      else badge.parentElement?.removeAttribute("aria-description");
    }
  }

  #clearPackageUpdates() {
    this.#packageUpdatesAbort?.abort();
    this.#packageUpdatesAbort = undefined;
    this.#packageUpdateCount = 0;
    this.#packageUpdatesLastCheck = 0;
    this.#renderPackageUpdateCount();
  }

  /** @param {{update_discovery?: unknown, update_count?: unknown}} status */
  #acceptPackageUpdates(status) {
    const count = status?.update_count;
    this.#packageUpdateCount = status?.update_discovery === "ready" &&
      typeof count === "number" && Number.isInteger(count) && count >= 0 && count <= 6 ? count : 0;
    this.#renderPackageUpdateCount();
  }

  async #checkPackageUpdates() {
    const hass = this.#hass;
    if (!hass?.user?.is_admin || this.#state !== "unlocked" || this.#closingVault ||
        !this.#transportPermitted() || this.#packageUpdatesAbort || this.#packageInventoryAbort ||
        Date.now() - this.#packageUpdatesLastCheck < 30000) return;
    this.#packageUpdatesLastCheck = Date.now();
    const controller = new AbortController();
    this.#packageUpdatesAbort = controller;
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/public-map/package-updates", {signal: controller.signal});
      const status = response.ok ? await response.json() : {};
      if (!controller.signal.aborted) this.#acceptPackageUpdates(status);
    } catch {
      if (!controller.signal.aborted) this.#acceptPackageUpdates({});
    } finally {
      if (this.#packageUpdatesAbort === controller) this.#packageUpdatesAbort = undefined;
    }
  }

  #closePackageInventory() {
    this.#packageInventoryAbort?.abort();
    this.#packageInventoryAbort = undefined;
    const dialog = this.shadowRoot?.querySelector("dialog.map-packages-dialog");
    dialog?.querySelector(".map-packages-inventory")?.replaceChildren();
    if (dialog instanceof HTMLDialogElement && dialog.open) dialog.close();
  }

  async #openPackageInventory() {
    const hass = this.#hass;
    if (!hass?.user?.is_admin || this.#state !== "unlocked" || this.#closingVault || !this.#transportPermitted()) return;
    const dialog = this.shadowRoot?.querySelector("dialog.map-packages-dialog");
    if (!(dialog instanceof HTMLDialogElement) || dialog.open) return;
    this.#packageUpdatesAbort?.abort();
    this.#packageUpdatesAbort = undefined;
    const controller = new AbortController();
    this.#packageInventoryAbort = controller;
    const language = this.#language();
    const text = messages[language];
    const container = /** @type {HTMLElement} */ (dialog.querySelector(".map-packages-inventory"));
    const heading = /** @type {HTMLElement} */ (dialog.querySelector("#map-packages-heading"));
    const refresh = /** @type {HTMLButtonElement} */ (dialog.querySelector(".map-packages-refresh"));
    const close = /** @type {HTMLButtonElement} */ (dialog.querySelector(".map-packages-close"));
    heading.textContent = text.mapPackages;
    refresh.textContent = text.mapPackagesRefresh;
    close.textContent = text.localMapClose;
    close.addEventListener("click", () => this.#closePackageInventory(), {signal: controller.signal});
    dialog.addEventListener("cancel", event => {
      event.preventDefault();
      this.#closePackageInventory();
    }, {signal: controller.signal});
    dialog.showModal();
    let refreshTimer = 0;
    let pavementSignature = "";
    const reload = async () => {
      window.clearTimeout(refreshTimer);
      refresh.disabled = true;
      try {
        const moduleUrl = new URL("./local-map/package-inventory.mjs", import.meta.url).href;
        const { loadInventory } = await import(moduleUrl);
        if (controller.signal.aborted) return;
        let checking = false;
        const running = await loadInventory(container, async (/** @type {AbortSignal} */ signal) => {
          const response = await hass.fetchWithAuth("/api/trackatlas/public-map/package-inventory", {signal});
          if (!response.ok) {
            if (!signal.aborted) this.#acceptPackageUpdates({});
            throw new Error("Package inventory unavailable");
          }
          const inventory = await response.json();
          return inventory;
        }, controller.signal, text, language, async (/** @type {{kind: string, action: string, expected_current: string | null, expected_candidate: string | null}} */ command) => {
          if (controller.signal.aborted || !this.#hass?.user?.is_admin || this.#state !== "unlocked" || this.#closingVault || !this.#transportPermitted()) return;
          window.clearTimeout(refreshTimer);
          refresh.disabled = true;
          this.#acceptPackageUpdates({});
          try {
            const response = await hass.fetchWithAuth("/api/trackatlas/public-map/package-operation", {
              method: "POST", signal: controller.signal,
              headers: {"Content-Type": "application/json"},
              body: JSON.stringify(command),
            });
            if (!response.ok) throw new Error("Package operation unavailable");
            if (command.kind.startsWith("pavement-") && this.#plannerActive) {
              this.shadowRoot?.querySelector(".route-planner")?.dispatchEvent(
                new Event("trackatlas-pavement-changing"));
            }
            await reload();
          } catch {
            if (!controller.signal.aborted) {
              container.textContent = text.mapOperationUnknown;
              refresh.disabled = false;
            }
          }
        }, (/** @type {{management_enabled?: boolean, update_discovery?: unknown, update_count?: unknown, pavement?: {kind: string, active?: {data_version?: string}, years?: {year: number, data_version?: string, state?: string}[]}[], operation?: {state?: string}} | null} */ inventory) => {
          if (Array.isArray(inventory?.pavement) && inventory.operation?.state !== "running") {
            const signature = JSON.stringify(inventory.pavement.map(row => [row.kind, row.years?.map(year => [year.year, year.state, year.data_version]) ?? row.active?.data_version]));
            if (signature !== pavementSignature) {
              pavementSignature = signature;
              if (this.#plannerActive) this.shadowRoot?.querySelector(".route-planner")?.dispatchEvent(
                new Event("trackatlas-pavement-changed"));
            }
          }
          this.#acceptPackageUpdates(inventory?.management_enabled === true ? inventory : {});
          checking = inventory?.update_discovery === "checking";
        });
        if ((running || checking) && !controller.signal.aborted) {
          refreshTimer = window.setTimeout(() => {
            if (!controller.signal.aborted && !refresh.disabled) void reload();
          }, 3000);
        }
      } catch {
        if (!controller.signal.aborted) {
          this.#acceptPackageUpdates({});
          container.textContent = text.mapPackagesUnavailable;
        }
      } finally {
        if (!controller.signal.aborted) refresh.disabled = false;
      }
    };
    controller.signal.addEventListener("abort", () => window.clearTimeout(refreshTimer), {once: true});
    refresh.addEventListener("click", async () => {
      refresh.disabled = true;
      // Old companion apps do not implement metadata refresh. Keep local refresh usable.
      try {
        const response = await hass.fetchWithAuth("/api/trackatlas/public-map/package-catalog-refresh", {
          method: "POST", signal: controller.signal,
        });
        if (response.ok && !controller.signal.aborted) this.#acceptPackageUpdates({});
      } catch {
        if (!controller.signal.aborted) this.#acceptPackageUpdates({});
      }
      if (!controller.signal.aborted) await reload();
    }, {signal: controller.signal});
    await reload();
  }

  #closeRoutePlanner() {
    const legend = this.shadowRoot?.querySelector(".map-legend-dialog");
    if (legend instanceof HTMLDialogElement && legend.open) legend.close();
    this.#plannerAbort?.abort();
    this.#plannerAbort = undefined;
    this.#plannerActive = false;
    const menu = this.shadowRoot?.querySelector(".local-map-layer-menu");
    if (menu instanceof HTMLDetailsElement) menu.open = false;
  }

  async #openRoutePlanner(remember = false) {
    if (!this.#hass || this.#state !== "unlocked" || this.#closingVault || !this.#transportPermitted()) return;
    const workspace = this.shadowRoot?.querySelector(".route-planner");
    if (!(workspace instanceof HTMLElement)) return;
    if (this.#drawerSide && !this.#closeDrawer(false)) return;
    this.#closeMapFilter();
    this.#closeMapTrack(false);
    this.#closeRoutePlanner();
    this.#plannerActive = true;
    if (remember) this.#rememberPlannerMode(true);
    // The persisted history mode and filters remain independent of this local map.
    this.#mapAbort?.abort();
    this.#mapAbort = undefined;
    this.#focusRouteAbort?.abort();
    this.#focusRouteAbort = undefined;
    window.clearTimeout(this.#mapDetailTimer);
    window.clearTimeout(this.#mapSpeedTimer);
    this.#map.setBasemap(false);
    this.#map.clear();
    this.#mapResult = undefined;
    this.#mapDetail = undefined;
    const controller = new AbortController();
    this.#plannerAbort = controller;
    const hass = this.#hass;
    const text = messages[this.#language()];
    /** @param {string} selector @param {string} value */
    const label = (selector, value) => {
      const element = workspace.querySelector(selector);
      if (element) element.textContent = value;
    };
    workspace.setAttribute("aria-label", text.mapRoutePlanner);
    label(".local-map-options > summary", text.localMapDevelopment);
    label(".local-map-layer-menu > summary > span", text.localMapLayers);
    label(".local-map-terrain-heading", text.localMapTerrainLayers);
    label(".local-map-pavement-heading", text.mapPavementHeading);
    label(".local-map-pavement-roads + span", text.mapPavementRoads);
    label(".local-map-pavement-cycling + span", text.mapPavementCycling);
    label(".local-map-pavement-gravel + span", text.mapPavementGravel);
    label(".local-map-fuel-heading", text.localMapFuelStations);
    label(".local-map-outdoor-heading", text.localMapOutdoorAccommodation);
    label(".local-map-speed-limits + span", text.localMapSpeedLimits);
    label(".local-map-campsites + span", text.localMapCampsites);
    label(".local-map-shelters + span", text.localMapShelters);
    label(".local-map-cabins + span", text.localMapCabins);
    const menu = /** @type {HTMLDetailsElement} */ (workspace.querySelector(".local-map-layer-menu"));
    /** @type {HTMLElement} */ (workspace.querySelector(".local-map-layer-controls")).hidden = true;
    // A disclosure stays open for repeated selection, but an outside click or Escape closes it.
    this.shadowRoot?.addEventListener("pointerdown", (event) => {
      if (event.target instanceof Node &&
          !workspace.querySelector(".local-map-layer-controls")?.contains(event.target)) menu.open = false;
    }, {signal: controller.signal});
    workspace.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && menu.open) {
        menu.open = false;
        menu.querySelector("summary")?.focus();
        event.stopPropagation();
      }
    }, {signal: controller.signal});
    label(".local-map-gates + span", text.localMapGates);
    label(".local-map-dark + span", text.localMapDark);
    label(".local-map-diagnostics summary", text.localMapDiagnostics);
    label(".local-map-coverage-note", text.localMapCoverageNote);
    label(".local-map-digiroad-coverage + span", text.localMapDigiroadCoverage);
    label(".local-map-digiroad-condition + span", text.localMapDigiroadCondition);
    label(".local-map-hillshade + span", text.mapPackageHillshade);
    label(".local-map-terrain + span", text.localMapTerrain);
    label(".local-map-status", text.localMapLoading);
    const preferenceStatus = /** @type {HTMLElement} */ (workspace.querySelector(".local-map-preference-status"));
    preferenceStatus.hidden = true;
    workspace.addEventListener("change", (event) => {
      if (!(event.target instanceof HTMLInputElement) || !event.target.dataset.plannerLayer) return;
      /** @type {{action: string} & Record<string, string | boolean>} */
      const body = {action: "set_planner_layers"};
      for (const input of workspace.querySelectorAll("input[data-planner-layer]")) {
        if (input instanceof HTMLInputElement && input.dataset.plannerLayer) {
          body[input.dataset.plannerLayer] = input.checked;
        }
      }
      this.#saveSetting(body, () => {
        if (controller.signal.aborted || this.#queuedSettings.has(body.action)) return;
        preferenceStatus.textContent = text.localMapPreferenceFailed;
        preferenceStatus.hidden = !this.#error && this.#state === "unlocked";
      });
    }, {signal: controller.signal});
    const refresh = workspace.querySelector(".local-map-refresh");
    if (refresh instanceof HTMLButtonElement) {
      refresh.textContent = text.mapPackagesRefresh;
      refresh.hidden = true;
      refresh.addEventListener("click", () => void this.#openRoutePlanner(), {signal: controller.signal});
    }
    this.#render(false);
    try {
      // Keep vendor loading outside ordinary history-map initialization.
      const moduleUrl = new URL("./local-map/preview.mjs", import.meta.url).href;
      const { openPreview } = await import(moduleUrl);
      if (!controller.signal.aborted) await openPreview(workspace, hass, controller.signal, text);
    } catch {
      if (!controller.signal.aborted) {
        label(".local-map-status", text.localMapFailed);
        if (refresh instanceof HTMLButtonElement) refresh.hidden = false;
      }
    }
  }

  #resetSession() {
    this.#clearPackageUpdates();
    this.#clearSoftwareVersions();
    this.#closePackageInventory();
    this.#closeRoutePlanner();
    const about = this.shadowRoot?.querySelector(".map-about-dialog");
    if (about instanceof HTMLDialogElement && about.open) about.close();
    void this.#clearRecoverySetup();
    const resetDialog = this.shadowRoot?.querySelector(".recovery-reset-dialog");
    if (resetDialog instanceof HTMLDialogElement) {
      resetDialog.querySelector("form")?.reset();
      if (resetDialog.open) resetDialog.close();
    }
    this.#recoveryConfigured = false;
    this.#recoveryNotice = "";
    this.#backupAbort?.abort();
    this.#backupAbort = undefined;
    if (this.#backupDialog.open) this.#backupDialog.close();
    const archivesDialog = this.shadowRoot?.querySelector(".archives-dialog");
    if (archivesDialog instanceof HTMLDialogElement && archivesDialog.open) archivesDialog.close();
    this.#archiveRequest++;
    this.#archives = [];
    this.#archiveError = "";
    this.#archiveDeleting = false;
    const abandonDialog = this.shadowRoot?.querySelector(".abandon-dialog");
    if (abandonDialog instanceof HTMLDialogElement && abandonDialog.open) abandonDialog.close();
    this.#clearReport();
    this.#clearMap();
    this.#mapMode = "routes";
    this.#historyRestorePending = false;
    this.#pendingPlannerPreference = undefined;
    this.#statusRetryPending = false;
    this.#drawerSide = "";
    this.#drawerOpener = undefined;
    this.#selectedId = undefined;
    this.#area = "activities";
    this.#request++;
    this.#clearImports();
    this.#clearFiles();
    this.#refreshFilesPending = false;
    this.#queuedIdleMinutes = undefined;
    this.#queuedFraming = undefined;
    this.#queuedSettings.clear();
    this.#languagePreference = "auto";
    this.#coordinateFormat = new Intl.NumberFormat(this.#language(), {maximumFractionDigits: 5, useGrouping: false});
    clearTimeout(this.#timer);
    this.#state = "loading";
    this.#osmAllowed = false;
    this.#setupLocalHttp = false;
    this.#pending = false;
    this.#closingVault = false;
    this.#error = "";
    this.#render();
  }

  /** @param {Record<string, string | boolean | number | null>} [body] */
  async #load(body) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#pending) return;
    const request = ++this.#request;
    clearTimeout(this.#timer);
    const previousState = this.#state;
    const previouslyAccessible = previousState === "unlocked" && this.#transportPermitted();
    let restoreWorkspace = false;
    let restorePlanner = false;
    this.#statusRetryPending = false;
    const previousIdle = this.#idleMinutes;
    const restoreIdleFocus = body?.action === "set_idle" &&
      this.shadowRoot?.activeElement === this.#settingsControls.querySelector('select[name="idle"]');
    const restoreLanguageFocus = body?.action === "set_language" &&
      this.shadowRoot?.activeElement === this.#settingsControls.querySelector(".language-trigger");
    const previousTransport = this.#transport;
    const previousLocalHttp = this.#localHttpEnabled;
    const previousOsm = this.#osmAllowed;
    const previousRoad = this.#roadEnabled;
    const previousRoadActive = this.#roadRemoteActive;
    const previousQuality = this.#mapQuality;
    const previousRadius = this.#initialRadius;
    const previousFit = this.#fitTracks;
    this.#pending = true;
    if (body) {
      if (body.action === "lock" || body.action === "set_local_http" || body.action === "restore_archive") {
        void this.#clearRecoverySetup();
        this.#backupAbort?.abort();
        this.#backupAbort = undefined;
        if (this.#backupDialog.open) this.#backupDialog.close();
        this.#closingVault = true;
        this.#clearMap();
        this.#mapMode = "routes";
        this.#selectedId = undefined;
        this.#area = "activities";
        this.#refreshFilesPending = false;
        this.#clearImports();
        this.#clearFiles();
        this.#render(false);
      }
      this.#controls.disabled = true;
      this.#settingsControls.disabled = true;
      /** @type {HTMLFieldSetElement} */ (this.#changePassphraseForm.querySelector("fieldset")).disabled = true;
      /** @type {HTMLButtonElement} */ (this.#changePassphraseForm.querySelector('button[type="submit"]')).disabled = true;
      this.#importControls.disabled = true;
      this.#lockButton.disabled = true;
      this.#policy.disabled = true;
      const consent = this.#basemapConsent.querySelector("button");
      if (consent) consent.disabled = true;
    }
    this.#error = "";
    if (body?.action === "reset_passphrase") this.#recoveryNotice = "";
    this.#errorMessage.hidden = true;
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/vault", {
        cache: "no-store",
        ...(body && {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
      });
      const result = await response.json();
      if (request !== this.#request) return;
      if (response.ok && ["uninitialized", "locked", "unlocked"].includes(result.state)) {
        this.#state = result.state;
        this.#recoveryConfigured = result.recovery_configured === true;
        if (result.state !== "locked") this.#recoveryNotice = "";
        else if (body?.action === "reset_passphrase") this.#recoveryNotice = "recoveryResetSuccess";
        this.#languagePreference = typeof result.language === "string" && result.language !== "auto"
          ? (isLanguageCode(result.language) ? result.language : "en") : "auto";
        this.#coordinateFormat = new Intl.NumberFormat(this.#language(), {maximumFractionDigits: 5, useGrouping: false});
        this.#idleMinutes = result.idle_minutes;
        this.#transport = result.transport;
        this.#localHttpEnabled = result.local_http_enabled === true;
        if (result.state === "unlocked" && this.#transportPermitted()) {
          if (this.#pendingPlannerPreference === result.planner_active) {
            this.#pendingPlannerPreference = undefined;
          }
          restoreWorkspace = !previouslyAccessible || this.#closingVault ||
            body?.action === "restore_archive";
          if (restoreWorkspace) {
            restorePlanner = this.#pendingPlannerPreference ?? (result.planner_active === true);
            for (const input of this.shadowRoot?.querySelectorAll("input[data-planner-layer]") ?? []) {
              if (input instanceof HTMLInputElement && input.dataset.plannerLayer) {
                const value = result.planner_layers?.[input.dataset.plannerLayer];
                input.checked = typeof value === "boolean" ? value : input.defaultChecked;
              }
            }
          }
        } else if (result.state !== "unlocked") {
          this.#pendingPlannerPreference = undefined;
        }
        this.#osmAllowed = result.osm_allowed === true;
        this.#roadEnabled = result.road_matching_enabled;
        this.#roadRemoteActive = result.road_matching_active === true;
        this.#initialRadius = result.map_radius_km ?? 300;
        this.#fitTracks = result.map_fit === true;
        this.#mapQuality = result.map_quality ?? "balanced";
        const style = result.heatmap_style ?? DEFAULT_HEATMAP_STYLE;
        if (style.start !== this.#heatmapStyle.start || style.end !== this.#heatmapStyle.end ||
            style.steps !== this.#heatmapStyle.steps) {
          this.#applyHeatmapStyle(style);
        }
        this.#topSpeedLimit = result.top_speed_display_limit_kmh ?? DEFAULT_TOP_SPEED_DISPLAY_LIMIT;
        this.#topSpeedLimitEnabled = result.top_speed_display_limit_enabled !== false;
        this.#map.setFraming(this.#initialRadius, this.#fitTracks);
        if (previousRadius !== this.#initialRadius || previousFit !== this.#fitTracks) {
          this.#framingPending = true;
        }
        if (result.state !== "uninitialized") this.#setupLocalHttp = false;
      } else {
        this.#error = result.error === "unlock_failed" && body?.action === "reset_passphrase"
          ? "recoveryBadKey" : result.error || "unavailable";
        if (!body || ["vault_locked", "passphrase_change_uncertain", "abandon_uncertain", "restore_uncertain", "not_loaded", "forbidden", "vault_unavailable"].includes(this.#error)) {
          this.#state = ["vault_locked", "passphrase_change_uncertain"].includes(this.#error) ? "locked" : "unavailable";
          this.#statusRetryPending = !body && response.status >= 500;
        }
        if (body?.action === "set_planner_active" && !this.#queuedSettings.has(body.action)) {
          this.#pendingPlannerPreference = undefined;
        }
      }
    } catch {
      if (request !== this.#request) return;
      this.#state = "unavailable";
      // Only a read or a non-sensitive mode preference save is safe to recover automatically.
      this.#statusRetryPending = !body || body.action === "set_planner_active";
      if (body?.action === "change_passphrase" || body?.action === "reset_passphrase") this.#error = "passphrase_change_uncertain";
      if (body?.action === "abandon") this.#error = "abandon_uncertain";
      if (body?.action === "restore_archive") this.#error = "restore_uncertain";
    } finally {
      if (request === this.#request) {
        this.#pending = false;
        this.#closingVault = false;
        this.#render(
          Boolean(body) || this.#state !== previousState || this.#idleMinutes !== previousIdle ||
          this.#transport !== previousTransport || this.#localHttpEnabled !== previousLocalHttp ||
          this.#osmAllowed !== previousOsm
        );
        if (body?.action === "set_language" && this.#state === "unlocked" && this.#error) {
          this.#errorMessage.hidden = true;
        }
        if (body?.action === "change_passphrase" && this.#state === "unlocked") {
          const status = /** @type {HTMLElement} */ (this.#changePassphraseForm.querySelector('[role="status"]'));
          const language = this.#language();
          const text = messages[language];
          status.textContent = !this.#error ? text.passphraseChanged
            : Object.hasOwn(text, this.#error) ? text[/** @type {keyof typeof text} */ (this.#error)] : text.unavailable;
          status.dataset.result = this.#error ? "error" : "success";
          status.hidden = false;
        }
        if (restoreIdleFocus && this.#drawerSide && this.#area === "settings") {
          const select = this.#settingsControls.querySelector('select[name="idle"]');
          if (select instanceof HTMLSelectElement) select.focus();
        }
        if (restoreLanguageFocus && this.#drawerSide && this.#area === "settings") {
          const trigger = this.#settingsControls.querySelector(".language-trigger");
          if (trigger instanceof HTMLButtonElement) trigger.focus();
        }
        if (previousState !== this.#state) {
          if (!this.#vaultHeading.hidden) this.#vaultHeading.focus();
          else if (this.#state === "unlocked" && this.#transportPermitted()) this.#mapActions.find((button) => button.dataset.map === "activities")?.focus();
        }
        if (body?.action === "set_osm_consent" && !this.#error) {
          if (this.#osmAllowed) {
            this.#mapActions.find((button) => button.dataset.map === "activities")?.focus();
          } else {
            this.#settingsHeading.focus();
          }
        }
        if (body?.action === "set_local_http" && !this.#policy.hidden) {
          const control = this.#policy.querySelector('button[role="switch"]:not(:disabled), input[type="checkbox"]');
          if (control instanceof HTMLElement) control.focus();
        }
        if (this.#state === "unlocked" && this.#transportPermitted()) {
          void this.#checkPackageUpdates();
          if (restoreWorkspace || this.#refreshFilesPending || body?.action === "restore_archive" ||
              body?.action === "lock" || body?.action === "set_local_http" ||
              previousTransport !== this.#transport ||
              previousLocalHttp !== this.#localHttpEnabled) {
            this.#refreshFilesPending = false;
            if (restoreWorkspace) {
              this.#historyRestorePending = true;
              if (restorePlanner) {
                void this.#openRoutePlanner();
              } else {
                void this.#loadFiles("", false);
                void this.#loadLibraryMap("restore");
              }
            } else if (!this.#plannerActive) void this.#loadFiles();
          } else if (!this.#historyRestorePending &&
              (previousRoad !== this.#roadEnabled || (previousRoadActive && !this.#roadRemoteActive) ||
              this.#framingPending || previousQuality !== this.#mapQuality)) {
            void this.#loadLibraryMap();
          }
          if (previousRoadActive && !this.#roadRemoteActive && !this.#roadAbort &&
              !this.#roadQueueAbort && this.#drawerSide && this.#area === "road-matching") {
            void this.#loadRoadQueue();
          }
          this.#timer = window.setTimeout(() => void this.#load(), 30000);
          const minutes = this.#queuedIdleMinutes;
          this.#queuedIdleMinutes = undefined;
          if (minutes !== undefined && minutes !== this.#idleMinutes) {
            void this.#load({ action: "set_idle", minutes });
          } else if (this.#queuedFraming) {
            const {radius, fit} = this.#queuedFraming;
            this.#queuedFraming = undefined;
            void this.#load({action: "set_map_framing", radius_km: radius, fit});
          }
          if (this.#queuedSettings.size) {
            // Let the completed save publish its status before the next request starts.
            window.setTimeout(() => this.#flushSettings(), 0);
          }
          if (restoreWorkspace && this.#pendingPlannerPreference !== undefined) {
            this.#rememberPlannerMode(this.#pendingPlannerPreference);
          }
        } else {
          this.#queuedIdleMinutes = undefined;
          this.#queuedFraming = undefined;
          this.#queuedSettings.clear();
          if (!this.#statusRetryPending && this.#state !== "unlocked") {
            this.#pendingPlannerPreference = undefined;
          }
          if (this.#statusRetryPending || this.#state === "unlocked") {
            this.#timer = window.setTimeout(() => void this.#load(), 30000);
          }
        }
        void this.#refreshArchives();
      }
    }
  }

  /** @param {string} action @param {HTMLFormElement} source */
  #submit(action, source) {
    if (this.#pending) return;
    const form = new FormData(source);
    if (action === "initialize" || action === "unlock") {
      this.#form.reset();
      const passphrase = String(form.get("passphrase") ?? "");
      /** @type {Record<string, string | boolean | number>} */
      const data = action === "initialize"
        ? { action, passphrase, confirm: String(form.get("confirmation") ?? ""),
            own_vault: form.has("ownership"),
            ...(this.#setupLocalHttp && { allow_local_http: true }) }
        : { action, passphrase };
      void this.#load(data);
    } else if (action === "change_passphrase") {
      const current = String(form.get("current") ?? "");
      const newPassphrase = String(form.get("new") ?? "");
      const confirm = String(form.get("confirm") ?? "");
      source.reset();
      const status = /** @type {HTMLElement} */ (source.querySelector('[role="status"]'));
      const language = this.#language();
      status.textContent = messages[language].passphraseChanging;
      status.dataset.result = "pending";
      status.hidden = false;
      void this.#load({action, current, new: newPassphrase, confirm});
    } else if (action === "revoke_osm") {
      void this.#load({ action: "set_osm_consent", allow_osm: false });
    } else if (action === "lock") {
      void this.#load({ action });
    }
  }

  #clearImports() {
    this.#uploadAbort?.abort();
    this.#uploadAbort = undefined;
    this.#importResults = [];
    this.#importArchiveCount = undefined;
    this.#importRenderKey = undefined;
    this.#batchMode = undefined;
    this.#previewFiles = [];
    this.#skippedImportFiles.clear();
    this.#importAttachments.clear();
    this.#importCategories = [];
    this.#importOverrides.clear();
    this.#importCategory.replaceChildren();
    this.#importProfile.replaceChildren();
    this.#importNewCategory.value = "";
    this.#importMatchNow.checked = false;
    this.#importMatching = false;
    this.#importMatchFailed = false;
    this.#importYearTag.checked = false;
    this.#importPrefix.value = "";
    this.#prefixHelp.hidden = true;
    this.#importMore.setAttribute("aria-expanded", "false");
  }

  /** @param {HomeAssistant} hass @param {File[]} files @param {AbortSignal} signal
   * @returns {Promise<ImportRow[]>} */
  async #expandImportFiles(hass, files, signal) {
    /** @type {ImportRow[]} */
    const rows = [];
    let logicalCount = files.filter(file => !/\.zip$/i.test(file.name)).length;
    let archiveCount = 0;
    let expandedBytes = 0;
    for (const file of files) {
      if (signal.aborted) return [];
      if (!/\.zip$/i.test(file.name)) {
        rows.push({name: file.name, file, outcome: "importWaiting"});
        continue;
      }
      if (!file.size || file.size > MAX_ARCHIVE_BYTES) {
        rows.push({name: file.name, outcome: file.size ? "archiveTooLarge" : "invalidArchive"});
        continue;
      }
      try {
        const response = await hass.fetchWithAuth("/api/trackatlas/preview", {
          method: "POST",
          cache: "no-store",
          headers: {
            "Content-Type": "application/octet-stream",
            "X-TrackAtlas-Filename": encodeURIComponent(file.name),
          },
          body: file,
          signal,
        });
        const result = await response.json();
        if (signal.aborted) return [];
        if ([401, 403, 409].includes(response.status)) {
          return [{name: file.name, outcome: "importSkipped"}];
        }
        const archive = result?.preview;
        if (!response.ok || archive?.format !== "zip" || !Array.isArray(archive.files) ||
            !Number.isSafeInteger(archive.file_count) || archive.file_count < 1) {
          rows.push({name: file.name, outcome: result?.error === "archiveTooLarge" ? "archiveTooLarge" : "invalidArchive"});
          continue;
        }
        archiveCount += archive.file_count;
        logicalCount += archive.file_count;
        if (logicalCount > MAX_BATCH_FILES) continue;
        for (const entry of archive.files) {
          if (typeof entry.name !== "string") continue;
          if (typeof entry.data !== "string") {
            rows.push({name: entry.name, outcome: entry.error === "import_too_large" ? "import_too_large"
              : entry.error === "invalid_gpx" ? "invalid_gpx" : "invalidArchive"});
            continue;
          }
          const binary = atob(entry.data);
          expandedBytes += binary.length;
          if (expandedBytes > MAX_ARCHIVE_BYTES) {
            this.#importArchiveCount = archiveCount;
            return [{name: file.name, outcome: "archiveTooLarge"}];
          }
          const bytes = Uint8Array.from(binary, character => character.charCodeAt(0));
          const member = new File([bytes], entry.name, {type: "application/octet-stream"});
          rows.push({name: entry.name, file: member, outcome: "importWaiting"});
        }
      } catch {
        if (signal.aborted) return [];
        rows.push({name: file.name, outcome: "invalidArchive"});
      }
    }
    this.#importArchiveCount = archiveCount || undefined;
    if (logicalCount > MAX_BATCH_FILES) {
      return [{name: files.filter(file => /\.zip$/i.test(file.name)).map(file => file.name).join(", "),
        outcome: "import_batch_too_large"}];
    }
    return rows;
  }

  /** @param {File[]} files @param {"preview" | "import"} mode @param {boolean} [tagByYear] */
  async #processGPX(files, mode, tagByYear = false) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" || this.#uploadAbort) return;
    const options = new Map(this.#importResults.filter(row => row.file && row.preview)
      .map(row => [row.file, row.preview]));
    const targets = /** @type {{id: string, profile: RoadProfile}[]} */ ([]);
    const matchNow = this.#importMatchNow.checked && typeof this.#roadEnabled === "boolean";
    const controller = new AbortController();
    this.#uploadAbort = controller;
    this.#batchMode = mode;
    const attachments = new Map(this.#importAttachments);
    this.#importAttachments.clear();
    const skipped = this.#importResults
      .filter(row => row.file && this.#skippedImportFiles.has(row.file))
      .map(row => ({name: row.name, outcome: /** @type {const} */ ("importSkipped")}));
    this.#importMore.setAttribute("aria-expanded", "false");
    this.#previewFiles = [];
    this.#skippedImportFiles.clear();
    const previewing = mode === "preview";
    const prefix = this.#importPrefix.value;
    const failure = previewing ? "previewFailed" : "import_failed";
    this.#error = "";
    this.#importMatchFailed = false;
    this.#importResults = files.map((file) => ({name: file.name, file, outcome: "importWaiting"}));
    if (!previewing) this.#importResults.push(...skipped);
    this.#render(false);
    if (previewing && files.some(file => /\.zip$/i.test(file.name))) {
      const rows = await this.#expandImportFiles(hass, files, controller.signal);
      if (controller.signal.aborted) return;
      this.#importResults = rows;
      this.#render(false);
    }

    for (const row of this.#importResults) {
      if (controller.signal.aborted) return;
      const file = row.file;
      if (!file) continue;
      if (!/\.(?:gpx|tcx|fit)$/i.test(file.name) || !file.size || file.size > MAX_GPX_BYTES) {
        row.outcome = file.size > MAX_GPX_BYTES ? "import_too_large" : "invalid_gpx";
        this.#render(false);
        continue;
      }

      let stop = false;
      try {
        const attachTo = attachments.get(file);
        const displayName = previewing || attachTo ? undefined : importDisplayName(file.name, prefix);
        const members = this.#importMembers(options.get(file));
        const choices = previewing ? undefined : attachTo ? {attach_to: attachTo} : this.#importChoices(file, members);
        const response = await hass.fetchWithAuth(`/api/trackatlas/${mode}`, {
          method: "POST",
          cache: "no-store",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/octet-stream",
            "X-TrackAtlas-Filename": encodeURIComponent(file.name),
            ...(!previewing && !attachTo && tagByYear && {"X-TrackAtlas-Tag-By-Year": "true"}),
            ...(displayName && {"X-TrackAtlas-Activity-Name": encodeURIComponent(displayName)}),
            ...(choices && {"X-TrackAtlas-Import-Choices": encodeURIComponent(JSON.stringify(choices))}),
          },
          body: file,
        });
        const result = await response.json().catch(() => undefined);
        if (controller.signal.aborted) return;
        const outcomeCode = result?.result;
        if (response.ok && previewing && result?.preview) {
          row.outcome = "previewReady";
          row.preview = result.preview;
          this.#previewFiles.push(file);
          if (this.#importMembers(row.preview).some(member => member.possible_matches?.length)) {
            this.#skippedImportFiles.add(file);
          }
        } else if (response.ok && !previewing && (outcomeCode === "imported" || outcomeCode === "attached" || outcomeCode === "duplicate" ||
            outcomeCode === "normalized_duplicate" || outcomeCode === "duplicate_check_pending")) {
          row.outcome = outcomeCode;
          if (outcomeCode === "attached" && this.#detailSpeeds && attachTo?.includes(this.#detailSpeeds.id)) {
            this.#detailSpeeds.controller.abort();
            this.#detailSpeeds = undefined;
          }
          if (matchNow && outcomeCode === "imported" && Array.isArray(result.activity_ids)) {
            for (const [ordinal, id] of result.activity_ids.entries()) {
              const profile = this.#importMemberProfile(file, members[ordinal], ordinal);
              if (profile !== "pending" && profile !== "never") targets.push({id, profile});
            }
          }
        } else {
          const outcome = result?.error;
          row.outcome = typeof outcome === "string" && Object.hasOwn(messages.en, outcome)
            ? /** @type {keyof typeof messages.en} */ (outcome)
            : failure;
          stop = [401, 403, 409].includes(response.status)
            || ["secure_transport", "not_loaded", "vault_unavailable"].includes(row.outcome);
        }
      } catch {
        if (controller.signal.aborted) return;
        row.outcome = failure;
        stop = true;
      }
      this.#render(false);
      if (stop) break;
    }

    if (!controller.signal.aborted && previewing && this.#previewFiles.length) {
      try {
        const classifications = await this.#loadClassificationItems(hass, controller.signal);
        if (!controller.signal.aborted) {
          this.#importCategories = classifications.filter(item => item.kind === "category");
        }
      } catch {
        if (!controller.signal.aborted) this.#importCategories = [];
      }
    }
    if (!controller.signal.aborted && targets.length) {
      this.#importMatching = true;
      this.#render(false);
      try {
        for (const profile of ["auto", "motorcycle", "bicycle"]) {
          for (const {id} of targets.filter(target => target.profile === profile)) {
            if (controller.signal.aborted) return;
            const result = await this.#roadRequest({method: "POST", signal: controller.signal,
              body: JSON.stringify({id, profile})});
            if (result.result === "unmatched") this.#importMatchFailed = true;
          }
        }
      } catch {
        if (!controller.signal.aborted) this.#importMatchFailed = true;
      }
    }
    if (controller.signal.aborted) return;
    this.#importMatching = false;
    this.#uploadAbort = undefined;
    for (const result of this.#importResults) {
      if (result.outcome === "importWaiting") result.outcome = "importSkipped";
      if (!previewing) result.file = undefined;
    }
    if (!previewing) this.#importOverrides.clear();
    const picker = this.#importControls.querySelector('input[type="file"]');
    if (!previewing && picker instanceof HTMLInputElement) picker.value = "";
    this.#render(false);
    if (!previewing) {
      this.#refreshFilesPending = true;
      void this.#load();
    }
  }

  #transportPermitted() {
    return (this.#transport === "secure" && window.isSecureContext)
      || (this.#transport === "local_http" && (this.#localHttpEnabled || this.#setupLocalHttp));
  }

  /** @param {boolean} keepFiltersOpen @param {boolean} keepPoster @param {boolean} keepClassifications */
  #clearFiles(keepFiltersOpen = false, keepPoster = false, keepClassifications = false) {
    if (!keepPoster) {
      this.#posterAbort?.abort();
      this.#posterAbort = undefined;
    }
    if (!keepFiltersOpen) this.#closeActivityFilters();
    this.#searchRefreshDeferred = false;
    this.#clearDeleteForm();
    this.#clearBulkEdit();
    this.#clearMetadata();
    if (!keepClassifications) this.#closeClassifications();
    this.#fileActionAbort?.abort();
    this.#fileActionAbort = undefined;
    this.#fileActionStatus = "";
    this.#filesAbort?.abort();
    this.#filesAbort = undefined;
    this.#files = [];
    this.#activitySelection.clear();
    this.#selectedActivityFiles.clear();
    this.#filesStatus = "";
  }

  #clearMap() {
    this.#reportTrackAbort?.abort();
    this.#reportTrackAbort = undefined;
    this.#reportTrack = undefined;
    this.#reportTrackOpener = undefined;
    this.#reportTrackError = false;
    this.#roadQueueAbort?.abort();
    this.#roadQueueAbort = undefined;
    this.#roadQueueError = false;
    this.#roadSavedMatches = 0;
    this.#roadRows = [];
    this.#roadSelected.clear();
    this.#roadArea.querySelector(".road-queue-list")?.replaceChildren();
    this.#roadArea.querySelector(".road-categories")?.replaceChildren();
    this.#roadMessage.textContent = "";
    this.#roadArea.querySelector(".road-totals")?.replaceChildren();
    const roadSearch = this.#roadArea.querySelector('input[type="search"]');
    if (roadSearch instanceof HTMLInputElement) roadSearch.value = "";
    this.#roadAbort?.abort();
    this.#roadAbort = undefined;
    this.#roadProgress = undefined;
    this.#roadRemoteActive = false;
    this.#framingPending = false;
    window.clearTimeout(this.#mapDetailTimer);
    this.#mapDetail = undefined;
    window.clearTimeout(this.#mapSpeedTimer);
    this.#searchRefreshDeferred = false;
    this.#closeMapFilter();
    this.#mapFilters = emptyFilters();
    this.#activitySearch.value = "";
    this.#mapAbort?.abort();
    this.#mapAbort = undefined;
    this.#focusRouteAbort?.abort();
    this.#focusRouteAbort = undefined;
    this.#map.clear(true);
    this.#mapResult = undefined;
    this.#mapFailed = false;
  }

  /** @param {string | undefined} id */
  #findActivity(id) {
    return this.#files.find((file) => file.id === id)
      ?? this.#mapResult?.files.find((file) => file.id === id);
  }

  /** @returns {import("./activity-map.js").Coordinate | undefined} */
  #homeLocation() {
    const latitude = this.#hass?.config?.latitude;
    const longitude = this.#hass?.config?.longitude;
    if (typeof latitude === "number" && typeof longitude === "number" &&
        Number.isFinite(latitude) && Number.isFinite(longitude)) return [latitude, longitude];
  }

  #positionMapFilter() {
    if (!this.#filterAnchor) return;
    const toolbar = this.#mapToolbar.getBoundingClientRect();
    const anchor = this.#filterAnchor.getBoundingClientRect();
    const top = toolbar.bottom + 12;
    const room = this.#mapSurface.getBoundingClientRect().bottom - top - 12;
    this.#filterPopover.style.setProperty("--map-filter-space", `${Math.max(0, room)}px`);
    this.#filterPopover.style.top = `${top - toolbar.top}px`;
    const width = this.#filterPopover.offsetWidth;
    const centered = anchor.left + (anchor.width - width) / 2 - toolbar.left;
    this.#filterPopover.style.left = `${Math.max(0, Math.min(centered, toolbar.width - width))}px`;
  }

  #closeMapFilter(restoreFocus = false) {
    const anchor = this.#filterAnchor;
    if (!anchor) return false;
    this.#mapChoicesAbort?.abort();
    this.#mapChoicesAbort = undefined;
    this.#filterAnchor = undefined;
    this.#filterPopover.hidden = true;
    this.#filterPopover.replaceChildren();
    anchor.setAttribute("aria-expanded", "false");
    if (restoreFocus) anchor.focus();
    return true;
  }

  /** @param {typeof messages.en} text */
  #filterContent(text) {
    const header = document.createElement("header");
    header.className = "map-filter-header";
    const title = document.createElement("h2");
    title.id = "map-filter-heading";
    title.textContent = this.#filterAnchor?.querySelector("span")?.textContent ?? "";
    header.append(title);
    const body = document.createElement("div");
    const close = this.#button("close-filter", "×");
    close.type = "button";
    close.className = "map-filter-close";
    close.setAttribute("aria-label", text.mapCloseFilter);
    close.addEventListener("click", () => this.#closeMapFilter(true));
    header.append(close);
    const footer = document.createElement("p");
    footer.className = "map-filter-footer";
    footer.textContent = text.mapFiltersImmediate;
    this.#filterPopover.replaceChildren(header, body, footer);
    this.#positionMapFilter();
    return body;
  }

  /** @param {HTMLButtonElement} anchor */
  async #openMapFilter(anchor) {
    const hass = this.#hass;
    if (!hass || this.#state !== "unlocked" || !this.#transportPermitted()) return;
    if (this.#filterAnchor === anchor) {
      this.#closeMapFilter(true);
      return;
    }
    if (this.#drawerSide && !this.#closeDrawer(false)) return;
    this.#closeMapTrack(false);
    this.#closeMapFilter();
    this.#filterAnchor = anchor;
    this.#filterPopover.setAttribute("aria-labelledby", "map-filter-heading");
    anchor.setAttribute("aria-expanded", "true");
    const key = anchor.dataset.map;
    const isRange = key === "date" || key === "rating" || key === "speed";
    this.#filterPopover.dataset.kind = isRange ? "range" : "badges";
    this.#filterPopover.hidden = false;
    if (key === "speed" || key === "date") {
      void this.#loadRangeOptions(hass, key);
      this.#filterPopover.focus();
      return;
    }
    if (key === "rating") {
      this.#showMapRange(key);
      this.#filterPopover.focus();
      return;
    }
    const kind = /** @type {ClassificationKind} */ (key);
    const text = messages[this.#language()];
    const loading = this.#filterContent(text);
    loading.setAttribute("role", "status");
    loading.textContent = text.filtersLoading;
    const controller = new AbortController();
    this.#mapChoicesAbort = controller;
    try {
      const items = await this.#loadClassificationItems(hass, controller.signal);
      if (controller.signal.aborted) return;
      /** @type {HTMLButtonElement[]} */
      const badges = [];
      const update = () => {
        for (const badge of badges) {
          badge.setAttribute("aria-pressed", String(this.#mapFilters.groups[kind].includes(badge.value)));
        }
        this.#refreshFilteredViews();
      };
      const body = this.#filterContent(text);
      body.className = "map-filter-badges";
      body.dataset.filter = kind;
      for (const item of items) {
        if (item.kind !== kind) continue;
        // Selection shows as a tinted badge, without a checkmark. The label
        // has its own element so long names wrap inside an aligned column.
        const badge = this.#button(item.id, "");
        badge.type = "button";
        badge.className = "map-filter-choice";
        const label = document.createElement("span");
        label.className = "filter-choice-label";
        label.textContent = item.name;
        badge.append(label);
        if (kind === "category") prependCategoryIcon(badge, item.icon);
        if (kind === "tag") {
          const icon = this.#filterAnchor?.querySelector("svg")?.cloneNode(true);
          if (icon) badge.prepend(icon);
        }
        badge.setAttribute("aria-pressed", String(this.#mapFilters.groups[kind].includes(item.id)));
        badge.addEventListener("click", () => {
          const selected = this.#mapFilters.groups[kind];
          this.#mapFilters.groups[kind] = selected.includes(item.id)
            ? selected.filter((id) => id !== item.id) : [...selected, item.id];
          update();
        });
        body.append(badge);
        badges.push(badge);
      }
      if (!badges.length) body.textContent = text.mapNoChoices;
      this.#positionMapFilter();
      if (this.shadowRoot?.activeElement === anchor) this.#filterPopover.focus();
    } catch (error) {
      if (!controller.signal.aborted) {
        this.#showClassificationError(error, controller.signal);
        loading.textContent = text.classification_failed;
      }
    } finally {
      if (this.#mapChoicesAbort === controller) this.#mapChoicesAbort = undefined;
    }
  }

  /** @param {HomeAssistant} hass @param {"date" | "speed"} kind */
  async #loadRangeOptions(hass, kind) {
    const text = messages[this.#language()];
    const loading = this.#filterContent(text);
    loading.setAttribute("role", "status");
    loading.textContent = text.mapLoading;
    const controller = new AbortController();
    this.#mapChoicesAbort = controller;
    const option = kind === "speed" ? "speed_bounds" : "date_months";
    const failed = kind === "speed" ? text.mapSpeedFailed : text.mapDateFailed;
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/activity-map", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({filters: this.#mapFilters, mode: this.#mapMode, [option]: true}),
      });
      const result = await response.json();
      if (controller.signal.aborted) return;
      if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
      } else if (response.ok && kind === "date" && Array.isArray(result.date_months) &&
          result.date_months.every((/** @type {unknown} */ month) =>
            typeof month === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(month))) {
        this.#showMapRange("date", null, false, result.date_months);
      } else if (response.ok && kind === "speed" && (result.speed_max === null || Number.isSafeInteger(result.speed_max))) {
        this.#showMapRange("speed", result.speed_max, result.truncated === true);
      } else {
        loading.textContent = failed;
      }
    } catch {
      if (!controller.signal.aborted) loading.textContent = failed;
    } finally {
      if (this.#mapChoicesAbort === controller) this.#mapChoicesAbort = undefined;
    }
  }

  /** @param {"date" | "rating" | "speed"} kind @param {number | null} [speedMax]
   * @param {boolean} [speedLimited] @param {string[]} [months] */
  #showMapRange(kind, speedMax = null, speedLimited = false, months = []) {
    const text = messages[this.#language()];
    const dates = kind === "date";
    const speeds = kind === "speed";
    if (dates && !months.length) {
      this.#filterContent(text).textContent = text.mapNoDates;
      return;
    }
    if (speeds && speedMax === null) {
      const body = this.#filterContent(text);
      body.textContent = speedLimited ? `${text.mapNoSpeeds} ${text.mapSpeedBoundsLimited}` : text.mapNoSpeeds;
      return;
    }
    const floor = 0;
    const step = speeds ? SPEED_FILTER_STEP_KMH : 1;
    const ceiling = dates ? months.length - 1
      : speeds ? Math.ceil((speedMax ?? 0) / step) * step : 5;
    const filters = this.#mapFilters;
    let saved = speeds ? filters.speed_range : filters.rating_range;
    if (dates && filters.start && filters.end) {
      const startMonth = filters.start.slice(0, 7);
      const endMonth = filters.end.slice(0, 7);
      const start = months.findIndex((month) => month >= startMonth);
      const afterEnd = months.findIndex((month) => month > endMonth);
      const end = afterEnd === -1 ? ceiling : afterEnd - 1;
      const first = start === -1 ? ceiling : start;
      saved = [first, Math.max(first, end)];
    }
    const body = this.#filterContent(text);
    body.className = "map-filter-range";
    const labels = dates ? [text.mapStartMonth, text.mapEndMonth]
      : speeds ? [text.mapMinSpeed, text.mapMaxSpeed] : [text.mapMinRating, text.mapMaxRating];
    const speedFormat = speeds ? new Intl.NumberFormat(this.#language(), {
      style: "unit", unit: "kilometer-per-hour",
    }) : undefined;
    const format = (/** @type {number} */ value) => {
      if (speedFormat) return speedFormat.format(value);
      if (!dates) return ratingDescription(value, text);
      const [year, month] = months[value].split("-");
      return `${month}/${year}`;
    };
    const track = document.createElement("div");
    track.className = "map-range-track";
    const rail = document.createElement("div");
    rail.className = "map-range-rail";
    rail.setAttribute("aria-hidden", "true");
    const output = document.createElement("output");
    const dateFields = document.createElement("div");
    dateFields.className = "map-date-fields";
    const dateInputs = dates ? [
      [text.mapEditStartMonth, text.mapEditStartYear], [text.mapEditEndMonth, text.mapEditEndYear],
    ].map((endpointLabels) => {
      const group = document.createElement("span");
      group.className = "map-date-endpoint";
      const [month, year] = endpointLabels.map((label, index) => {
        const input = document.createElement("input");
        input.type = "text";
        input.inputMode = "numeric";
        input.maxLength = index ? 4 : 2;
        input.placeholder = index ? "YYYY" : "MM";
        input.setAttribute("aria-label", label);
        input.addEventListener("beforeinput", (event) => {
          if (event instanceof InputEvent && event.inputType === "insertText" &&
              event.data && /[^0-9]/.test(event.data)) event.preventDefault();
        });
        input.addEventListener("paste", (event) => {
          const pasted = event.clipboardData?.getData("text/plain");
          if (pasted && /[^0-9]/.test(pasted)) event.preventDefault();
        });
        return input;
      });
      group.append(month, "/", year);
      return {group, month, year};
    }) : [];
    if (dates) dateFields.append(dateInputs[0].group, "–", dateInputs[1].group);
    track.append(rail);
    body.append(track, dates ? dateFields : output);
    if (speeds) {
      const note = document.createElement("small");
      note.textContent = speedLimited ? `${text.mapSpeedRecorded} ${text.mapSpeedBoundsLimited}` : text.mapSpeedRecorded;
      body.append(note);
    }
    const entries = labels.map((label, index) => {
      const input = document.createElement("input");
      input.type = "range";
      input.min = String(floor);
      input.max = String(ceiling);
      input.step = String(step);
      input.value = String(Math.max(floor, Math.min(ceiling, saved?.[index] ?? (index ? ceiling : floor))));
      input.disabled = floor === ceiling;
      input.id = `map-filter-${kind}-${index}`;
      input.setAttribute("aria-label", label);
      track.append(input);
      output.htmlFor.add(input.id);
      return input;
    });
    const display = () => {
      const [start, end] = entries.map((input) => Number(input.value));
      if (speeds) {
        output.textContent = `${start.toLocaleString(this.#language())} – ${format(end)}`;
      } else if (dates) {
        dateInputs.forEach(({month, year}, index) => {
          [year.value, month.value] = months[index ? end : start].split("-");
          month.setCustomValidity("");
          year.setCustomValidity("");
        });
      } else {
        output.replaceChildren(starRow(start), " – ", starRow(end));
        output.setAttribute("aria-label", `${format(start)} – ${format(end)}`);
      }
      const span = ceiling - floor;
      track.style.setProperty("--range-start", `${span ? 100 * (start - floor) / span : 0}%`);
      track.style.setProperty("--range-end", `${span ? 100 * (end - floor) / span : 0}%`);
      entries.forEach((input) => input.setAttribute("aria-valuetext", format(Number(input.value))));
    };
    const apply = () => {
      const [start, end] = entries.map((input) => Number(input.value));
      const all = start === floor && end === ceiling;
      if (dates) {
        filters.period = all ? "all" : "custom";
        filters.start = all ? null : months[start] + "-01";
        const last = new Date(months[end] + "-01T00:00:00Z");
        last.setUTCMonth(last.getUTCMonth() + 1, 0);
        filters.end = all ? null : last.toISOString().slice(0, 10);
      } else if (speeds) {
        if (all) delete filters.speed_range;
        else filters.speed_range = [start, end];
      } else if (all) delete filters.rating_range;
      else filters.rating_range = [start, end];
      display();
      if (speeds) {
        this.#render(false);
        window.clearTimeout(this.#mapSpeedTimer);
        this.#mapSpeedTimer = window.setTimeout(() => this.#refreshFilteredViews(), 180);
      } else {
        this.#refreshFilteredViews();
      }
    };
    rail.addEventListener("click", (event) => {
      if (floor === ceiling) return;
      const rect = rail.getBoundingClientRect();
      const fraction = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
      const value = floor + Math.round(fraction * (ceiling - floor) / step) * step;
      const [start, end] = entries.map((input) => Number(input.value));
      const handle = value <= (start + end) / 2 ? entries[0] : entries[1];
      handle.value = String(value);
      handle.focus();
      apply();
    });
    entries.forEach((input, index) => {
      input.addEventListener("input", () => {
        if (Number(entries[0].value) > Number(entries[1].value)) input.value = entries[1 - index].value;
        display();
      });
      input.addEventListener("change", apply);
    });
    dateInputs.forEach(({group, month, year}, index) => {
      /** @param {HTMLInputElement} [focusedField] */
      const commit = (focusedField) => {
        const selected = month.value && year.value.length === 4
          ? months.indexOf(`${year.value}-${month.value.padStart(2, "0")}`) : -1;
        if (selected === -1) {
          const invalid = focusedField ?? month;
          invalid.setCustomValidity(text.mapMonthUnavailable);
          focusedField?.reportValidity();
          return;
        }
        if (selected === Number(entries[index].value)) {
          display();
          return;
        }
        entries[index].value = String(selected);
        if (Number(entries[0].value) > Number(entries[1].value)) entries[1 - index].value = String(selected);
        apply();
      };
      group.addEventListener("input", (event) => {
        const input = event.target;
        if (!(input instanceof HTMLInputElement)) return;
        const digits = input.value.replace(/[^0-9]/g, "").slice(0, input.maxLength);
        if (input.value !== digits) input.value = digits;
        month.setCustomValidity("");
        year.setCustomValidity("");
      });
      group.addEventListener("focusout", (event) => {
        if (!(event.relatedTarget instanceof Node) || !group.contains(event.relatedTarget)) commit();
      });
      group.addEventListener("keydown", (event) => {
        if (event.key !== "Enter" || !(event.target instanceof HTMLInputElement)) return;
        event.preventDefault();
        commit(event.target);
      });
    });
    display();
  }

  /** @param {RequestInit} [options] @param {string} [query] */
  async #roadRequest(options, query = "") {
    if (!this.#hass || this.#state !== "unlocked" || !this.#transportPermitted()) {
      throw new Error("roadMatchUnavailable");
    }
    const response = await this.#hass.fetchWithAuth("/api/trackatlas/road-match" + query, {
      cache: "no-store",
      ...options,
      ...(options?.body && {headers: {"Content-Type": "application/json"}}),
    });
    const data = await response.json().catch(() => undefined);
    if ([401, 403].includes(response.status) || data?.error === "vault_locked") {
      if (!options?.signal?.aborted) {
        this.#resetSession();
        void this.#load();
      }
      throw new Error("roadMatchUnavailable");
    }
    if (!response.ok || !data) throw new Error(data?.error ?? "roadMatchFailed");
    return data;
  }

  async #loadRoadQueue() {
    this.#roadQueueAbort?.abort();
    const controller = new AbortController();
    this.#roadQueueAbort = controller;
    this.#roadQueueError = false;
    this.#renderRoadQueue();
    try {
      /** @type {RoadCandidate[]} */
      const rows = [];
      let after = "";
      do {
        const result = await this.#roadRequest({signal: controller.signal}, after ? "?after=" + after : "");
        if (controller.signal.aborted) return;
        if (!after) this.#roadSavedMatches = result.matched ?? 0;
        rows.push(...result.rows);
        after = result.next;
      } while (after);
      this.#roadRows = rows;
      const ids = new Set(rows.map(row => row.id));
      for (const id of this.#roadSelected) if (!ids.has(id)) this.#roadSelected.delete(id);
    } catch {
      if (!controller.signal.aborted) this.#roadQueueError = true;
    } finally {
      if (this.#roadQueueAbort === controller) {
        this.#roadQueueAbort = undefined;
        this.#renderRoadQueue();
      }
    }
  }

  #visibleRoadRows() {
    const category = /** @type {HTMLSelectElement} */ (this.#roadArea.querySelector(".road-categories"));
    const search = /** @type {HTMLInputElement} */ (this.#roadArea.querySelector('input[type="search"]'));
    const term = search.value.trim().toLocaleLowerCase(this.#language());
    return this.#roadRows.filter(row =>
      row.name.toLocaleLowerCase(this.#language()).includes(term) &&
      (!category.value || row.categories.some(item => item.id === category.value)));
  }

  /** @param {HTMLSelectElement} select @param {RoadProfile | null} value @param {typeof messages.en} text */
  #roadProfileOptions(select, value, text) {
    select.replaceChildren(...Object.entries(roadProfileLabels).map(([key, label]) => new Option(text[label], key)));
    if (value === null) {
      const placeholder = new Option(text.roadMatchProfile, "");
      placeholder.disabled = true;
      select.prepend(placeholder);
    }
    select.value = value ?? "";
  }

  /** @param {string[]} ids @param {RoadProfile} profile */
  async #changeRoadProfiles(ids, profile) {
    if (this.#roadAbort || this.#roadQueueAbort) return false;
    const controller = new AbortController();
    this.#roadAbort = controller;
    this.#roadProgress = undefined;
    this.#roadQueueError = false;
    this.#renderRoadQueue();
    try {
      for (let offset = 0; offset < ids.length; offset += 1000) {
        const batch = ids.slice(offset, offset + 1000);
        await this.#roadRequest({method: "PUT", signal: controller.signal,
          body: JSON.stringify({ids: batch, profile})});
        if (controller.signal.aborted) return false;
        const saved = new Set(batch);
        for (const row of this.#roadRows) {
          if (saved.has(row.id) && row.profile !== profile) {
            row.profile = profile;
            row.retry = false;
          }
        }
        if (profile === "never") {
          this.#roadRows = this.#roadRows.filter(row => !saved.has(row.id));
          for (const id of batch) this.#roadSelected.delete(id);
        }
      }
      return true;
    } catch {
      if (!controller.signal.aborted) this.#roadQueueError = true;
      return false;
    } finally {
      if (this.#roadAbort === controller) {
        this.#roadAbort = undefined;
        this.#renderRoadQueue();
      }
    }
  }

  /** @param {string} id @param {HTMLButtonElement} button */
  async #openActivityRoadPreference(id, button) {
    button.disabled = true;
    const text = messages[this.#language()];
    try {
      const preference = await this.#roadRequest(undefined, "?id=" + id);
      let profile = preference.profile;
      if (!button.isConnected) return;
      const label = document.createElement("label");
      const field = document.createElement("select");
      label.append(text.roadMatchProfile, field);
      this.#roadProfileOptions(field, profile, text);
      field.addEventListener("change", async () => {
        field.disabled = true;
        const selected = /** @type {RoadProfile} */ (field.value);
        if (!(await this.#changeRoadProfiles([id], selected))) {
          field.value = profile;
          field.setCustomValidity(text.roadMatchFailed);
          field.reportValidity();
          field.setCustomValidity("");
        } else profile = selected;
        field.disabled = false;
        if (field.isConnected) field.focus();
      });
      button.replaceWith(label);
      field.focus();
    } catch {
      if (button.isConnected) {
        button.disabled = false;
        button.textContent = text.roadMatchFailed;
      }
    }
  }

  #roadRunRows() {
    const rows = this.#visibleRoadRows();
    const hasSelection = rows.some(row => this.#roadSelected.has(row.id));
    return rows.filter(row => row.profile !== "pending" && row.profile !== "never" &&
      (!hasSelection || this.#roadSelected.has(row.id)));
  }

  async #matchRoadQueue() {
    if (this.#roadAbort || this.#roadQueueAbort || this.#roadRemoteActive) return;
    const rows = this.#roadRunRows();
    if (!rows.length) return;
    const controller = new AbortController();
    this.#roadAbort = controller;
    this.#roadQueueError = false;
    const progress = {total: rows.length, done: 0, matched: 0, unmatched: 0,
      error: /** @type {keyof typeof messages.en | undefined} */ (undefined)};
    this.#roadProgress = progress;
    this.#renderRoadQueue();
    const completed = new Set();
    try {
      for (const profile of ["auto", "motorcycle", "bicycle"]) {
        for (const row of rows.filter(candidate => candidate.profile === profile)) {
          const result = await this.#roadRequest({method: "POST", signal: controller.signal,
            body: JSON.stringify({id: row.id, profile})});
          if (controller.signal.aborted) return;
          progress.done++;
          if (result.result === "unmatched") {
            progress.unmatched++;
            row.retry = true;
          } else {
            progress.matched++;
            completed.add(row.id);
          }
          this.#updateRoadStatus(messages[this.#language()]);
        }
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        const code = error instanceof Error ? error.message : "";
        progress.error = code === "roadMatchUnavailable" || code === "roadMatchBusy" ||
          code === "roadMatchProfileChanged" ? code : "roadMatchFailed";
      }
    } finally {
      if (this.#roadAbort === controller) {
        this.#roadAbort = undefined;
        this.#roadSavedMatches += completed.size;
        this.#roadRows = this.#roadRows.filter(row => !completed.has(row.id));
        for (const id of completed) this.#roadSelected.delete(id);
        this.#renderRoadQueue();
        if (this.#drawerSide && this.#area === "road-matching") void this.#loadRoadQueue();
        if (progress.matched) void this.#loadLibraryMap();
      }
    }
  }

  /** @param {typeof messages.en} text */
  #updateRoadStatus(text) {
    const progress = this.#roadProgress;
    this.#roadMessage.textContent = [
      this.#roadQueueAbort ? text.mapLoading : "",
      progress && this.#roadAbort
        ? text.roadMatchProgress.replace("{done}", String(progress.done)).replace("{total}", String(progress.total))
        : progress ? text.roadMatchSummary.replace("{matched}", String(progress.matched))
          .replace("{unmatched}", String(progress.unmatched)).replace("{pending}", String(progress.total - progress.done))
        : this.#roadRemoteActive ? text.roadMatchActive : "",
      progress?.error ? text[progress.error] : "",
      this.#roadQueueError ? text.roadMatchFailed : "",
    ].filter(Boolean).join(" ");
  }

  #renderRoadQueue() {
    if (this.#roadArea.hidden || this.#state !== "unlocked") return;
    const text = messages[this.#language()];
    for (const node of this.#roadArea.querySelectorAll("[data-road-text]")) {
      node.textContent = text[/** @type {keyof typeof text} */ (node.getAttribute("data-road-text"))];
    }
    const category = /** @type {HTMLSelectElement} */ (this.#roadArea.querySelector(".road-categories"));
    const previousCategory = category.value;
    const categories = new Map(this.#roadRows.flatMap(row => row.categories.map(item => [item.id, item.name])));
    category.replaceChildren(new Option(text.roadQueueAllCategories, ""), ...[...categories]
      .sort(([, a], [, b]) => a.localeCompare(b, this.#language())).map(([id, name]) => new Option(name, id)));
    category.value = categories.has(previousCategory) ? previousCategory : "";
    const bulk = /** @type {HTMLSelectElement} */ (this.#roadArea.querySelector(".road-bulk"));
    this.#roadProfileOptions(bulk, null, text);
    const rows = this.#visibleRoadRows();
    const busy = Boolean(this.#roadAbort || this.#roadQueueAbort || this.#roadRemoteActive);
    const selectedCount = rows.filter(row => this.#roadSelected.has(row.id)).length;
    const selectAll = /** @type {HTMLInputElement} */ (this.#roadArea.querySelector(".road-select-all"));
    selectAll.checked = rows.length > 0 && selectedCount === rows.length;
    selectAll.indeterminate = selectedCount > 0 && selectedCount < rows.length;
    selectAll.disabled = busy || !rows.length;
    const selectionControls = /** @type {HTMLElement} */ (this.#roadArea.querySelector(".road-selection-controls"));
    selectionControls.hidden = !rows.length;
    const selectionLabel = /** @type {HTMLElement} */ (selectionControls.querySelector("span"));
    selectionLabel.textContent = `${text.selectAllActivities} (${rows.length.toLocaleString(this.#language())})`;
    bulk.disabled = busy || !selectedCount;
    category.disabled = busy;
    /** @type {HTMLInputElement} */ (this.#roadArea.querySelector('input[type="search"]')).disabled = busy;
    const runRows = this.#roadRunRows();
    const start = /** @type {HTMLButtonElement} */ (this.#roadArea.querySelector(".road-start"));
    start.disabled = busy || !runRows.length;
    const totals = new Map();
    for (const row of runRows) totals.set(row.profile, (totals.get(row.profile) ?? 0) + 1);
    const summary = /** @type {HTMLElement} */ (this.#roadArea.querySelector(".road-summary"));
    summary.textContent = totals.size
      ? [...totals].map(([profile, count]) => `${text[roadProfileLabels[/** @type {RoadProfile} */ (profile)]]} (${count})`).join(" · ")
      : !rows.length && !busy ? text.roadQueueEmpty : "";
    const list = /** @type {HTMLElement} */ (this.#roadArea.querySelector(".road-queue-list"));
    const focused = this.shadowRoot?.activeElement;
    const focusedRow = focused instanceof HTMLElement ? focused.closest("li")?.getAttribute("data-road-id") : null;
    const focusedSelect = focused instanceof HTMLSelectElement;
    list.replaceChildren(...[...rows].sort((a, b) => a.name.localeCompare(b.name, this.#language())).map(row => {
      const item = document.createElement("li");
      item.dataset.roadId = row.id;
      const label = document.createElement("label");
      const check = document.createElement("input");
      check.type = "checkbox";
      check.checked = this.#roadSelected.has(row.id);
      check.disabled = busy;
      check.addEventListener("change", () => {
        if (check.checked) this.#roadSelected.add(row.id);
        else this.#roadSelected.delete(row.id);
        this.#renderRoadQueue();
      });
      const name = document.createElement("span");
      name.textContent = row.name;
      if (row.retry) {
        const status = document.createElement("small");
        status.textContent = text.roadQueueRejected;
        name.append(status);
      }
      label.append(check, name);
      const profile = document.createElement("select");
      profile.setAttribute("aria-label", `${text.roadMatchProfile} · ${row.name}`);
      this.#roadProfileOptions(profile, row.profile, text);
      profile.disabled = busy;
      profile.addEventListener("change", () => void this.#changeRoadProfiles([row.id], /** @type {RoadProfile} */ (profile.value)));
      item.append(label, profile);
      return item;
    }));
    if (focusedRow && !busy) {
      const row = list.querySelector(`[data-road-id="${CSS.escape(focusedRow)}"]`);
      const control = row?.querySelector(focusedSelect ? "select" : "input");
      if (control instanceof HTMLElement) control.focus({preventScroll: true});
    }
    const rejected = this.#roadRows.filter(row => row.retry).length;
    const counts = this.#roadArea.querySelector(".road-totals");
    if (counts) counts.textContent = this.#roadQueueAbort ? "" : text.roadMatchSummary
      .replace("{matched}", String(this.#roadSavedMatches))
      .replace("{unmatched}", String(rejected))
      .replace("{pending}", String(this.#roadRows.length - rejected));
    this.#updateRoadStatus(text);
  }

  /** @param {typeof messages.en} text */
  #renderRoadSettings(text) {
    const controls = /** @type {HTMLElement} */ (this.#roadSettings.querySelector(".road-settings-controls"));
    const note = this.#roadSettings.querySelector(".road-settings-note");
    const configured = typeof this.#roadEnabled === "boolean";
    if (note) note.textContent = configured ? text.roadMatchInfo : text.roadMatchConfigure;
    for (const element of this.#roadSettings.querySelectorAll("[data-road-setup]")) {
      const key = /** @type {keyof typeof text} */ (element.getAttribute("data-road-setup"));
      element.textContent = text[key];
    }
    controls.hidden = !configured;
    this.#roadUse.checked = this.#roadEnabled === true;
    this.#roadUse.disabled = this.#pending;
    const label = this.#roadUse.closest("label")?.querySelector("span");
    if (label) label.textContent = text.roadMatchEnable;
    if (!this.#roadArea.hidden) this.#renderRoadQueue();
  }

  #renderRadiusValue() {
    const language = this.#language();
    const value = new Intl.NumberFormat(language, {style: "unit", unit: "kilometer"})
      .format(Number(this.#radiusInput.value));
    const output = this.#framingSettings.querySelector("output");
    if (output) output.textContent = value;
    this.#radiusInput.setAttribute("aria-valuetext", value);
  }

  /** @param {typeof messages.en} text */
  #renderFramingSettings(text) {
    const radiusLabel = this.#framingSettings.querySelector(".framing-radius-label span");
    const fitLabel = this.#framingSettings.querySelector(".framing-fit span");
    if (radiusLabel) radiusLabel.textContent = text.mapRadius;
    if (fitLabel) fitLabel.textContent = text.mapFit;
    if (!this.#radiusInput.matches(":focus") && !this.#pending) {
      this.#radiusInput.value = String(this.#initialRadius);
    }
    this.#fitInput.checked = this.#fitTracks;
    this.#fitInput.disabled = this.#pending;
    this.#radiusInput.disabled = this.#fitTracks || this.#pending;
    const qualityLabel = this.#framingSettings.querySelector(".map-quality-label span");
    const qualityHint = this.#framingSettings.querySelector("#map-quality-hint");
    if (qualityLabel) qualityLabel.textContent = text.mapQuality;
    if (qualityHint) qualityHint.textContent = text.mapQualityHint;
    this.#mapQualityInput.options[0].text = text.mapQualityFast;
    this.#mapQualityInput.options[1].text = text.mapQualityBalanced;
    this.#mapQualityInput.options[2].text = text.mapQualityHigh;
    if (!this.#pending) this.#mapQualityInput.value = this.#mapQuality;
    this.#mapQualityInput.disabled = this.#pending;
    this.#renderRadiusValue();
  }

  /** @param {import("./activity-map.js").HeatmapStyle} style */
  #applyHeatmapStyle(style) {
    this.#heatmapStyle = style;
    const palette = heatmapPalette(style);
    const ramp = /** @type {HTMLElement} */ (this.#mapLegend.querySelector(".ramp"));
    const stops = palette.map((color, index) =>
      `rgb(${color.join(", ")}) ${100 * index / palette.length}% ${100 * (index + 1) / palette.length}%`
    );
    ramp.style.backgroundImage = `linear-gradient(90deg, ${stops.join(", ")})`;
    this.#map.setHeatPalette(palette);
  }

  /** @param {typeof messages.en} text */
  #renderHeatmapSettings(text) {
    const fields = /** @type {HTMLFieldSetElement} */ (this.#heatmapForm.querySelector("fieldset"));
    const style = this.#heatmapStyle;
    const start = this.#colorPicker(text, text.heatmapStart, style.start, DEFAULT_HEATMAP_START);
    const end = this.#colorPicker(text, text.heatmapEnd, style.end, DEFAULT_HEATMAP_END);
    const steps = document.createElement("select");
    for (let count = 2; count <= 12; count++) {
      steps.add(new Option(String(count), String(count), false, count === style.steps + 2));
    }
    const colors = document.createElement("div");
    colors.className = "heatmap-color-fields";
    colors.append(start.field, end.field);
    fields.replaceChildren(colors);
    addField(fields, text.heatmapSteps, steps);
    const draft = () => ({start: start.color, end: end.color, steps: Number(steps.value) - 2});
    fields.oninput = appearancePreview(fields, (ctx, path) => {
      const palette = heatmapPalette(draft());
      const gradient = ctx.createLinearGradient(22, 0, 218, 0);
      for (const [index, color] of palette.entries()) {
        const rgb = `rgb(${color.join(", ")})`;
        gradient.addColorStop(index / palette.length, rgb);
        gradient.addColorStop((index + 1) / palette.length, rgb);
      }
      ctx.strokeStyle = gradient;
      ctx.lineWidth = 4;
      ctx.stroke(path);
    });
    fields.onchange = () => {
      this.#saveAppearance(this.#heatmapForm, {action: "set_heatmap_style", ...draft()},
        text.heatmapSaved, text.heatmapSaveFailed);
    };
    this.#heatmapForm.onsubmit = (event) => event.preventDefault();
  }

  /** @param {typeof messages.en} text */
  #renderTopSpeedLimitSettings(text) {
    const form = this.#topSpeedLimitForm;
    const fields = /** @type {HTMLFieldSetElement} */ (form.querySelector("fieldset"));
    const limit = document.createElement("input");
    limit.type = "number";
    limit.min = "0";
    limit.max = String(Number.MAX_SAFE_INTEGER);
    limit.step = "1";
    limit.required = true;
    limit.value = String(this.#topSpeedLimit);
    let enabled = this.#topSpeedLimitEnabled;
    const toggle = this.#settingsSwitch("toggle-top-speed-limit", text.hideHighTopSpeeds, enabled);
    const save = () => {
      if (!limit.validity.valid) return;
      this.#saveAppearance(form, {action: "set_top_speed_limit", limit_kmh: limit.valueAsNumber, enabled},
        text.topSpeedLimitSaved, text.topSpeedLimitSaveFailed);
    };
    limit.disabled = !enabled;
    toggle.addEventListener("click", () => {
      enabled = !enabled;
      if (!enabled && !limit.validity.valid) limit.value = String(this.#topSpeedLimit);
      limit.disabled = !enabled;
      toggle.setAttribute("aria-checked", String(enabled));
      save();
    });
    fields.replaceChildren(toggle);
    addField(fields, text.topSpeedDisplayLimit, limit);
    fields.onchange = save;
    form.onsubmit = (event) => {
      event.preventDefault();
      save();
    };
  }

  /** @param {boolean} active */
  #rememberPlannerMode(active) {
    this.#pendingPlannerPreference = active;
    this.#saveSetting({action: "set_planner_active", active});
  }

  /** @param {{action: string} & Record<string, string | number | boolean | null>} body
   * @param {() => void} [onComplete] */
  #saveSetting(body, onComplete) {
    if (this.#state !== "unlocked") return;
    this.#queuedSettings.set(body.action, async () => {
      await this.#load(body);
      onComplete?.();
    });
    this.#flushSettings();
  }

  #flushSettings() {
    if (this.#pending || this.#state !== "unlocked") return;
    const next = this.#queuedSettings.entries().next().value;
    if (!next) return;
    const [action, save] = next;
    this.#queuedSettings.delete(action);
    void save();
  }

  /** @param {HTMLFormElement} form
   * @param {{action: string} & Record<string, string | number | boolean | null>} body
   * @param {string} saved @param {string} failed */
  #saveAppearance(form, body, saved, failed) {
    const status = /** @type {HTMLParagraphElement} */ (form.querySelector("p"));
    status.hidden = true;
    this.#saveSetting(body, () => {
      if (this.#area === "settings" && this.#state === "unlocked" && !this.#queuedSettings.has(body.action)) {
        status.textContent = this.#error ? failed : saved;
        status.hidden = false;
      }
    });
  }

  #queueMapDetail() {
    if (this.#plannerActive) return;
    window.clearTimeout(this.#mapDetailTimer);
    if (!this.#mapResult || this.#mapAbort) return;
    const detail = this.#map.detail(this.#mapDetail);
    if (detail?.join(",") !== this.#mapDetail?.join(",")) {
      this.#mapDetailTimer = window.setTimeout(() => {
        if (!this.#mapAbort) void this.#loadLibraryMap(undefined, true);
      }, 240);
    }
  }

  /** @param {"restore" | "remember" | "filter"} [view] @param {boolean} [cameraRefresh]
   * @param {"routes" | "heatmap"} [selectedMode] */
  async #loadLibraryMap(view, cameraRefresh = false, selectedMode) {
    const hass = this.#hass;
    if (this.#plannerActive || !hass || !this.isConnected || this.#state !== "unlocked" || !this.#transportPermitted()) return;
    this.#focusRouteAbort?.abort();
    this.#focusRouteAbort = undefined;
    this.#mapAbort?.abort();
    const controller = new AbortController();
    this.#mapAbort = controller;
    window.clearTimeout(this.#mapSpeedTimer);
    window.clearTimeout(this.#mapDetailTimer);
    const fitFiltered = view === "filter";
    const frame = view === "restore" || this.#framingPending;
    const detail = frame || fitFiltered ? undefined : this.#map.detail(this.#mapDetail);
    this.#mapDetail = detail;
    if (!cameraRefresh) {
      this.#map.clear();
      this.#mapResult = undefined;
      this.#mapFailed = false;
      this.#render(false);
    }
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/activity-map", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          filters: this.#mapFilters,
          mode: this.#mapMode,
          view: fitFiltered ? "remember" : view,
          detail,
        }),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (!response.ok || !Array.isArray(result?.files)) {
        if (!cameraRefresh) this.#mapFailed = true;
        return;
      }
      // A pan or zoom during the fetch must not replace the visible layer with
      // obsolete detail. The finally block queues the current viewport next.
      if (cameraRefresh && this.#map.detail(detail)?.join(",") !== detail?.join(",")) return;
      if (view === "restore" && result.view) {
        this.#historyRestorePending = false;
        const restoredFilters = result.view.filters;
        const restoredSearch = restoredFilters.search;
        restoredFilters.search = "";
        const filtersChanged = JSON.stringify(this.#mapFilters) !== JSON.stringify(restoredFilters);
        this.#mapMode = selectedMode ?? result.view.mode;
        this.#mapFilters = restoredFilters;
        this.#activitySearch.value = restoredSearch;
        if (filtersChanged || selectedMode) void this.#loadFiles("", false);
        if (restoredSearch || selectedMode) {
          void this.#loadLibraryMap("remember");
          return;
        }
      }
      if (view === "restore") this.#historyRestorePending = false;
      this.#mapResult = result;
      const home = this.#homeLocation();
      if (this.#mapMode === "heatmap") this.#map.setHeat(result.heat ?? [], home);
      else {
        const routes = result.routes ?? {};
        this.#map.setRoutes(routes, home, result.route_colors);
        const selectedActivityId = this.#drawerSide && this.#area === "activities"
          ? this.#selectedId : this.#map.selection;
        this.#map.selectRoute(selectedActivityId);
        this.#map.setSpeedGradient(
          selectedActivityId,
          this.#detailSpeeds?.id === selectedActivityId
            ? this.#detailSpeeds?.values?.speed_legs ?? [] : [],
        );
      }
      if (frame || fitFiltered) this.#framingPending = false;
      if (fitFiltered) this.#map.fitTracks(this.#mapOverlayInsets());
      else if (frame) this.#map.resetView();
    } catch {
      if (!controller.signal.aborted && !cameraRefresh) this.#mapFailed = true;
    } finally {
      if (!controller.signal.aborted) {
        this.#mapAbort = undefined;
        if (!this.#filesAbort && !this.#findActivity(this.#selectedId)) this.#selectedId = undefined;
        if (cameraRefresh && !this.#drawerSide && this.#state === "unlocked" &&
            !this.#closingVault && this.#transportPermitted()) {
          const language = this.#language();
          this.#renderMap(messages[language], true);
        } else {
          this.#render(false);
        }
        this.#queueMapDetail();
      }
    }
  }

  /** @param {string} id @param {boolean} [fromMap] */
  async #loadFocusedActivityRoute(id, fromMap = false) {
    const hass = this.#hass;
    if (this.#plannerActive || !hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted()) return;

    this.#focusRouteAbort?.abort();
    this.#focusRouteAbort = undefined;
    this.#mapAbort?.abort();
    this.#mapAbort = undefined;
    window.clearTimeout(this.#mapDetailTimer);
    const controller = new AbortController();
    this.#focusRouteAbort = controller;
    const filters = structuredClone(this.#mapFilters);
    const filterSnapshot = JSON.stringify(filters);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/activity-map", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          filters,
          mode: "routes",
          focus_activity_id: id,
        }),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
        return;
      }
      const selectedId = fromMap && !this.#drawerSide ? this.#map.selection : this.#selectedId;
      if (selectedId !== id || this.#mapMode !== "routes" ||
          JSON.stringify(this.#mapFilters) !== filterSnapshot) return;
      if (result?.error === "speed_no_match") {
        this.#mapFailed = false;
        return;
      }
      if (!response.ok || !Array.isArray(result?.files) ||
          !result.routes || typeof result.routes !== "object" || !result.routes[id]) {
        this.#mapFailed = true;
        return;
      }

      const previous = this.#mapResult;
      if (!previous) {
        this.#mapFailed = true;
        return;
      }
      const routes = {...(previous.routes ?? {}), ...result.routes};
      const routeColors = {...previous.route_colors, ...result.route_colors};
      this.#mapResult = {...previous, routes, route_colors: routeColors};
      this.#map.setRoutes(routes, this.#homeLocation(), routeColors);
      this.#map.selectRoute(id);
      this.#map.setSpeedGradient(
        id,
        this.#detailSpeeds?.id === id
          ? this.#detailSpeeds.values?.speed_legs ?? [] : [],
      );
      if (!this.#map.fitRoute(id, this.#mapOverlayInsets(fromMap))) {
        this.#mapFailed = true;
        return;
      }
      this.#mapFailed = false;
    } catch {
      if (!controller.signal.aborted) this.#mapFailed = true;
    } finally {
      if (!controller.signal.aborted && this.#focusRouteAbort === controller) {
        this.#focusRouteAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {boolean} [fromMap] */
  #mapOverlayInsets(fromMap = false) {
    const overlay = fromMap ? this.#mapTrackDetail : this.#workspace;
    if (overlay.hidden || (!fromMap && (!this.#drawerSide || this.#area !== "activities"))) return {};
    const right = fromMap || this.#drawerSide === "right";
    const canvas = this.shadowRoot?.querySelector("canvas");
    if (!(canvas instanceof HTMLCanvasElement)) return {};
    const canvasBounds = canvas.getBoundingClientRect();
    const workspaceBounds = overlay.getBoundingClientRect();
    if (!canvasBounds.width || !workspaceBounds.width) return {};

    const inset = right
      ? canvasBounds.right - workspaceBounds.left
      : workspaceBounds.right - canvasBounds.left;
    const boundedInset = Math.max(0, Math.min(canvasBounds.width, inset));
    if (canvasBounds.width - boundedInset < canvasBounds.width / 4) return {};
    return right
      ? {right: boundedInset}
      : {left: boundedInset};
  }

  /** @param {"" | "activity_deleted" | "metadata_saved" | "bulk_saved" | "bulk_unchanged" | "bulk_delete_done" | "delete_stale"} actionStatus
   * @param {boolean} refreshMap @param {boolean} preserveSelection @param {boolean} keepClassifications */
  async #loadFiles(actionStatus = "", refreshMap = true, preserveSelection = false, keepClassifications = false) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" || !this.#transportPermitted()) return;
    const selectedActivities = preserveSelection ? [...this.#selectedActivityFiles] : [];
    this.#clearFiles(true, true, keepClassifications);
    for (const [id, file] of selectedActivities) {
      this.#activitySelection.add(id);
      this.#selectedActivityFiles.set(id, file);
    }
    const filters = this.#mapFilters;
    const recordedCalendar = !this.#activityFilterCount() && this.#mapFilters.period === "all";
    const controller = new AbortController();
    this.#filesAbort = controller;
    this.#filesStatus = "filesLoading";
    this.#render(false);
    /** @type {string | null} */
    let before = null;
    /** @type {GPXFile[]} */
    const files = [];
    const mapRequest = refreshMap ? this.#loadLibraryMap() : undefined;
    try {
      do {
        const response = await hass.fetchWithAuth("/api/trackatlas/activity-list", {
          method: "POST",
          cache: "no-store",
          signal: controller.signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({filters, before, recorded_calendar: recordedCalendar}),
        });
        const result = await response.json().catch(() => undefined);
        if (controller.signal.aborted) return;
        if (response.ok && Array.isArray(result?.files)) {
          files.push(...result.files);
          before = result.next_cursor;
        } else if (result?.error === "vault_locked") {
          this.#resetSession();
          void this.#load();
          return;
        } else {
          this.#filesStatus = result?.error === "filters_invalid" ? "filters_invalid" : "list_failed";
          return;
        }
      } while (before);
      // Publish only the complete list so monthly totals never describe a partial page.
      this.#files = files;
      if (!refreshMap && this.#mapResult) {
        const byId = new Map(files.map((file) => [file.id, file]));
        const colors = {...this.#mapResult.route_colors};
        for (const file of files) {
          if (file.route_color) colors[file.id] = file.route_color;
          else delete colors[file.id];
        }
        this.#mapResult = {
          ...this.#mapResult,
          files: this.#mapResult.files.map((file) => byId.get(file.id) ?? file),
          route_colors: colors,
        };
        if (this.#mapMode === "routes") {
          this.#map.setRouteColors(colors);
        }
      }
      for (const file of files) {
        if (this.#activitySelection.has(file.id)) {
          this.#selectedActivityFiles.set(file.id, file);
        }
      }
      this.#fileActionStatus = actionStatus;
      this.#filesStatus = files.length ? ""
        : this.#activityFilterCount() || this.#mapFilters.period !== "all"
          ? "filteredEmpty" : "filesEmpty";
    } catch {
      if (!controller.signal.aborted) this.#filesStatus = "list_failed";
    } finally {
      if (!controller.signal.aborted) {
        this.#filesAbort = undefined;
        if (!this.#mapAbort && !this.#findActivity(this.#selectedId)) this.#selectedId = undefined;
        this.#render(this.#state !== "unlocked");
      }
    }
    await mapRequest;
  }

  /** @param {Pick<GPXFile, "id" | "filename">} file @param {"export" | "metrics"} action @param {string} [sourceId] */
  async #runFileAction(file, action, sourceId) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#fileActionAbort) return;

    const controller = new AbortController();
    this.#fileActionAbort = controller;
    const calculate = action === "metrics";
    const failure = calculate ? "metrics_failed" : "export_failed";
    this.#fileActionStatus = calculate ? "calculating_metrics" : "exporting";
    this.#render(false);
    try {
      const path = calculate ? "/api/trackatlas/files" : "/api/trackatlas/export";
      const response = await hass.fetchWithAuth(path, {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: file.id, ...(sourceId && {source_id: sourceId})}),
      });
      if (controller.signal.aborted) return;
      if (response.status === 409) {
        this.#resetSession();
        void this.#load();
      } else if (!response.ok) {
        this.#fileActionStatus = response.status === 404 ? "file_not_found"
          : !calculate && response.status === 429 ? "export_busy" : failure;
      } else if (calculate) {
        this.#fileActionAbort = undefined;
        await this.#loadFiles();
      } else {
        const original = await response.blob();
        if (controller.signal.aborted) return;
        const url = URL.createObjectURL(original);
        const link = document.createElement("a");
        link.href = url;
        link.download = file.filename;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
        this.#fileActionStatus = "";
      }
    } catch {
      if (!controller.signal.aborted) this.#fileActionStatus = failure;
    } finally {
      if (!controller.signal.aborted) {
        this.#fileActionAbort = undefined;
        this.#render(false);
      }
    }
  }

  async #refreshArchives() {
    if (this.#archiveDeleting) return;
    const request = ++this.#archiveRequest;
    const hass = this.#hass;
    if (!hass || !this.isConnected || !this.#transportPermitted() ||
        !["locked", "uninitialized", "unlocked"].includes(this.#state)) {
      this.#archives = [];
      this.#archiveError = "";
      return;
    }
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/vault", {
        method: "POST", cache: "no-store",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          action: "list_archives",
          allow_local_http: this.#state === "uninitialized" && this.#setupLocalHttp,
        }),
      });
      const result = await response.json();
      if (request !== this.#archiveRequest) return;
      if ([401, 403].includes(response.status) ||
          ["not_loaded", "forbidden", "vault_unavailable"].includes(result?.error)) {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (!response.ok || !Array.isArray(result.archives) ||
          !result.archives.every((/** @type {unknown} */ archive) =>
            archive !== null && typeof archive === "object" &&
            "id" in archive && typeof archive.id === "string" &&
            /^[ul]-[0-9a-f]{32}$/.test(archive.id) &&
            "modified" in archive && typeof archive.modified === "number" &&
            Number.isFinite(archive.modified))) {
        throw new Error("archive_failed");
      }
      this.#archives = result.archives;
      this.#archiveError = "";
    } catch {
      if (request !== this.#archiveRequest) return;
      this.#archives = [];
      this.#archiveError = "archive_failed";
    }
    this.#render(false);
  }

  #openArchives() {
    if (this.#pending || this.#archiveDeleting || !this.#archives.length ||
        !this.#transportPermitted()) return;
    const root = /** @type {ShadowRoot} */ (this.shadowRoot);
    const dialog = /** @type {HTMLDialogElement} */ (root.querySelector(".archives-dialog"));
    const restore = /** @type {HTMLFormElement} */ (dialog.querySelector(".archive-restore-form"));
    const remove = /** @type {HTMLFormElement} */ (dialog.querySelector(".archive-delete-form"));
    const options = /** @type {HTMLFieldSetElement} */ (dialog.querySelector(".archive-options"));
    const language = this.#language();
    const text = messages[language];
    dialog.lang = language;
    restore.reset();
    remove.reset();
    remove.hidden = this.#state !== "unlocked";
    for (const element of dialog.querySelectorAll("[data-archive-text]")) {
      const key = /** @type {keyof typeof text} */ (element.getAttribute("data-archive-text"));
      element.textContent = text[key];
    }
    const count = new Intl.NumberFormat(language).format(this.#archives.length);
    /** @type {HTMLElement} */ (dialog.querySelector("#archive-list-title")).textContent =
      text.archiveCount.replace("{count}", count);
    const passphrase = /** @type {HTMLInputElement} */ (restore.querySelector('input[type="password"]'));
    passphrase.placeholder = text.archivePassphrasePlaceholder;
    const dismiss = /** @type {HTMLButtonElement} */ (dialog.querySelector(".archives-dismiss"));
    dismiss.setAttribute("aria-label", languages[language].poster.close);
    dismiss.title = languages[language].poster.close;
    /** @type {HTMLElement} */ (dialog.querySelector(".archives-status")).hidden = true;
    const formatter = new Intl.DateTimeFormat(language, {dateStyle: "medium", timeStyle: "short"});
    const newestFirst = [...this.#archives].sort((first, second) => second.modified - first.modified);
    options.replaceChildren(...newestFirst.map((archive, index) => {
      const label = document.createElement("label");
      label.className = "archive-option";
      const choice = document.createElement("input");
      choice.type = "radio";
      choice.name = "archive";
      choice.value = archive.id;
      choice.checked = index === 0;
      const body = document.createElement("span");
      body.className = "archive-option-body";
      const heading = document.createElement("span");
      heading.className = "archive-option-heading";
      const date = document.createElement("time");
      date.textContent = formatter.format(archive.modified);
      heading.append(date);
      if (index === 0) {
        const latest = document.createElement("span");
        latest.className = "archive-latest";
        latest.textContent = text.archiveLatest;
        heading.append(latest);
      }
      const identifier = document.createElement("code");
      identifier.textContent = archive.id;
      body.append(heading, identifier);
      label.append(choice, body);
      return label;
    }));
    this.#renderArchiveSelection(dialog);
    dialog.showModal();
    /** @type {HTMLInputElement | null} */ (options.querySelector("input:checked"))?.focus();
  }

  /** @param {HTMLDialogElement} dialog */
  #selectedArchive(dialog) {
    const choice = dialog.querySelector(".archive-options input:checked");
    if (choice instanceof HTMLInputElement) return this.#archives.find(archive => archive.id === choice.value);
  }

  /** @param {HTMLDialogElement} dialog */
  #renderArchiveSelection(dialog) {
    const archive = this.#selectedArchive(dialog);
    const formatter = new Intl.DateTimeFormat(dialog.lang, {dateStyle: "medium", timeStyle: "short"});
    /** @type {HTMLElement} */ (dialog.querySelector(".archive-selection time")).textContent =
      archive ? formatter.format(archive.modified) : "";
    /** @type {HTMLElement} */ (dialog.querySelector(".archive-selection code")).textContent = archive?.id ?? "";
    this.#updateArchiveActions(dialog);
  }

  /** @param {HTMLDialogElement} dialog */
  #updateArchiveActions(dialog) {
    const restore = /** @type {HTMLFormElement} */ (dialog.querySelector(".archive-restore-form"));
    const remove = /** @type {HTMLFormElement} */ (dialog.querySelector(".archive-delete-form"));
    const selected = this.#selectedArchive(dialog) !== undefined;
    const busy = this.#archiveDeleting;
    const passphrase = /** @type {HTMLInputElement} */ (restore.querySelector('input[type="password"]'));
    const replace = /** @type {HTMLInputElement} */ (restore.querySelector('input[type="checkbox"]'));
    const deleteConfirmed = /** @type {HTMLInputElement} */ (remove.querySelector('input[type="checkbox"]'));
    const status = /** @type {HTMLElement} */ (dialog.querySelector(".archives-status"));
    /** @type {HTMLButtonElement} */ (restore.querySelector("button")).disabled =
      !selected || busy || !replace.checked || passphrase.value.length === 0;
    /** @type {HTMLButtonElement} */ (remove.querySelector("button")).disabled =
      !selected || busy || !deleteConfirmed.checked || !status.hidden;
    /** @type {HTMLFieldSetElement} */ (dialog.querySelector(".archive-options")).disabled = busy;
    /** @type {HTMLButtonElement} */ (dialog.querySelector(".archives-dismiss")).disabled = busy;
  }

  /** @param {string} id */
  async #deleteArchive(id) {
    const hass = this.#hass;
    if (!hass || this.#state !== "unlocked" || this.#archiveDeleting) return;
    const request = this.#archiveRequest;
    const root = /** @type {ShadowRoot} */ (this.shadowRoot);
    const dialog = /** @type {HTMLDialogElement} */ (root.querySelector(".archives-dialog"));
    const status = /** @type {HTMLElement} */ (dialog.querySelector(".archives-status"));
    this.#archiveDeleting = true;
    status.hidden = true;
    this.#updateArchiveActions(dialog);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/vault", {
        method: "POST", cache: "no-store",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "delete_archive", id, confirm: true}),
      });
      const result = await response.json();
      if (request !== this.#archiveRequest) return;
      if ([401, 403].includes(response.status) ||
          ["vault_locked", "not_loaded", "forbidden", "vault_unavailable"].includes(result?.error)) {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (!response.ok) throw new Error("archive_delete_uncertain");
      this.#archiveDeleting = false;
      dialog.close();
      await this.#refreshArchives();
      return;
    } catch {
      if (request !== this.#archiveRequest) return;
      status.textContent = messages[this.#language()].archive_delete_uncertain;
      status.hidden = false;
    } finally {
      if (request === this.#archiveRequest) {
        this.#archiveDeleting = false;
        this.#updateArchiveActions(dialog);
      }
    }
  }

  async #clearRecoverySetup() {
    const root = this.shadowRoot;
    const hass = this.#hass;
    const identifier = this.#recoverySetupId;
    this.#recoverySetupId = undefined;
    this.#recoveryRequest++;
    this.#recoveryBusy = false;
    this.#recoveryExpired = false;
    clearTimeout(this.#recoveryTimer);
    const dialog = root?.querySelector(".recovery-dialog");
    const form = root?.querySelector("#recovery-form");
    const key = root?.querySelector(".recovery-key-value");
    const copy = root?.querySelector(".recovery-copy");
    const copyStatus = root?.querySelector(".recovery-copy-status");
    const progress = root?.querySelector(".recovery-progress-wrap");
    if (key) key.textContent = "";
    if (copy instanceof HTMLButtonElement) copy.disabled = true;
    if (copyStatus instanceof HTMLElement) {
      copyStatus.textContent = "";
      copyStatus.hidden = true;
    }
    if (progress instanceof HTMLElement) progress.hidden = true;
    if (form instanceof HTMLFormElement) form.reset();
    if (dialog instanceof HTMLDialogElement && dialog.open) dialog.close();
    if (identifier && hass) await this.#cancelRecoverySetup(hass, identifier);
  }

  /** @param {HomeAssistant} hass @param {string} identifier */
  async #cancelRecoverySetup(hass, identifier) {
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/vault", {
        method: "POST", cache: "no-store",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "cancel_recovery_setup", id: identifier}),
      });
      if (!response.ok) throw new Error("Recovery setup cancellation failed");
    } catch {
      // The server also expires pending setup automatically.
      console.warn("TrackAtlas: recovery setup cancellation could not be confirmed.");
    }
  }

  async #copyRecoveryKey() {
    const dialog = /** @type {HTMLDialogElement} */ (this.shadowRoot?.querySelector(".recovery-dialog"));
    const key = /** @type {HTMLElement} */ (dialog.querySelector(".recovery-key-value"));
    const button = /** @type {HTMLButtonElement} */ (dialog.querySelector(".recovery-copy"));
    const status = /** @type {HTMLElement} */ (dialog.querySelector(".recovery-copy-status"));
    const identifier = this.#recoverySetupId;
    const value = key.textContent;
    if (!dialog.open || !identifier || this.#recoveryExpired || !value) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
      } else {
        const temporary = document.createElement("textarea");
        temporary.value = value;
        temporary.readOnly = true;
        temporary.tabIndex = -1;
        temporary.setAttribute("aria-hidden", "true");
        temporary.style.cssText = "position:fixed;inline-size:1px;block-size:1px;opacity:0";
        dialog.append(temporary);
        try {
          temporary.select();
          if (!document.execCommand("copy")) throw new Error("Copy failed");
        } finally {
          temporary.value = "";
          temporary.remove();
          button.focus();
        }
      }
      if (!dialog.open || identifier !== this.#recoverySetupId || this.#recoveryExpired) return;
      status.textContent = messages[this.#language()].recoveryCopySuccess;
      status.hidden = false;
    } catch {
      if (!dialog.open || identifier !== this.#recoverySetupId || this.#recoveryExpired) return;
      status.textContent = messages[this.#language()].recoveryCopyFailed;
      status.hidden = false;
    }
  }

  async #startRecoverySetup() {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#pending || this.#recoveryBusy ||
        this.#state !== "unlocked" || !this.#drawerSide || this.#area !== "settings" ||
        this.#recoveryConfigured || !this.#transportPermitted()) return;
    const request = ++this.#recoveryRequest;
    const started = performance.now();
    this.#recoveryBusy = true;
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/vault", {
        method: "POST", cache: "no-store",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "start_recovery_setup"}),
      });
      const result = await response.json();
      if (request !== this.#recoveryRequest || !this.isConnected ||
          this.#state !== "unlocked" || !this.#drawerSide || this.#area !== "settings") {
        if (typeof result.id === "string" && /^[0-9a-f]{32}$/.test(result.id)) {
          await this.#cancelRecoverySetup(hass, result.id);
        }
        return;
      }
      if (!response.ok || typeof result.id !== "string" || !/^[0-9a-f]{32}$/.test(result.id) ||
          typeof result.recovery_key !== "string" || !/^[0-9a-f]{64}$/.test(result.recovery_key)) {
        if (typeof result.id === "string" && /^[0-9a-f]{32}$/.test(result.id)) {
          await this.#cancelRecoverySetup(hass, result.id);
          if (request !== this.#recoveryRequest) return;
        }
        this.#error = typeof result.error === "string" ? result.error : "unavailable";
        if (["vault_locked", "forbidden", "not_loaded", "vault_unavailable"].includes(this.#error)) {
          this.#resetSession();
          await this.#load();
          return;
        }
        this.#render(false);
        return;
      }
      const root = /** @type {ShadowRoot} */ (this.shadowRoot);
      const dialog = /** @type {HTMLDialogElement} */ (root.querySelector(".recovery-dialog"));
      const form = /** @type {HTMLFormElement} */ (root.querySelector("#recovery-form"));
      const text = messages[this.#language()];
      form.reset();
      dialog.lang = this.#language();
      this.#recoverySetupId = result.id;
      /** @type {HTMLElement} */ (dialog.querySelector("#recovery-title")).textContent = text.recoverySetupTitle;
      /** @type {HTMLElement} */ (dialog.querySelector(".recovery-help")).textContent = text.recoverySetupHelp;
      /** @type {HTMLElement} */ (dialog.querySelector(".recovery-key-value")).textContent = result.recovery_key;
      const copy = /** @type {HTMLButtonElement} */ (dialog.querySelector(".recovery-copy"));
      copy.setAttribute("aria-label", text.recoveryCopy);
      copy.title = text.recoveryCopy;
      copy.disabled = false;
      /** @type {HTMLElement} */ (dialog.querySelector(".recovery-copy-status")).hidden = true;
      /** @type {HTMLElement} */ (dialog.querySelector(".recovery-confirmation span")).textContent = text.recoverySaved;
      /** @type {HTMLElement} */ (dialog.querySelector(".recovery-current-label")).textContent = text.currentPassphrase;
      /** @type {HTMLElement} */ (dialog.querySelector(".recovery-status")).hidden = true;
      /** @type {HTMLButtonElement} */ (dialog.querySelector(".recovery-cancel")).textContent = text.cancelMetadata;
      const submit = /** @type {HTMLButtonElement} */ (dialog.querySelector('button[type="submit"]'));
      submit.textContent = text.recoveryFinish;
      submit.disabled = false;
      dialog.showModal();
      this.#recoveryExpired = false;
      this.#recoveryTimer = window.setTimeout(() => {
        if (this.#recoverySetupId !== result.id) return;
        this.#recoveryExpired = true;
        /** @type {HTMLElement} */ (dialog.querySelector(".recovery-key-value")).textContent = "";
        copy.disabled = true;
        /** @type {HTMLElement} */ (dialog.querySelector(".recovery-copy-status")).hidden = true;
        if (!this.#recoveryBusy) {
          const status = /** @type {HTMLElement} */ (dialog.querySelector(".recovery-status"));
          status.textContent = messages[this.#language()].recovery_setup_expired;
          status.hidden = false;
        }
        /** @type {HTMLButtonElement} */ (dialog.querySelector('button[type="submit"]')).disabled = true;
      }, Math.max(0, 300000 - (performance.now() - started)));
    } catch {
      if (request === this.#recoveryRequest) {
        this.#error = "unavailable";
        this.#render(false);
      }
    } finally {
      if (request === this.#recoveryRequest) {
        this.#recoveryBusy = false;
        this.#render(false);
      }
    }
  }

  async #finishRecoverySetup() {
    const hass = this.#hass;
    const identifier = this.#recoverySetupId;
    const root = this.shadowRoot;
    if (!hass || !identifier || !root || this.#pending || this.#recoveryBusy || this.#recoveryExpired ||
        this.#state !== "unlocked" || !this.#transportPermitted()) return;
    const dialog = /** @type {HTMLDialogElement} */ (root.querySelector(".recovery-dialog"));
    const form = /** @type {HTMLFormElement} */ (root.querySelector("#recovery-form"));
    if (!form.reportValidity()) return;
    const password = /** @type {HTMLInputElement} */ (form.elements.namedItem("passphrase"));
    const passphrase = password.value;
    password.value = "";
    const status = /** @type {HTMLElement} */ (dialog.querySelector(".recovery-status"));
    const progress = /** @type {HTMLElement} */ (dialog.querySelector(".recovery-progress-wrap"));
    const progressStatus = /** @type {HTMLElement} */ (dialog.querySelector(".recovery-progress-status"));
    const progressBar = /** @type {HTMLProgressElement} */ (dialog.querySelector(".recovery-progress"));
    const submit = /** @type {HTMLButtonElement} */ (form.querySelector('button[type="submit"]'));
    const cancel = /** @type {HTMLButtonElement} */ (dialog.querySelector(".recovery-cancel"));
    const request = ++this.#recoveryRequest;
    this.#recoveryBusy = true;
    submit.disabled = true;
    cancel.disabled = true;
    status.hidden = true;
    progressStatus.textContent = messages[this.#language()].recoverySetupRunning;
    progressBar.setAttribute("aria-label", messages[this.#language()].recoverySetupRunning);
    progress.hidden = false;
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/vault", {
        method: "POST", cache: "no-store",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "finish_recovery_setup", id: identifier, passphrase, confirm: true}),
      });
      const result = await response.json();
      if (request !== this.#recoveryRequest) return;
      if (response.ok && result.state === "locked" && result.recovery_configured === true) {
        this.#recoverySetupId = undefined;
        this.#resetSession();
        this.#recoveryNotice = "recoveryEnabled";
        await this.#load();
        return;
      }
      const code = typeof result.error === "string" ? result.error : "restore_uncertain";
      if (["restore_uncertain", "vault_locked", "forbidden", "not_loaded", "vault_unavailable"].includes(code)) {
        this.#recoverySetupId = undefined;
        this.#resetSession();
        this.#state = "unavailable";
        this.#error = code;
        this.#render();
        return;
      }
      const text = messages[this.#language()];
      if (code === "recovery_setup_expired" || code === "recovery_already_configured") {
        this.#recoveryExpired = true;
        clearTimeout(this.#recoveryTimer);
        /** @type {HTMLElement} */ (dialog.querySelector(".recovery-key-value")).textContent = "";
        /** @type {HTMLButtonElement} */ (dialog.querySelector(".recovery-copy")).disabled = true;
        /** @type {HTMLElement} */ (dialog.querySelector(".recovery-copy-status")).hidden = true;
      }
      status.textContent = code === "recovery_already_configured" ? text.recovery_already_configured
        : this.#recoveryExpired ? text.recovery_setup_expired
        : Object.hasOwn(text, code) ? text[/** @type {keyof typeof text} */ (code)] : text.unavailable;
      status.hidden = false;
    } catch {
      if (request !== this.#recoveryRequest) return;
      this.#recoverySetupId = undefined;
      this.#resetSession();
      this.#state = "unavailable";
      this.#error = "restore_uncertain";
      this.#render();
    } finally {
      progress.hidden = true;
      submit.disabled = this.#recoveryExpired;
      cancel.disabled = false;
      if (request === this.#recoveryRequest) this.#recoveryBusy = false;
    }
  }

  /** @param {"export" | "restore"} action */
  #openBackup(action) {
    if (this.#backupAbort || !this.#transportPermitted() ||
        (action === "export" && this.#state !== "unlocked") ||
        !["uninitialized", "locked", "unlocked"].includes(this.#state)) return;
    const text = messages[this.#language()];
    const title = /** @type {HTMLElement} */ (this.#backupDialog.querySelector("#backup-title"));
    const description = /** @type {HTMLElement} */ (this.#backupDialog.querySelector(".backup-description"));
    const fileLabel = /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-file-label"));
    const file = /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("backup"));
    const status = /** @type {HTMLElement} */ (this.#backupForm.querySelector('[role="status"]'));
    const progress = /** @type {HTMLProgressElement} */ (this.#backupForm.querySelector(".backup-progress"));
    const progressWrap = /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-progress-wrap"));
    const percent = /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-percent"));
    const submit = /** @type {HTMLButtonElement} */ (this.#backupForm.querySelector('[type="submit"]'));
    this.#backupForm.reset();
    this.#backupDialog.lang = this.#language();
    this.#backupForm.dataset.action = action;
    title.textContent = action === "export" ? text.backupExport : text.backupRestore;
    description.textContent = text.backupDescription;
    /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-use-recovery span")).textContent = text.recoveryBackupOption;
    /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-new-passphrase span")).textContent = text.newPassphrase;
    /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-confirm-passphrase span")).textContent = text.confirmNewPassphrase;
    /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-use-recovery")).hidden = action !== "restore";
    this.#renderBackupRecoveryFields();
    /** @type {HTMLElement} */ (fileLabel.querySelector("span")).textContent = text.backupFile;
    const actions = languages[this.#language()].poster;
    const dismiss = /** @type {HTMLButtonElement} */ (this.#backupForm.querySelector(".backup-dismiss"));
    const cancel = /** @type {HTMLButtonElement} */ (this.#backupForm.querySelector(".backup-cancel"));
    dismiss.setAttribute("aria-label", actions.close);
    dismiss.title = actions.close;
    dismiss.disabled = false;
    cancel.textContent = actions.cancel;
    cancel.disabled = false;
    fileLabel.hidden = action !== "restore";
    file.required = action === "restore";
    submit.disabled = false;
    submit.textContent = action === "export" ? text.backupExport : text.backupRestore;
    status.textContent = "";
    progressWrap.hidden = true;
    progress.removeAttribute("value");
    percent.textContent = "";
    progress.setAttribute("aria-label", text.backupRunning);
    this.#backupDialog.showModal();
    const firstField = action === "restore" ? file
      : /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("passphrase"));
    firstField.focus();
  }

  #renderBackupRecoveryFields() {
    const recovery = this.#backupForm.dataset.action === "restore" &&
      /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("recovery")).checked;
    const password = /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("passphrase"));
    const text = messages[this.#language()];
    /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-passphrase-label")).textContent =
      recovery ? text.recoveryKeyLabel : text.passphrase;
    password.value = "";
    if (recovery) password.pattern = "[0-9a-f]{64}";
    else password.removeAttribute("pattern");
    for (const selector of [".backup-new-passphrase", ".backup-confirm-passphrase"]) {
      const label = /** @type {HTMLElement} */ (this.#backupForm.querySelector(selector));
      const input = /** @type {HTMLInputElement} */ (label.querySelector("input"));
      label.hidden = !recovery;
      input.required = recovery;
      input.value = "";
    }
  }

  async #runBackup() {
    const hass = this.#hass;
    const action = this.#backupForm.dataset.action;
    if (!hass || !this.isConnected || this.#backupAbort || !this.#transportPermitted() ||
        (action !== "export" && action !== "restore")) return;
    const text = messages[this.#language()];
    const password = /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("passphrase"));
    const recovery = action === "restore" &&
      /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("recovery")).checked;
    const newPassword = /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("new_passphrase"));
    const confirmation = /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("confirm"));
    const fileInput = /** @type {HTMLInputElement} */ (this.#backupForm.elements.namedItem("backup"));
    const status = /** @type {HTMLElement} */ (this.#backupForm.querySelector('[role="status"]'));
    const progress = /** @type {HTMLProgressElement} */ (this.#backupForm.querySelector(".backup-progress"));
    const progressWrap = /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-progress-wrap"));
    const percent = /** @type {HTMLElement} */ (this.#backupForm.querySelector(".backup-percent"));
    const submit = /** @type {HTMLButtonElement} */ (this.#backupForm.querySelector('[type="submit"]'));
    const cancel = /** @type {HTMLButtonElement} */ (this.#backupForm.querySelector(".backup-cancel"));
    const dismiss = /** @type {HTMLButtonElement} */ (this.#backupForm.querySelector(".backup-dismiss"));
    const actions = languages[this.#language()].poster;
    const file = fileInput.files?.[0];
    if (action === "restore" && !file) {
      status.textContent = text.backupFailed;
      return;
    }
    if (recovery && newPassword.value !== confirmation.value) {
      status.textContent = text.passphrase_mismatch;
      return;
    }
    const replace = action === "restore" && this.#state !== "uninitialized";
    if (replace && !window.confirm(text.backupReplaceConfirm)) return;
    const passphrase = password.value;
    const newPassphrase = newPassword.value;
    const confirm = confirmation.value;
    password.value = "";
    newPassword.value = "";
    confirmation.value = "";
    const controller = new AbortController();
    this.#backupAbort = controller;
    clearTimeout(this.#timer);
    submit.disabled = true;
    cancel.textContent = actions.cancel;
    cancel.disabled = true;
    dismiss.disabled = true;
    let uncertain = false;
    let pollTimer = 0;
    let polling = false;
    let pollActive = false;
    /** @param {string} label @param {number} completed @param {number} total */
    const showProgress = (label, completed, total) => {
      if (status.textContent !== label) status.textContent = label;
      if (progress.getAttribute("aria-label") !== label) progress.setAttribute("aria-label", label);
      if (Number.isSafeInteger(completed) && Number.isSafeInteger(total) &&
          total > 0 && completed >= 0 && completed <= total) {
        const value = Math.floor(completed / total * 100);
        progress.max = 100;
        if (!progress.hasAttribute("value") || progress.value !== value) {
          progress.value = value;
          percent.textContent = `${value}%`;
        }
      } else {
        progress.removeAttribute("value");
        percent.textContent = "";
      }
    };
    try {
      /** @type {FileSystemFileHandle | undefined} */
      let saveHandle;
      const now = new Date();
      const date = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
      const backupFilename = `${date}_trackatlas_backup.db`;
      const picker = /** @type {Window & {showSaveFilePicker?: (options: {suggestedName: string}) => Promise<FileSystemFileHandle>}} */ (window).showSaveFilePicker;
      if (action === "export" && picker) {
        try {
          saveHandle = await picker.call(window, {suggestedName: backupFilename});
        } catch (error) {
          if (error instanceof DOMException && error.name === "AbortError") return;
          throw error;
        }
        if (controller.signal.aborted) return;
      }
      status.textContent = text.backupRunning;
      progressWrap.hidden = false;
      progress.removeAttribute("value");
      percent.textContent = "";
      /** @type {RequestInit} */
      const request = {method: "POST", cache: "no-store", signal: controller.signal};
      const random = new Uint8Array(16);
      crypto.getRandomValues(random);
      const progressId = Array.from(random, (byte) => byte.toString(16).padStart(2, "0")).join("");
      if (action === "export") {
        request.headers = {"Content-Type": "application/json"};
        request.body = JSON.stringify({passphrase, progress_id: progressId});
      } else {
        if (!file) return;
        const form = new FormData();
        form.append("metadata", JSON.stringify({
          passphrase, replace,
          allow_local_http: this.#state === "uninitialized" && this.#setupLocalHttp,
          progress_id: progressId,
          backup_size: Number.isSafeInteger(file.size) && file.size > 0 ? file.size : undefined,
          ...(recovery && {recovery: true, new_passphrase: newPassphrase, confirm}),
        }));
        form.append("backup", file);
        request.body = form;
      }
      const responsePromise = hass.fetchWithAuth(`/api/trackatlas/backup/${action}`, request);
      pollActive = true;
      const poll = async () => {
        if (!pollActive || polling) return;
        polling = true;
        try {
          const result = await hass.fetchWithAuth(`/api/trackatlas/backup/${action}/progress`, {
            method: "POST", cache: "no-store", signal: controller.signal,
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({progress_id: progressId}),
          });
          if (!pollActive) return;
          if (!result.ok) {
            showProgress(text.backupRunning, 0, 0);
            return;
          }
          const detail = await result.json();
          if (!pollActive) return;
          if (detail.phase === "creating" || detail.phase === "checking") {
            const label = detail.phase === "creating" ? text.backupCreating : text.backupChecking;
            showProgress(label, detail.completed, detail.total);
          } else if (action === "restore") {
            const labels = {
              restore_uploading: text.restoreUploading,
              restore_staging: text.restoreStaging,
              restore_checking: text.restoreChecking,
              restore_copying: text.restoreCopying,
              restore_preparing: text.restorePreparing,
              restore_publishing: text.restorePublishing,
            };
            if (Object.hasOwn(labels, detail.phase)) {
              showProgress(labels[/** @type {keyof typeof labels} */ (detail.phase)], detail.completed, detail.total);
            }
          }
        } catch {
          if (pollActive && !controller.signal.aborted) showProgress(text.backupRunning, 0, 0);
        } finally {
          polling = false;
        }
      };
      pollTimer = window.setInterval(() => void poll(), 500);
      void poll();
      const response = await responsePromise;
      pollActive = false;
      clearInterval(pollTimer);
      if (controller.signal.aborted) return;
      if (!response.ok) {
        const result = await response.json();
        const code = typeof result?.error === "string" ? result.error : "";
        uncertain = action === "restore" && (code === "restore_uncertain" ||
          (response.status >= 500 &&
            !["restore_unavailable", "restore_failed", "vault_unavailable", "not_loaded"].includes(code)));
        status.textContent = uncertain ? text.restore_uncertain
          : recovery && ["restore_invalid", "unlock_failed"].includes(code) ? text.recoveryBackupInvalid
          : code === "export_failed" ? text.backupFailed : Object.hasOwn(text, code)
          ? text[/** @type {keyof typeof text} */ (code)] : text.backupFailed;
      } else if (action === "export") {
        if (!response.body) throw new Error("Missing backup response");
        const length = Number(response.headers.get("Content-Length"));
        const total = Number.isSafeInteger(length) && length > 0 &&
          !response.headers.has("Content-Encoding") ? length : 0;
        let received = 0;
        showProgress(text.backupDownloading, 0, total);
        const reader = response.body.getReader();
        const stream = new ReadableStream({
          async pull(destination) {
            const chunk = await reader.read();
            if (chunk.done) {
              if (total && received !== total) throw new Error("Incomplete backup response");
              destination.close();
              return;
            }
            received += chunk.value.byteLength;
            if (total && received > total) throw new Error("Invalid backup response length");
            showProgress(text.backupDownloading, received, total);
            destination.enqueue(chunk.value);
          },
          cancel(reason) { return reader.cancel(reason); },
        });
        try {
          if (saveHandle) {
            const writable = await saveHandle.createWritable();
            await stream.pipeTo(writable, {signal: controller.signal});
            if (controller.signal.aborted) return;
            this.#backupDialog.close();
          } else {
            const blob = await new Response(stream).blob();
            if (controller.signal.aborted) return;
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = backupFilename;
            link.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 1000);
            status.textContent = text.backupDownloadStarted;
            cancel.textContent = actions.close;
          }
        } catch (error) {
          await reader.cancel(error);
          throw error;
        }
      } else {
        this.#backupAbort = undefined;
        this.#backupDialog.close();
        this.#resetSession();
        await this.#load();
        return;
      }
    } catch {
      if (!controller.signal.aborted) {
        uncertain = action === "restore";
        status.textContent = uncertain ? text.restore_uncertain : text.backupFailed;
      }
    } finally {
      pollActive = false;
      clearInterval(pollTimer);
      if (this.#backupAbort === controller) {
        this.#backupAbort = undefined;
        progressWrap.hidden = true;
        submit.disabled = uncertain;
        cancel.disabled = false;
        dismiss.disabled = false;
        if (this.#state === "unlocked") this.#timer = window.setTimeout(() => void this.#load(), 30000);
      }
    }
  }

  #closeActivityFilters() {
    this.#filterAbort?.abort();
    this.#filterAbort = undefined;
    this.#activityFilterAccordion.open = false;
    this.#activityFilterChoices.replaceChildren();
  }

  #activityFilterCount() {
    const {rating, rating_range: ratingRange, favorite, missing, groups} = this.#mapFilters;
    return Number(rating !== null || ratingRange !== undefined) + Number(favorite) + missing.length +
      Object.values(groups).reduce((count, ids) => count + ids.length, 0);
  }

  /** @param {ClassificationKind} kind */
  #classificationFilterActive(kind) {
    return this.#mapFilters.groups[kind].length > 0 || this.#mapFilters.missing.includes(kind);
  }

  #hasFlatActivityResults() {
    return this.#activityFilterCount() > 0 ||
      Boolean(this.#activitySearch.value.trim()) ||
      this.#mapFilters.period !== "all";
  }

  #refreshFilteredViews() {
    void this.#loadLibraryMap("filter");
    if (this.#drawerSide && this.#area === "activities" && this.#activitySearch.disabled) {
      this.#searchRefreshDeferred = true;
    } else if (this.#drawerSide && this.#area === "activities") {
      this.#searchRefreshDeferred = false;
      void this.#loadFiles("", false, true);
    }
  }

  #clearSharedFilters() {
    this.#mapFilters = emptyFilters();
    this.#refreshFilteredViews();
  }

  #clearActivityFilters() {
    this.#mapFilters = emptyFilters();
    this.#refreshFilteredViews();
  }

  async #openFilters() {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#filterAbort) return;
    const controller = new AbortController();
    this.#filterAbort = controller;
    const text = messages[this.#language()];
    this.#fileActionStatus = "filtersLoading";
    this.#render(false);
    try {
      const items = await this.#loadClassificationItems(hass, controller.signal);
      if (controller.signal.aborted) return;
      this.#fileActionStatus = "";
      this.#showFilters(text, items);
    } catch (error) {
      this.#showClassificationError(error, controller.signal);
    } finally {
      if (!controller.signal.aborted) {
        this.#filterAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {typeof messages.en} text @param {Classification[]} items */
  #showFilters(text, items) {
    const fields = document.createElement("fieldset");
    const missingLabels = {category: text.noCategory, equipment: text.noEquipment, tag: text.noTag};
    for (const kind of classificationKinds) {
      const {badges: group} = this.#badgeGroup(fields, text[kind], kind);
      this.#choiceBadge(group, "", missingLabels[kind]);
      for (const item of items) {
        if (item.kind !== kind || !item.id) continue;
        const badge = this.#choiceBadge(group, item.id, item.name);
        if (kind === "category") prependCategoryIcon(badge, item.icon);
      }
    }
    const {badges: ratings} = this.#badgeGroup(fields, text.minimumRating, "rating");
    this.#choiceBadge(ratings, "unrated", text.unrated);
    for (const score of [1, 2, 3, 4, 5]) {
      const badge = this.#choiceBadge(ratings, String(score), "");
      badge.prepend(starRow(score), "+");
      badge.setAttribute("aria-label", text.ratingAtLeast.replace("{rating}", String(score)));
    }
    this.#choiceBadge(this.#badgeGroup(fields, text.favorite, "favorite").badges, "", text.favoritesOnly);
    fields.addEventListener("click", (event) => {
      const badge = event.target instanceof Element ? event.target.closest("button") : null;
      const group = badge?.parentElement?.dataset.group;
      if (!(badge instanceof HTMLButtonElement) || !group || badge.disabled) return;
      const value = badge.value;
      const filters = this.#mapFilters;
      /** @template T @param {T[]} values @param {T} value */
      const toggle = (values, value) => values.includes(value)
        ? values.filter((item) => item !== value) : [...values, value];
      if (group === "rating") {
        const range = value === "unrated" ? [0, 0] : [Number(value), 5];
        const current = filters.rating_range;
        if (current?.[0] === range[0] && current?.[1] === range[1]) {
          delete filters.rating_range;
        } else {
          filters.rating_range = [range[0], range[1]];
        }
      } else if (group === "favorite") {
        filters.favorite = !filters.favorite;
      } else {
        const kind = /** @type {ClassificationKind} */ (group);
        if (value) filters.groups[kind] = toggle(filters.groups[kind], value);
        else filters.missing = toggle(filters.missing, kind);
      }
      this.#refreshFilteredViews();
    });
    this.#activityFilterChoices.replaceChildren(fields);
  }

  /** @param {boolean} busy */
  #renderActivityFilterBadges(busy) {
    const filters = this.#mapFilters;
    const fields = this.#activityFilterChoices.querySelector("fieldset");
    if (fields) fields.disabled = busy;
    for (const badge of this.#activityFilterChoices.querySelectorAll("button")) {
      const group = badge.parentElement?.dataset.group;
      let pressed;
      if (group === "rating") {
        const range = filters.rating_range;
        pressed = badge.value === "unrated"
          ? range?.[0] === 0 && range?.[1] === 0
          : Boolean(range && Number(badge.value) === range[0] && range[1] === 5);
      } else if (group === "favorite") pressed = filters.favorite;
      else {
        const kind = /** @type {ClassificationKind} */ (group);
        const ids = filters.groups[kind];
        pressed = badge.value ? ids.includes(badge.value) : filters.missing.includes(kind);
        badge.disabled = Boolean(badge.value && !pressed && ids.length >= MAX_FILTER_LABELS);
      }
      badge.setAttribute("aria-pressed", String(pressed));
    }
  }

  async #requestBulkDelete() {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#fileActionAbort) return;
    const activities = [...this.#selectedActivityFiles.values()]
      .map(({id, revision}) => ({id, revision}));
    const count = activities.length;
    const text = messages[this.#language()];
    if (!count || !window.confirm(text.confirmBulkDelete.replace("{count}", String(count)) + "\n\n" + text.deleteExplanation)) return;
    const body = {activities, confirm: true};
    const controller = new AbortController();
    this.#fileActionAbort = controller;
    this.#fileActionStatus = "deleting_activity";
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/bulk-delete", {
        method: "POST", cache: "no-store", signal: controller.signal,
        headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if (!response.ok) {
        this.#requireClassificationResponse(response, result);
      }
      if (result?.deleted === count) {
        this.#fileActionAbort = undefined;
        await this.#loadFiles("bulk_delete_done");
        this.#filesHeading.focus();
      } else {
        this.#fileActionStatus = "delete_failed";
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      const code = error instanceof Error ? error.message : "";
      if (["vault_locked", "secure_transport", "not_loaded", "vault_unavailable"].includes(code)) {
        this.#resetSession();
        void this.#load();
      } else if (code === "delete_stale") {
        this.#fileActionAbort = undefined;
        await this.#loadFiles("delete_stale");
        this.#filesHeading.focus();
      } else {
        this.#fileActionStatus = "delete_failed";
      }
    } finally {
      if (!controller.signal.aborted && this.#fileActionAbort === controller) {
        this.#fileActionAbort = undefined;
        this.#render(false);
      }
    }
  }

  #clearDeleteForm() {
    this.#deleteForm.onsubmit = null;
    this.#deleteForm.replaceChildren();
    this.#deleteForm.hidden = true;
  }

  /** @param {GPXFile} file @param {typeof messages.en} text */
  #confirmActivityDelete(file, text) {
    const fields = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = text.deleteActivity;
    const target = document.createElement("strong");
    target.textContent = file.name && file.name !== file.filename
      ? file.name + " (" + file.filename + ")" : file.filename;
    const help = document.createElement("p");
    help.textContent = text.deleteExplanation;
    fields.append(legend, target, help);

    const confirm = document.createElement("input");
    confirm.type = "checkbox";
    addField(fields, text.confirmActivityDelete, confirm);
    const remove = this.#button("delete", text.deletePermanently);
    remove.disabled = true;
    const cancel = this.#button("cancel", text.cancelMetadata);
    cancel.type = "button";
    confirm.addEventListener("change", () => { remove.disabled = !confirm.checked; });
    cancel.addEventListener("click", () => {
      const refresh = ["delete_stale", "file_not_found", "delete_invalid", "delete_failed"]
        .includes(this.#fileActionStatus);
      this.#clearDeleteForm();
      this.#fileActionStatus = "";
      if (refresh) void this.#loadFiles();
      else {
        this.#render(false);
        const button = this.#detailContent.querySelector('[data-delete-id="' + CSS.escape(file.id) + '"]');
        if (button instanceof HTMLButtonElement) button.focus();
      }
    });
    const actions = document.createElement("div");
    actions.className = "detail-actions";
    remove.classList.add("activity-primary");
    actions.append(remove, cancel);
    fields.append(actions);
    this.#deleteForm.replaceChildren(fields);
    this.#deleteForm.hidden = false;
    this.#deleteForm.onsubmit = (event) => {
      event.preventDefault();
      if (confirm.checked && !remove.disabled) void this.#deleteActivity(file, fields, confirm);
    };
    this.#render(false);
    cancel.focus();
  }

  /** @param {GPXFile} file @param {HTMLFieldSetElement} fields
   * @param {HTMLInputElement} confirmation */
  async #deleteActivity(file, fields, confirmation) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#fileActionAbort) return;

    const controller = new AbortController();
    this.#fileActionAbort = controller;
    fields.disabled = true;
    this.#fileActionStatus = "deleting_activity";
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/files", {
        method: "DELETE", cache: "no-store", signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: file.id, revision: file.revision, confirm: true}),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if (response.ok && result?.result === "deleted") {
        this.#fileActionAbort = undefined;
        await this.#loadFiles("activity_deleted");
        if (this.#state === "unlocked" && this.#area === "activities") this.#filesHeading.focus();
      } else if ([401, 403].includes(response.status) ||
        ["vault_locked", "secure_transport", "not_loaded", "vault_unavailable"].includes(result?.error)) {
        this.#resetSession();
        void this.#load();
      } else {
        this.#fileActionStatus = result?.error === "delete_stale" ? "delete_stale"
          : result?.error === "delete_invalid" ? "delete_invalid"
          : response.status === 404 ? "file_not_found" : "delete_failed";
      }
    } catch {
      if (!controller.signal.aborted) this.#fileActionStatus = "delete_failed";
    } finally {
      if (!controller.signal.aborted && this.#fileActionAbort === controller) {
        this.#fileActionAbort = undefined;
        confirmation.checked = false;
        confirmation.disabled = true;
        const remove = fields.querySelector('button[type="submit"]');
        if (remove instanceof HTMLButtonElement) remove.disabled = true;
        fields.disabled = false;
        this.#render(false);
      }
    }
  }

  #clearBulkEdit() {
    this.#bulkAbort?.abort();
    this.#bulkAbort = undefined;
    this.#bulkForm.onsubmit = null;
    this.#bulkForm.replaceChildren();
    this.#bulkForm.hidden = true;
  }

  /** @param {BulkEdit} [update] */
  async #bulkEdit(update) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#bulkAbort ||
        !this.#metadataForm.hidden || !this.#labelForm.hidden || !this.#activitySelection.size) return;
    const controller = new AbortController();
    this.#bulkAbort = controller;
    const fields = this.#bulkForm.querySelector("fieldset");
    if (fields) fields.disabled = true;
    const text = messages[this.#language()];
    this.#fileActionStatus = update ? "bulk_saving" : "classification_loading";
    this.#render(false);
    try {
      if (update) {
        const response = await hass.fetchWithAuth("/api/trackatlas/bulk-classifications", {
          method: "POST",
          cache: "no-store",
          signal: controller.signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(update),
        });
        const result = await response.json();
        if (controller.signal.aborted) return;
        this.#requireClassificationResponse(response, result);
        this.#bulkAbort = undefined;
        const refreshMap = result.changed.length > 0 && (
          Boolean(this.#mapAbort || this.#focusRouteAbort || !this.#mapResult) ||
          classificationKinds.some((kind) =>
            Object.hasOwn(update.labels_by_kind, kind) && this.#classificationFilterActive(kind))
        );
        await this.#loadFiles(result.changed.length ? "bulk_saved" : "bulk_unchanged", refreshMap);
      } else {
        const items = await this.#loadClassificationItems(hass, controller.signal);
        if (controller.signal.aborted) return;
        this.#fileActionStatus = "";
        this.#showBulkForm(text, items);
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      const code = error instanceof Error ? error.message : "";
      if (["bulk_stale", "bulk_invalid", "bulk_failed", "association_limit"].includes(code)) {
        this.#fileActionStatus = /** @type {keyof typeof messages.en} */ (code);
      } else {
        this.#showClassificationError(error, controller.signal);
      }
    } finally {
      if (!controller.signal.aborted) {
        this.#bulkAbort = undefined;
        if (fields) fields.disabled = false;
        this.#render(false);
        if (update && this.#bulkForm.hidden) this.#filesHeading.focus();
      }
    }
  }

  /** @param {typeof messages.en} text @param {Classification[]} items */
  #showBulkForm(text, items) {
    const fields = document.createElement("fieldset");
    fields.setAttribute("aria-label", text.bulkEdit);

    const activities = Object.fromEntries([...this.#selectedActivityFiles.values()]
      .map((file) => [file.id, file.revision]));
    const operationOptions = document.createElement("fieldset");
    operationOptions.className = "bulk-operation-options";
    operationOptions.setAttribute("aria-label", text.bulkOperation);
    /** @type {BulkOperation} */
    let operation = "add";
    for (const value of /** @type {const} */ (["add", "replace", "remove"])) {
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "bulk-operation";
      radio.value = value;
      radio.checked = value === operation;
      radio.addEventListener("change", () => { operation = value; });
      const badge = document.createElement("label");
      badge.className = "bulk-operation-choice";
      badge.append(radio, text[value]);
      operationOptions.append(badge);
    }
    fields.append(operationOptions);

    /** @type {Map<ClassificationKind, Set<string>>} */
    const selections = new Map();
    const replaceHelp = document.createElement("p");
    replaceHelp.textContent = text.bulkReplaceHelp;
    const confirm = document.createElement("input");
    confirm.type = "checkbox";
    const confirmation = document.createElement("div");
    addField(confirmation, text.bulkConfirm, confirm);
    const apply = this.#button("apply", text.bulkApply);
    const cancel = this.#button("cancel", text.cancelMetadata);
    cancel.type = "button";
    const refreshApply = () => {
      apply.disabled = !selections.size || (operation !== "add" && !confirm.checked);
    };
    for (const kind of classificationKinds) {
      const group = document.createElement("fieldset");
      group.className = "bulk-classification-group";
      const heading = document.createElement("legend");
      heading.textContent = text[kind];
      const badges = document.createElement("div");
      badges.className = "map-filter-badges";
      for (const item of items) {
        if (item.kind !== kind || !item.id) continue;
        const badge = this.#button(item.id, item.name);
        badge.type = "button";
        badge.className = "map-filter-choice";
        badge.setAttribute("aria-pressed", "false");
        if (kind === "category") prependCategoryIcon(badge, item.icon);
        badges.append(badge);
      }
      const choices = [...badges.querySelectorAll("button")];
      if (!choices.length) badges.textContent = text.mapNoChoices;
      const clear = this.#button("clear-collection", text.bulkClearCollection);
      clear.type = "button";
      clear.className = "map-filter-choice";
      for (const badge of [...choices, clear]) {
        const mark = document.createElement("span");
        mark.className = "map-filter-choice-mark";
        mark.setAttribute("aria-hidden", "true");
        mark.innerHTML = '<svg viewBox="0 0 24 24"><path d="m5 12 4 4L19 6"/></svg>';
        badge.append(mark);
      }
      badges.append(clear);
      const updateBadges = () => {
        const selected = selections.get(kind);
        for (const badge of choices) badge.setAttribute("aria-pressed", String(selected?.has(badge.value) ?? false));
        clear.hidden = operation !== "replace";
        clear.setAttribute("aria-pressed", String(selected?.size === 0));
      };
      badges.addEventListener("click", (event) => {
        const badge = event.target instanceof Element ? event.target.closest("button") : null;
        if (!(badge instanceof HTMLButtonElement)) return;
        const selected = selections.get(kind) ?? new Set();
        if (badge === clear) {
          if (selections.has(kind) && !selected.size) selections.delete(kind);
          else selections.set(kind, new Set());
        } else {
          const id = badge.value;
          if (selected.has(id)) selected.delete(id);
          else selected.add(id);
          if (selected.size) selections.set(kind, selected);
          else selections.delete(kind);
        }
        confirm.checked = false;
        updateBadges();
        refreshApply();
      });
      operationOptions.addEventListener("change", () => {
        if (operation !== "replace" && selections.get(kind)?.size === 0) selections.delete(kind);
        updateBadges();
      });
      updateBadges();
      group.append(heading, badges);
      fields.append(group);
    }
    const refreshOperation = () => {
      replaceHelp.hidden = operation !== "replace";
      confirmation.hidden = operation === "add";
      confirm.checked = false;
      refreshApply();
    };
    operationOptions.addEventListener("change", refreshOperation);
    confirm.addEventListener("change", refreshApply);
    const actions = document.createElement("div");
    actions.className = "detail-actions";
    apply.classList.add("activity-primary");
    actions.append(apply, cancel);
    fields.append(replaceHelp, confirmation, actions);

    cancel.addEventListener("click", () => {
      const refresh = this.#fileActionStatus === "bulk_stale" ||
        this.#fileActionStatus === "classification_unavailable";
      this.#clearBulkEdit();
      this.#fileActionStatus = "";
      if (refresh) void this.#loadFiles();
      else this.#render(false);
      this.#bulkButton.focus();
    });
    this.#bulkForm.replaceChildren(fields);
    this.#bulkForm.hidden = false;
    this.#bulkForm.onsubmit = (event) => {
      event.preventDefault();
      if (apply.disabled) return;
      void this.#bulkEdit({
        activities,
        operation,
        labels_by_kind: Object.fromEntries([...selections].map(([kind, ids]) => [kind, [...ids]])),
        confirm: confirm.checked,
      });
    };
    refreshOperation();
    operationOptions.querySelector("input")?.focus();
  }

  #closeClassifications() {
    this.#labelAbort?.abort();
    this.#labelAbort = undefined;
    this.#labelForm.onsubmit = null;
    this.#labelForm.replaceChildren();
    this.#labelForm.hidden = true;
  }

  /** @param {ClassificationKind} kind @param {ClassificationChange} [change] */
  async #manageClassifications(kind, change) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#labelAbort || this.#metadataAbort || !this.#metadataForm.hidden) return;
    const controller = new AbortController();
    this.#labelAbort = controller;
    const fields = this.#labelForm.querySelector("fieldset");
    if (fields) fields.disabled = true;
    const text = messages[this.#language()];
    const removing = change && "confirmed_usage" in change;
    this.#fileActionStatus = "classification_loading";
    for (const choice of this.#classificationChoices) {
      choice.setAttribute("aria-pressed", String(choice.dataset.kind === kind));
    }
    this.#render(false);
    /** @type {keyof typeof text | ""} */
    let status = "";
    try {
      if (change) {
        const response = await hass.fetchWithAuth("/api/trackatlas/classifications", {
          method: removing ? "DELETE" : "POST",
          cache: "no-store",
          signal: controller.signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(change),
        });
        const result = await response.json();
        if (controller.signal.aborted) return;
        if (removing && result?.error === "classification_in_use") {
          status = "classification_in_use";
        } else {
          this.#requireClassificationResponse(response, result);
          status = removing ? "classification_deleted" : "classification_saved";
          const refreshMap = Boolean(this.#mapAbort || this.#focusRouteAbort || !this.#mapResult) ||
            Boolean(removing && (
              this.#mapFilters.groups[kind].includes(change.id) ||
              (change.confirmed_usage > 0 && this.#mapFilters.missing.includes(kind))
            ));
          if (removing) {
            this.#mapFilters.groups[kind] = this.#mapFilters.groups[kind].filter((id) => id !== change.id);
          }
          if (removing && refreshMap) await this.#loadLibraryMap("remember");
          else if (refreshMap && change.id) await this.#loadLibraryMap();
          if (change.id) await this.#loadFiles("", false, true, true);
        }
      }
      const items = await this.#loadClassificationItems(hass, controller.signal, kind === "equipment");
      if (controller.signal.aborted) return;
      this.#fileActionStatus = status;
      this.#showClassifications(items, text, kind);
      if (change) {
        const button = this.#labelForm.querySelector('button[value="add"]');
        if (button instanceof HTMLButtonElement) button.focus();
      }
    } catch (error) {
      this.#showClassificationError(error, controller.signal);
    } finally {
      if (!controller.signal.aborted) {
        if (fields) fields.disabled = false;
        this.#labelAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {HomeAssistant} hass @param {AbortSignal} signal @param {boolean} [includeLastUsed] @returns {Promise<Classification[]>} */
  async #loadClassificationItems(hass, signal, includeLastUsed = false) {
    const url = "/api/trackatlas/classifications" + (includeLastUsed ? "?include_last_used=1" : "");
    const response = await hass.fetchWithAuth(url, {
      cache: "no-store", signal,
    });
    const data = await response.json();
    this.#requireClassificationResponse(response, data);
    const collator = new Intl.Collator(this.#language(), {sensitivity: "base"});
    return /** @type {Classification[]} */ (data.items)
      .sort((first, second) => collator.compare(first.name, second.name));
  }

  /** @param {Response} response @param {{error?: string}} data */
  #requireClassificationResponse(response, data) {
    if (response.ok) return;
    if ([401, 403].includes(response.status)) throw new Error("vault_locked");
    throw new Error(data?.error);
  }

  /** @param {unknown} error @param {AbortSignal} signal */
  #showClassificationError(error, signal) {
    if (signal.aborted) return;
    const code = error instanceof Error ? error.message : "";
    if (["vault_locked", "secure_transport", "not_loaded", "vault_unavailable"].includes(code)) {
      this.#resetSession();
      void this.#load();
    } else {
      this.#fileActionStatus = (code.startsWith("classification_") || code === "association_limit") && Object.hasOwn(messages.en, code)
        ? /** @type {keyof typeof messages.en} */ (code) : "classification_failed";
    }
  }

  /** @param {typeof messages.en} text @param {string} label
   * @param {string | null | undefined} initialColor @param {string} [defaultColor] */
  #colorPicker(text, label, initialColor, defaultColor = DEFAULT_ROUTE_COLOR) {
    const field = document.createElement("div");
    field.className = "category-color-field";
    const caption = document.createElement("span");
    caption.textContent = label;
    const picker = document.createElement("details");
    picker.className = "category-color-picker";
    const trigger = document.createElement("summary");
    const chip = document.createElement("span");
    chip.className = "category-color-chip";
    chip.setAttribute("aria-hidden", "true");
    trigger.append(chip);
    const panel = document.createElement("div");
    panel.className = "category-color-panel";
    const swatches = document.createElement("div");
    swatches.className = "category-swatches";
    const reset = this.#button("default-color", text.categoryDefaultColor);
    reset.type = "button";
    let color = initialColor ?? null;
    const names = text.routeColorNames.split(",").map((name) => name.trim());
    const update = () => {
      const displayed = routeColor(color ?? defaultColor);
      chip.style.backgroundColor = displayed;
      trigger.setAttribute("aria-label", label + " · " + displayed);
      for (const swatch of swatches.querySelectorAll("button")) {
        swatch.setAttribute("aria-pressed", String(swatch.value.toUpperCase() === displayed.toUpperCase()));
      }
    };
    /** @param {string | null} selected */
    const choose = (selected) => {
      color = selected;
      update();
      picker.open = false;
      trigger.focus();
      field.dispatchEvent(new Event("input", {bubbles: true}));
      field.dispatchEvent(new Event("change", {bubbles: true}));
    };
    for (const [index, hex] of routeColors.entries()) {
      const name = names[index];
      const swatch = this.#button(hex, "");
      swatch.type = "button";
      swatch.style.backgroundColor = hex;
      swatch.setAttribute("aria-label", name);
      swatch.addEventListener("keydown", (event) => {
        const offsets = {ArrowRight: 1, ArrowLeft: -1, ArrowDown: 6, ArrowUp: -6};
        const offset = offsets[/** @type {keyof typeof offsets} */ (event.key)];
        if (offset === undefined && event.key !== "Home" && event.key !== "End") return;
        event.preventDefault();
        const next = event.key === "Home" ? 0 : event.key === "End" ? routeColors.length - 1
          : (index + offset + routeColors.length) % routeColors.length;
        swatches.querySelectorAll("button")[next].focus();
      });
      swatch.addEventListener("click", () => choose(hex));
      swatches.append(swatch);
    }
    reset.addEventListener("click", () => choose(null));
    picker.addEventListener("focusout", (event) => {
      if (!(event.relatedTarget instanceof Node) || !picker.contains(event.relatedTarget)) picker.open = false;
    });
    picker.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !picker.open) return;
      event.stopPropagation();
      picker.open = false;
      trigger.focus();
    });
    panel.append(swatches, reset);
    picker.append(trigger, panel);
    field.append(caption, picker);
    update();
    return {field, get color() { return color; }};
  }

  /** @param {typeof messages.en} text @param {string | undefined} initialIcon */
  #categoryIconPicker(text, initialIcon) {
    const picker = document.createElement("fieldset");
    const heading = document.createElement("legend");
    heading.textContent = text.categoryIcon;
    const badges = document.createElement("div");
    badges.className = "map-filter-badges";
    const language = this.#language();
    const names = languages[language].categoryIcons;
    const options = [["", text.defaultCategoryIcon], ...Object.entries(categoryIcons)
      .map(([id]) => [id, names[/** @type {keyof typeof names} */ (id)]])];
    let selected = initialIcon && Object.hasOwn(categoryIcons, initialIcon) ? initialIcon : "";
    const update = () => {
      for (const badge of badges.querySelectorAll("button")) {
        badge.setAttribute("aria-pressed", String(badge.value === selected));
      }
    };
    for (const [id, name] of options) {
      const badge = this.#button(id, name);
      badge.type = "button";
      badge.className = "map-filter-choice";
      prependCategoryIcon(badge, id);
      badge.addEventListener("click", () => {
        selected = id;
        update();
      });
      badges.append(badge);
    }
    update();
    picker.append(heading, badges);
    return {field: picker, get icon() { return selected || null; }};
  }

  /** @param {Classification[]} items @param {typeof messages.en} text @param {ClassificationKind} kind */
  #showClassifications(items, text, kind) {
    const fields = document.createElement("fieldset");
    const add = this.#button("add", text[addClassificationLabel[kind]]);
    add.type = "button";
    add.className = "activity-primary";
    const editor = document.createElement("div");
    editor.className = "classification-name-editor";
    editor.hidden = true;
    const list = document.createElement("ul");
    list.className = "classification-list";
    list.setAttribute("aria-label", text[kind]);
    list.setAttribute("role", "list");
    const collection = items.filter((item) => item.kind === kind);
    const empty = document.createElement("p");
    empty.textContent = text.classificationsEmpty;

    /** @param {HTMLButtonElement} opener @param {Classification} [current] */
    const openEditor = (opener, current) => {
      const name = document.createElement("input");
      name.required = true;
      name.maxLength = 100;
      name.value = current?.name ?? "";
      const label = document.createElement("label");
      label.append(text.labelName, name);
      let lastUsed;
      if (kind === "equipment" && current) {
        lastUsed = document.createElement("p");
        lastUsed.className = "classification-last-used";
        const value = current.last_used_date
          ? new Intl.DateTimeFormat(this.#language(), {dateStyle: "medium", timeZone: "UTC"})
            .format(new Date(current.last_used_date + "T00:00:00Z"))
          : current.usage_count ? text.unknown : text.equipmentNeverUsed;
        lastUsed.textContent = text.equipmentLastUsed + ": " + value;
      }
      const save = this.#button("save", text.saveClassification);
      const cancel = this.#button("cancel", text.cancelMetadata);
      cancel.type = "button";
      cancel.addEventListener("click", () => {
        editor.replaceChildren();
        editor.hidden = true;
        this.#labelForm.onsubmit = null;
        opener.focus();
      });
      const actions = document.createElement("div");
      actions.className = "detail-actions";
      actions.append(save, cancel);
      const picker = kind === "category" ? this.#colorPicker(text, text.categoryColor, current ? current.color : DEFAULT_ROUTE_COLOR) : undefined;
      const iconPicker = kind === "category" ? this.#categoryIconPicker(text, current?.icon) : undefined;
      editor.replaceChildren(label, ...(lastUsed ? [lastUsed] : []), ...(picker ? [picker.field] : []), ...(iconPicker ? [iconPicker.field] : []), actions);
      editor.hidden = false;
      this.#labelForm.onsubmit = (event) => {
        event.preventDefault();
        if (name.value.trim()) void this.#manageClassifications(kind, {
          kind, id: current?.id ?? null, name: name.value,
          ...(picker && {color: picker.color}),
          ...(iconPicker && {icon: iconPicker.icon}),
        });
      };
      name.focus();
    };
    add.addEventListener("click", () => openEditor(add));
    for (const item of collection) {
      const row = document.createElement("li");
      const name = document.createElement("strong");
      name.textContent = item.name;
      if (item.color) {
        const chip = document.createElement("span");
        chip.className = "category-color-chip";
        chip.style.backgroundColor = routeColor(item.color);
        chip.setAttribute("aria-hidden", "true");
        name.prepend(chip);
      }
      if (kind === "category") prependCategoryIcon(name, item.icon);
      const edit = this.#button("edit", text.editLabel);
      edit.type = "button";
      edit.setAttribute("aria-label", text.editClassification + " " + item.name);
      // Listing actions show as icons, so the tooltip repeats the accessible name.
      edit.title = text.editClassification + " " + item.name;
      edit.addEventListener("click", () => openEditor(edit, item));
      const remove = this.#button("delete", text.deleteLabel);
      remove.type = "button";
      remove.className = "danger";
      remove.setAttribute("aria-label", text.deleteClassification + " " + item.name);
      remove.title = text.deleteClassification + " " + item.name;
      remove.addEventListener("click", () => {
        const message = text.confirmClassificationDelete.replace("{name}", () => item.name);
        const warning = item.usage_count ? "\n\n" + text.classificationDeleteLinks
          .replace("{count}", String(item.usage_count)) : "";
        if (window.confirm(message + warning)) void this.#manageClassifications(kind, {
          kind, id: item.id, confirmed_usage: item.usage_count,
        });
      });
      const actions = document.createElement("div");
      actions.className = "detail-actions";
      actions.append(edit, remove);
      row.append(name, actions);
      list.append(row);
    }
    fields.append(add, editor, collection.length ? list : empty);
    this.#labelForm.onsubmit = null;
    this.#labelForm.replaceChildren(fields);
    this.#labelForm.hidden = false;
  }

  #clearMetadata() {
    this.#metadataAbort?.abort();
    this.#metadataAbort = undefined;
    this.#metadataForm.onsubmit = null;
    this.#metadataForm.replaceChildren();
    this.#metadataForm.hidden = true;
    this.#detailContent.after(this.#metadataForm);
  }

  /** @param {GPXFile} file @param {typeof messages.en} text
   * @param {ActivityMetadata} [update] @param {ActivityMetadata} [previous] */
  async #editMetadata(file, text, update, previous) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#metadataAbort || this.#labelAbort || !this.#labelForm.hidden) return;

    const controller = new AbortController();
    this.#metadataAbort = controller;
    const fields = this.#metadataForm.querySelector("fieldset");
    if (fields) fields.disabled = true;
    this.#fileActionStatus = update ? "metadata_saving" : "metadata_loading";
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/metadata", {
        method: update ? "PUT" : "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: file.id, ...update}),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if (response.status === 401 || response.status === 403 || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
      } else if (!response.ok || !result) {
        this.#fileActionStatus = result?.error === "metadata_stale" ? "metadata_stale"
          : result?.error === "metadata_invalid" ? "metadata_invalid"
          : result?.error === "classification_unavailable" ? "classification_unavailable"
          : response.status === 404 ? "file_not_found" : "metadata_failed";
      } else if (update) {
        this.#metadataAbort = undefined;
        const filters = this.#mapFilters;
        const changedLabels = (/** @type {ClassificationKind} */ kind) => {
          const before = previous?.associations?.[kind] ?? [];
          const after = update.associations?.[kind] ?? [];
          return before.length !== after.length || before.some((id) => !after.includes(id));
        };
        const refreshMap = !previous || Boolean(this.#mapAbort || this.#focusRouteAbort || !this.#mapResult) ||
          previous.date_override !== update.date_override ||
          ((filters.rating !== null || filters.rating_range !== undefined) && previous.rating !== update.rating) ||
          (filters.favorite && previous.favorite !== update.favorite) ||
          (Boolean(filters.search) && (previous.name !== update.name || previous.notes !== update.notes)) ||
          classificationKinds.some((kind) => this.#classificationFilterActive(kind) && changedLabels(kind));
        const fromReport = this.#reportTrack?.id === file.id;
        await this.#loadFiles("metadata_saved", refreshMap);
        if (fromReport && this.#reportTrack?.id === file.id) {
          await this.#openReportTrack(file.id, undefined, false);
          if (this.#area === "reports" && this.#drawerSide) void this.#loadReport();
        }
      } else {
        const items = await this.#loadClassificationItems(hass, controller.signal);
        if (controller.signal.aborted) return;
        this.#fileActionStatus = "";
        this.#showMetadataForm(file, text, result, items);
      }
    } catch (error) {
      if (error instanceof Error && error.message === "vault_locked") {
        this.#showClassificationError(error, controller.signal);
      } else if (!controller.signal.aborted) {
        this.#fileActionStatus = "metadata_failed";
      }
    } finally {
      if (!controller.signal.aborted) {
        this.#metadataAbort = undefined;
        if (fields) fields.disabled = false;
        this.#render(false);
        if (update && this.#metadataForm.hidden) this.#focusEdit(file);
      }
    }
  }

  /** @param {GPXFile} file */
  #focusEdit(file) {
    const edit = this.#mapTrackDetail.hidden
      ? this.#detailContent.querySelector('[data-edit-id="' + CSS.escape(file.id) + '"]')
      : this.#mapTrackDetail.querySelector(".map-track-edit");
    if (edit instanceof HTMLButtonElement) edit.focus();
    else if (this.#state === "unlocked" && this.#area === "activities") this.#filesHeading.focus();
  }

  /** @param {GPXFile} file @param {typeof messages.en} text @param {ActivityMetadata} metadata
   * @param {Classification[]} items */
  #showMetadataForm(file, text, metadata, items) {
    const fields = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = text.editMetadata;
    fields.append(legend);

    const name = document.createElement("input");
    name.required = true;
    name.maxLength = 255;
    name.value = metadata.name;
    addField(fields, text.activityName, name);
    const choices = {
      category: this.#assignmentOptions(fields, "category", text, items, metadata),
      equipment: this.#assignmentOptions(fields, "equipment", text, items, metadata),
      tag: this.#assignmentOptions(fields, "tag", text, items, metadata),
    };
    if (!Object.values(choices).some((boxes) => boxes.length)) {
      const empty = document.createElement("p");
      empty.textContent = text.noAssignableLabels;
      fields.append(empty);
    }

    const {badges: ratingGroup} = this.#badgeGroup(fields, text.rating, "rating");
    let rating = metadata.rating;
    for (const score of [1, 2, 3, 4, 5]) {
      const badge = this.#choiceBadge(ratingGroup, String(score), "");
      badge.prepend(starRow(score));
      badge.setAttribute("aria-label", ratingDescription(score, text));
      badge.setAttribute("aria-pressed", String(rating === score));
      badge.addEventListener("click", () => {
        rating = rating === score ? null : score;
        for (const choice of ratingGroup.querySelectorAll("button")) {
          choice.setAttribute("aria-pressed", String(Number(choice.value) === rating));
        }
      });
    }
    const favorite = document.createElement("input");
    favorite.type = "checkbox";
    favorite.checked = metadata.favorite;
    addField(fields, text.favorite, favorite);
    const notes = document.createElement("textarea");
    notes.rows = 3;
    notes.maxLength = 2000;
    notes.value = metadata.notes ?? "";
    addField(fields, text.notes, notes);
    const date = document.createElement("input");
    date.type = "date";
    date.max = "9999-12-31";
    date.value = metadata.date_override ?? "";
    const dates = document.createElement("fieldset");
    dates.className = "activity-dates";
    const gpxDate = document.createElement("p");
    const gpxDateLabel = document.createElement("strong");
    gpxDateLabel.textContent = text.gpxDate;
    const gpxDateValue = document.createElement("span");
    gpxDateValue.textContent = file.gpx_date ?? text.noGpxDate;
    gpxDate.append(gpxDateLabel, gpxDateValue);
    const overrideHelp = document.createElement("small");
    overrideHelp.id = "date-override-help";
    overrideHelp.textContent = text.overrideHelp;
    date.setAttribute("aria-describedby", overrideHelp.id);
    dates.append(gpxDate);
    addField(dates, text.dateOverride, date);
    dates.append(overrideHelp);
    fields.append(dates);

    const save = this.#button("save", text.saveMetadata);
    const cancel = this.#button("cancel", text.cancelMetadata);
    cancel.type = "button";
    cancel.addEventListener("click", () => {
      this.#clearMetadata();
      this.#fileActionStatus = "";
      this.#render(false);
      this.#focusEdit(file);
    });
    const actions = document.createElement("div");
    actions.className = "editor-actions";
    save.classList.add("activity-primary");
    actions.append(save, cancel);
    fields.append(actions);
    this.#metadataForm.replaceChildren(fields);
    this.#metadataForm.hidden = false;
    this.#metadataForm.onsubmit = (event) => {
      event.preventDefault();
      const selected = (/** @type {ClassificationKind} */ kind) =>
        choices[kind].filter((badge) => badge.getAttribute("aria-pressed") === "true")
          .map((badge) => badge.value);
      const associations = {
        category: selected("category"), equipment: selected("equipment"), tag: selected("tag"),
      };
      if (Object.values(associations).some((ids) => ids.length > 50)) {
        this.#fileActionStatus = "associationLimit";
        this.#render(false);
        return;
      }
      void this.#editMetadata(file, text, {
        name: name.value,
        notes: notes.value || null,
        rating,
        favorite: favorite.checked,
        date_override: date.value || null,
        revision: metadata.revision,
        associations,
      }, metadata);
    };
    name.focus();
  }

  /** @param {HTMLElement} parent @param {ClassificationKind} kind
   * @param {typeof messages.en} text @param {Classification[]} items
   * @param {ActivityMetadata} metadata */
  #assignmentOptions(parent, kind, text, items, metadata) {
    const linked = new Set(metadata.associations?.[kind] ?? []);
    const available = items.filter((item) => item.kind === kind);
    if (!available.length) return [];

    const {group, badges: options} = this.#badgeGroup(parent, text[kind], kind);
    const badges = available.map((item) => {
      const badge = this.#choiceBadge(options, item.id, item.name);
      if (kind === "category") prependCategoryIcon(badge, item.icon);
      badge.setAttribute("aria-pressed", String(linked.has(item.id)));
      badge.addEventListener("click", () => {
        badge.setAttribute("aria-pressed", String(badge.getAttribute("aria-pressed") !== "true"));
      });
      return badge;
    });

    if (kind !== "equipment" && available.length > 8) {
      const search = document.createElement("input");
      search.type = "search";
      search.maxLength = 100;
      addField(group, text.searchLabels, search);
      const empty = document.createElement("small");
      empty.textContent = text.noMatchingLabels;
      empty.hidden = true;
      search.addEventListener("input", () => {
        const query = search.value.trim().toLocaleLowerCase();
        let matches = 0;
        for (const [index, badge] of badges.entries()) {
          badge.hidden = !available[index].name.toLocaleLowerCase().includes(query);
          if (!badge.hidden) matches += 1;
        }
        empty.hidden = matches > 0;
      });
      group.append(empty, options);
    }
    return badges;
  }

  /** @param {HTMLElement} parent @param {string} title @param {string} groupKey */
  #badgeGroup(parent, title, groupKey) {
    const group = document.createElement("fieldset");
    group.className = "assignment-group";
    const heading = document.createElement("legend");
    heading.textContent = title;
    const badges = document.createElement("div");
    badges.className = "map-filter-badges";
    badges.dataset.group = groupKey;
    group.append(heading, badges);
    parent.append(group);
    return {group, badges};
  }

  /** @param {HTMLElement} group @param {string} value @param {string} label */
  #choiceBadge(group, value, label) {
    const badge = this.#button(value, label);
    badge.type = "button";
    badge.className = "map-filter-choice";
    const mark = document.createElement("span");
    mark.className = "map-filter-choice-mark";
    mark.setAttribute("aria-hidden", "true");
    mark.innerHTML = '<svg viewBox="0 0 24 24"><path d="m5 12 4 4L19 6"/></svg>';
    badge.append(mark);
    group.append(badge);
    return badge;
  }

  #closeActivityDetail() {
    const previous = this.#selectedId;
    this.#focusRouteAbort?.abort();
    this.#focusRouteAbort = undefined;
    this.#clearMetadata();
    this.#clearDeleteForm();
    this.#selectedId = undefined;
    this.#map.selectRoute(undefined);
    this.#map.setSpeedGradient(undefined, []);
    this.#render(false);
    if (previous) this.#focusRow(previous);
  }

  /** @param {string} id */
  #focusRow(id) {
    const row = this.#fileList.querySelector('[data-activity-id="' + CSS.escape(id) + '"]');
    if (row instanceof HTMLButtonElement) row.focus();
  }

  #clearReport() {
    this.#reportTrackAbort?.abort();
    this.#reportTrackAbort = undefined;
    this.#reportTrackError = false;
    this.#reportAbort?.abort();
    this.#reportAbort = undefined;
    this.#report = undefined;
    this.#reportMode = "year";
    this.#reportKind = "equipment";
    this.#reportMetric = "distance";
    this.#reportCategory = null;
    this.#reportTag = null;
    this.#reportEquipment = null;
    this.#reportPeriod = null;
    this.#reportSort = "distance_m";
    this.#reportDescending = true;
    this.#reportError = false;
    this.#lastReportRender = undefined;
    this.#reportsArea.querySelector(".report-content")?.replaceChildren();
    this.#reportsArea.querySelectorAll("select").forEach((select) => select.replaceChildren());
    const status = this.#reportsArea.querySelector(".report-status");
    if (status) status.textContent = "";
  }

  async #loadReport() {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#area !== "reports" ||
        !this.#drawerSide || this.#state !== "unlocked" || !this.#transportPermitted()) return;
    this.#reportAbort?.abort();
    const controller = new AbortController();
    this.#reportAbort = controller;
    this.#reportError = false;
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/usage-report", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          mode: this.#reportMode, kind: this.#reportKind, category: this.#reportCategory,
          tag: this.#reportKind === "equipment" ? this.#reportTag : null,
          equipment: this.#reportKind === "tag" ? this.#reportEquipment : null,
          period: this.#reportPeriod,
          ...(this.#reportKind === "highlights" ? {metric: this.#reportMetric} : {}),
        }),
      });
      const result = await response.json();
      if (controller.signal.aborted || this.#reportAbort !== controller) return;
      if (result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (!response.ok) {
        this.#reportError = true;
        return;
      }
      this.#report = /** @type {UsageReport} */ (result);
      this.#reportPeriod = this.#report.period;
      this.#reportCategory = this.#report.category;
      if (this.#reportKind === "equipment") this.#reportTag = this.#report.tag;
      else if (this.#reportKind === "tag") this.#reportEquipment = this.#report.equipment;
    } catch {
      if (!controller.signal.aborted) this.#reportError = true;
    } finally {
      if (!controller.signal.aborted && this.#reportAbort === controller) {
        this.#reportAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {string} id @param {HTMLElement | undefined} opener @param {boolean} [focus] */
  async #openReportTrack(id, opener, focus = true) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#metadataAbort) return;
    this.#reportTrackAbort?.abort();
    const controller = new AbortController();
    this.#reportTrackAbort = controller;
    this.#reportTrackError = false;
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/files", {
        method: "POST", cache: "no-store", signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id, detail: true}),
      });
      const result = await response.json();
      if (controller.signal.aborted || this.#reportTrackAbort !== controller) return;
      if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (!response.ok || result?.id !== id) {
        this.#reportTrackError = true;
        return;
      }
      this.#clearMetadata();
      this.#reportTrack = /** @type {GPXFile} */ (result);
      if (opener) this.#reportTrackOpener = opener;
      if (focus) this.#fileActionStatus = "";
      this.#render(false);
      if (focus) this.#mapTrackClose.focus();
    } catch {
      if (!controller.signal.aborted) this.#reportTrackError = true;
    } finally {
      if (!controller.signal.aborted && this.#reportTrackAbort === controller) {
        this.#reportTrackAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {typeof messages.en} text @param {string} language */
  #renderReport(text, language) {
    const renderState = [
      this.#report, language, this.#reportMode, this.#reportKind, this.#reportCategory,
      this.#reportTag, this.#reportEquipment, this.#reportPeriod, Boolean(this.#reportAbort), this.#reportError,
      this.#reportSort, this.#reportDescending, this.#reportMetric, this.#reportTrackError,
      this.#metadataForm.hidden,
    ];
    if (this.#lastReportRender?.every((value, index) => value === renderState[index])) return;
    this.#lastReportRender = renderState;
    const area = this.#reportsArea;
    const heading = area.querySelector("h3");
    const description = /** @type {HTMLElement | null} */ (area.querySelector(".report-description"));
    const status = area.querySelector(".report-status");
    const content = area.querySelector(".report-content");
    const retry = /** @type {HTMLButtonElement} */ (area.querySelector(".report-retry"));
    const categoryLabel = area.querySelector('[data-report-label="category"]');
    const tagLabel = area.querySelector('[data-report-label="tag"]');
    const equipmentLabel = area.querySelector('[data-report-label="equipment"]');
    const yearLabel = area.querySelector('[data-report-label="year"]');
    const monthLabel = area.querySelector('[data-report-label="month"]');
    const metricLabel = area.querySelector('[data-report-label="metric"]');
    if (!heading || !description || !status || !content || !categoryLabel || !tagLabel || !equipmentLabel || !yearLabel || !monthLabel || !metricLabel) return;
    const highlights = this.#reportKind === "highlights";
    heading.textContent = highlights ? text.reportSeasonHighlights : this.#reportKind === "equipment" ? text.reportEquipment : text.reportTags;
    retry.textContent = text.reportRetry;
    retry.hidden = !this.#reportError;
    description.textContent = text.reportDescription;
    description.hidden = highlights;
    categoryLabel.textContent = text.reportCategory;
    tagLabel.textContent = text.reportTag;
    equipmentLabel.textContent = text.equipment;
    yearLabel.textContent = text.reportYear;
    monthLabel.textContent = text.reportMonth;
    metricLabel.textContent = text.reportType;
    for (const button of area.querySelectorAll("button[data-report-kind]")) {
      if (!(button instanceof HTMLButtonElement)) continue;
      const kind = button.dataset.reportKind;
      button.textContent = kind === "equipment" ? text.reportEquipment : kind === "tag" ? text.reportTags : text.reportSeasonHighlights;
      button.setAttribute("aria-pressed", String(this.#reportKind === kind));
    }
    /** @param {string} name @param {[string, string][]} entries @param {string} selected */
    const updateOptions = (name, entries, selected) => {
      const select = /** @type {HTMLSelectElement} */ (area.querySelector(`select[name="${name}"]`));
      const existing = [...select.options].map((option) => [option.value, option.text]);
      if (JSON.stringify(existing) !== JSON.stringify(entries)) {
        select.replaceChildren(...entries.map(([value, label]) => new Option(label, value)));
      }
      select.value = selected;
    };
    const report = this.#report;
    updateOptions("report-category", [
      ["", text.reportAll], ...(report?.categories ?? []).map((item) => /** @type {[string, string]} */ ([item.id, item.name])),
    ], this.#reportCategory ?? "");
    updateOptions("report-tag", [
      ["", text.reportAll], ...(report?.tags ?? []).map((item) => /** @type {[string, string]} */ ([item.id, item.name])),
    ], this.#reportTag ?? "");
    updateOptions("report-equipment", [
      ["", text.reportAll], ...(report?.equipment_options ?? []).map((item) => /** @type {[string, string]} */ ([item.id, item.name])),
    ], this.#reportEquipment ?? "");
    const categoryControl = /** @type {HTMLElement} */ (area.querySelector(".report-category"));
    const tagControl = /** @type {HTMLElement} */ (area.querySelector(".report-tag"));
    const equipmentControl = /** @type {HTMLElement} */ (area.querySelector(".report-equipment"));
    categoryControl.hidden = highlights || !report?.categories.length;
    tagControl.hidden = this.#reportKind !== "equipment" || !report?.tags.length;
    equipmentControl.hidden = this.#reportKind !== "tag" || !report?.equipment_options.length;
    const classifications = /** @type {HTMLElement} */ (area.querySelector(".report-classifications"));
    classifications.hidden = categoryControl.hidden && tagControl.hidden && equipmentControl.hidden;
    const selectedYear = this.#reportPeriod?.slice(0, 4) ?? "";
    updateOptions("report-year", [
      ...(highlights ? [] : /** @type {[string, string][]} */ ([["all", text.reportAll]])),
      ...(report?.years ?? []).map((year) => /** @type {[string, string]} */ ([year, year])),
    ], selectedYear);
    const metricLabels = {
      distance: text.distance, speed: text.movingAverageSpeed,
      duration: text.elapsedDuration, elevation: text.elevationGain,
    };
    updateOptions("report-metric", Object.entries(metricLabels), this.#reportMetric);
    /** @type {HTMLElement} */ (area.querySelector(".report-month")).hidden = highlights;
    /** @type {HTMLElement} */ (area.querySelector(".report-metric")).hidden = !highlights;
    const monthFormatter = new Intl.DateTimeFormat(language, {month: "long", timeZone: "UTC"});
    updateOptions("report-month", [
      ["", text.reportAll],
      ...(report?.months ?? []).filter((month) => month.startsWith(`${selectedYear}-`))
        .map((month) => /** @type {[string, string]} */ ([
          month.slice(5), monthFormatter.format(new Date(Date.UTC(2020, Number(month.slice(5)) - 1, 1))),
        ])),
    ], this.#reportMode === "month" ? this.#reportPeriod?.slice(5) ?? "" : "");
    const yearSelect = /** @type {HTMLSelectElement} */ (area.querySelector('select[name="report-year"]'));
    const monthSelect = /** @type {HTMLSelectElement} */ (area.querySelector('select[name="report-month"]'));
    yearSelect.disabled = Boolean(this.#reportAbort) || !report?.years.length;
    monthSelect.disabled = Boolean(this.#reportAbort) || !selectedYear || selectedYear === "all";
    status.textContent = this.#reportAbort ? text.reportLoading : this.#reportError || this.#reportTrackError ? text.reportError
      : !report?.period ? text.reportEmpty : "";
    content.replaceChildren();
    if (this.#reportAbort || this.#reportError || !report) return;
    if (report.undated_count) {
      const notice = document.createElement("p");
      notice.textContent = text.reportUndated.replace("{count}", report.undated_count.toLocaleString(language));
      content.append(notice);
    }
    if (!report.period) return;

    if (highlights) {
      if (!report.rows.length) {
        status.textContent = text.reportEmpty;
        return;
      }
      const wrapper = document.createElement("div");
      wrapper.className = "report-table-scroll";
      const table = document.createElement("table");
      const header = table.createTHead().insertRow();
      for (const [key, label] of /** @type {const} */ ([["name", text.equipment], ["value", metricLabels[this.#reportMetric]]])) {
        const cell = document.createElement("th");
        cell.scope = "col";
        if (key === this.#reportSort) cell.setAttribute("aria-sort", this.#reportDescending ? "descending" : "ascending");
        const button = document.createElement("button");
        button.type = "button";
        button.dataset.reportSort = key;
        button.textContent = label + (key === this.#reportSort ? (this.#reportDescending ? " ↓" : " ↑") : "");
        cell.append(button);
        header.append(cell);
      }
      const activityHeader = document.createElement("th");
      activityHeader.scope = "col";
      activityHeader.textContent = text.activityName;
      header.append(activityHeader);
      const direction = this.#reportDescending ? -1 : 1;
      const rows = [...report.rows].sort((a, b) => {
        if (this.#reportSort === "name") return direction * (a.name ?? "").localeCompare(b.name ?? "", language);
        const left = a.value ?? null, right = b.value ?? null;
        if (left === null || right === null) return left === right ? 0 : left === null ? 1 : -1;
        return direction * (left - right);
      });
      const body = table.createTBody();
      for (const row of rows) {
        const tableRow = body.insertRow();
        const name = document.createElement("th");
        name.scope = "row";
        name.textContent = row.name;
        tableRow.append(name);
        const value = row.value ?? null;
        const cell = tableRow.insertCell();
        cell.textContent = value === null ? text.unknown
          : this.#reportMetric === "distance" ? new Intl.NumberFormat(language, {
            style: "unit", unit: "kilometer", maximumFractionDigits: 2,
          }).format(value / 1000)
          : this.#reportMetric === "speed" ? formatActivitySpeed(value, text, language)
          : this.#reportMetric === "duration" ? formatDuration(value)
          : new Intl.NumberFormat(language, {style: "unit", unit: "meter", maximumFractionDigits: 0}).format(value);
        const activityCell = tableRow.insertCell();
        if (row.activity_id && row.activity_name) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "report-activity";
          button.disabled = !this.#metadataForm.hidden || Boolean(this.#metadataAbort);
          button.dataset.reportActivity = row.activity_id;
          button.textContent = row.activity_name;
          activityCell.append(button);
        } else {
          activityCell.textContent = text.unknown;
        }
      }
      wrapper.append(table);
      content.append(wrapper);
      return;
    }

    /** @param {number | null} value @param {number} known @param {number} count @param {"time" | "distance"} kind */
    const measurement = (value, known, count, kind) => {
      const formatted = value === null ? text.unknown
        : kind === "distance" ? formatDistance(value, language)
        : value > 0 && value < 60
          ? new Intl.NumberFormat(language, {style: "unit", unit: "second", maximumFractionDigits: 2}).format(value)
          : formatMapDuration(value * 1e6, language);
      return known < count ? `${formatted} (${known}/${count})` : formatted;
    };
    const summary = document.createElement("dl");
    summary.className = "report-summary";
    const amounts = report.totals;
    for (const [label, value] of [
      [text.reportMovingTime, measurement(amounts.moving_time_s, amounts.moving_time_count, amounts.activity_count, "time")],
      [text.distance, measurement(amounts.distance_m, amounts.distance_count, amounts.activity_count, "distance")],
      [text.activitiesArea, amounts.activity_count.toLocaleString(language)],
    ]) {
      const item = document.createElement("div");
      const term = document.createElement("dt");
      const detail = document.createElement("dd");
      term.textContent = label;
      detail.textContent = value;
      item.append(term, detail);
      summary.append(item);
    }
    content.append(summary);
    const wrapper = document.createElement("div");
    wrapper.className = "report-table-scroll";
    const table = document.createElement("table");
    const header = table.createTHead().insertRow();
    for (const [key, label] of /** @type {const} */ ([
      ["name", this.#reportKind === "equipment" ? text.equipment : text.tag],
      ["moving_time_s", text.reportMovingTime], ["distance_m", text.distance],
    ])) {
      const cell = document.createElement("th");
      cell.scope = "col";
      if (key === this.#reportSort) cell.setAttribute("aria-sort", this.#reportDescending ? "descending" : "ascending");
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.reportSort = key;
      button.textContent = label + (key === this.#reportSort ? (this.#reportDescending ? " ↓" : " ↑") : "");
      cell.append(button);
      header.append(cell);
    }
    const body = table.createTBody();
    const sort = this.#reportSort;
    const direction = this.#reportDescending ? -1 : 1;
    const missing = this.#reportKind === "equipment" ? text.noEquipment : text.noTag;
    const rows = [...report.rows].sort((a, b) => {
      if (sort === "name") return direction * (a.name ?? missing).localeCompare(b.name ?? missing, language);
      const left = a[sort] ?? null, right = b[sort] ?? null;
      if (left === null || right === null) return left === right ? 0 : left === null ? 1 : -1;
      return direction * (left - right);
    });
    for (const row of rows) {
      const tableRow = body.insertRow();
      const name = document.createElement("th");
      name.scope = "row";
      name.textContent = row.name ?? missing;
      tableRow.append(name);
      for (const [key, known, kind] of /** @type {const} */ ([
        ["moving_time_s", "moving_time_count", "time"], ["distance_m", "distance_count", "distance"],
      ])) {
        const cell = tableRow.insertCell();
        const value = row[key], total = amounts[key];
        cell.textContent = measurement(value, row[known], row.activity_count, kind);
        if (value !== null && total !== null && total > 0) {
          const percentage = Math.min(100, value / total * 100);
          const label = document.createElement("small");
          label.textContent = ` ${new Intl.NumberFormat(language, {maximumFractionDigits: 1}).format(percentage)}%`;
          const bar = document.createElement("span");
          bar.className = "report-bar";
          const fill = document.createElement("span");
          fill.style.width = `${percentage}%`;
          bar.append(fill);
          cell.append(label, bar);
        }
      }
    }
    wrapper.append(table);
    content.append(wrapper);
  }

  /**
   * @param {"left" | "right"} side
   * @param {"activities" | "import" | "classifications" | "settings" | "reports" | "road-matching"} area
   * @param {HTMLElement} opener
   */
  #openDrawer(side, area, opener) {
    this.#closeMapFilter();
    this.#closeMapTrack(false);
    const refresh = area === "activities" && (!this.#drawerSide || this.#area !== "activities");
    if (this.#drawerSide && !this.#closeDrawer(false)) return;
    this.#drawerSide = side;
    this.#drawerOpener = opener;
    this.#area = area;
    this.#selectedId = undefined;
    this.#fileActionStatus = "";
    if (refresh) void this.#loadFiles("", false);
    else this.#render(area === "settings");
    const heading = area === "settings" ? this.#settingsHeading
      : area === "classifications" ? this.#classificationHeading
      : area === "import" ? this.#importHeading
      : area === "reports" ? this.#reportsHeading
      : area === "road-matching" ? this.#roadHeading : this.#filesHeading;
    heading.focus();
  }

  /** @param {boolean} restoreFocus */
  #closeDrawer(restoreFocus) {
    if (!this.#drawerSide || this.#drawerClose.disabled) return false;
    if (this.#area === "settings" && (this.#recoverySetupId || this.#recoveryBusy)) {
      void this.#clearRecoverySetup();
    }
    this.#clearReport();
    this.#drawerSide = "";
    this.#changePassphraseForm.reset();
    /** @type {HTMLElement} */ (this.#changePassphraseForm.querySelector('[role="status"]')).hidden = true;
    this.#activitySelection.clear();
    this.#selectedActivityFiles.clear();
    if (this.#area === "activities") this.#map.selectRoute(undefined);
    this.#selectedId = undefined;
    this.#focusRouteAbort?.abort();
    this.#focusRouteAbort = undefined;
    this.#clearDeleteForm();
    this.#clearMetadata();
    this.#closeActivityFilters();
    this.#clearBulkEdit();
    this.#closeClassifications();
    const opener = this.#drawerOpener;
    this.#drawerOpener = undefined;
    this.#render(false);
    if (restoreFocus) opener?.focus();
    return true;
  }

  /** @param {boolean} restoreFocus */
  #closeMapTrack(restoreFocus) {
    if (this.#mapTrackDetail.hidden) return false;
    if (this.#metadataAbort) return true;
    this.#focusRouteAbort?.abort();
    this.#focusRouteAbort = undefined;
    this.#clearMetadata();
    this.#fileActionStatus = "";
    this.#reportTrackAbort?.abort();
    this.#reportTrackAbort = undefined;
    const opener = this.#reportTrackOpener;
    const activityId = this.#reportTrack?.id;
    this.#reportTrack = undefined;
    this.#reportTrackOpener = undefined;
    this.#map.selectRoute(undefined);
    this.#render(false);
    if (restoreFocus) {
      if (opener?.isConnected) opener.focus();
      else if (activityId && this.#area === "reports" && this.#drawerSide) {
        const replacement = this.#reportsArea.querySelector(
          `button[data-report-activity="${CSS.escape(activityId)}"]`
        );
        if (replacement instanceof HTMLButtonElement) replacement.focus();
        else this.#reportsHeading.focus();
      } else this.#mapActions.find((button) => button.dataset.map === "activities")?.focus();
    }
    return true;
  }

  /** @param {typeof messages.en} text @param {boolean} unlocked */
  #renderBasemap(text, unlocked) {
    const available = supportsBasemap(this.#homeLocation());
    const showBasemap = unlocked && !this.#plannerActive && available && this.#osmAllowed;
    this.#map.setBasemap(showBasemap);
    this.#basemapConsent.hidden = !unlocked || this.#plannerActive || showBasemap;
    const resetView = this.#mapActions.find((button) => button.dataset.map === "reset-view");
    if (resetView) resetView.hidden = showBasemap;
    const warning = this.#basemapConsent.querySelector("p");
    const enable = this.#basemapConsent.querySelector("button");
    if (warning) warning.textContent = available ? text.basemapWarning : text.basemapUnavailable;
    if (enable) {
      enable.textContent = text.basemapEnable;
      enable.hidden = !available;
      enable.disabled = this.#pending;
    }
  }

  /** @param {import("./activity-map.js").Coordinate | undefined} coordinates @param {string} fallback */
  #renderMapLocation(coordinates, fallback) {
    const location = coordinates ? coordinates.map((value) => this.#coordinateFormat.format(value)).join(" · ") : fallback;
    if (this.#mapLocation.textContent !== location) this.#mapLocation.textContent = location;
  }

  /** @param {typeof messages.en} text @param {boolean} unlocked */
  #renderMap(text, unlocked) {
    if (!unlocked || this.#closingVault || !this.#transportPermitted()) {
      this.#clearPackageUpdates();
      this.#closePackageInventory();
      this.#closeRoutePlanner();
    }
    this.#mapSurface.hidden = !unlocked;
    this.#mapSurface.dataset.mode = this.#plannerActive ? "planner" : this.#mapMode;
    const legendButton = this.shadowRoot?.querySelector(".map-legend-open");
    if (legendButton instanceof HTMLButtonElement) {
      legendButton.hidden = !unlocked || !this.#plannerActive;
      legendButton.setAttribute("aria-label", text.mapLegendTitle);
      legendButton.title = text.mapLegendTitle;
    }
    const legendHeading = this.shadowRoot?.querySelector("#map-legend-heading");
    if (legendHeading) legendHeading.textContent = text.mapLegendTitle;
    const legendClose = this.shadowRoot?.querySelector(".map-legend-close");
    if (legendClose) {
      legendClose.setAttribute("aria-label", text.localMapClose);
      legendClose.setAttribute("title", text.localMapClose);
    }
    const planner = this.#mapSurface.querySelector(".route-planner");
    if (planner instanceof HTMLElement) planner.hidden = !unlocked || !this.#plannerActive;
    const brandHost = unlocked ? this.#mapShortcuts : this.#mapSurface.parentElement;
    if (brandHost && this.#brand.parentElement !== brandHost) brandHost.prepend(this.#brand);
    this.#mapSurface.setAttribute("aria-label", text.mapTitle);
    this.#workspace.hidden = !unlocked || !this.#drawerSide;
    this.#workspace.dataset.side = this.#drawerSide;
    this.#workspace.dataset.area = this.#area;
    this.#drawerClose.setAttribute("aria-label", text.mapClose);
    this.#renderBasemap(text, unlocked);
    const language = this.#language();
    const home = unlocked ? this.#homeLocation() : undefined;
    const locationLabel = this.#mapSummary.querySelector(".map-summary-home small");
    if (locationLabel) locationLabel.textContent = text.mapLocation;
    this.#renderMapLocation(unlocked ? this.#map.center ?? home : undefined,
      unlocked ? this.#hass?.config?.location_name || text.mapHome : "");
    const homeButton = /** @type {HTMLButtonElement} */ (this.#mapSummary.querySelector(".map-summary-pin"));
    homeButton.hidden = !home;
    const selected = unlocked && !this.#plannerActive && this.#reportTrack && (!this.#drawerSide || this.#area === "reports")
      ? this.#reportTrack
      : unlocked && !this.#plannerActive && !this.#drawerSide && this.#mapMode === "routes"
        ? this.#findActivity(this.#map.selection) : undefined;
    this.#mapTrackDetail.hidden = !selected;
    this.#mapTrackDetail.toggleAttribute("data-tcx", hasRecordingDetails(selected));
    this.#mapTrackClose.setAttribute("aria-label", text.closeTrackDetails);
    this.#mapTrackClose.disabled = Boolean(this.#metadataAbort);
    const mapEditorOpen = this.#mapTrackDetail.contains(this.#metadataForm) && !this.#metadataForm.hidden;
    const mapEdit = /** @type {HTMLButtonElement} */ (this.#mapTrackDetail.querySelector(".map-track-edit"));
    mapEdit.textContent = text.editMetadata;
    mapEdit.hidden = mapEditorOpen || !selected;
    mapEdit.disabled = Boolean(this.#metadataAbort);
    const mapPoster = /** @type {HTMLButtonElement} */ (this.#mapTrackDetail.querySelector(".map-track-poster"));
    /** @type {HTMLElement} */ (mapPoster.querySelector("span")).textContent = text.createPoster;
    mapPoster.hidden = mapEditorOpen || !selected;
    mapPoster.disabled = Boolean(this.#metadataAbort || this.#posterAbort);
    const mapExport = /** @type {HTMLButtonElement} */ (this.#mapTrackDetail.querySelector(".map-track-export"));
    mapExport.textContent = selected ? originalDownloadLabel(text.exportOriginal, selected.filename) : "";
    mapExport.hidden = mapEditorOpen || !selected;
    mapExport.disabled = Boolean(this.#metadataAbort || this.#fileActionAbort);
    this.#mapTrackFacts.hidden = mapEditorOpen;
    const mapStatus = /** @type {HTMLElement} */ (this.#mapTrackDetail.querySelector(".map-track-status"));
    mapStatus.textContent = selected && this.#fileActionStatus ? text[this.#fileActionStatus] : "";
    mapStatus.hidden = !this.#fileActionStatus;
    this.#renderActivityHeading(
      selected, this.#mapTrackHeading, this.#mapTrackCategory, this.#mapTrackDate, text,
    );
    // Viewport responses can arrive while a reveal is turning on the same activity.
    if (!selected || this.#detailSpeeds?.id !== selected.id ||
        (!this.#mapTrackFacts.querySelector("[data-top-speed-flipping]") &&
         !this.#hasActiveProfile(this.#mapTrackFacts, language))) {
      if (this.#profileHoverFigure && this.#mapTrackFacts.contains(this.#profileHoverFigure)) {
        this.#clearProfileHover();
      }
      this.#mapTrackFacts.replaceChildren(
        ...(selected ? this.#activityFacts(selected, text, language, false) : []),
      );
    }
    const layer = this.#mapSurface.querySelector(".map-layers");
    layer?.setAttribute("aria-label", text.mapLayer);
    const result = this.#mapResult;
    const count = result?.activity_count ?? 0;
    const metrics = this.#mapSummary.querySelector("dl");
    if (metrics) {
      metrics.hidden = !unlocked || !result;
      const labels = [text.activitiesArea, text.distance, text.mapElapsed];
      const distances = result?.files.filter((file) => file.distance_m != null).length ?? 0;
      const durations = result?.files.filter((file) => file.elapsed_us != null).length ?? 0;
      const coverage = (/** @type {number} */ known) => known < count
        ? ` (${known.toLocaleString(language)}/${count.toLocaleString(language)})` : "";
      const values = result && unlocked ? [
        new Intl.NumberFormat(language).format(count),
        !count ? new Intl.NumberFormat(language, {style: "unit", unit: "kilometer"}).format(0)
          : (result.distance_m === null ? text.unknown : formatDistance(result.distance_m, language, 0)) + coverage(distances),
        !count ? formatMapDuration(0, language)
          : (result.elapsed_us === null ? text.unknown : formatMapDuration(result.elapsed_us, language)) + coverage(durations),
      ] : ["", "", ""];
      metrics.querySelectorAll("dt").forEach((label, index) => { label.textContent = labels[index]; });
      metrics.querySelectorAll("dd").forEach((value, index) => { value.textContent = values[index]; });
    }
    const filteredBySpeed = this.#mapFilters.speed_range !== undefined;
    const noSpeedPaths = filteredBySpeed && !result?.heat?.length && !Object.keys(result?.routes ?? {}).length;
    this.#mapMessages.textContent = this.#mapAbort ? text.mapLoading : this.#mapFailed ? text.mapFailed
      : result && (count || filteredBySpeed) ? [
        noSpeedPaths ? (this.#mapMode === "heatmap" ? text.mapNoSpeedMatches : text.mapNoSpeedActivities) : "",
        result.activities_limited ? text.mapLimited : "",
        result.truncated ? text.mapTruncated : "",
      ].filter(Boolean).join(" · ") : text.mapEmpty;
    this.#mapLegend.hidden = this.#mapMode !== "heatmap" || !result;
    if (!this.#mapLegend.hidden) {
      const [less, more] = this.#mapLegend.querySelectorAll("span");
      const scale = this.#mapLegend.querySelector("small");
      less.textContent = text.mapHeatLegend;
      more.textContent = text.mapHeatMore.replace("{count}", String(this.#heatmapStyle.steps + 2));
      if (scale) {
        const total = (this.#heatmapStyle.steps + 2).toLocaleString(language);
        const colors = text.mapHeatColorSteps.replace("{count}", total);
        scale.textContent = result?.heat?.length ? `${text.mapHeatScale} · ${colors}`
          : text.mapHeatEmpty;
      }
    }
    this.#renderPackageUpdateCount();
    const filterKeys = /** @type {const} */ ({
      category: ["category", "mapFilterCategory"], equipment: ["equipment", "mapFilterEquipment"],
      tag: ["tag", "mapFilterTag"], date: ["mapDate", "mapFilterDate"],
      rating: ["rating", "mapFilterRating"], speed: ["mapSpeed", "mapFilterSpeed"],
    });
    const buttonLabels = /** @type {const} */ ({
      import: "mapImport", manage: "mapManage", "road-matching": "roadQueueTitle", reports: "reports", activities: "mapActivityList",
      settings: "integrationSettings",
      "zoom-in": "mapZoomIn", "zoom-out": "mapZoomOut", "reset-view": "mapReset", home: "mapCenterHome",
      routes: "mapRoutes", heatmap: "mapHeatmap", planner: "mapRoutePlanner",
    });
    let totalMapFilters = 0;
    for (const button of this.#mapActions) {
      const action = button.dataset.map ?? "";
      if (action === "road-matching") button.hidden = !unlocked || typeof this.#roadEnabled !== "boolean";
      const filter = filterKeys[/** @type {keyof typeof filterKeys} */ (action)];
      if (filter) {
        const label = button.querySelector("span");
        if (label) label.textContent = text[filter[0]];
        button.setAttribute("aria-label", text[filter[1]]);
        const range = action === "date" || action === "rating" || action === "speed";
        const filterCount = action === "date" ? Number(this.#mapFilters.period !== "all")
          : action === "rating" ? Number(this.#mapFilters.rating !== null || this.#mapFilters.rating_range !== undefined)
          : action === "speed" ? Number(this.#mapFilters.speed_range !== undefined)
          : this.#mapFilters.groups[/** @type {ClassificationKind} */ (action)].length +
            Number(this.#mapFilters.missing.includes(/** @type {ClassificationKind} */ (action)));
        totalMapFilters += filterCount;
        const counter = button.querySelector(".map-filter-count");
        if (counter instanceof HTMLElement) {
          const count = String(filterCount);
          counter.textContent = count;
          counter.hidden = !filterCount;
          if (filterCount) {
            button.setAttribute("aria-description", range ? text.mapFilterRangeActive
              : text.filterSelectionCount.replace("{count}", count));
          } else {
            button.removeAttribute("aria-description");
          }
        }
        button.toggleAttribute("data-active", filterCount > 0);
        button.setAttribute("aria-expanded", String(this.#filterAnchor === button));
      } else {
        const title = text[buttonLabels[/** @type {keyof typeof buttonLabels} */ (action)]];
        if (title) {
          button.setAttribute("aria-label", title);
          button.title = title;
          if (action === "activities") {
            const count = unlocked ? result?.activity_count : undefined;
            const countLabel = count === undefined ? title
              : (count === 1 ? text.libraryActivity : text.libraryActivities)
                .replace("{count}", count.toLocaleString(language));
            const headline = button.querySelector("strong");
            const subtitle = button.querySelector("small");
            if (headline) headline.textContent = countLabel;
            if (subtitle) subtitle.textContent = text.libraryHistory;
            if (count === undefined) button.removeAttribute("aria-description");
            else button.setAttribute("aria-description", `${countLabel} · ${text.libraryHistory}`);
          }
          if (action === "routes" || action === "heatmap" || action === "planner") {
            const label = button.querySelector("span");
            if (label) label.textContent = title;
            button.setAttribute("aria-pressed", String(action === (this.#plannerActive ? "planner" : this.#mapMode)));
          }
        }
      }
      if (button.getAttribute("aria-controls") === "activity-drawer") {
        button.disabled = Boolean(this.#drawerSide) && this.#drawerClose.disabled;
        button.setAttribute("aria-expanded", String(!this.#workspace.hidden && this.#drawerOpener === button));
      }
    }
    totalMapFilters += Number(Boolean(this.#mapFilters.search)) + Number(this.#mapFilters.favorite);
    const hasMapFilters = totalMapFilters > 0;
    const broomVisibilityChanged = this.#mapClearFiltersButton.hidden === hasMapFilters;
    this.#mapClearFiltersButton.hidden = !hasMapFilters;
    if (broomVisibilityChanged) this.#positionMapFilter();
    this.#mapClearFiltersButton.title = text.mapClearFilters;
    this.#mapClearFiltersButton.setAttribute("aria-label", text.mapClearFilters);
    const total = String(totalMapFilters);
    this.#mapClearFiltersCount.textContent = total;
    this.#mapClearFiltersButton.setAttribute("aria-description", text.filterSelectionCount.replace("{count}", total));
  }

  /** @param {typeof messages.en} text @param {string} language */
  #renderFiles(text, language) {
    const unlocked = this.#state === "unlocked" && !this.#closingVault && this.#transportPermitted();
    this.#workspace.lang = language;
    if (!unlocked) {
      this.#clearReport();
      this.#clearMap();
      this.#drawerSide = "";
      this.#drawerOpener = undefined;
      this.#selectedId = undefined;
      this.#area = "activities";
      this.#clearFiles();
      this.#periodOverrides.clear();
    }
    const selected = this.#findActivity(this.#selectedId);
    const reportTrack = this.#reportTrack && (!this.#drawerSide || this.#area === "reports")
      ? this.#reportTrack : undefined;
    const speedId = !unlocked || this.#plannerActive ? undefined : reportTrack?.id ?? (this.#drawerSide
      ? (this.#area === "activities" ? selected?.id : undefined)
      : (this.#mapMode === "routes" ? this.#map.selection : undefined));
    void this.#loadActivitySpeeds(speedId, text, language);
    void this.#loadActivityNotes(this.#plannerActive ? undefined : reportTrack ?? this.#findActivity(speedId));
    const activeMapTrackId = !unlocked || this.#plannerActive || this.#mapMode !== "routes" ? undefined
      : reportTrack
        ? (Object.hasOwn(this.#mapResult?.routes ?? {}, reportTrack.id) ? reportTrack.id : undefined)
      : this.#drawerSide
        ? (this.#area === "activities" ? selected?.id : undefined)
        : this.#map.selection;
    this.#map.selectRoute(activeMapTrackId);
    this.#map.setSpeedGradient(
      speedId,
      this.#detailSpeeds?.id === speedId
        ? this.#detailSpeeds?.values?.speed_legs ?? [] : [],
    );
    this.#filesSection.hidden = this.#area !== "activities";
    this.#filesSection.toggleAttribute("data-detail", Boolean(selected));
    this.#filesSection.toggleAttribute("data-tcx", hasRecordingDetails(selected));
    this.#importArea.hidden = this.#area !== "import";
    this.#classificationArea.hidden = this.#area !== "classifications";
    this.#settingsArea.hidden = this.#area !== "settings";
    this.#reportsArea.hidden = this.#area !== "reports";
    this.#filesHeading.hidden = this.#filesSection.hidden;
    this.#importHeading.hidden = this.#importArea.hidden;
    this.#classificationHeading.hidden = this.#classificationArea.hidden;
    this.#settingsHeading.hidden = this.#settingsArea.hidden;
    this.#reportsHeading.hidden = this.#reportsArea.hidden;
    this.#roadArea.hidden = this.#area !== "road-matching";
    this.#roadHeading.hidden = this.#roadArea.hidden;
    this.#roadHeading.textContent = text.roadQueueTitle;
    this.#filesHeading.textContent = text.savedFiles;
    this.#classificationHeading.textContent = text.classificationArea;
    this.#settingsHeading.textContent = text.integrationSettings;
    this.#reportsHeading.textContent = text.reports;
    if (!this.#reportsArea.hidden) this.#renderReport(text, language);
    this.#renderFramingSettings(text);
    this.#renderRoadSettings(text);
    this.#importHeading.textContent = text.importActivities;

    const deleting = !this.#deleteForm.hidden;
    const editingDetails = deleting || !this.#metadataForm.hidden || Boolean(this.#metadataAbort);
    const filtering = Boolean(this.#filterAbort);
    const bulkEditing = !this.#bulkForm.hidden || Boolean(this.#bulkAbort);
    const busy = Boolean(this.#labelAbort || this.#fileActionAbort);
    const activityOperation = editingDetails || filtering || bulkEditing || busy;
    this.#drawerClose.disabled = busy || Boolean(
      this.#uploadAbort || this.#metadataAbort || this.#bulkAbort || this.#filterAbort
    );
    this.#renderMap(text, unlocked);
    const aboutButton = this.shadowRoot?.querySelector(".map-about");
    aboutButton?.setAttribute("aria-label", text.mapAboutTitle);
    aboutButton?.setAttribute("title", text.mapAboutTitle);
    for (const [selector, value] of [
      ["#map-about-heading", text.mapAboutTitle], [".map-about-close", text.localMapClose],
      [".map-about-data", text.mapAboutData], [".map-about-software", text.mapAboutSoftware],
      [".map-about-osm", text.mapAboutOsm], [".map-about-digiroad", text.mapAboutDigiroad],
      [".map-about-terrain", text.mapAboutTerrain], [".map-about-versions", text.mapAboutVersions],
    ]) {
      const node = this.shadowRoot?.querySelector(selector);
      if (node) node.textContent = value;
    }
    this.#lockButton.setAttribute("aria-label", text.lock);
    this.#lockButton.title = text.lock;
    this.#lockButton.disabled = this.#pending;
    this.#filterSummary.textContent = text.filterActivities;
    const filterCount = this.#activityFilterCount();
    const filtered = filterCount > 0;
    this.#filterSummary.toggleAttribute("data-active", filtered);
    this.#renderActivityFilterBadges(activityOperation);
    this.#clearFilterButton.hidden = !filtered;
    this.#clearFilterButton.disabled = activityOperation;
    this.#clearFilterButton.setAttribute("aria-label", text.clearFilters);
    this.#clearFilterButton.title = text.clearFilters;
    this.#clearFilterButton.setAttribute("aria-description", text.filterSelectionCount.replace("{count}", String(filterCount)));
    this.#activityFilterCounter.textContent = String(filterCount);
    for (const choice of this.#classificationChoices) {
      const kind = /** @type {ClassificationKind} */ (choice.dataset.kind);
      choice.textContent = text[kind];
      choice.disabled = Boolean(this.#labelAbort);
    }
    const matchingFiles = this.#matchingActivityNames();
    const flatResults = this.#hasFlatActivityResults();
    const selectedCount = this.#activitySelection.size;
    const exceedsBulkLimit = selectedCount > MAX_BULK_ACTIVITIES;
    this.#bulkToolbar.hidden = selectedCount === 0;
    this.#bulkActionLimit.hidden = !exceedsBulkLimit;
    this.#bulkActionLimit.textContent = exceedsBulkLimit
      ? text.bulkActionLimit.replace("{count}", MAX_BULK_ACTIVITIES.toLocaleString(language)) : "";
    this.#bulkButton.textContent = `${text.bulkEdit} (${selectedCount})`;
    this.#bulkButton.disabled = activityOperation || exceedsBulkLimit;
    /** @type {HTMLElement} */ (this.#posterButton.querySelector("span")).textContent = text.createPoster;
    this.#posterButton.disabled = activityOperation || exceedsBulkLimit || Boolean(this.#posterAbort);
    this.#activitySearch.hidden = !this.#files.length && !this.#activitySearch.value;
    this.#activitySearch.disabled = activityOperation;
    if (this.#searchRefreshDeferred && !this.#activitySearch.disabled && !this.#filesAbort) {
      this.#searchRefreshDeferred = false;
      queueMicrotask(() => void this.#loadFiles("", false, true));
    }
    this.#activitySearch.placeholder = text.searchActivityNames;
    this.#activitySearch.setAttribute("aria-label", text.searchActivityNames);
    this.#renderSelectAll(matchingFiles, text, activityOperation, flatResults);
    this.#clearSelectionsButton.textContent = text.clearSelections;
    this.#clearSelectionsButton.disabled = activityOperation || selectedCount === 0;
    this.#clearSelectionsButton.hidden = !this.#files.length && !selectedCount;
    if (this.#filesStatus) {
      this.#filesMessage.textContent = this.#activitySearch.value.trim() &&
        ["filesEmpty", "filteredEmpty"].includes(this.#filesStatus)
        ? text.noActivityNames : text[this.#filesStatus];
    } else {
      this.#filesMessage.textContent =
        !matchingFiles.length && this.#activitySearch.value.trim() ? text.noActivityNames : "";
    }
    this.#filesMessage.hidden = !this.#filesMessage.textContent;
    this.#fileActionMessage.textContent = this.#fileActionStatus ? text[this.#fileActionStatus] : "";
    this.#fileActionMessage.hidden = !this.#fileActionStatus;

    const deleteLabel = `${text.deleteSelected} (${selectedCount})`;
    this.#bulkDeleteButton.setAttribute("aria-label", deleteLabel);
    this.#bulkDeleteButton.title = deleteLabel;
    this.#bulkDeleteButton.disabled = activityOperation || exceedsBulkLimit;
    this.#bulkDeleteCount.textContent = String(selectedCount);
    this.#renderActivityList(matchingFiles, text, language, activityOperation, flatResults);
    this.#detailClose.disabled = filtering || bulkEditing || busy || Boolean(this.#metadataAbort);
    this.#renderDetail(selected, text, language, activityOperation);
  }

  #matchingActivityNames() {
    const query = this.#activitySearch.value.trim().toLocaleLowerCase().normalize("NFC");
    if (!query) return this.#files;
    return this.#files.filter((file) =>
      (file.name || file.filename).toLocaleLowerCase().normalize("NFC").includes(query)).sort((first, second) => {
      if (!first.effective_order || !second.effective_order) return 0;
      const [firstDated, firstTime, firstId] = first.effective_order;
      const [secondDated, secondTime, secondId] = second.effective_order;
      if (firstDated !== secondDated) return secondDated - firstDated;
      const timeDifference = BigInt(secondTime) - BigInt(firstTime);
      if (timeDifference) return timeDifference > 0n ? 1 : -1;
      const idDifference = BigInt(secondId) - BigInt(firstId);
      return idDifference > 0n ? 1 : idDifference < 0n ? -1 : 0;
    });
  }

  /** @param {GPXFile[]} files @param {typeof messages.en} text @param {boolean} busy @param {boolean} flatResults */
  #renderSelectAll(files, text, busy, flatResults) {
    const visible = files.length > 0;
    const selected = this.#activitySelection;
    const selectedMatches = files.filter((file) => selected.has(file.id)).length;
    this.#selectAllControl.hidden = !visible;
    this.#selectAllCheckbox.checked = visible && selectedMatches === files.length;
    this.#selectAllCheckbox.indeterminate = visible && selectedMatches > 0 && selectedMatches < files.length;
    this.#selectAllCheckbox.disabled = !visible || busy;
    const label = flatResults ? text.selectAllSearchResults : text.selectAllActivities;
    this.#selectAllLabel.textContent = `${label} (${files.length})`;
  }

  /** @param {GPXFile[]} files @param {typeof messages.en} text @param {string} language
   * @param {boolean} busy @param {boolean} flatResults */
  #renderActivityList(files, text, language, busy, flatResults) {
    const focused = this.shadowRoot?.activeElement;
    const focusedId = focused instanceof HTMLButtonElement ? focused.dataset.activityId : undefined;
    const focusedCheckbox = focused instanceof HTMLInputElement ? focused.dataset.selectedActivity : undefined;
    const focusedPeriod = focused?.closest("details[data-period]")?.getAttribute("data-period");
    const groups = document.createDocumentFragment();
    const monthFormat = new Intl.DateTimeFormat(language, {month: "long", timeZone: "UTC"});
    /** @type {Map<string, {count: number, distance: number, elapsed: number, distances: number, durations: number}>} */
    const totals = new Map();
    /** @type {Map<string, {count: number, distance: number, distances: number}>} */
    const yearTotals = new Map();
    for (const file of flatResults ? [] : files) {
      const month = file.gpx_date?.slice(0, 7) ?? "";
      const year = month.slice(0, 4);
      const total = totals.get(month) ?? {count: 0, distance: 0, elapsed: 0, distances: 0, durations: 0};
      const yearTotal = yearTotals.get(year) ?? {count: 0, distance: 0, distances: 0};
      total.count += 1;
      yearTotal.count += 1;
      if (file.distance_m != null) {
        total.distance += file.distance_m;
        total.distances += 1;
        yearTotal.distance += file.distance_m;
        yearTotal.distances += 1;
      }
      if (file.elapsed_us != null) {
        total.elapsed += file.elapsed_us;
        total.durations += 1;
      }
      totals.set(month, total);
      yearTotals.set(year, yearTotal);
    }
    const latestMonth = this.#files[0]?.gpx_date?.slice(0, 7) ?? "";
    const latestYear = latestMonth.slice(0, 4);
    let currentYear;
    let currentMonth;
    let yearList = document.createElement("ul");
    let monthList = document.createElement("ul");

    /** @param {HTMLElement} heading @param {string} value */
    const appendTotals = (heading, value) => {
      const metrics = document.createElement("span");
      metrics.className = "activity-group-totals";
      metrics.textContent = value;
      heading.append(metrics);
    };
    /** @param {{count: number, distance: number, distances: number}} total */
    const distanceTotal = (total) => {
      if (!total.distances) return text.unknown;
      const coverage = total.distances < total.count ? ` (${total.distances}/${total.count})` : "";
      return formatDistance(total.distance, language, 0) + coverage;
    };

    /** @param {DocumentFragment | HTMLUListElement} parent @param {string} key @param {string} title
     * @param {string} [metrics] */
    const group = (parent, key, title, metrics) => {
      const row = document.createElement("li");
      const accordion = document.createElement("details");
      accordion.dataset.period = key;
      const openByDefault = key === latestYear || key === latestMonth;
      accordion.open = this.#periodOverrides.get(key) ?? openByDefault;
      accordion.addEventListener("toggle", () => {
        if (!accordion.isConnected) return;
        if (accordion.open === openByDefault) this.#periodOverrides.delete(key);
        else this.#periodOverrides.set(key, accordion.open);
      });
      const heading = document.createElement("summary");
      heading.textContent = title;
      if (metrics) appendTotals(heading, metrics);
      const list = document.createElement("ul");
      list.setAttribute("role", "list");
      accordion.append(heading, list);
      row.append(accordion);
      parent.append(row);
      return list;
    };

    for (const file of files) {
      const year = file.gpx_date?.slice(0, 4) ?? "";
      const month = file.gpx_date?.slice(0, 7) ?? "";
      if (!flatResults && year !== currentYear) {
        currentYear = year;
        currentMonth = undefined;
        const total = yearTotals.get(year);
        yearList = group(groups, year, year || text.undated,
          year && total?.distances ? ` · ${distanceTotal(total)}` : undefined);
      }
      if (!flatResults && month !== currentMonth) {
        currentMonth = month;
        monthList = month
          ? group(yearList, month, monthFormat.format(new Date(month + "-01T00:00:00Z")))
          : yearList;
        const total = totals.get(month);
        const heading = monthList.parentElement?.querySelector("summary");
        if (total && heading) {
          const duration = total.durations ? formatMapDuration(total.elapsed, language) : text.unknown;
          const durationCoverage = total.durations && total.durations < total.count
            ? ` (${total.durations}/${total.count})` : "";
          appendTotals(heading, ` (${total.count}) · ${distanceTotal(total)} · ${duration}${durationCoverage}`);
        }
        if (month) monthList.parentElement?.classList.add("activity-month");
      }
      const row = document.createElement("li");
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.dataset.selectedActivity = file.id;
      checkbox.checked = this.#activitySelection.has(file.id);
      checkbox.disabled = busy;
      checkbox.setAttribute("aria-label", `${text.selectActivity} ${file.name || file.filename}`);
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) {
          this.#activitySelection.add(file.id);
          this.#selectedActivityFiles.set(file.id, file);
        } else {
          this.#activitySelection.delete(file.id);
          this.#selectedActivityFiles.delete(file.id);
        }
        this.#render(false);
      });
      row.append(checkbox);
      const button = this.#button("view", "");
      button.type = "button";
      button.className = "activity-row";
      button.dataset.activityId = file.id;
      button.disabled = busy;
      button.setAttribute("aria-label", text.viewActivity + " " + file.filename);
      const selected = this.#selectedId === file.id;
      button.setAttribute("aria-expanded", String(selected));
      if (selected) button.setAttribute("aria-current", "true");
      const icon = document.createElement("span");
      icon.className = "workspace-icon";
      icon.innerHTML = categoryIconMarkup(file.category_icon);
      const rowText = document.createElement("span");
      rowText.className = "row-text";
      const name = document.createElement("span");
      name.className = "row-name";
      name.textContent = file.name || file.filename;
      rowText.append(name);
      const summary = document.createElement("small");
      summary.className = "row-meta";
      summary.textContent = [
        file.gpx_date ?? text.undated,
        file.favorite ? text.favorite : "",
        file.metrics_ready ? formatMetrics(file, text, language) : "",
      ].filter(Boolean).join(" · ");
      rowText.append(summary);
      button.append(icon, rowText);
      button.addEventListener("click", () => {
        if (this.#selectedId === file.id) {
          this.#closeActivityDetail();
          return;
        }
        const needsRouteLayer = this.#mapMode !== "routes" || !this.#mapResult?.routes;
        this.#mapMode = "routes";
        this.#selectedId = file.id;
        this.#fileActionStatus = "";
        this.#map.selectRoute(file.id);
        this.#render(false);
        if (needsRouteLayer) {
          void this.#loadLibraryMap().then(() => {
            if (this.#selectedId === file.id) void this.#loadFocusedActivityRoute(file.id);
          });
        } else {
          void this.#loadFocusedActivityRoute(file.id);
        }
        this.#detailHeading.focus();
      });
      row.append(button);
      (flatResults ? groups : monthList).append(row);
    }
    this.#fileList.replaceChildren(groups);
    if (focusedId) this.#focusRow(focusedId);
    if (focusedCheckbox) {
      const checkbox = this.#fileList.querySelector(
        'input[data-selected-activity="' + CSS.escape(focusedCheckbox) + '"]'
      );
      if (checkbox instanceof HTMLInputElement) checkbox.focus();
    }
    if (focusedPeriod !== undefined && focusedPeriod !== null) {
      const summary = this.#fileList.querySelector(
        'details[data-period="' + CSS.escape(focusedPeriod) + '"] > summary'
      );
      if (summary instanceof HTMLElement) summary.focus();
    }
  }

  /** @param {GPXFile[]} [files] @param {HTMLElement} [opener] */
  #openPoster(files = [...this.#selectedActivityFiles.values()], opener) {
    const hass = this.#hass;
    const root = this.shadowRoot;
    if (!hass || !root || this.#posterAbort || !files.length ||
        files.length > MAX_BULK_ACTIVITIES) return;
    const selected = files.map((file) => ({
      id: file.id,
      name: file.name || file.filename,
      date: file.effective_date ?? file.gpx_date ?? null,
      equipment: file.labels?.equipment ?? [],
    }));
    const controller = new AbortController();
    this.#posterAbort = controller;
    this.#posterButton.disabled = true;
    try {
      openPosterDialog(root, selected, async (id, signal) => {
        const response = await hass.fetchWithAuth("/api/trackatlas/files", {
          method: "POST", cache: "no-store", signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({id, poster: true}),
        });
        const result = await response.json();
        if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
          this.#resetSession();
          void this.#load();
          throw new Error("vault_locked");
        }
        if (!response.ok) throw new Error("poster_failed");
        return result;
      }, async (data, signal) => {
        const response = await hass.fetchWithAuth("/api/trackatlas/poster-styles", {
          method: "POST", cache: "no-store", signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(data),
        });
        const result = await response.json();
        if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
          this.#resetSession();
          void this.#load();
          throw new Error("vault_locked");
        }
        if (!response.ok) throw new Error(result?.error || "style_failed");
        return result.result;
      }, this.#language(), languages[this.#language()].poster,
      this.#osmAllowed, controller.signal, () => {
        if (this.#posterAbort === controller) this.#posterAbort = undefined;
        this.#render(false);
        if (opener?.isConnected && this.#state === "unlocked" && !this.#mapTrackDetail.hidden) {
          opener.focus();
        }
      });
    } catch {
      if (!controller.signal.aborted) this.#fileActionStatus = "poster_failed";
      if (this.#posterAbort === controller) this.#posterAbort = undefined;
      this.#render(false);
    }
  }

  /** @param {GPXFile | undefined} file */
  async #loadActivityNotes(file) {
    if (this.#detailNotes?.id === file?.id && this.#detailNotes?.revision === file?.revision) return;
    this.#detailNotes?.controller.abort();
    if (this.#detailNotes?.failed && this.#fileActionStatus === "metadata_failed") {
      this.#fileActionStatus = "";
    }
    this.#detailNotes = undefined;
    if (!file || !this.#hass) return;
    const controller = new AbortController();
    const detail = {id: file.id, revision: file.revision, controller, failed: false,
      notes: /** @type {string | null | undefined} */ (undefined)};
    this.#detailNotes = detail;
    try {
      const response = await this.#hass.fetchWithAuth("/api/trackatlas/metadata", {
        method: "POST", cache: "no-store", signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: file.id}),
      });
      const result = await response.json();
      if (controller.signal.aborted || this.#detailNotes !== detail) return;
      if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (!response.ok || (result?.notes !== null && typeof result?.notes !== "string")) {
        throw new Error("metadata_failed");
      }
      detail.notes = result.notes;
      for (const host of [this.#detailContent, this.#mapTrackFacts]) {
        const details = host.querySelector(".detail-data");
        if (details instanceof HTMLElement && details.dataset.activityId === file.id &&
            details.dataset.revision === String(file.revision)) {
          this.#renderActivityNotes(details, messages[this.#language()].notes, detail.notes);
        }
      }
    } catch {
      if (!controller.signal.aborted && this.#detailNotes === detail) {
        detail.failed = true;
        this.#fileActionStatus = "metadata_failed";
        this.#render(false);
      }
    }
  }

  /** @param {HTMLElement} details @param {string} label @param {string | null | undefined} notes */
  #renderActivityNotes(details, label, notes) {
    let group = details.querySelector(".detail-notes");
    if (!notes?.trim()) {
      group?.remove();
      return;
    }
    if (!group) {
      group = document.createElement("dl");
      group.className = "detail-notes";
      group.append(document.createElement("dt"), document.createElement("dd"));
      details.append(group);
    }
    const term = group.querySelector("dt");
    const description = group.querySelector("dd");
    if (term) term.textContent = label;
    if (description) description.textContent = notes;
  }

  /** @param {string | undefined} id @param {typeof messages.en} text @param {string} language */
  async #loadActivitySpeeds(id, text, language) {
    if (this.#detailSpeeds?.id === id) return;
    this.#detailSpeeds?.controller.abort();
    this.#detailSpeeds = undefined;
    if (!id || !this.#hass) return;
    const controller = new AbortController();
    this.#detailSpeeds = {id, controller, revealed: false};
    /** @type {ActivitySpeeds} */
    let speeds = {moving_average_kmh: null, top_speed_kmh: null};
    try {
      const response = await this.#hass.fetchWithAuth("/api/trackatlas/files", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id, speed: true, gradient: true}),
      });
      const result = await response.json();
      if (controller.signal.aborted) return;
      if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (response.ok) {
        const speedLegs = Array.isArray(result?.speed_legs)
          ? result.speed_legs.filter(isSpeedGradientLeg)
          : [];
        speeds = {
          moving_average_kmh: Number.isFinite(result?.moving_average_kmh) ? result.moving_average_kmh : null,
          top_speed_kmh: Number.isFinite(result?.top_speed_kmh) ? result.top_speed_kmh : null,
          moving_time_s: Number.isFinite(result?.moving_time_s) ? result.moving_time_s : undefined,
          fit_elapsed_s: Number.isFinite(result?.fit_elapsed_s) ? result.fit_elapsed_s : undefined,
          speed_legs: speedLegs,
          speed_profile: result?.speed_profile,
          elevation: isElevationResult(result?.elevation) ? result.elevation : null,
          tcx: result?.tcx,
          attached_sources: result?.attached_sources,
        };
      }
    } catch {
      // The detail cards can still show the other saved metrics.
    }
    if (controller.signal.aborted || this.#detailSpeeds?.controller !== controller) return;
    this.#detailSpeeds.values = speeds;
    this.#map.setSpeedGradient(id, speeds.speed_legs ?? []);
    const timeline = activityChartTimeline(speeds);
    for (const host of [this.#detailContent, this.#mapTrackFacts]) {
      const duration = host.querySelector("[data-elapsed-duration]");
      if (duration && speeds.fit_elapsed_s !== undefined) {
        duration.textContent = formatDuration(Math.round(speeds.fit_elapsed_s) * 1e6);
        if (duration.parentElement) duration.parentElement.hidden = false;
      }
      const movingTime = host.querySelector("[data-moving-time]");
      if (movingTime instanceof HTMLElement) this.#renderMovingTime(movingTime, speeds.moving_time_s);
      const average = host.querySelector("[data-speed=average]");
      const top = host.querySelector("[data-speed=top]");
      if (average) average.textContent = formatActivitySpeed(speeds.moving_average_kmh, text, language);
      if (top instanceof HTMLElement) this.#renderTopSpeed(top, speeds, text, language);
      this.#updateRouteProfiles(host, id, speeds, text, language, timeline);
      const metrics = host.querySelector(".detail-metrics");
      if (metrics) this.#updateRecordedMetricTiles(metrics, speeds, text, language);
      const equipment = host.querySelector("[data-activity-equipment]");
      if (equipment) this.#renderRecordingDevice(equipment, speeds.tcx?.device_name, text);
      const details = host.querySelector(".detail-data[data-activity-id]");
      if (details instanceof HTMLElement && details.dataset.activityId === id) {
        this.#renderAttachedSources(details, id, speeds.attached_sources, text);
      }
      host.querySelector("[data-tcx-details]")?.replaceWith(
        this.#recordedTcxDetails(id, speeds.tcx, text, language, timeline),
      );
    }
  }

  /** @param {HTMLElement} tile @param {number | undefined} seconds */
  #renderMovingTime(tile, seconds) {
    tile.hidden = seconds === undefined;
    const value = tile.querySelector("dd");
    if (value) value.textContent = seconds === undefined ? "" : formatDuration(Math.round(seconds * 1e6));
  }

  /** @param {HTMLElement} target @param {ActivitySpeeds | undefined} speeds
   * @param {typeof messages.en} text @param {string} language */
  #renderTopSpeed(target, speeds, text, language) {
    const tile = target.parentElement;
    const detail = this.#detailSpeeds;
    if (!tile) return;
    const recorded = speeds?.tcx?.reported_top_speed_mps;
    const speed = recorded === undefined ? speeds?.top_speed_kmh : recorded * 3.6;
    const interactive = this.#topSpeedLimitEnabled && detail && speed != null && speed > this.#topSpeedLimit;
    const concealed = Boolean(interactive && !detail.revealed);
    tile.querySelector(".top-speed-toggle")?.remove();
    tile.classList.toggle("top-speed-interactive", Boolean(interactive));
    target.textContent = formatActivitySpeed(concealed ? this.#topSpeedLimit : speed, text, language);
    if (!interactive) return;
    const toggle = document.createElement("button");
    toggle.className = "top-speed-toggle";
    toggle.type = "button";
    toggle.setAttribute("aria-label", concealed ? text.revealTopSpeed : text.concealTopSpeed);
    toggle.setAttribute("aria-description", target.textContent);
    toggle.addEventListener("click", async () => {
      if (tile.hasAttribute("data-top-speed-flipping")) return;
      const host = tile.closest(".map-track-facts") ?? this.#detailContent;
      const hadFocus = this.shadowRoot?.activeElement === toggle;
      const turn = concealed ? 90 : -90;
      const animate = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      let turnIn;
      if (animate) {
        tile.setAttribute("data-top-speed-flipping", "");
        const turnAway = tile.animate([
          {transform: "perspective(650px) rotateY(0deg)"},
          {transform: `perspective(650px) rotateY(${turn}deg)`},
        ], {duration: 180, easing: "ease-in", fill: "forwards"});
        await turnAway.finished;
        turnAway.cancel();
        if (this.#detailSpeeds !== detail) return;
        if (tile.isConnected) {
          // The card is the readable back face of the same center-pivot flip.
          turnIn = tile.animate([
            {transform: `perspective(650px) rotateY(${-turn}deg)`},
            {transform: "perspective(650px) rotateY(0deg)"},
          ], {duration: 180, easing: "ease-out"});
        }
      }
      const current = host.querySelector('[data-speed="top"]');
      if (!(current instanceof HTMLElement)) return;
      const focused = this.shadowRoot?.activeElement;
      detail.revealed = concealed;
      this.#renderTopSpeed(current, detail.values, text, language);
      if (hadFocus && (focused === toggle || !focused)) {
        const next = current.parentElement?.querySelector(".top-speed-toggle");
        if (next instanceof HTMLElement) next.focus({preventScroll: true});
      }
      if (turnIn) {
        await turnIn.finished;
        tile.removeAttribute("data-top-speed-flipping");
      }
    });
    tile.append(toggle);
  }

  /** @param {typeof messages.en} text @param {string} language */
  #speedGradientLegend(text, language) {
    const legend = document.createElement("section");
    legend.className = "speed-gradient-legend";
    const heading = document.createElement("span");
    heading.className = "speed-gradient-title";
    heading.textContent = text.speedGradientTitle;

    const bar = document.createElement("div");
    bar.className = "speed-gradient-bar";
    bar.role = "slider";
    bar.tabIndex = 0;
    bar.setAttribute("aria-label", text.speedGradientTitle);
    bar.setAttribute("aria-valuemin", "0.5");
    bar.setAttribute("aria-valuemax", "2");
    bar.setAttribute("aria-valuenow", "1");
    bar.style.backgroundImage = SPEED_GRADIENT_BACKGROUND;

    const tooltip = document.createElement("span");
    tooltip.className = "speed-gradient-tooltip";
    tooltip.hidden = true;
    bar.append(tooltip);

    const labels = document.createElement("div");
    labels.className = "speed-gradient-labels";
    for (const label of [
      `${text.speedGradientLow}x`,
      text.speedGradientAverage,
      `${text.speedGradientHigh}x`,
    ]) {
      const tick = document.createElement("span");
      tick.textContent = label;
      labels.append(tick);
    }

    let position = 0.375;
    /** @param {number} nextPosition */
    const updateTooltip = (nextPosition) => {
      position = Math.max(0, Math.min(1, nextPosition));
      const ratio = speedRatioAtPosition(position);
      const ratioLabel = ratio === null ? `${text.speedGradientLow}x`
        : !Number.isFinite(ratio) ? `${text.speedGradientHigh}x`
          : `${new Intl.NumberFormat(language, {maximumFractionDigits: 2}).format(ratio)}x`;
      tooltip.textContent = text.speedGradientTooltip.replace("{ratio}", ratioLabel);
      tooltip.hidden = false;
      tooltip.style.left = `${position * 100}%`;
      tooltip.style.transform = position < 0.12 ? "translateX(0)"
        : position > 0.88 ? "translateX(-100%)" : "translateX(-50%)";
      bar.setAttribute("aria-valuenow", String(ratio === null ? 0.5
        : Number.isFinite(ratio) ? ratio : 2));
      bar.setAttribute("aria-valuetext", tooltip.textContent);
    };
    bar.addEventListener("pointermove", (event) => {
      const bounds = bar.getBoundingClientRect();
      if (bounds.width) updateTooltip((event.clientX - bounds.left) / bounds.width);
    });
    bar.addEventListener("pointerleave", () => {
      if (document.activeElement !== bar) tooltip.hidden = true;
    });
    bar.addEventListener("focus", () => updateTooltip(position));
    bar.addEventListener("blur", () => { tooltip.hidden = true; });
    bar.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        updateTooltip(position + (event.key === "ArrowRight" ? 0.01 : -0.01));
      } else if (event.key === "Home") {
        event.preventDefault();
        updateTooltip(0);
      } else if (event.key === "End") {
        event.preventDefault();
        updateTooltip(1);
      }
    });

    legend.append(heading, bar, labels);
    return legend;
  }

  /** @param {ElevationResult} elevation @param {typeof messages.en} text @param {string} language */
  #elevationMetricTiles(elevation, text, language) {
    const values = [
      {label: text.elevationGain, meters: elevation.gain_m, direction: "up"},
      {label: text.elevationLoss, meters: elevation.loss_m, direction: "down"},
    ];
    return values.map(({label, meters, direction}) => {
      const tile = document.createElement("div");
      tile.dataset.elevationMetric = direction;
      tile.dataset.metricSeries = "elevation";
      tile.innerHTML = direction === "up"
        ? '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6"/></svg>'
        : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14m6-6-6 6-6-6"/></svg>';
      const term = document.createElement("dt");
      term.textContent = label;
      const description = document.createElement("dd");
      description.textContent = new Intl.NumberFormat(language, {
        style: "unit", unit: "meter", maximumFractionDigits: 0,
      }).format(meters);
      tile.append(term, description);
      return tile;
    });
  }

  /** @param {HTMLElement} host @param {string} id @param {ActivitySpeeds} speeds
   * @param {typeof messages.en} text @param {string} language @param {ChartTimeline | undefined} timeline */
  #updateRouteProfiles(host, id, speeds, text, language, timeline) {
    const elevation = speeds.elevation;
    const compact = this.#hasMeasurementCharts(speeds.tcx);
    const elevationProfile = host.querySelector("[data-elevation-profile]");
    const speedProfile = host.querySelector("[data-speed-profile]");
    if (elevationProfile === this.#profileHoverFigure || speedProfile === this.#profileHoverFigure) {
      this.#clearProfileHover();
    }
    elevationProfile?.replaceWith(this.#elevationProfile(id, elevation, text, language, compact, timeline));
    speedProfile?.replaceWith(this.#speedProfile(id, speeds, text, language, compact, timeline));
  }

  /** @param {HTMLElement} [figure] */
  #clearProfileHover(figure) {
    if (figure && figure !== this.#profileHoverFigure) return;
    const tooltip = this.#profileHoverFigure?.querySelector(".elevation-tooltip");
    if (tooltip instanceof HTMLElement) tooltip.hidden = true;
    if (this.#profileHoverFigure) this.#updateProfileCursors(this.#profileHoverFigure);
    this.#profileHoverFigure = undefined;
    this.#map.setProfileMarker(undefined);
  }

  /** @param {HTMLElement} host @param {string} language */
  #hasActiveProfile(host, language) {
    const focused = this.shadowRoot?.activeElement;
    return [...host.querySelectorAll("figure[data-map-profile]")].some(figure =>
      figure.getAttribute("lang") === language &&
      (figure === this.#profileHoverFigure || (focused && figure.contains(focused))),
    );
  }

  /** @param {string} id @param {ElevationResult | null | undefined} elevation
   * @param {typeof messages.en} text @param {string} language @param {boolean} compact
   * @param {ChartTimeline | undefined} timeline */
  #elevationProfile(id, elevation, text, language, compact, timeline) {
    const figure = document.createElement("figure");
    figure.className = "elevation-profile";
    figure.lang = language;
    figure.dataset.elevationProfile = "";
    figure.hidden = !elevation;
    if (!elevation) return figure;

    const caption = document.createElement("figcaption");
    caption.textContent = `${text.elevationProfile} (m)`;
    const wallClock = elevation.profile.map((path, pathIndex) =>
      path.map(([position, value], index) => ({
        position, value, coordinate: elevation.coordinates?.[pathIndex]?.[index],
        instant: elevation.times?.[pathIndex]?.[index]?.[0],
        timeRun: elevation.times?.[pathIndex]?.[index]?.[1],
      })));
    const timer = timerProfile(wallClock, timeline);
    const samples = timer?.paths ?? wallClock;
    if (!samples.length) {
      figure.hidden = true;
      return figure;
    }
    const distance = new Intl.NumberFormat(language, {maximumFractionDigits: 2});
    const positionMaximum = timer?.duration ?? elevation.distance_m
      ?? Math.max(...samples.flat().map(sample => sample.position));
    const plot = this.#drawActivityProfile(samples.map(path => path.map(
      ({position, value}) => [position, value],
    )), language, {
      label: text.elevationProfile,
      positionMaximum,
      startLabel: timer ? "00:00:00" : elevation.distance_m === null ? "1" : "0 km",
      endLabel: timer ? `${formatDuration(Math.round(timer.duration * 1e6))} · ${text.fitTimerTime}`
        : elevation.distance_m === null ? String(Math.round(positionMaximum) + 1)
        : `${new Intl.NumberFormat(language, {maximumFractionDigits: 1})
          .format(positionMaximum / 1000)} km`,
      minimumPadding: 2,
      compact,
      connectGaps: true,
    });
    const height = new Intl.NumberFormat(language, {
      style: "unit", unit: "meter", maximumFractionDigits: 1,
    });
    figure.append(caption, plot.element);
    this.#bindProfileHover(figure, plot.svg, id, samples, {
      ...plot,
      describe: (sample) => {
        const distanceText = timer ? formatDuration(Math.round(sample.position * 1e6))
          : elevation.distance_m === null ? `${text.elevationPoint} ${Math.round(sample.position) + 1}`
          : `${text.elevationDistance}: ${distance.format(sample.position / 1000)} km`;
        return `${distanceText} · ${text.elevationHeight}: ${height.format(sample.value)}`;
      },
    });
    return figure;
  }

  /** @param {[number, number][][]} paths @param {string} language
   * @param {{label: string, positionMaximum: number, startLabel: string, endLabel: string, minimumPadding: number, compact: boolean, average?: number, averageLabel?: string, connectGaps?: boolean}} options */
  #drawActivityProfile(paths, language, {label, positionMaximum, startLabel: startText, endLabel: endText, minimumPadding, compact, average, averageLabel, connectGaps}) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const chartHeight = compact ? 110 : 220;
    svg.setAttribute("viewBox", `0 0 640 ${chartHeight}`);
    if (compact) {
      svg.dataset.compactProfile = "";
      svg.setAttribute("preserveAspectRatio", "none");
    }
    svg.setAttribute("aria-label", label);
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    title.textContent = label;
    svg.append(title);

    const heights = paths.flat().map(([, value]) => value);
    if (average !== undefined && Number.isFinite(average)) heights.push(average);
    const positionRange = positionMaximum > 0 ? positionMaximum : 1;
    let minimumHeight = Math.min(...heights);
    let maximumHeight = Math.max(...heights);
    if (minimumHeight === maximumHeight) {
      const padding = Math.max(minimumPadding, Math.abs(minimumHeight) * 0.02);
      minimumHeight -= padding;
      maximumHeight += padding;
    }
    const heightRange = maximumHeight - minimumHeight;
    const left = 54;
    const right = 12;
    const top = compact ? 8 : 12;
    const bottom = compact ? 86 : 178;
    const plotWidth = 640 - left - right;
    const plotHeight = bottom - top;
    /** @param {number} position */
    const x = (position) => left + (positionMaximum > 0 ? position / positionRange : 0.5) * plotWidth;
    /** @param {number} height */
    const y = (height) => bottom - (height - minimumHeight) / heightRange * plotHeight;
    const grid = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const fills = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const lines = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const element = document.createElement("div");
    element.className = "profile-plot";
    element.append(svg);
    const cursor = document.createElement("span");
    cursor.className = "profile-cursor";
    cursor.hidden = true;
    cursor.setAttribute("aria-hidden", "true");
    element.append(cursor);
    /** @param {ProfileSample} [sample] */
    const drawCursor = (sample) => {
      cursor.hidden = !sample;
      if (!sample) return;
      cursor.style.left = `${100 * x(sample.position) / 640}%`;
      cursor.style.top = `${100 * y(sample.value) / chartHeight}%`;
    };
    /** @param {string} value @param {number} x @param {number} y
     * @param {SVGElement} parent @param {boolean} [endAligned] */
    const addAxisLabel = (value, x, y, parent, endAligned = false) => {
      if (compact) {
        const tick = document.createElement("span");
        tick.className = "compact-profile-label";
        tick.toggleAttribute("data-end", endAligned);
        tick.setAttribute("aria-hidden", "true");
        tick.style.left = `${100 * x / 640}%`;
        tick.style.top = `${100 * y / chartHeight}%`;
        tick.textContent = value;
        element.append(tick);
        return;
      }
      const tick = document.createElementNS("http://www.w3.org/2000/svg", "text");
      tick.setAttribute("x", String(x));
      tick.setAttribute("y", String(y));
      tick.setAttribute("class", "elevation-axis-label");
      if (endAligned) tick.setAttribute("text-anchor", "end");
      tick.textContent = value;
      parent.append(tick);
    };
    const axisNumber = new Intl.NumberFormat(language, {maximumFractionDigits: minimumPadding < 1 ? 1 : 0});
    for (let index = 0; index <= 4; index += 1) {
      const elevationValue = maximumHeight - heightRange * index / 4;
      const gridY = y(elevationValue);
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", String(left));
      line.setAttribute("x2", String(640 - right));
      line.setAttribute("y1", String(gridY));
      line.setAttribute("y2", String(gridY));
      line.setAttribute("class", "elevation-grid");
      grid.append(line);
      addAxisLabel(axisNumber.format(elevationValue), 0, compact ? gridY : gridY + 4, grid);
    }
    let plotPaths = paths;
    if (connectGaps) {
      // Join only the plotted endpoints. Hover still uses the original runs.
      plotPaths = [];
      for (const path of paths) {
        if (!path.length) continue;
        const previous = plotPaths.at(-1);
        if (previous && previous[previous.length - 1][0] <= path[0][0]) {
          previous.push(...path);
        } else {
          plotPaths.push([...path]);
        }
      }
    }
    for (const path of plotPaths) {
      if (path.length === 1) {
        const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        dot.setAttribute("cx", String(x(path[0][0])));
        dot.setAttribute("cy", String(y(path[0][1])));
        dot.setAttribute("r", "3");
        dot.setAttribute("class", "elevation-dot");
        lines.append(dot);
        continue;
      }
      const linePath = document.createElementNS("http://www.w3.org/2000/svg", "path");
      const linePoints = path.map(([position, height]) => `${x(position)} ${y(height)}`);
      const lineCommands = linePoints.map((point, index) =>
        `${index === 0 ? "M" : "L"}${point}`).join(" ");
      linePath.setAttribute("d", lineCommands);
      linePath.setAttribute("class", "elevation-line");
      lines.append(linePath);

      const firstPoint = path[0];
      const lastPoint = path[path.length - 1];
      if (!firstPoint || !lastPoint) continue;
      const area = document.createElementNS("http://www.w3.org/2000/svg", "path");
      const firstX = x(firstPoint[0]);
      const lastX = x(lastPoint[0]);
      area.setAttribute("d", `M${firstX} ${bottom} L${linePoints.join(" L")} L${lastX} ${bottom} Z`);
      area.setAttribute("class", "elevation-area");
      fills.append(area);
    }
    svg.append(fills, grid, lines);
    if (average !== undefined && Number.isFinite(average)) {
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("class", "profile-average");
      line.setAttribute("x1", String(left));
      line.setAttribute("x2", String(640 - right));
      line.setAttribute("y1", String(y(average)));
      line.setAttribute("y2", String(y(average)));
      const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
      title.textContent = averageLabel ?? "";
      line.append(title);
      svg.append(line);
    }

    addAxisLabel(startText, left, compact ? 102 : 207, svg);
    addAxisLabel(endText, 640 - right, compact ? 102 : 207, svg, true);
    return {
      svg,
      element,
      drawCursor,
      plotStart: positionMaximum > 0 ? left / 640 : (left + plotWidth / 2) / 640,
      plotEnd: (left + plotWidth) / 640,
      range: positionRange,
    };
  }

  /** @param {HTMLElement} source @param {number} [instant] */
  #updateProfileCursors(source, instant) {
    const detail = source.closest(".activity-detail, .map-track-detail");
    for (const figure of detail?.querySelectorAll("figure[data-map-profile]") ?? []) {
      if (instant === undefined || figure !== source) this.#profileCursors.get(figure)?.(instant);
    }
  }

  /** @param {ProfileSample[][]} paths @param {number} instant */
  #sampleProfileAtTime(paths, instant) {
    for (const path of paths) {
      for (const [index, sample] of path.entries()) {
        if (sample.instant === instant) return sample;
        const previous = path[index - 1];
        if (sample.instant === undefined || previous?.instant === undefined ||
            sample.timeRun !== previous.timeRun ||
            instant <= previous.instant || instant >= sample.instant) continue;
        const fraction = (instant - previous.instant) / (sample.instant - previous.instant);
        return {
          position: previous.position + (sample.position - previous.position) * fraction,
          value: previous.value + (sample.value - previous.value) * fraction,
        };
      }
    }
    return undefined;
  }

  /** @param {HTMLElement} figure @param {SVGSVGElement} svg @param {string} id
   * @param {ProfileSample[][]} paths
   * @param {{plotStart: number, plotEnd: number, range: number, drawCursor: (sample?: ProfileSample) => void,
   * describe: (sample: ProfileSample) => string}} options */
  #bindProfileHover(figure, svg, id, paths, {plotStart, plotEnd, range, drawCursor, describe}) {
    figure.dataset.mapProfile = "";
    this.#profileCursors.set(figure, instant => drawCursor(
      instant === undefined ? undefined : this.#sampleProfileAtTime(paths, instant),
    ));
    const tooltip = document.createElement("span");
    tooltip.className = "elevation-tooltip";
    tooltip.hidden = true;
    tooltip.setAttribute("aria-hidden", "true");
    figure.append(tooltip);
    const samples = paths.flat();
    let active = samples[0];
    const positions = samples.map(sample => sample.position);
    svg.setAttribute("role", "slider");
    svg.setAttribute("tabindex", "0");
    svg.setAttribute("aria-valuemin", String(Math.min(...positions)));
    svg.setAttribute("aria-valuemax", String(Math.max(...positions)));
    svg.setAttribute("aria-valuenow", String(active.position));

    /** @param {ProfileSample} sample */
    const show = (sample) => {
      if (this.#profileHoverFigure === figure && active === sample) return;
      if (this.#profileHoverFigure !== figure) this.#clearProfileHover();
      active = sample;
      const description = describe(sample);
      svg.setAttribute("aria-valuenow", String(sample.position));
      svg.setAttribute("aria-valuetext", description);
      tooltip.textContent = description;
      tooltip.hidden = false;
      this.#profileHoverFigure = figure;
      this.#updateProfileCursors(figure, sample.instant);
      drawCursor(sample);
      this.#map.setProfileMarker(id, sample.coordinate);
    };
    svg.addEventListener("pointermove", (event) => {
      if (event.pointerType !== "mouse" && event.pointerType !== "pen") return;
      const bounds = svg.getBoundingClientRect();
      if (!bounds.width) return;
      const fraction = (event.clientX - bounds.left) / bounds.width;
      const position = (fraction - plotStart) / (plotEnd - plotStart) * range;
      const tolerance = 5 * range / (bounds.width * (plotEnd - plotStart));
      const path = paths.find(points => points.length === 1
        ? Math.abs(points[0].position - position) <= tolerance
        : position >= points[0].position && position <= points[points.length - 1].position);
      if (!path) {
        this.#clearProfileHover(figure);
        return;
      }
      const nearest = path.reduce((best, sample) =>
        Math.abs(sample.position - position) < Math.abs(best.position - position) ? sample : best,
      );
      show(nearest);
    });
    svg.addEventListener("pointerleave", () => this.#clearProfileHover(figure));
    svg.addEventListener("focus", () => show(active));
    svg.addEventListener("blur", () => this.#clearProfileHover(figure));
    svg.addEventListener("keydown", (event) => {
      let nextIndex = samples.indexOf(active);
      if (event.key === "ArrowRight" || event.key === "ArrowUp") {
        nextIndex = Math.min(samples.length - 1, nextIndex + 1);
      } else if (event.key === "ArrowLeft" || event.key === "ArrowDown") {
        nextIndex = Math.max(0, nextIndex - 1);
      } else if (event.key === "Home") nextIndex = 0;
      else if (event.key === "End") nextIndex = samples.length - 1;
      else return;
      event.preventDefault();
      show(samples[nextIndex]);
    });
  }

  /** @param {GPXFile | undefined} file @param {typeof messages.en} text
   * @param {string} language @param {boolean} disabled */
  #renderDetail(file, text, language, disabled) {
    if (file && this.#detailSpeeds?.id === file.id && this.#metadataForm.hidden && this.#deleteForm.hidden &&
        (this.#detailContent.querySelector("[data-top-speed-flipping]") ||
         this.#hasActiveProfile(this.#detailContent, language))) return;
    if (this.#profileHoverFigure && this.#detailContent.contains(this.#profileHoverFigure)) {
      this.#clearProfileHover();
    }
    this.#detailContent.replaceChildren();
    this.#renderActivityHeading(file, this.#detailHeading, this.#detailCategory, this.#detailDate, text);
    this.#detailClose.setAttribute("aria-label", text.closeTrackDetails);
    this.#detailContent.hidden = !this.#metadataForm.hidden || !this.#deleteForm.hidden;
    if (!file) return;
    const actions = document.createElement("div");
    actions.className = "detail-actions";
    /** @param {string} action @param {string} title @param {() => void} run */
    const actionButton = (action, title, run) => {
      const button = this.#button(action, title);
      button.type = "button";
      button.disabled = disabled;
      button.addEventListener("click", run);
      actions.append(button);
      return button;
    };
    const edit = actionButton("edit", text.editMetadata, () => void this.#editMetadata(file, text));
    edit.dataset.editId = file.id;
    edit.className = "activity-primary";
    actionButton("export", originalDownloadLabel(text.exportOriginal, file.filename), () => {
      if (window.confirm(text.confirmExport)) void this.#runFileAction(file, "export");
    });
    if (!file.metrics_ready) {
      actionButton("metrics", text.calculateMetrics, () => void this.#runFileAction(file, "metrics"));
    }
    if (typeof this.#roadEnabled === "boolean") {
      const road = actionButton("road-preference", text.roadMatchProfile, () => {
        void this.#openActivityRoadPreference(file.id, road);
      });
    }
    const remove = actionButton("delete", text.deleteActivity, () => this.#confirmActivityDelete(file, text));
    remove.dataset.deleteId = file.id;
    remove.className = "danger";
    this.#detailContent.append(...this.#activityFacts(file, text, language, false), actions);
  }

  /** @param {GPXFile | undefined} file @param {HTMLElement} heading
   * @param {HTMLElement} categoryHost @param {HTMLTimeElement} dateHost
   * @param {typeof messages.en} text */
  #renderActivityHeading(file, heading, categoryHost, dateHost, text) {
    heading.textContent = file?.name || file?.filename || "";
    categoryHost.replaceChildren();
    dateHost.textContent = "";
    dateHost.removeAttribute("datetime");
    if (!file) return;
    const categories = file.labels?.category ?? [];
    const categoryIcons = file.category_icons ?? {};
    if (categories.length) {
      for (const name of categories) {
        const category = document.createElement("span");
        category.textContent = name;
        prependCategoryIcon(
          category,
          Object.hasOwn(categoryIcons, name) ? categoryIcons[name] : null,
        );
        categoryHost.append(category);
      }
    } else {
      categoryHost.textContent = text.noCategory;
    }
    if (file.effective_date) {
      const [year, month, day] = file.effective_date.split("-");
      dateHost.dateTime = file.effective_date;
      dateHost.textContent = year && month && day
        ? `${Number(day)}.${Number(month)}.${year}` : text.undated;
    } else {
      dateHost.textContent = text.undated;
    }
  }

  /** @param {Element} equipment @param {string | undefined} name @param {typeof messages.en} text */
  #renderRecordingDevice(equipment, name, text) {
    const previous = equipment.previousElementSibling;
    if (previous?.hasAttribute("data-recording-device")) previous.remove();
    if (!name) return;
    const field = document.createElement("div");
    field.dataset.recordingDevice = "";
    const term = document.createElement("dt");
    term.textContent = text.tcxRecordingDevice;
    const description = document.createElement("dd");
    description.className = "detail-badges";
    const badge = document.createElement("span");
    badge.textContent = name;
    description.append(badge);
    field.append(term, description);
    equipment.before(field);
  }

  /** @param {HTMLElement} details @param {string} activityId @param {AttachedSource[] | undefined} sources
   * @param {typeof messages.en} text */
  #renderAttachedSources(details, activityId, sources, text) {
    details.querySelector("[data-attached-sources]")?.remove();
    const rightColumn = details.querySelector("[data-activity-original]");
    if (!rightColumn || !sources?.length) return;
    const field = document.createElement("div");
    field.dataset.attachedSources = "";
    const label = document.createElement("dt");
    label.textContent = text.attachedSources;
    const value = document.createElement("dd");
    const list = document.createElement("ul");
    for (const source of sources) {
      const row = document.createElement("li");
      const button = document.createElement("button");
      button.className = "activity-source-filename";
      button.type = "button";
      button.textContent = source.filename;
      button.setAttribute("aria-label", `${originalDownloadLabel(text.exportOriginal, source.filename)} · ${source.filename}`);
      button.addEventListener("click", () => {
        if (window.confirm(text.confirmExport)) {
          void this.#runFileAction({id: activityId, filename: source.filename}, "export", source.id);
        }
      });
      row.append(button);
      list.append(row);
    }
    value.append(list);
    field.append(label, value);
    rightColumn.append(field);
  }

  /** @param {GPXFile} file @param {typeof messages.en} text @param {string} language
   * @param {boolean} [includeCategoryAndDate] */
  #activityFacts(file, text, language, includeCategoryAndDate = true) {
    const details = document.createElement("div");
    details.className = "detail-data";
    details.dataset.activityId = file.id;
    details.dataset.revision = String(file.revision);
    /** @param {HTMLDListElement} list @param {string} label @param {string | string[] | Node} value
     * @param {Record<string, string>} [icons] */
    const addDetail = (list, label, value, icons) => {
      const group = document.createElement("div");
      const term = document.createElement("dt");
      term.textContent = label;
      const description = document.createElement("dd");
      if (Array.isArray(value)) {
        description.className = "detail-badges";
        for (const name of value) {
          const badge = document.createElement("span");
          badge.textContent = name;
          if (icons) prependCategoryIcon(badge, Object.hasOwn(icons, name) ? icons[name] : null);
          description.append(badge);
        }
      } else if (value instanceof Node) {
        description.append(value);
      } else {
        description.textContent = value;
      }
      group.append(term, description);
      list.append(group);
      return group;
    };
    if (includeCategoryAndDate) {
      const general = document.createElement("dl");
      general.className = "detail-data-wide";
      details.append(general);
      const [year, month, day] = file.effective_date?.split("-") ?? [];
      addDetail(general, text.effectiveDate, year && month && day
        ? `${Number(day)}.${Number(month)}.${year}` : text.undated);
      const categories = file.labels?.category ?? [];
      addDetail(general, text.category, categories.length ? categories : text.noCategory, file.category_icons ?? {});
    }
    const speeds = this.#detailSpeeds?.id === file.id ? this.#detailSpeeds.values : undefined;
    const left = document.createElement("dl");
    const right = document.createElement("dl");
    details.append(left, right);
    const equipment = file.labels?.equipment ?? [];
    const equipmentField = addDetail(left, text.equipment, equipment.length ? equipment : text.noEquipment);
    equipmentField.dataset.activityEquipment = "";
    this.#renderRecordingDevice(equipmentField, speeds?.tcx?.device_name, text);
    const tags = file.labels?.tag ?? [];
    addDetail(left, text.tag, tags.length ? tags : text.noTag);
    if (file.rating) {
      const stars = starRow(file.rating);
      stars.setAttribute("role", "img");
      stars.setAttribute("aria-label", ratingDescription(file.rating, text));
      addDetail(right, text.rating, stars);
    } else {
      addDetail(right, text.rating, text.unrated);
    }
    if (file.favorite) addDetail(right, text.favorite, "✓");
    const originalFilename = document.createElement("span");
    originalFilename.className = "activity-source-filename";
    originalFilename.textContent = file.filename;
    addDetail(right, text.originalFilename, originalFilename);
    right.dataset.activityOriginal = "";
    this.#renderAttachedSources(details, file.id, speeds?.attached_sources, text);
    const notes = this.#detailNotes?.id === file.id && this.#detailNotes.revision === file.revision
      ? this.#detailNotes.notes : undefined;
    this.#renderActivityNotes(details, text.notes, notes);
    const metrics = document.createElement("div");
    metrics.className = "detail-metrics";
    metrics.toggleAttribute("data-compact", !hasRecordingDetails(file));
    const overview = document.createElement("dl");
    const performance = document.createElement("dl");
    const effort = document.createElement("dl");
    for (const [name, row] of Object.entries({overview, performance, effort})) {
      row.className = "detail-metric-row";
      row.dataset.metricRow = name;
      metrics.append(row);
    }
    const distance = file.distance_m === null ? text.unknown : formatDistance(file.distance_m, language);
    const elapsed = speeds?.fit_elapsed_s === undefined ? file.elapsed_us : Math.round(speeds.fit_elapsed_s) * 1e6;
    const duration = elapsed === null ? text.unknown : formatDuration(elapsed);
    for (const [label, value, icon, speed] of [
      ...(file.metrics_ready ? [[text.distance, distance, routeIcon]] : []),
      [text.elapsedDuration, duration, clockIcon, "elapsed-duration"],
      [text.reportMovingTime, "", clockIcon, "moving-time"],
      [text.movingAverageSpeed, formatActivitySpeed(speeds?.moving_average_kmh, text, language), speedometerIcon, "average"],
      [text.topSpeed, "", speedometerIcon, "top"],
    ]) {
      const tile = document.createElement("div");
      tile.innerHTML = icon;
      const term = document.createElement("dt");
      term.textContent = label;
      const description = document.createElement("dd");
      tile.append(term, description);
      if (speed === "moving-time") {
        tile.dataset.movingTime = "";
        this.#renderMovingTime(tile, speeds?.moving_time_s);
      } else if (speed === "elapsed-duration") {
        tile.hidden = !file.metrics_ready && speeds?.fit_elapsed_s === undefined;
        description.dataset.elapsedDuration = "";
        description.textContent = value;
      } else {
        if (speed) description.dataset.speed = speed;
        if (speed === "top") this.#renderTopSpeed(description, speeds, text, language);
        else description.textContent = value;
      }
      if (speed === "average" || speed === "top") {
        tile.dataset.metricSeries = "speed";
        performance.append(tile);
      } else {
        overview.append(tile);
      }
    }
    if (speeds) this.#updateRecordedMetricTiles(metrics, speeds, text, language);
    const compact = this.#hasMeasurementCharts(speeds?.tcx);
    const timeline = activityChartTimeline(speeds);
    return [
      metrics,
      this.#elevationProfile(file.id, speeds?.elevation, text, language, compact, timeline),
      this.#speedProfile(file.id, speeds, text, language, compact, timeline),
      this.#recordedTcxDetails(file.id, speeds?.tcx, text, language, timeline),
      this.#speedGradientLegend(text, language),
      details,
    ];
  }

  /** @param {TCXDetails | undefined} details */
  #hasMeasurementCharts(details) {
    return Object.values(details?.sensors ?? {}).some(sensor => sensor.paths.length > 0);
  }

  /** @param {string} id @param {ActivitySpeeds | undefined} speeds @param {typeof messages.en} text
   * @param {string} language @param {boolean} compact @param {ChartTimeline | undefined} timeline */
  #speedProfile(id, speeds, text, language, compact, timeline) {
    const figure = document.createElement("figure");
    figure.className = "speed-profile";
    figure.dataset.speedProfile = "";
    figure.lang = language;
    const profile = speeds?.speed_profile;
    figure.hidden = !profile?.paths.length;
    if (!profile?.paths.length) return figure;
    const caption = document.createElement("figcaption");
    caption.textContent = `${text.mapSpeed} (km/h)`;
    const chart = this.#timedChart(figure, id, profile, profile, {
      label: text.mapSpeed, unit: "km/h", language, timerLabel: text.fitTimerTime, compact, timeline,
      average: speeds?.moving_average_kmh ?? undefined, averageLabel: text.movingAverageSpeed,
    });
    if (chart) figure.append(caption, chart);
    else figure.hidden = true;
    return figure;
  }

  /** @param {Element} metrics @param {ActivitySpeeds} speeds
   * @param {typeof messages.en} text @param {string} language */
  #updateRecordedMetricTiles(metrics, speeds, text, language) {
    const overview = metrics.querySelector('[data-metric-row="overview"]');
    const performance = metrics.querySelector('[data-metric-row="performance"]');
    const effort = metrics.querySelector('[data-metric-row="effort"]');
    const compact = metrics.hasAttribute("data-compact");
    metrics.querySelectorAll("[data-elevation-metric], [data-tcx-metric]").forEach(tile => tile.remove());
    if (speeds.elevation) {
      performance?.prepend(...this.#elevationMetricTiles(speeds.elevation, text, language));
    }
    const details = speeds.tcx;
    if (!details) return;
    const heartRate = details.sensors.heartRate;
    const cadence = details.sensors.cadence;
    const power = details.sensors.power;
    const averageTemperature = details.sensors.temperature?.paths.length
      ? details.average_temperature_c : undefined;
    const cadenceRow = compact ? performance : effort;
    const caloriesRow = compact ? effort : overview;
    const integer = new Intl.NumberFormat(language, {maximumFractionDigits: 0});
    const temperature = new Intl.NumberFormat(language, {style: "unit", unit: "celsius", maximumFractionDigits: 1});
    /** @type {{row: Element | null, label: string, value: number | undefined, icon: string, unit: string, series?: string}[]} */
    const measurements = [
      {row: performance, label: text.tcxAverageHeartRate, value: heartRate?.average, icon: pulseIcon, unit: "/min", series: "heartRate"},
      {row: performance, label: text.tcxMaxHeartRate, value: heartRate?.maximum, icon: pulseIcon, unit: "/min", series: "heartRate"},
      {row: cadenceRow, label: text.tcxAverageCadence, value: cadence?.average, icon: speedometerIcon, unit: "/min", series: "cadence"},
      {row: cadenceRow, label: text.tcxMaxCadence, value: cadence?.maximum, icon: speedometerIcon, unit: "/min", series: "cadence"},
      {row: effort, label: text.tcxAveragePower, value: power?.average, icon: powerIcon, unit: "W", series: "power"},
      {row: effort, label: text.tcxMaxPower, value: power?.maximum, icon: powerIcon, unit: "W", series: "power"},
      {
        row: caloriesRow,
        label: details.active_calories === undefined ? text.tcxEstimatedActiveCalories : text.tcxActiveCalories,
        value: details.active_calories ?? details.estimated_active_calories,
        icon: caloriesIcon, unit: "kcal",
      },
      {row: caloriesRow, label: text.tcxTotalCalories, value: details.total_calories, icon: caloriesIcon, unit: "kcal"},
      {row: overview, label: text.tcxAverageTemperature, value: averageTemperature, icon: temperatureIcon, unit: "°C", series: "temperature"},
    ];
    for (const {row, label, value, icon, unit, series} of measurements) {
      if (!row || value === undefined || !Number.isFinite(value)) continue;
      const tile = document.createElement("div");
      tile.dataset.tcxMetric = "";
      if (series) tile.dataset.metricSeries = series;
      tile.innerHTML = icon;
      const term = document.createElement("dt");
      term.textContent = label;
      const description = document.createElement("dd");
      description.textContent = unit === "°C" ? temperature.format(value) : `${integer.format(value)} ${unit}`;
      tile.append(term, description);
      row.append(tile);
    }
  }

  /** @param {string} id @param {TCXDetails | undefined} details @param {typeof messages.en} text @param {string} language
   * @param {ChartTimeline | undefined} timeline */
  #recordedTcxDetails(id, details, text, language, timeline) {
    const section = document.createElement("div");
    section.dataset.tcxDetails = "";
    section.hidden = !details;
    if (!details) return section;
    const number = new Intl.NumberFormat(language, {maximumFractionDigits: 0});
    const sensors = [
      {key: "heartRate", label: text.importHeartRate, unit: "/min", chartUnit: text.tcxHeartRateChartUnit},
      {key: "cadence", label: text.importCadence, unit: "/min", chartUnit: "rpm"},
      {key: "power", label: text.importPower, unit: "W"},
      {key: "temperature", label: text.tcxTemperature, unit: "°C"},
    ];
    /** @param {number} value @param {string} unit */
    const measurement = (value, unit) => `${number.format(value)} ${unit}`;
    const available = sensors.filter(({key}) => details.sensors[key]);
    for (const {key, label, unit, chartUnit = unit} of available) {
      const sensor = details.sensors[key];
      if (!sensor.paths.length && key !== "power") continue;
      const figure = document.createElement("figure");
      figure.className = "tcx-sensor";
      figure.dataset.sensor = key;
      figure.lang = language;
      const caption = document.createElement("figcaption");
      caption.textContent = `${label} (${chartUnit})`;
      const summary = document.createElement("p");
      summary.textContent = [
        sensor.average === undefined ? "" : `${text.tcxAverage} ${measurement(sensor.average, unit)}`,
        sensor.maximum === undefined ? "" : `${text.tcxMaximum} ${measurement(sensor.maximum, unit)}`,
      ].filter(Boolean).join(" · ");
      figure.append(caption);
      if (key === "power") figure.append(summary);
      if (sensor.paths.length) {
        const chart = this.#timedChart(figure, id, sensor, sensor.timing ?? details, {
          label, unit: chartUnit, language, timerLabel: text.fitTimerTime, compact: true, timeline,
          connectGaps: key === "temperature",
          average: key === "temperature" ? undefined : sensor.average,
          averageLabel: text.tcxAverage,
        });
        if (chart) figure.append(chart);
        else if (key !== "power") continue;
      }
      section.append(figure);
    }

    if (!details.laps.length) return section;
    const table = document.createElement("table");
    table.className = "tcx-laps";
    table.createCaption().textContent = text.importLaps;
    const hasDistance = details.laps.some(lap => lap.distance_m !== undefined);
    const hasDuration = details.laps.some(lap => lap.elapsed_us !== undefined);
    const lapSensors = sensors.filter(({key}) => details.laps.some(lap => lap.averages?.[key] !== undefined));
    const head = table.createTHead().insertRow();
    for (const label of [
      text.tcxLap,
      ...(hasDistance ? [text.distance] : []),
      ...(hasDuration ? [text.elapsedDuration] : []),
      ...lapSensors.map(({label}) => `${label} (${text.tcxAverage.toLocaleLowerCase(language)})`),
    ]) {
      const cell = document.createElement("th");
      cell.scope = "col";
      cell.textContent = label;
      head.append(cell);
    }
    const body = table.createTBody();
    for (const lap of details.laps) {
      const row = body.insertRow();
      const ordinal = document.createElement("th");
      ordinal.scope = "row";
      ordinal.textContent = number.format(lap.number);
      row.append(ordinal);
      if (hasDistance) row.insertCell().textContent = lap.distance_m === undefined ? "–" : formatDistance(lap.distance_m, language);
      if (hasDuration) row.insertCell().textContent = lap.elapsed_us === undefined ? "–" : formatDuration(lap.elapsed_us);
      for (const {key, unit} of lapSensors) {
        const value = lap.averages?.[key];
        row.insertCell().textContent = value === undefined ? "–" : measurement(value, unit);
      }
    }
    const scroll = document.createElement("div");
    scroll.className = "tcx-lap-scroll";
    scroll.tabIndex = 0;
    scroll.setAttribute("role", "region");
    scroll.setAttribute("aria-label", text.importLaps);
    scroll.append(table);
    section.append(scroll);
    return section;
  }

  /** @param {HTMLElement} figure @param {string} id @param {TCXSensor} sensor
   * @param {ProfileTiming} details
   * @param {{label: string, unit: string, language: string, timerLabel: string, compact: boolean,
   * average?: number, averageLabel: string, timeline?: ChartTimeline, connectGaps?: boolean}} options */
  #timedChart(figure, id, {paths, coordinates}, details, {label, unit, language, timerLabel, compact, average, averageLabel, timeline, connectGaps}) {
    const origin = details.time_origin_us;
    const original = paths.map((path, pathIndex) => path.map(([position, value], index) => ({
      position, value, coordinate: coordinates?.[pathIndex]?.[index] ?? undefined,
      instant: origin === undefined ? undefined : origin + Math.round(position * 1e6),
    })));
    const timer = timerProfile(original, timeline);
    const samples = timer?.paths ?? original;
    if (!samples.length) return undefined;
    const duration = timer?.duration ?? details.duration_s;
    const number = new Intl.NumberFormat(language, {maximumFractionDigits: unit === "°C" || unit === "km/h" ? 1 : 0});
    const plot = this.#drawActivityProfile(samples.map(path => path.map(
      ({position, value}) => [position, value],
    )), language, {
      label: `${label} (${unit})`,
      positionMaximum: duration,
      startLabel: duration ? "00:00:00" : "",
      endLabel: duration ? formatDuration(Math.round(duration * 1e6)) + (timer ? ` · ${timerLabel}` : "") : "",
      minimumPadding: unit === "°C" ? 0.5 : 2,
      compact,
      connectGaps,
      average,
      averageLabel: average === undefined ? undefined : `${averageLabel}: ${number.format(average)} ${unit}`,
    });
    plot.svg.setAttribute("aria-label", label);
    this.#bindProfileHover(figure, plot.svg, id, samples, {
      ...plot,
      describe: (sample) => {
        const value = `${number.format(sample.value)} ${unit}`;
        return duration ? `${formatDuration(Math.round(sample.position * 1e6))} · ${value}` : value;
      },
    });
    return plot.element;
  }

  /** @param {GPXPreview | TCXPreview | undefined} preview */
  #importMembers(preview) {
    return !preview ? [] : "format" in preview ? preview.activities : [preview];
  }

  /** @param {GPXPreview} member */
  #suggestImportCategory(member) {
    if (!("sport" in member)) return null;
    const {sport} = /** @type {TCXActivityPreview} */ (member);
    const icon = sport === "Biking" ? "cycle" : sport === "Running" ? "running" : "";
    if (!icon) return null;
    const text = messages[this.#language()];
    const names = sport === "Biking" ? [text.roadMatchBicycle, "Cycling"] : [text.importRunning, "Running"];
    const collator = new Intl.Collator(this.#language(), {sensitivity: "base"});
    const matches = this.#importCategories.filter(category => category.icon === icon ||
      names.some(name => collator.compare(name, category.name) === 0));
    return matches.length === 1 ? matches[0].id : null;
  }

  /** @param {File} file @param {GPXPreview | undefined} member @param {number} ordinal */
  #importMemberProfile(file, member, ordinal) {
    const hasRoute = member && ("has_route" in member ? member.has_route : member.points > member.segments);
    if (!hasRoute) return "never";
    if (typeof this.#roadEnabled !== "boolean") return "pending";
    return this.#importOverrides.get(file)?.[ordinal]?.profile
      ?? /** @type {RoadProfile} */ (this.#importProfile.value || "pending");
  }

  /** @param {File} file @param {GPXPreview[]} members */
  #importChoices(file, members) {
    const category = this.#importCategory.value;
    /** @type {Record<number, ImportOverride>} */
    const overrides = {};
    for (const [ordinal, member] of members.entries()) {
      const chosen = this.#importOverrides.get(file)?.[ordinal]?.category;
      const profile = this.#importMemberProfile(file, member, ordinal);
      const effectiveCategory = chosen !== undefined ? chosen
        : category === "suggest" ? this.#suggestImportCategory(member) : undefined;
      overrides[ordinal] = {profile, ...(effectiveCategory !== undefined && {category: effectiveCategory})};
    }
    return {
      category: ["", "suggest", "new", "none"].includes(category) ? null : category,
      ...(category === "new" && {new_category: this.#importNewCategory.value.trim()}),
      overrides,
    };
  }

  /** @param {typeof messages.en} text */
  #renderImportOptions(text) {
    const category = this.#importCategory.value || "suggest";
    this.#importCategory.replaceChildren(new Option(text.importSuggestCategory, "suggest"),
      new Option(text.noCategory, "none"),
      ...this.#importCategories.map(item => new Option(item.name, item.id)),
      new Option(text.addCategory, "new"));
    this.#importCategory.value = category;
    const profile = /** @type {RoadProfile} */ (this.#importProfile.value || "pending");
    this.#roadProfileOptions(this.#importProfile, profile, text);
    const newCategory = /** @type {HTMLElement} */ (this.#importNewCategory.closest("label"));
    newCategory.hidden = category !== "new";
    const matchNow = /** @type {HTMLElement} */ (this.#importMatchNow.closest("label"));
    const canMatchRoutes = typeof this.#roadEnabled === "boolean";
    matchNow.hidden = !canMatchRoutes;
    const profileLabel = /** @type {HTMLElement} */ (this.#importProfile.closest("label"));
    profileLabel.hidden = !canMatchRoutes;
    for (const element of this.#importOptions.querySelectorAll("[data-import-text]")) {
      element.textContent = text[/** @type {keyof typeof text} */ (element.getAttribute("data-import-text"))];
    }
    /** @type {Map<RoadProfile, number>} */
    const totals = new Map();
    if (this.#importMatchNow.checked && !matchNow.hidden) {
      for (const {file, preview} of this.#importResults) {
        if (!file || this.#skippedImportFiles.has(file) || this.#importAttachments.has(file)) continue;
        for (const [ordinal, member] of this.#importMembers(preview).entries()) {
          const chosen = this.#importMemberProfile(file, member, ordinal);
          if (chosen !== "pending" && chosen !== "never") totals.set(chosen, (totals.get(chosen) ?? 0) + 1);
        }
      }
    }
    const summary = /** @type {HTMLElement} */ (this.#importOptions.querySelector(".import-matching-summary"));
    summary.hidden = !totals.size;
    summary.textContent = [...totals].map(([chosen, count]) => `${text[roadProfileLabels[chosen]]} (${count})`).join(" · ");
    this.#updateImportConfirmation();
  }

  #updateImportConfirmation() {
    const needsCategory = this.#importCategory.value === "new" && this.#previewFiles.some(
      file => !this.#skippedImportFiles.has(file) && !this.#importAttachments.has(file),
    );
    this.#confirmImport.disabled = this.#pending || this.#previewFiles.length === this.#skippedImportFiles.size ||
      (needsCategory && !this.#importNewCategory.value.trim());
  }

  /** @param {File} file @param {GPXPreview} member @param {number} ordinal @param {typeof messages.en} text */
  #importRowOptions(file, member, ordinal, text) {
    const controls = document.createElement("div");
    controls.className = "import-row-options";
    const previous = this.#importOverrides.get(file)?.[ordinal];
    /** @param {ImportOverride} changes */
    const update = (changes) => {
      const overrides = this.#importOverrides.get(file) ?? {};
      overrides[ordinal] = {...overrides[ordinal], ...changes};
      this.#importOverrides.set(file, overrides);
      this.#renderImportOptions(text);
    };
    const categoryLabel = document.createElement("label");
    const category = document.createElement("select");
    const suggested = this.#importCategory.value === "suggest" ? this.#suggestImportCategory(member) : null;
    const suggestedName = this.#importCategories.find(item => item.id === suggested)?.name;
    category.append(new Option(suggestedName ?? text.importBatchChoice, "inherit"),
      new Option(text.noCategory, "none"), ...this.#importCategories.map(item => new Option(item.name, item.id)));
    category.value = previous?.category === undefined ? "inherit" : previous.category ?? "none";
    category.addEventListener("change", () => update({
      category: category.value === "inherit" ? undefined : category.value === "none" ? null : category.value,
    }));
    categoryLabel.append(text.category, category);
    controls.append(categoryLabel);
    const hasRoute = "has_route" in member ? member.has_route : member.points > member.segments;
    if (typeof this.#roadEnabled === "boolean" && hasRoute) {
      const profileLabel = document.createElement("label");
      const profile = document.createElement("select");
      this.#roadProfileOptions(profile, null, text);
      if (profile.options[0]) {
        profile.options[0].text = text.importBatchChoice;
        profile.options[0].disabled = false;
      }
      profile.value = previous?.profile ?? "";
      profile.addEventListener("change", () => update({
        profile: /** @type {RoadProfile} */ (profile.value) || undefined,
      }));
      profileLabel.append(text.roadMatchProfile, profile);
      controls.append(profileLabel);
    }
    return controls;
  }

  /** @param {File} file @param {NonNullable<GPXPreview["possible_matches"]>} matches
   * @param {boolean} showChoice @param {typeof messages.en} text */
  #importPossibleMatches(file, matches, showChoice, text) {
    const section = document.createElement("section");
    section.className = "import-possible-matches";
    const title = document.createElement("p");
    title.textContent = text.importPossibleMatch;
    const list = document.createElement("ul");
    for (const match of matches) {
      const item = document.createElement("li");
      item.textContent = `${match.name} (${match.format.toUpperCase()})`;
      list.append(item);
    }
    section.append(title, list);
    if (showChoice) {
      const label = document.createElement("label");
      const skip = document.createElement("input");
      skip.type = "checkbox";
      skip.checked = this.#skippedImportFiles.has(file);
      skip.addEventListener("change", () => {
        if (skip.checked) this.#skippedImportFiles.add(file);
        else this.#skippedImportFiles.delete(file);
        this.#render(false);
      });
      label.append(skip, text.importSkipMatchingFile);
      section.append(label);
    }
    return section;
  }

  /** @param {File} file @param {GPXPreview[]} members @param {number} index
   * @param {typeof messages.en} text */
  #attachmentMode(file, members, index, text) {
    const label = document.createElement("label");
    const mode = document.createElement("select");
    mode.dataset.importAttachmentMode = String(index);
    mode.append(new Option(text.importSkipMatchingFile, "skip"),
      new Option(text.importSeparate, "separate"), new Option(text.importAttach, "attach"));
    mode.value = this.#importAttachments.has(file) ? "attach"
      : this.#skippedImportFiles.has(file) ? "skip" : "separate";
    mode.addEventListener("change", () => {
      if (mode.value === "attach") {
        const targets = members.map(member => {
          const candidates = member.possible_matches?.filter(match => match.can_attach) ?? [];
          return candidates.length === 1 ? candidates[0].id : "";
        });
        this.#importAttachments.set(file, targets);
        this.#updateAttachmentSelection(file, targets);
      } else {
        this.#importAttachments.delete(file);
        if (mode.value === "skip") this.#skippedImportFiles.add(file);
        else this.#skippedImportFiles.delete(file);
      }
      this.#render(false);
      const replacement = this.#importList.querySelector(
        `[data-import-attachment-mode="${index}"]`
      );
      if (replacement instanceof HTMLSelectElement) replacement.focus();
    });
    label.append(text.importAction, mode);
    return label;
  }

  /** @param {File} file @param {string[]} targets */
  #updateAttachmentSelection(file, targets) {
    if (targets.every(Boolean) && new Set(targets).size === targets.length) {
      this.#skippedImportFiles.delete(file);
    } else {
      this.#skippedImportFiles.add(file);
    }
  }

  /** @param {File} file @param {GPXPreview} member @param {number} ordinal
   * @param {string[]} targets @param {typeof messages.en} text */
  #attachmentTarget(file, member, ordinal, targets, text) {
    const label = document.createElement("label");
    const select = document.createElement("select");
    select.append(new Option(text.importAttachTarget, ""));
    for (const match of member.possible_matches ?? []) {
      if (match.can_attach) select.append(new Option(
        `${match.name} (${match.format.toUpperCase()})`, match.id,
      ));
    }
    select.value = targets[ordinal];
    select.addEventListener("change", () => {
      targets[ordinal] = select.value;
      this.#updateAttachmentSelection(file, targets);
      this.#render(false);
    });
    label.append(text.importAttachTarget, select);
    return label;
  }

  /** @param {typeof messages.en} text @param {string} language */
  #renderImportResults(text, language) {
    const expanded = this.#importMore.getAttribute("aria-expanded") === "true";
    const remaining = this.#importResults.length - VISIBLE_IMPORT_FILES;
    const number = new Intl.NumberFormat(language);
    this.#importMore.hidden = remaining <= 0;
    const more = remaining === 1 ? text.showOneMoreImportFile : text.showMoreImportFiles;
    this.#importMore.textContent = expanded
      ? text.showFewerImportFiles.replace("{count}", number.format(VISIBLE_IMPORT_FILES))
      : more.replace("{count}", number.format(remaining));
    const visible = expanded ? this.#importResults : this.#importResults.slice(0, VISIBLE_IMPORT_FILES);
    // Keep preview rows attached while unrelated map or vault status changes.
    const key = JSON.stringify([
      language, Boolean(this.#uploadAbort), this.#importPrefix.value,
      this.#importYearTag.checked, this.#importCategory.value, this.#importCategories,
      typeof this.#roadEnabled === "boolean",
      visible.map(({name, outcome, preview, file}) => [
        name, outcome, preview, file && this.#importAttachments.has(file),
      ]),
    ]);
    if (key === this.#importRenderKey) return;
    this.#importRenderKey = key;
    this.#importList.replaceChildren(...visible.flatMap(({name, outcome, preview, file}, index) => {
      const members = this.#importMembers(preview);
      const firstMatch = members.findIndex(member => member.possible_matches?.length);
      const attachable = members.length > 0 &&
        members.every(member => member.possible_matches?.some(match => match.can_attach));
      return (members.length ? members : [undefined]).map((member, ordinal) => {
        const originalName = name;
        const activityName = member ? importDisplayName(name, this.#importPrefix.value) || member.name : null;
        const memberName = members.length > 1 ? `${activityName || name} (${ordinal + 1})` : activityName;
        const row = document.createElement("li");
        row.className = "import-file";
        // Styling hook: previews are ready, neutral outcomes are results, the rest are errors.
        row.dataset.importState = member ? "ready"
          : NEUTRAL_IMPORT_OUTCOMES.has(outcome) ? "result" : "error";
        const header = document.createElement("header");
        const title = document.createElement("div");
        const nameLabel = document.createElement("strong");
        nameLabel.textContent = memberName || name;
        title.append(nameLabel);
        if (memberName && memberName !== originalName) {
          const original = document.createElement("small");
          original.textContent = name;
          title.append(original);
        }
        const status = document.createElement(member ? "span" : "p");
        status.className = "import-file-status";
        status.textContent = text[outcome];
        header.append(title);
        row.append(header);
        if (!member) {
          row.append(status);
          return row;
        }

        const badges = document.createElement("div");
        badges.className = "import-file-badges";
        badges.append(status);
        if (this.#importYearTag.checked && member.gpx_year) {
          const year = document.createElement("span");
          year.className = "import-file-year";
          year.textContent = member.gpx_year;
          badges.append(year);
        }
        header.append(badges);

        const metrics = document.createElement("dl");
        metrics.className = "import-file-metrics";
        const distance = member.distance_m === null ? text.unknown : formatDistance(member.distance_m, language);
        const duration = member.elapsed_us === null ? text.unknown : formatDuration(member.elapsed_us);
        for (const [label, value] of [[text.distance, distance], [text.elapsedDuration, duration]]) {
          const metric = document.createElement("div");
          const term = document.createElement("dt");
          term.textContent = label;
          const description = document.createElement("dd");
          description.textContent = value;
          metric.append(term, description);
          metrics.append(metric);
        }
        const counts = document.createElement("p");
        counts.className = "import-file-counts";
        counts.textContent = [
          `${text.tracks}: ${number.format(member.tracks)}`,
          `${text.segments}: ${number.format(member.segments)}`,
          `${text.points}: ${number.format(member.points)}`,
        ].join(" · ");
        row.append(metrics, counts);
        if (preview && file && !this.#uploadAbort) {
          const formatName = "format" in preview ? preview.format.toUpperCase() : "GPX";
          const format = document.createElement("small");
          format.textContent = formatName;
          if ("sport" in member) {
            const tcx = /** @type {TCXActivityPreview} */ (member);
            const sportLabel = tcx.sport === "Running" ? text.importRunning
              : tcx.sport === "Biking" ? text.roadMatchBicycle : "";
            const labels = /** @type {Record<string, string>} */ ({
              distance: text.distance, elevation: text.elevationProfile, heartRate: text.importHeartRate,
              cadence: text.importCadence, power: text.importPower, speed: text.mapSpeed,
              temperature: text.tcxTemperature,
            });
            format.textContent = [formatName, sportLabel, `${text.importLaps} (${tcx.laps})`,
              tcx.has_route ? "" : text.importNoRoute,
              ...tcx.measurements.map(key => labels[key]).filter(Boolean)].filter(Boolean).join(" · ");
          }
          row.append(format);
          if (member.possible_matches?.length) {
            row.append(this.#importPossibleMatches(
              file, member.possible_matches, ordinal === firstMatch && !attachable, text,
            ));
          }
          if (attachable && ordinal === firstMatch) {
            row.append(this.#attachmentMode(file, members, index, text));
          }
          const targets = this.#importAttachments.get(file);
          row.append(targets ? this.#attachmentTarget(file, member, ordinal, targets, text)
            : this.#importRowOptions(file, member, ordinal, text));
        }
        return row;
      });
    }));
  }

  #render(rebuild = true) {
    const language = this.#language();
    const text = messages[language];
    this.#renderFiles(text, language);
    this.#message.lang = language;
    const unlocked = this.#state === "unlocked" && !this.#closingVault && this.#transportPermitted();
    const gateRestore = /** @type {HTMLButtonElement} */ (this.shadowRoot?.querySelector(".vault-restore"));
    const recoveryOptions = /** @type {HTMLDetailsElement} */ (this.shadowRoot?.querySelector(".vault-recovery-options"));
    const setupRestore = /** @type {HTMLElement} */ (this.shadowRoot?.querySelector(".vault-restore-setup"));
    const gateAbandon = /** @type {HTMLButtonElement} */ (this.shadowRoot?.querySelector(".vault-abandon"));
    const recoveryReset = /** @type {HTMLButtonElement} */ (this.shadowRoot?.querySelector(".vault-recovery-reset"));
    const gateArchives = /** @type {HTMLButtonElement} */ (this.shadowRoot?.querySelector(".vault-archives"));
    /** @type {HTMLElement} */ (recoveryOptions.querySelector("summary")).textContent = text.recoveryOptions;
    recoveryOptions.hidden = this.#state !== "locked" || !this.#transportPermitted();
    if (this.#state !== "locked") recoveryOptions.open = false;
    if (this.#state === "uninitialized") {
      if (gateRestore.parentElement !== setupRestore) setupRestore.append(gateRestore);
      if (gateArchives.parentElement !== setupRestore) setupRestore.append(gateArchives);
    } else if (gateRestore.parentElement !== recoveryOptions) {
      recoveryOptions.insertBefore(gateRestore, recoveryReset);
    }
    if (this.#state !== "uninitialized" && gateArchives.parentElement !== recoveryOptions) {
      recoveryOptions.append(gateArchives);
    }
    gateRestore.textContent = text.backupRestore;
    gateRestore.hidden = !["locked", "uninitialized"].includes(this.#state) || !this.#transportPermitted();
    gateRestore.disabled = this.#pending;
    recoveryReset.textContent = text.recoveryResetTitle;
    recoveryReset.hidden = this.#state !== "locked" || !this.#recoveryConfigured || !this.#transportPermitted();
    recoveryReset.disabled = this.#pending;
    const resetDialog = this.shadowRoot?.querySelector(".recovery-reset-dialog");
    if (this.#state !== "locked" && resetDialog instanceof HTMLDialogElement && resetDialog.open) {
      resetDialog.querySelector("form")?.reset();
      resetDialog.close();
    }
    const recoverySetup = /** @type {HTMLButtonElement} */ (this.shadowRoot?.querySelector(".recovery-setup"));
    recoverySetup.textContent = text.recoverySetupTitle;
    recoverySetup.hidden = !unlocked || this.#recoveryConfigured;
    recoverySetup.disabled = this.#pending || this.#recoveryBusy;
    if (!unlocked && (this.#recoverySetupId || this.#recoveryBusy)) void this.#clearRecoverySetup();
    gateAbandon.textContent = text.abandonTitle;
    gateAbandon.hidden = this.#state !== "locked" || !this.#transportPermitted();
    gateAbandon.disabled = this.#pending;
    for (const button of this.shadowRoot?.querySelectorAll(".vault-archives, .settings-archives") ?? []) {
      if (!(button instanceof HTMLButtonElement)) continue;
      button.textContent = text.archiveManage;
      button.hidden = !this.#archives.length || !this.#transportPermitted() ||
        (button.classList.contains("vault-archives") ? !["locked", "uninitialized"].includes(this.#state) : !unlocked);
      button.disabled = this.#pending || this.#archiveDeleting;
    }
    for (const status of this.shadowRoot?.querySelectorAll(".archive-error") ?? []) {
      if (!(status instanceof HTMLElement)) continue;
      status.textContent = this.#archiveError ? text.archive_failed : "";
      status.hidden = !this.#archiveError;
    }
    const backupExport = /** @type {HTMLButtonElement} */ (this.#settingsArea.querySelector(".backup-export"));
    const backupRestore = /** @type {HTMLButtonElement} */ (this.#settingsArea.querySelector(".backup-restore"));
    backupExport.textContent = text.backupExport;
    backupRestore.textContent = text.backupRestore;
    const backupDescription = this.#settingsArea.querySelector(".backup-description");
    if (backupDescription) backupDescription.textContent = text.backupDescription;
    const showVaultCard = this.#state === "locked" || this.#state === "uninitialized";
    const vaultCard = this.#vaultHeading.parentElement;
    if (showVaultCard) vaultCard?.setAttribute("aria-labelledby", this.#vaultHeading.id);
    else vaultCard?.removeAttribute("aria-labelledby");
    const locked = this.#state === "locked";
    vaultCard?.toggleAttribute("data-locked", locked);
    const vaultHelp = vaultCard?.querySelector(".vault-help");
    if (vaultHelp) vaultHelp.textContent = text.unlockHelp;
    vaultCard?.querySelector(".vault-icon")?.toggleAttribute("hidden", !showVaultCard);
    this.#vaultHeading.hidden = !showVaultCard;
    this.#vaultHeading.lang = language;
    this.#vaultHeading.textContent = this.#state === "locked" ? text.lockedHeading : text.create;
    this.#message.classList.toggle("quiet", unlocked || locked);
    if (!unlocked) this.#clearImports();
    const previewing = this.#batchMode === "preview";
    const importStatus = this.#uploadAbort
      ? (this.#importMatching ? text.roadMatchActive : previewing ? text.previewingGPX : text.importingGPX)
      : this.#importResults.length
        ? (previewing ? text.previewComplete
          : [text.importComplete, this.#importMatchFailed ? text.roadMatchFailed : ""].filter(Boolean).join(" "))
        : "";
    this.#message.textContent = (this.#drawerSide && this.#area === "import" && importStatus) ||
      (this.#state === "locked" && this.#recoveryNotice ? text[this.#recoveryNotice] : text[this.#state]);
    const archiveCount = this.#importArchiveCount === undefined ? ""
      : text.importArchiveCount.replace("{count}", new Intl.NumberFormat(language).format(this.#importArchiveCount));
    const rejectedCount = archiveCount && previewing && !this.#uploadAbort
      ? this.#importResults.filter(row => row.outcome !== "previewReady" &&
        row.outcome !== "import_batch_too_large" && !NEUTRAL_IMPORT_OUTCOMES.has(row.outcome)).length
      : 0;
    const rejected = rejectedCount
      ? text.importRejectedCount.replace("{count}", new Intl.NumberFormat(language).format(rejectedCount)) : "";
    this.#importMessage.textContent = [archiveCount, rejected, importStatus].filter(Boolean).join(" ");
    this.#importMessage.hidden = !importStatus && !archiveCount;
    const importHeadings = [
      ["#import-selection-heading", text.importChooseFiles],
      ["#import-options-heading", text.importOptionsHeading],
      ["#import-review-heading", text.importReviewHeading],
    ];
    for (const [selector, label] of importHeadings) {
      const heading = this.shadowRoot?.querySelector(selector);
      if (heading) heading.textContent = label;
    }
    this.shadowRoot?.querySelector("#import-review-heading")?.toggleAttribute("hidden", !importStatus);
    this.#importList.lang = language;
    this.#importList.hidden = this.#importResults.length === 0;
    this.#importList.setAttribute("aria-label", previewing ? text.previewResults : text.importResults);
    this.#renderImportResults(text, language);
    this.#confirmImport.textContent = text.confirmImport;
    this.#importOptions.hidden = !previewing || this.#previewFiles.length === 0 ||
      Boolean(this.#uploadAbort) || !this.#transportPermitted();
    // The sticky footer holds the import action, so it follows the options' visibility.
    this.#importFooter.hidden = this.#importOptions.hidden;
    const readyCount = this.#previewFiles.length - this.#skippedImportFiles.size;
    const readyText = (readyCount === 1 ? text.importReadyOne : text.importReadyMany)
      .replace("{count}", new Intl.NumberFormat(language).format(readyCount));
    // Writing unchanged text would make screen readers repeat the status.
    if (this.#importReadyCount.textContent !== readyText) this.#importReadyCount.textContent = readyText;
    this.#importPrefix.placeholder = text.importPrefixPlaceholder;
    if (this.#importOptions.hidden || this.#area !== "import" || !this.#drawerSide) {
      this.#prefixHelp.hidden = true;
    }
    this.#renderImportOptions(text);
    const label = this.#importOptions.querySelector('label[for="gpx-prefix"]');
    if (label) label.textContent = text.importPrefix;
    const yearLabel = this.#importOptions.querySelector(".gpx-year-option span");
    if (yearLabel) yearLabel.textContent = text.tagByYear;
    this.#importOptions.querySelector(".gpx-prefix-help")?.setAttribute("aria-label", text.importPrefixHelpLabel);
    this.#prefixHelp.textContent = text.importPrefixHelp;
    this.#importYearTag.disabled = this.#pending;
    this.#importPrefix.disabled = this.#pending;
    const error = this.#error;
    this.#errorMessage.lang = language;
    this.#errorMessage.hidden = !error;
    this.#errorMessage.toggleAttribute("data-passphrase-uncertain", error === "passphrase_change_uncertain");
    this.#errorMessage.textContent = Object.hasOwn(text, error)
      ? text[/** @type {keyof typeof text} */ (error)]
      : text.unavailable;
    this.#form.lang = language;
    this.#controls.disabled = this.#pending;
    this.#settingsControls.disabled = this.#pending;
    /** @type {HTMLFieldSetElement} */ (this.#changePassphraseForm.querySelector("fieldset")).disabled = this.#pending;
    /** @type {HTMLButtonElement} */ (this.#changePassphraseForm.querySelector('button[type="submit"]')).disabled = this.#pending;
    this.#importControls.disabled = this.#pending;
    const picker = this.#importControls.querySelector('input[type="file"]');
    if (picker instanceof HTMLInputElement) picker.disabled = Boolean(this.#uploadAbort);
    const browse = this.#importControls.querySelector('button[value="browse"]');
    if (browse instanceof HTMLButtonElement) browse.disabled = Boolean(this.#uploadAbort);
    this.#policy.disabled = this.#pending;
    const showingSettings = unlocked && this.#drawerSide && this.#area === "settings";
    const versionsSection = this.#settingsArea.querySelector(".software-versions");
    if (versionsSection instanceof HTMLDetailsElement) {
      const showVersions = Boolean(showingSettings && this.#hass?.user?.is_admin && this.#transportPermitted());
      versionsSection.hidden = !showVersions;
      if (!showVersions) {
        versionsSection.open = false;
        this.#clearSoftwareVersions();
      }
    }
    if (!unlocked) {
      this.#changePassphraseForm.reset();
      /** @type {HTMLFieldSetElement} */ (this.#changePassphraseForm.querySelector("fieldset")).replaceChildren();
      /** @type {HTMLElement} */ (this.#changePassphraseForm.querySelector('[role="status"]')).hidden = true;
      for (const section of this.#settingsArea.querySelectorAll("details.settings-section")) {
        if (section instanceof HTMLDetailsElement) section.open = section.hasAttribute("data-default-open");
      }
      for (const form of [this.#heatmapForm, this.#topSpeedLimitForm]) {
        if (!form.onsubmit) continue;
        form.onsubmit = null;
        const fields = form.querySelector("fieldset");
        if (fields) {
          fields.oninput = null;
          fields.onchange = null;
          fields.replaceChildren();
        }
      }
    }
    if (!rebuild) return;
    this.#controls.replaceChildren();
    this.#settingsControls.replaceChildren();
    this.#importControls.replaceChildren();
    this.#policy.lang = language;
    const available = this.#state !== "loading" && this.#state !== "unavailable";
    const permitted = this.#transportPermitted();
    const policyHost = unlocked
      ? this.#settingsArea.querySelector(".settings-policy")
      : this.#lockPanel.querySelector(".gate-policy");
    policyHost?.append(this.#policy);
    this.#renderTransport(text, available, unlocked);
    this.#lockPanel.hidden = unlocked;
    this.#form.hidden = unlocked || !available || !permitted;
    if (!available || !permitted) {
      if (available && this.#policy.hidden) {
        this.#errorMessage.hidden = false;
        this.#errorMessage.textContent = text.secure_transport;
      }
      return;
    }
    if (unlocked) {
      if (this.#changePassphraseForm.lang !== language) {
        this.#changePassphraseForm.reset();
        /** @type {HTMLFieldSetElement} */ (this.#changePassphraseForm.querySelector("fieldset")).replaceChildren();
        this.#changePassphraseForm.lang = language;
      }
      this.#renderVaultSettings(text);
      if (showingSettings) {
        if (this.#settingsLanguage !== language) {
          this.#heatmapForm.onsubmit = null;
          this.#topSpeedLimitForm.onsubmit = null;
          this.#settingsLanguage = language;
        }
        const packageButton = /** @type {HTMLButtonElement} */ (this.#settingsArea.querySelector(".map-packages-open"));
        packageButton.hidden = !this.#hass?.user?.is_admin;
        for (const heading of this.#settingsArea.querySelectorAll("[data-settings-title]")) {
          const label = /** @type {keyof typeof text} */ (heading.getAttribute("data-settings-title"));
          heading.textContent = text[label];
        }
        if (!this.#heatmapForm.onsubmit) this.#renderHeatmapSettings(text);
        if (!this.#topSpeedLimitForm.onsubmit) this.#renderTopSpeedLimitSettings(text);
      }
      this.#renderImportForm(text);
      return;
    }
    const setup = this.#state === "uninitialized";
    this.#controls.append(this.#passphrase("passphrase", text.passphrase, setup,
      setup ? undefined : text.unlockPlaceholder));
    if (setup) {
      const consent = document.createElement("label");
      consent.className = "consent";
      const ownership = document.createElement("input");
      ownership.type = "checkbox";
      ownership.name = "ownership";
      ownership.required = true;
      consent.append(ownership, text.ownership);
      const hint = document.createElement("small");
      hint.id = "passphrase-help";
      hint.textContent = text.passphraseHelp;
      this.#controls.querySelector('input[name="passphrase"]')?.setAttribute(
        "aria-describedby", hint.id
      );
      this.#controls.append(hint, this.#passphrase("confirmation", text.confirmation, true), consent);
    }
    const submit = setup ? this.#button("initialize", text.create) : this.#button("unlock", text.unlock);
    if (!setup) {
      submit.className = "vault-unlock";
      submit.insertAdjacentHTML("beforeend", '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h15m-6-6 6 6-6 6"/></svg>');
    }
    this.#controls.append(submit);
  }

  /** @param {typeof messages.en} text */
  #renderVaultSettings(text) {
    const passphraseFields = /** @type {HTMLFieldSetElement} */ (this.#changePassphraseForm.querySelector("fieldset"));
    if (!passphraseFields.childElementCount) {
      const title = document.createElement("h3");
      title.textContent = text.changePassphrase;
      const hint = document.createElement("small");
      hint.textContent = text.changePassphraseHelp;
      passphraseFields.append(
        title,
        this.#passphrase("current", text.currentPassphrase, false),
        this.#passphrase("new", text.newPassphrase, true),
        this.#passphrase("confirm", text.confirmNewPassphrase, true),
        hint,
      );
    }
    /** @type {HTMLButtonElement} */ (this.#changePassphraseForm.querySelector('button[type="submit"]')).textContent = text.changePassphrase;
    const select = document.createElement("select");
    select.name = "idle";
    for (const [minutes, name] of [
      [5, text.five], [15, text.fifteen], [30, text.thirty],
      [1440, text.day], [10080, text.week], [43200, text.month], [0, text.never],
    ]) {
      const selected = minutes === this.#idleMinutes;
      select.add(new Option(String(name), String(minutes), selected, selected));
    }
    const hint = document.createElement("small");
    hint.id = "idle-policy-help";
    hint.textContent = text.idleHelp;
    select.setAttribute("aria-describedby", hint.id);
    addField(this.#settingsControls, text.idle, select);
    this.#settingsControls.append(hint);
    select.addEventListener("change", () => {
      const minutes = Number(select.value);
      if (this.#pending) this.#queuedIdleMinutes = minutes;
      else void this.#load({action: "set_idle", minutes});
    });
    const languageLabel = document.createElement("span");
    languageLabel.id = "language-label";
    languageLabel.textContent = text.language;
    const picker = document.createElement("div");
    picker.className = "language-picker";
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "language-trigger";
    trigger.setAttribute("role", "combobox");
    trigger.setAttribute("aria-labelledby", languageLabel.id);
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute("aria-controls", "language-options");
    const selected = document.createElement("span");
    selected.className = "language-label";
    if (this.#languagePreference !== "auto") {
      selected.innerHTML = languageFlag(this.#languagePreference);
      selected.append(document.createTextNode(LANGUAGE_CHOICES[this.#languagePreference]));
    } else {
      selected.textContent = text.languageAutomatic;
    }
    const arrow = document.createElement("span");
    arrow.setAttribute("aria-hidden", "true");
    arrow.textContent = "▾";
    trigger.append(selected, arrow);
    const options = document.createElement("div");
    options.className = "language-options";
    options.id = "language-options";
    options.setAttribute("role", "listbox");
    options.setAttribute("aria-labelledby", languageLabel.id);
    options.hidden = true;
    const choices = [
      {value: "auto", label: text.languageAutomatic},
      ...languageCodes.map((code) => ({value: code, label: LANGUAGE_CHOICES[code]})),
    ];
    for (const choice of choices) {
      const option = document.createElement("button");
      option.type = "button";
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", String(choice.value === this.#languagePreference));
      option.tabIndex = -1;
      if (isLanguageCode(choice.value)) option.innerHTML = languageFlag(choice.value);
      option.append(document.createTextNode(choice.label));
      option.addEventListener("click", () => {
        options.hidden = true;
        trigger.setAttribute("aria-expanded", "false");
        trigger.focus();
        if (choice.value !== this.#languagePreference) {
          this.#saveSetting({action: "set_language", language: choice.value}, () => {
            const error = this.#settingsControls.querySelector("[data-language-error]");
            if (error instanceof HTMLElement && this.#error && !this.#queuedSettings.has("set_language")) {
              error.textContent = messages[this.#language()].languageSaveFailed;
              error.hidden = false;
            }
          });
        }
      });
      options.append(option);
    }
    const openOptions = () => {
      const bounds = picker.getBoundingClientRect();
      const workspace = this.#workspace.getBoundingClientRect();
      const below = Math.min(window.innerHeight, workspace.bottom) - bounds.bottom;
      const above = bounds.top - Math.max(0, workspace.top);
      const openAbove = below < 200 && above > below;
      options.toggleAttribute("data-above", openAbove);
      options.style.maxHeight = `${Math.max(44, Math.min(320, (openAbove ? above : below) - 8))}px`;
      options.hidden = false;
      trigger.setAttribute("aria-expanded", "true");
    };
    trigger.addEventListener("click", () => {
      if (options.hidden) {
        openOptions();
        const selectedOption = options.querySelector('[aria-selected="true"]');
        if (selectedOption instanceof HTMLButtonElement) selectedOption.focus();
      } else {
        options.hidden = true;
        trigger.setAttribute("aria-expanded", "false");
      }
    });
    picker.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !options.hidden) {
        options.hidden = true;
        trigger.setAttribute("aria-expanded", "false");
        trigger.focus();
        event.preventDefault();
        event.stopPropagation();
      } else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
        const buttons = [...options.querySelectorAll("button")];
        const current = buttons.findIndex((button) => button === this.shadowRoot?.activeElement);
        const index = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1
          : event.key === "ArrowDown" ? Math.min(current + 1, buttons.length - 1)
            : current < 0 ? buttons.length - 1 : Math.max(current - 1, 0);
        if (options.hidden) openOptions();
        buttons[index]?.focus();
        event.preventDefault();
      }
    });
    picker.addEventListener("focusout", (event) => {
      if (!(event.relatedTarget instanceof Node) || !picker.contains(event.relatedTarget)) {
        options.hidden = true;
        trigger.setAttribute("aria-expanded", "false");
      }
    });
    picker.append(trigger, options);
    this.#settingsControls.append(languageLabel, picker);
    const languageError = document.createElement("p");
    languageError.dataset.languageError = "";
    languageError.setAttribute("role", "alert");
    languageError.hidden = true;
    this.#settingsControls.append(languageError);
    if (this.#osmAllowed) {
      this.#settingsControls.append(this.#button("revoke_osm", text.basemapRevoke));
    }
  }

  /** @param {typeof messages.en} text */
  #renderImportForm(text) {
    const fileInput = document.createElement("input");
    fileInput.type = "file";
    fileInput.name = "gpx";
    fileInput.accept = ".gpx,.tcx,.fit,.zip";
    fileInput.multiple = true;
    fileInput.disabled = Boolean(this.#uploadAbort);
    fileInput.setAttribute("aria-describedby", "gpx-help");
    fileInput.setAttribute("aria-label", text.gpxFile);
    fileInput.tabIndex = -1;
    const dropZone = document.createElement("div");
    dropZone.className = "gpx-drop";
    const icon = document.createElement("span");
    icon.className = "workspace-icon";
    icon.innerHTML = uploadIcon;
    const prompt = document.createElement("strong");
    prompt.textContent = text.gpxDrop;
    const browse = this.#button("browse", text.gpxBrowse);
    browse.type = "button";
    browse.disabled = fileInput.disabled;
    browse.setAttribute("aria-describedby", "gpx-help");
    browse.addEventListener("click", () => fileInput.click());
    dropZone.append(icon, prompt, fileInput, browse);
    this.#importControls.append(dropZone);
    const fileHelp = document.createElement("small");
    fileHelp.id = "gpx-help";
    fileHelp.textContent = text.gpxHelp;
    const selectionError = document.createElement("p");
    selectionError.id = "gpx-selection-error";
    selectionError.className = "gpx-selection-error";
    selectionError.setAttribute("role", "alert");
    selectionError.textContent = text.import_batch_too_large;
    selectionError.hidden = true;
    this.#importControls.append(fileHelp, selectionError);
    /** @param {File[]} files */
    const selectFiles = (files) => {
      if (this.#pending || this.#uploadAbort || !files.length) return;
      this.#clearImports();
      this.#error = "";
      const tooMany = files.length > MAX_BATCH_FILES;
      selectionError.hidden = !tooMany;
      fileInput.setAttribute("aria-invalid", String(tooMany));
      fileInput.setAttribute("aria-describedby", tooMany
        ? "gpx-help gpx-selection-error" : "gpx-help");
      if (files.length && !tooMany) {
        void this.#processGPX(files, "preview");
      } else {
        this.#render(false);
      }
    };
    fileInput.addEventListener("change", () => {
      selectFiles(Array.from(fileInput.files ?? []));
      fileInput.value = "";
    });
    dropZone.addEventListener("dragover", (event) => {
      const transfer = event.dataTransfer;
      if (!transfer?.types.includes("Files")) return;
      event.preventDefault();
      transfer.dropEffect = this.#pending || this.#uploadAbort ? "none" : "copy";
      dropZone.toggleAttribute("data-dragging", transfer.dropEffect === "copy");
    });
    dropZone.addEventListener("dragleave", (event) => {
      if (!(event.relatedTarget instanceof Node) || !dropZone.contains(event.relatedTarget)) {
        dropZone.removeAttribute("data-dragging");
      }
    });
    dropZone.addEventListener("drop", (event) => {
      event.preventDefault();
      dropZone.removeAttribute("data-dragging");
      selectFiles(Array.from(event.dataTransfer?.files ?? []));
    });
  }

  /** @param {typeof messages.en} text @param {boolean} available @param {boolean} unlocked */
  #renderTransport(text, available, unlocked) {
    this.#policy.replaceChildren();
    const local = this.#transport === "local_http";
    const secure = this.#transport === "secure";
    this.#policy.hidden = !available || !(local || (secure && (unlocked || this.#localHttpEnabled)));
    if (this.#policy.hidden) return;

    if (!this.#localHttpEnabled) {
      const warning = document.createElement("p");
      warning.textContent = text.localHttpWarning;
      this.#policy.append(warning);
    }

    if (this.#state === "uninitialized") {
      const consent = this.#localHttpConsent(text);
      const checkbox = /** @type {HTMLInputElement} */ (consent.querySelector("input"));
      checkbox.checked = this.#setupLocalHttp;
      checkbox.addEventListener("change", () => {
        this.#setupLocalHttp = checkbox.checked;
        this.#render();
        void this.#refreshArchives();
        this.#policy.querySelector("input")?.focus();
      });
      this.#policy.append(consent);
      return;
    }

    const toggle = this.#settingsSwitch("set_local_http", text.localHttpAccess, this.#localHttpEnabled);
    if (!this.#localHttpEnabled) {
      const consent = this.#localHttpConsent(text);
      const checkbox = /** @type {HTMLInputElement} */ (consent.querySelector("input"));
      toggle.disabled = true;
      checkbox.addEventListener("change", () => { toggle.disabled = !checkbox.checked; });
      this.#policy.append(consent);
    }
    toggle.addEventListener("click", () => {
      void this.#load({ action: "set_local_http", allow_local_http: !this.#localHttpEnabled });
    });
    this.#policy.append(toggle);
  }

  /** @param {typeof messages.en} text */
  #localHttpConsent(text) {
    const consent = document.createElement("label");
    consent.className = "consent";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    consent.append(checkbox, text.allowLocalHttp);
    return consent;
  }

  /** @param {string} name @param {string} text @param {boolean} setup @param {string} [placeholder] */
  #passphrase(name, text, setup, placeholder) {
    const label = document.createElement("label");
    label.textContent = text;
    const input = document.createElement("input");
    input.type = "password";
    input.name = name;
    input.autocomplete = setup ? "new-password" : "current-password";
    input.required = true;
    input.minLength = 8;
    input.maxLength = 256;
    if (placeholder) input.placeholder = placeholder;
    label.append(input);
    return label;
  }

  /** @param {string} action @param {string} label @param {boolean} checked */
  #settingsSwitch(action, label, checked) {
    const toggle = this.#button(action, label);
    toggle.type = "button";
    toggle.className = "settings-switch";
    toggle.setAttribute("role", "switch");
    toggle.setAttribute("aria-checked", String(checked));
    const track = document.createElement("span");
    track.className = "settings-switch-track";
    track.setAttribute("aria-hidden", "true");
    toggle.append(track);
    return toggle;
  }

  /** @param {string} action @param {string} text */
  #button(action, text) {
    const button = document.createElement("button");
    button.type = "submit";
    button.value = action;
    button.textContent = text;
    return button;
  }
}

if (!customElements.get("trackatlas-panel")) {
  customElements.define("trackatlas-panel", TrackAtlasPanel);
}
