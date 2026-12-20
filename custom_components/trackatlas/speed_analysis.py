"""Derive ground speed from timed GPX points and screen local GPS spikes."""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import pairwise
from math import ceil, isfinite
from statistics import median
from typing import NamedTuple, TypedDict

from .gpx import Point, parse_gpx
from .heatmap import leg_m

# Above terrestrial travel, including commercial aircraft and orbital ground tracks.
_EXTREME_SPEED_MPS = 12_000.0
_MOVING_SPEED_MPS = 1 / 3.6
_LOCAL_RADIUS = 6


@dataclass(frozen=True, slots=True)
class SpeedConfig:
    """Limits for valid sample intervals and the shortest peak average window."""

    max_gap_s: float = 60.0
    window_s: float = 3.0

    def __post_init__(self) -> None:
        if not (isfinite(self.max_gap_s) and self.max_gap_s > 0):
            raise ValueError("max_gap_s must be finite and positive")
        if not (isfinite(self.window_s) and self.window_s > 0):
            raise ValueError("window_s must be finite and positive")


class SpeedDiagnostics(TypedDict):
    """Summary of the cleaned recordings, with all speeds in m/s."""

    raw_max_mps: float | None
    filtered_top_mps: float | None
    p99_mps: float | None
    dropped_spike_count: int
    segment_count: int
    multi_regime: bool


class SpeedAnalysis(NamedTuple):
    moving_average_mps: float | None
    diagnostics: SpeedDiagnostics


class _Leg(NamedTuple):
    distance: float
    seconds: float
    speed: float
    lower_quality: bool


def _timed_segments(
    segments: Iterable[Iterable[Point]], max_gap_s: float
) -> Iterator[list[Point]]:
    for segment in segments:
        run: list[Point] = []
        last_stamp = None
        for point in segment:
            stamp = point.recorded_at_us
            if (
                type(stamp) is not int
                or not -90 <= point.latitude <= 90
                or not -180 <= point.longitude <= 180
            ):
                if len(run) >= 2:
                    yield run
                run = []
                last_stamp = None
                continue
            if last_stamp is not None and not 0 < stamp - last_stamp <= max_gap_s * 1e6:
                if len(run) >= 2:
                    yield run
                run = []
            run.append(point)
            last_stamp = stamp
        if len(run) >= 2:
            yield run


def _lower_quality(point: Point) -> bool:
    return (
        point.fix == "none"
        or (point.sat is not None and point.sat <= 3)
        or (point.hdop is not None and point.hdop >= 4)
        or (point.pdop is not None and point.pdop >= 6)
    )


def _distance(first: Point, second: Point) -> float:
    return leg_m((first.latitude, first.longitude), (second.latitude, second.longitude))


def _legs(points: list[Point]) -> list[_Leg]:
    edges = []
    for first, second in pairwise(points):
        assert first.recorded_at_us is not None and second.recorded_at_us is not None
        seconds = (second.recorded_at_us - first.recorded_at_us) / 1e6
        distance = _distance(first, second)
        edges.append(
            _Leg(
                distance,
                seconds,
                distance / seconds,
                _lower_quality(first) or _lower_quality(second),
            )
        )
    return edges


def _local_limit(legs: list[_Leg], start: int, end: int, lower_quality: bool) -> float:
    """Hampel-style upper bound with a noise floor for near-constant motion."""
    before = legs[max(0, start - _LOCAL_RADIUS) : start]
    after = legs[end : end + _LOCAL_RADIUS]
    neighbors = [leg.speed for leg in before + after if leg.speed <= _EXTREME_SPEED_MPS]
    if len(neighbors) < 3:
        return float("inf")
    baseline = median(neighbors)
    mad = median(abs(speed - baseline) for speed in neighbors)
    scale = max(1.4826 * mad, baseline * 0.06, 0.25)
    return baseline + (3.5 if lower_quality else 4.5) * scale


def _remove_excursions(
    points: list[Point], legs: list[_Leg], cadence: float
) -> tuple[list[Point], int]:
    """Drop one- or two-point detours that leave and quickly return to the route."""
    kept = [points[0]]
    dropped = 0
    start = 0
    while start < len(legs):
        advance = 1
        for end in range(start + 2, min(start + 3, len(legs)) + 1):
            outbound, inbound = legs[start], legs[end - 1]
            # Skip ordinary continuations before calculating neighborhood statistics.
            if min(outbound.distance, inbound.distance) < 3:
                continue
            detour = legs[start:end]
            duration = sum(leg.seconds for leg in detour)
            if duration > max(6.0, 4 * cadence):
                continue
            direct = _distance(points[start], points[end])
            if direct > 0.35 * sum(leg.distance for leg in detour):
                continue
            limit = _local_limit(
                legs, start, end, any(leg.lower_quality for leg in detour)
            )
            extreme = all(leg.speed > _EXTREME_SPEED_MPS for leg in (outbound, inbound))
            if not extreme and min(outbound.speed, inbound.speed) <= limit:
                continue
            # Check the replacement leg before reconnecting the retained points.
            if direct / duration > _EXTREME_SPEED_MPS:
                continue
            advance = end - start
            dropped += 1
            break
        start += advance
        kept.append(points[start])
    return kept, dropped


def _screen_speeds(legs: list[_Leg], max_gap_s: float) -> tuple[list[list[_Leg]], int]:
    runs: list[list[_Leg]] = []
    current: list[_Leg] = []
    dropped = 0
    for index, leg in enumerate(legs):
        extreme = not isfinite(leg.speed) or leg.speed > _EXTREME_SPEED_MPS
        isolated = False
        if 0 < index < len(legs) - 1:
            # Adjacent evidence of high speed protects short, sustained bursts.
            adjacent = max(legs[index - 1].speed, legs[index + 1].speed)
            isolated = leg.speed > adjacent * 1.4 and leg.speed > _local_limit(
                legs, index, index + 1, leg.lower_quality
            )
        if extreme or isolated or leg.seconds > max_gap_s:
            if extreme or isolated:
                dropped += 1
            if current:
                runs.append(current)
                current = []
        else:
            current.append(leg)
    if current:
        runs.append(current)
    return runs, dropped


def _rolling_peak(legs: Iterable[_Leg], window: float) -> float:
    """Maximise a fixed-duration average over windows ending at leg boundaries."""
    pending: deque[_Leg] = deque()
    distance = seconds = peak = 0.0
    for leg in legs:
        pending.append(leg)
        distance += leg.distance
        seconds += leg.seconds
        while len(pending) > 1 and seconds - pending[0].seconds >= window:
            expired = pending.popleft()
            distance -= expired.distance
            seconds -= expired.seconds
        if seconds >= window:
            covered_distance = distance - pending[0].speed * (seconds - window)
            peak = max(peak, covered_distance / window)
    return peak


def _regime_warning(runs: list[list[_Leg]], period: float) -> bool:
    """Flag substantially different sustained speeds. Stopped periods are excluded."""
    typical = []
    for run in runs:
        elapsed = moving = 0.0
        speeds: list[float] = []
        for leg in run:
            elapsed += leg.seconds
            if leg.speed >= _MOVING_SPEED_MPS:
                moving += leg.seconds
                speeds.append(leg.speed)
            if elapsed >= period:
                if len(speeds) >= 4 and moving >= elapsed / 2:
                    typical.append(median(speeds))
                elapsed = moving = 0.0
                speeds.clear()
    return (
        len(typical) >= 2
        and max(typical) >= 3 * min(typical)
        and max(typical) - min(typical) >= 3.0
    )


def analyze_gpx_speed(
    content: bytes, config: SpeedConfig = SpeedConfig()
) -> SpeedAnalysis:
    """Use optional quality fields from the original GPX, without persisting samples."""
    gpx = parse_gpx(content, speed_analysis=True)
    return analyze_speed((segment for track in gpx.tracks for segment in track), config)


def analyze_speed(
    segments: Iterable[Iterable[Point]], config: SpeedConfig = SpeedConfig()
) -> SpeedAnalysis:
    """Compute an activity's horizontal, adaptive top speed and diagnostics."""
    raw_max = None
    dropped = 0
    accepted: list[list[_Leg]] = []
    for points in _timed_segments(segments, config.max_gap_s):
        legs = _legs(points)
        segment_max = max(leg.speed for leg in legs)
        raw_max = segment_max if raw_max is None else max(raw_max, segment_max)
        cadence = median(leg.seconds for leg in legs)
        cleaned, excursions = _remove_excursions(points, legs, cadence)
        if excursions:
            legs = _legs(cleaned)
        runs, spikes = _screen_speeds(legs, config.max_gap_s)
        accepted.extend(runs)
        dropped += excursions + spikes
    ordered_speeds = sorted(leg.speed for run in accepted for leg in run)
    top = None
    p99 = None
    multi_regime = False
    if ordered_speeds:
        cadence = median(leg.seconds for run in accepted for leg in run)
        window = max(config.window_s, 2 * cadence)
        # Evaluate both window endpoints. A short isolated run uses its whole duration.
        top = max(
            max(_rolling_peak(run, window), _rolling_peak(reversed(run), window))
            if sum(leg.seconds for leg in run) >= window
            else sum(leg.distance for leg in run) / sum(leg.seconds for leg in run)
            for run in accepted
        )
        p99 = ordered_speeds[ceil(0.99 * len(ordered_speeds)) - 1]
        multi_regime = _regime_warning(accepted, max(4 * window, 6 * cadence))
    moving_distance = moving_time = 0.0
    for run in accepted:
        for leg in run:
            if leg.speed >= _MOVING_SPEED_MPS:
                moving_distance += leg.distance
                moving_time += leg.seconds
    return SpeedAnalysis(
        moving_distance / moving_time if moving_time else None,
        {
            "raw_max_mps": raw_max,
            "filtered_top_mps": top,
            "p99_mps": p99,
            "dropped_spike_count": dropped,
            "segment_count": len(accepted),
            "multi_regime": multi_regime,
        },
    )
