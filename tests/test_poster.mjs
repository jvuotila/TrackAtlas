import assert from "node:assert/strict";
import test from "node:test";
import {
  combinedStatistics, distanceBetween, fitRoute, formatMapDuration, formatPosterPeriod, lightenFrameColor,
  orderAndCheckActivities,
  pauseStops, posterDimensions, routeDirectionArrows,
} from "../custom_components/trackatlas/frontend/poster.js";

function activity(name, start, end, timestamp, speed = 10, seconds = 100, equipment = []) {
  return {
    id: name, name, date: null, equipment,
    data: {
      start_us: timestamp, start, end, paths: [[start, end]], distance_m: 1000, elapsed_us: 60000000,
      moving_average_kmh: speed, moving_time_s: seconds, top_speed_kmh: speed + 5, speed_legs: [],
      elevation: {gain_m: 50, loss_m: 0, distance_m: 1000, profile: []},
    },
  };
}

test("sorts timed tracks before checking a 500 metre chain", () => {
  const first = activity("first", [0, 0], [0, 0.01], 1);
  const second = activity("second", [0, 0.014], [0, 0.02], 2);
  assert.equal(orderAndCheckActivities([first]).failure, null);
  assert.deepEqual(orderAndCheckActivities([second, first]).ordered, [first, second]);
  assert.equal(orderAndCheckActivities([first, second]).failure, null);
  second.data.start = [0, 0.02];
  assert.ok(orderAndCheckActivities([first, second]).failure.distance > 500);
  const longitude500m = 500 / 6378137 * 180 / Math.PI;
  assert.ok(Math.abs(distanceBetween([0, 0], [0, longitude500m]) - 500) < 1e-5);
  assert.equal(orderAndCheckActivities([
    activity("a", [0, 0], [0, 0], 1),
    activity("b", [0, longitude500m - 1e-9], [0, 0.1], 2),
  ]).failure, null);
  assert.ok(orderAndCheckActivities([
    activity("a", [0, 0], [0, 0], 1),
    activity("b", [0, longitude500m + 1e-9], [0, 0.1], 2),
  ]).failure);
});

test("combines averages by moving time and deduplicates equipment", () => {
  const first = activity("a", [0, 0], [0, 1], 1, 10, 100, ["Bike", "Bag"]);
  const second = activity("b", [0, 1], [0, 2], 2, 20, 300, ["Bike"]);
  assert.deepEqual(combinedStatistics([first, second]), {
    distance_m: 2000, elapsed_us: 120000000, gain_m: 100,
    speed_kmh: 17.5, top_speed_kmh: 25, equipment: ["Bike", "Bag"],
  });
  second.data.elevation = null;
  second.data.moving_average_kmh = null;
  assert.equal(combinedStatistics([first, second]).gain_m, null);
  assert.equal(combinedStatistics([first, second]).speed_kmh, null);
  second.data.top_speed_kmh = null;
  assert.equal(combinedStatistics([first, second]).top_speed_kmh, null);
});

test("sums elapsed durations, preserves unknowns, and formats complete minutes", () => {
  const first = activity("a", [0, 0], [0, 1], 1);
  const second = activity("b", [0, 1], [0, 2], 2);
  first.data.elapsed_us = (21 * 60 + 45) * 60_000_000;
  second.data.elapsed_us = (12 * 60 + 40) * 60_000_000 + 59_000_000;
  const total = combinedStatistics([first, second]).elapsed_us;
  assert.equal(formatMapDuration(total, "fi"), "1 pv 10 t 25 min");
  assert.equal(formatMapDuration(0, "fi"), "0 min");
  assert.equal(formatMapDuration(60 * 60_000_000, "fi"), "1 t");
  second.data.elapsed_us = null;
  assert.equal(combinedStatistics([first, second]).elapsed_us, null);
});

test("filters pause markers by the selected duration", () => {
  const minimumPause = 6 * 60 * 60 * 1_000_000;
  const quarterHour = 15 * 60 * 1_000_000;
  const first = activity("first", [0, 0], [0, 0.01], 1);
  first.data.end_us = 10_000_000;
  first.data.pause_candidates = [
    [quarterHour - 1, 0, 0.002, 0, 0.003],
    [quarterHour, 0, 0.004, 0, 0.005],
    [minimumPause, 0, 0.006, 0, 0.007],
  ];
  const second = activity("second", [0, 0.01], [0, 0.02], 2);
  second.data.start_us = first.data.end_us + minimumPause - 1;
  second.data.end_us = second.data.start_us + 1_000_000;

  assert.deepEqual(pauseStops([first, second]), [[0, 0.006]]);
  assert.deepEqual(pauseStops([first, second], 0.25), [
    [0, 0.004], [0, 0.006], [0, 0.01],
  ]);
  second.data.start_us = first.data.end_us + minimumPause;
  assert.deepEqual(pauseStops([first, second]), [[0, 0.006], [0, 0.01]]);
  assert.deepEqual(pauseStops([first], 0.25), [[0, 0.004], [0, 0.006]]);
});

test("places arrows per connected route or pause-delimited section, not per source path", () => {
  const first = activity("first", [0, 0], [0, 0.01], 1);
  first.data.paths = [[
    [0, 0], [0, 0.002], [0, 0.004], [0, 0.006], [0, 0.008], [0, 0.01],
  ]];
  first.data.pause_candidates = [
    [6 * 60 * 60 * 1_000_000, 0, 0.002, 0, 0.004],
    [9 * 60 * 60 * 1_000_000, 0, 0.006, 0, 0.008],
  ];

  const routeArrows = routeDirectionArrows([first], 6, false);
  const repositionedArrow = routeDirectionArrows(
    [first], 6, false, new Map([[routeArrows[0].sectionKey, 0.5]]),
  )[0];
  const pauseArrows = routeDirectionArrows([first], 6, true);
  assert.equal(routeArrows.length, 1);
  assert.deepEqual(repositionedArrow.first, [0, 0.004]);
  assert.ok(Math.abs(repositionedArrow.progress - 0.5) < 0.01);
  assert.equal(pauseArrows.length, 3);
  assert.deepEqual(pauseArrows.map((arrow) => arrow.first), [
    [0, 0], [0, 0.004], [0, 0.008],
  ]);
  assert.ok(pauseArrows.every((arrow) => arrow.progress >= 0 && arrow.progress <= 1));
  const positions = new Map([
    [pauseArrows[0].sectionKey, 0.05],
    [pauseArrows[1].sectionKey, 0.5],
    [pauseArrows[2].sectionKey, 0.95],
  ]);
  const adjusted = routeDirectionArrows([first], 6, true, positions);
  assert.deepEqual(adjusted.map((arrow) => arrow.first), pauseArrows.map((arrow) => arrow.first));
  assert.ok(adjusted.every((arrow, index) =>
    Math.abs(arrow.progress - [0.05, 0.5, 0.95][index]) < 0.001));
  const changedSections = routeDirectionArrows([first], 8, true, positions);
  assert.equal(changedSections.length, 2);
  assert.equal(changedSections[1].sectionKey, pauseArrows[2].sectionKey);
  assert.ok(Math.abs(changedSections[1].progress - 0.95) < 0.001);
  assert.ok(!positions.has(changedSections[0].sectionKey));

  const fragmented = activity("fragmented", [0, 0], [0, 0.01], 1);
  fragmented.data.paths = [
    [[0, 0], [0, 0.002]],
    [[0, 0.003], [0, 0.005]],
    [[0, 0.006], [0, 0.01]],
  ];
  fragmented.data.pause_candidates = [
    [6 * 60 * 60 * 1_000_000, 0, 0.002, 0, 0.003],
    [9 * 60 * 60 * 1_000_000, 0, 0.005, 0, 0.006],
  ];
  assert.equal(routeDirectionArrows([fragmented], 6, false).length, 1);
  assert.deepEqual(
    routeDirectionArrows([fragmented], 6, true).map((arrow) => arrow.first),
    [[0, 0], [0, 0.003], [0, 0.006]],
  );
  assert.equal(routeDirectionArrows([
    activity("track one", [0, 0], [0, 0.01], 1),
    activity("track two", [0, 0.01], [0, 0.02], 2),
    activity("track three", [0, 0.02], [0, 0.03], 3),
  ], 6, false).length, 1);
});

test("splits arrows at qualifying timestamp gaps between activity files", () => {
  const first = activity("first", [0, 0], [0, 0.01], 0);
  const second = activity("second", [0, 0.01], [0, 0.02], 0);
  first.data.end_us = 1_000_000;
  second.data.start_us = first.data.end_us + 6 * 60 * 60 * 1_000_000;

  assert.equal(routeDirectionArrows([first, second], 6, true).length, 2);
  assert.equal(routeDirectionArrows([first, second], 6, false).length, 1);

  first.data.end_us = undefined;
  second.data.start_us = undefined;
  assert.equal(routeDirectionArrows([first, second], 6, true).length, 1);
});

test("formats Finnish dates across months and years", () => {
  assert.equal(formatPosterPeriod(["2026-05-01"], "fi"), "1.5.2026");
  assert.equal(formatPosterPeriod(["2026-06-29", "2026-06-22"], "fi"), "22.-29.6.2026");
  assert.equal(formatPosterPeriod(["2026-06-29", "2026-07-02"], "fi"), "29.6.-2.7.2026");
  assert.equal(formatPosterPeriod(["2026-12-29", "2027-01-02"], "fi"), "29.12.2026–2.1.2027");
});

test("lightens frame edges toward white by the selected percentage", () => {
  assert.equal(lightenFrameColor("#0000ff"), "#1a1aff");
  assert.equal(lightenFrameColor("#12ab34"), "#2ab348");
  assert.equal(lightenFrameColor("#12ab34", 25), "#4dc067");
  assert.equal(lightenFrameColor("#12ab34", 50), "#89d59a");
  assert.equal(lightenFrameColor("#ffffff"), "#ffffff");
});

test("dimensions respect the long side, ratio and orientation", () => {
  for (const size of [1000, 2000, 4000, 8000]) {
    for (const ratio of [1, 4 / 3, 3 / 2, 16 / 9, 2]) {
      assert.deepEqual(posterDimensions(size, ratio, "landscape"), [size, Math.round(size / ratio)]);
      assert.deepEqual(posterDimensions(size, ratio, "portrait"), [Math.round(size / ratio), size]);
    }
  }
});

test("route fitting uses ten percent padding on its limiting axis and handles the date line", () => {
  const fit = fitRoute([[[0, 179], [0, -179]]], 1000, 800);
  assert.ok(fit);
  const [first, second] = fit.paths[0];
  assert.ok(Math.abs((second[0] - first[0]) * fit.scale - 800) < 1e-6);
  assert.ok(Math.abs(fit.centerX - 1) < 1e-6);
  const seam = fitRoute([[[0, -180], [1, 180]]], 1000, 800);
  assert.ok(seam);
  assert.equal(seam.paths[0][0][0], seam.paths[0][1][0]);
  assert.equal(fitRoute([], 1000, 800), null);
});

test("route fitting keeps nearby longitudes together despite rounding at the wrap boundary", () => {
  for (const longitude of [0.1, 25.12, -30.12345]) {
    const fit = fitRoute([
      [[60, longitude], [60.05, longitude + 0.1]],
      [[60.02, longitude], [60.03, longitude + 0.05]],
    ], 1000, 800);
    assert.ok(fit);
    const [first, second] = fit.paths[0];
    assert.ok(Math.abs((second[0] - first[0]) * 360 - 0.1) < 1e-10);
    assert.equal(first[0], fit.paths[1][0][0]);
    assert.ok(Math.abs((second[0] - first[0]) * fit.scale) > 400);
  }
});
