import assert from "node:assert/strict";
import test from "node:test";
import {
  combinedStatistics, distanceBetween, fitRoute, formatPosterPeriod, orderAndCheckActivities,
  overnightStops, posterDimensions,
} from "../custom_components/trackatlas/frontend/poster.js";

function activity(name, start, end, timestamp, speed = 10, seconds = 100, equipment = []) {
  return {
    id: name, name, date: null, equipment,
    data: {
      start_us: timestamp, start, end, paths: [[start, end]], distance_m: 1000,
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
    distance_m: 2000, gain_m: 100, speed_kmh: 17.5, top_speed_kmh: 25, equipment: ["Bike", "Bag"],
  });
  second.data.elevation = null;
  second.data.moving_average_kmh = null;
  assert.equal(combinedStatistics([first, second]).gain_m, null);
  assert.equal(combinedStatistics([first, second]).speed_kmh, null);
  second.data.top_speed_kmh = null;
  assert.equal(combinedStatistics([first, second]).top_speed_kmh, null);
});

test("keeps the latest location on each day and omits the final day", () => {
  const first = activity("first", [0, 0], [0, 0.01], 1);
  first.data.end_date = "2024-01-02";
  first.data.daily_endpoints = [
    ["2024-01-01", 100, 0, 0.004],
    ["2024-01-02", 200, 0, 0.01],
  ];
  const second = activity("second", [0, 0.01], [0, 0.02], 2);
  second.data.end_date = "2024-01-03";
  second.data.daily_endpoints = [
    ["2024-01-02", 250, 0, 0.015],
    ["2024-01-03", 300, 0, 0.02],
  ];

  assert.deepEqual(overnightStops([first, second]), [[0, 0.004], [0, 0.015]]);
  assert.deepEqual(overnightStops([first]), [[0, 0.004]]);
  second.data.end_date = null;
  assert.deepEqual(overnightStops([first, second]), []);
});

test("formats Finnish dates across months and years", () => {
  assert.equal(formatPosterPeriod(["2026-05-01"], "fi"), "1.5.2026");
  assert.equal(formatPosterPeriod(["2026-06-29", "2026-06-22"], "fi"), "22.-29.6.2026");
  assert.equal(formatPosterPeriod(["2026-06-29", "2026-07-02"], "fi"), "29.6.-2.7.2026");
  assert.equal(formatPosterPeriod(["2026-12-29", "2027-01-02"], "fi"), "29.12.2026–2.1.2027");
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
