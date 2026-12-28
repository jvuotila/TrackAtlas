"""Derive ground speed from timed GPX points and screen local GPS spikes."""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import groupby, pairwise
from math import ceil, isfinite
from statistics import median
from typing import NamedTuple, TypedDict

from .gpx import Point, parse_gpx
from .heatmap import leg_m

SPEED_ALGORITHM_VERSION = 3

# Bump when display-gap screening or its thresholds change.
DISPLAY_PATH_ALGORITHM_VERSION = 1
_SPEED_PROFILE_SAMPLE_TARGET = 800
_CHART_STOP_MIN_SECONDS = 30

# Above terrestrial travel, including commercial aircraft and orbital ground tracks.
_EXTREME_SPEED_MPS = 12_000.0
_MOVING_SPEED_MPS = 1 / 3.6
_LOCAL_RADIUS = 6
_PEAK_CONTEXT_RADIUS = 8
_DISPLAY_GAP_DISTANCE_M = 1_000.0
_DISPLAY_GAP_SECONDS = 60.0
_DISPLAY_GAP_LOCAL_MULTIPLIER = 3.0
_DISPLAY_GAP_ABSOLUTE_DISTANCE_M = 10_000.0
_DISPLAY_GAP_CLUSTER_DISTANCE_M = 1_000.0
_DISPLAY_GAP_CLUSTER_SECONDS = 60.0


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
    moving_time_s: float


class _Leg(NamedTuple):
    first: Point
    second: Point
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
                first,
                second,
                distance,
                seconds,
                distance / seconds,
                _lower_quality(first) or _lower_quality(second),
            )
        )
    return edges


def _chart_track_intervals(legs: list[_Leg]) -> list[tuple[int, int]]:
    """Remove sustained stationary sections from the chart clock."""
    start = legs[0].first.recorded_at_us
    end = legs[-1].second.recorded_at_us
    assert start is not None and end is not None
    intervals = []
    active_start = start
    for moving, run in groupby(legs, key=lambda leg: leg.speed >= _MOVING_SPEED_MPS):
        if moving:
            continue
        stopped = list(run)
        stop_start = stopped[0].first.recorded_at_us
        stop_end = stopped[-1].second.recorded_at_us
        assert stop_start is not None and stop_end is not None
        if stop_end - stop_start < _CHART_STOP_MIN_SECONDS * 1_000_000:
            continue
        if active_start < stop_start:
            intervals.append((active_start, stop_start))
        active_start = stop_end
    if active_start < end:
        intervals.append((active_start, end))
    return intervals


def _merge_chart_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Keep ordered intervals even if separate tracks overlap in time."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def sensor_recording_intervals(instants: list[int]) -> list[tuple[int, int]]:
    """Infer pauses from the complete observation stream when GPS is unavailable."""
    if len(instants) < 2:
        return []
    ordered = sorted(instants)
    start = ordered[0]
    intervals = []
    for previous, current in pairwise(ordered):
        if current - previous > _DISPLAY_GAP_SECONDS * 1e6:
            if start < previous:
                intervals.append((start, previous))
            start = current
    if start < ordered[-1]:
        intervals.append((start, ordered[-1]))
    return intervals


type GradientLeg = tuple[float, float, float, float, float, float]


class SpeedProfile(TypedDict):
    """Bounded speed samples and corresponding original route positions."""

    time_origin_us: int
    duration_s: float
    paths: list[list[tuple[float, float]]]
    coordinates: list[list[tuple[float, float]]]
    chart_intervals_us: list[tuple[int, int]]


def speed_gradient_legs(
    segments: Iterable[Iterable[Point]],
    average_mps: float | None,
    config: SpeedConfig = SpeedConfig(),
) -> list[GradientLeg]:
    """Return original legs with speed ratios for map and poster rendering."""
    return speed_visualizations(segments, average_mps, config)[0]


def speed_visualizations(
    segments: Iterable[Iterable[Point]],
    average_mps: float | None,
    config: SpeedConfig,
    *,
    include_profile: bool = False,
) -> tuple[list[GradientLeg], SpeedProfile | None]:
    """Use the same accepted legs for the map gradient and speed chart."""
    has_average = average_mps is not None and isfinite(average_mps) and average_mps > 0
    if not has_average and not include_profile:
        return [], None

    gradient_legs: list[GradientLeg] = []
    profile_runs: list[list[_Leg]] = []
    chart_intervals: list[tuple[int, int]] = []
    for points in _timed_segments(segments, config.max_gap_s):
        original_edges = {(id(first), id(second)) for first, second in pairwise(points)}
        legs = _legs(points)
        if include_profile:
            chart_intervals.extend(_chart_track_intervals(legs))
        cadence = median(leg.seconds for leg in legs)
        cleaned, excursions = _remove_excursions(points, legs, cadence)
        if excursions:
            legs = _legs(cleaned)
        runs, _ = _screen_speeds(legs, config.max_gap_s)
        for run in runs:
            profile_run: list[_Leg] = []
            for leg in run:
                if (id(leg.first), id(leg.second)) not in original_edges:
                    profile_run = []
                    continue
                if include_profile:
                    if not profile_run:
                        profile_runs.append(profile_run)
                    profile_run.append(leg)
                if (
                    average_mps is None
                    or not has_average
                    or leg.speed < _MOVING_SPEED_MPS
                ):
                    continue
                ratio = leg.speed / average_mps
                if isfinite(ratio):
                    gradient_legs.append(
                        (
                            leg.first.latitude,
                            leg.first.longitude,
                            leg.second.latitude,
                            leg.second.longitude,
                            ratio,
                            leg.speed * 3.6,
                        )
                    )
    profile = (
        _sample_speed_profile(profile_runs, _merge_chart_intervals(chart_intervals))
        if profile_runs
        else None
    )
    return gradient_legs, profile


def _sample_speed_profile(
    runs: list[list[_Leg]], chart_intervals: list[tuple[int, int]]
) -> SpeedProfile:
    origin = min(
        run[0].first.recorded_at_us
        for run in runs
        if run[0].first.recorded_at_us is not None
    )
    end = max(
        run[-1].second.recorded_at_us
        for run in runs
        if run[-1].second.recorded_at_us is not None
    )
    stride = ceil(sum(map(len, runs)) / _SPEED_PROFILE_SAMPLE_TARGET)
    result: SpeedProfile = {
        "time_origin_us": origin,
        "duration_s": (end - origin) / 1e6,
        "paths": [],
        "coordinates": [],
        "chart_intervals_us": chart_intervals,
    }
    offset = 0
    for run in runs:
        sampled = run[(-offset % stride) :: stride]
        offset += len(run)
        if not sampled:
            continue
        first = run[0].first
        assert first.recorded_at_us is not None
        values = [((first.recorded_at_us - origin) / 1e6, run[0].speed * 3.6)]
        coordinates = [(first.latitude, first.longitude)]
        if sampled[-1] != run[-1]:
            sampled.append(run[-1])
        for leg in sampled:
            point = leg.second
            assert point.recorded_at_us is not None
            values.append(((point.recorded_at_us - origin) / 1e6, leg.speed * 3.6))
            coordinates.append((point.latitude, point.longitude))
        result["paths"].append(values)
        result["coordinates"].append(coordinates)
    return result


def _in_unstable_long_leg_cluster(legs: list[_Leg], index: int) -> bool:
    """Reject changing clusters of multi-kilometre, minute-scale legs."""
    context = legs[max(0, index - _LOCAL_RADIUS * 2) : index + _LOCAL_RADIUS * 2 + 1]
    candidates = [
        leg
        for leg in context
        if leg.distance >= _DISPLAY_GAP_CLUSTER_DISTANCE_M
        and leg.seconds >= _DISPLAY_GAP_CLUSTER_SECONDS
    ]
    if len(candidates) < 3:
        return False
    typical_distance = median(leg.distance for leg in candidates)
    typical_seconds = median(leg.seconds for leg in candidates)
    distance_spread = max(leg.distance for leg in candidates) / typical_distance
    seconds_spread = max(leg.seconds for leg in candidates) / typical_seconds
    return distance_spread >= 2.0 or seconds_spread >= 2.0


def _is_display_gap_leg(legs: list[_Leg], index: int) -> bool:
    leg = legs[index]
    if (
        leg.distance >= _DISPLAY_GAP_ABSOLUTE_DISTANCE_M
        and leg.seconds >= _DISPLAY_GAP_SECONDS
    ):
        return True

    if leg.distance > _DISPLAY_GAP_DISTANCE_M and leg.seconds > _DISPLAY_GAP_SECONDS:
        neighbors = legs[max(0, index - _LOCAL_RADIUS) : index]
        neighbors += legs[index + 1 : index + 1 + _LOCAL_RADIUS]
        if len(neighbors) >= 2:
            typical_distance = median(item.distance for item in neighbors)
            typical_seconds = median(item.seconds for item in neighbors)
            if (
                leg.distance > typical_distance * _DISPLAY_GAP_LOCAL_MULTIPLIER
                and leg.seconds > typical_seconds * _DISPLAY_GAP_LOCAL_MULTIPLIER
            ):
                return True

    return (
        leg.distance >= _DISPLAY_GAP_CLUSTER_DISTANCE_M
        and leg.seconds >= _DISPLAY_GAP_CLUSTER_SECONDS
        and _in_unstable_long_leg_cluster(legs, index)
    )


def reliable_display_paths(
    segments: Iterable[Iterable[Point]],
) -> list[list[Point]]:
    """Split display geometry at unreliable legs without changing GPX samples."""
    paths: list[list[Point]] = []

    def append_timed_run(points: list[Point]) -> None:
        if len(points) < 2:
            return

        legs = _legs(points)
        accepted_runs, _ = _screen_speeds(legs, None)
        accepted = {id(leg) for run in accepted_runs for leg in run}
        current: list[Point] = []

        def finish_path() -> None:
            if len(current) > 1:
                paths.append(current.copy())
            current.clear()

        for index, leg in enumerate(legs):
            if id(leg) not in accepted or _is_display_gap_leg(legs, index):
                finish_path()
                continue
            if current and current[-1] is not leg.first:
                finish_path()
            if not current:
                current.append(leg.first)
            current.append(leg.second)
        finish_path()

    for segment in segments:
        points = list(segment)
        if not points:
            continue
        if len(points) == 1:
            paths.append(points)
            continue
        if any(type(point.recorded_at_us) is not int for point in points):
            paths.append(points)
            continue

        run = [points[0]]
        for point in points[1:]:
            point_stamp = point.recorded_at_us
            previous_stamp = run[-1].recorded_at_us
            assert point_stamp is not None and previous_stamp is not None
            if point_stamp <= previous_stamp:
                append_timed_run(run)
                run = [point]
            else:
                run.append(point)
        append_timed_run(run)
    return paths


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


def _screen_speeds(
    legs: list[_Leg], max_gap_s: float | None
) -> tuple[list[list[_Leg]], int]:
    runs: list[list[_Leg]] = []
    current: list[_Leg] = []
    dropped = 0
    for index, leg in enumerate(legs):
        extreme = not isfinite(leg.speed) or leg.speed > _EXTREME_SPEED_MPS
        isolated = False
        if 0 < index < len(legs) - 1 or len(legs) >= _LOCAL_RADIUS:
            # Boundary decisions need a longer baseline because all evidence
            # comes from one side of the suspected jump.
            before = legs[index - 1].speed if index else 0.0
            after = legs[index + 1].speed if index + 1 < len(legs) else 0.0
            adjacent = max(before, after)
            isolated = leg.speed > adjacent * 1.4 and leg.speed > _local_limit(
                legs, index, index + 1, leg.lower_quality
            )
        if extreme or isolated or (max_gap_s is not None and leg.seconds > max_gap_s):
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


def _unstable_peak_legs(legs: list[_Leg]) -> set[int]:
    """Mark intervals surrounded by repeated large speed reversals.

    Several similar samples may occur by chance within a noisy recording.
    Check a wider neighborhood before discarding outliers, so splitting the
    recording does not hide the surrounding instability from the peak check.
    """
    reversals = [0]
    for before, current, after in zip(legs, legs[1:], legs[2:]):
        rise = current.speed - before.speed
        fall = after.speed - current.speed
        scale = max(before.speed, current.speed, after.speed, 1.0)
        reversal = rise * fall < 0 and min(abs(rise), abs(fall)) >= 0.2 * scale
        reversals.append(reversals[-1] + int(reversal))
    if reversals[-1] < 3:
        return set()

    unstable: set[int] = set()
    for index, leg in enumerate(legs):
        # A reversal is centered on the second interval of its triplet.
        start = max(0, index - _PEAK_CONTEXT_RADIUS - 1)
        end = min(len(reversals) - 1, index + _PEAK_CONTEXT_RADIUS)
        count = reversals[end] - reversals[start]
        if count >= 3 and 5 * count >= end - start:
            unstable.add(id(leg))
    return unstable


def _rolling_peak(
    legs: Iterable[_Leg], window: float, cadence: float, unstable: set[int]
) -> float | None:
    """Find the fastest window with corroboration across recorded intervals."""
    pending: deque[tuple[int, _Leg]] = deque()
    slowest: deque[tuple[int, float]] = deque()
    fastest: deque[tuple[int, float]] = deque()
    distance = seconds = 0.0
    unstable_count = 0
    peak = None
    # Dense recordings need evidence across three intervals. The effective
    # window of uniformly sparse recordings can be only two intervals long.
    required = 3 if window > 2.1 * cadence else 2
    for index, leg in enumerate(legs):
        pending.append((index, leg))
        unstable_count += id(leg) in unstable
        distance += leg.distance
        seconds += leg.seconds
        while slowest and slowest[-1][1] > leg.speed:
            slowest.pop()
        slowest.append((index, leg.speed))
        while fastest and fastest[-1][1] < leg.speed:
            fastest.pop()
        fastest.append((index, leg.speed))
        while len(pending) > 1 and seconds - pending[0][1].seconds >= window:
            expired_index, expired = pending.popleft()
            unstable_count -= id(expired) in unstable
            distance -= expired.distance
            seconds -= expired.seconds
            if slowest[0][0] == expired_index:
                slowest.popleft()
            if fastest[0][0] == expired_index:
                fastest.popleft()
        if seconds < window:
            continue
        first_index, first = pending[0]
        excess = seconds - window
        # A tiny remainder of an interval does not independently confirm a peak.
        partial = first.seconds - excess < min(0.15 * window, 0.5 * first.seconds)
        supported = len(pending) - int(partial)
        if supported < required or unstable_count > int(
            partial and id(first) in unstable
        ):
            continue
        if required == 3:
            low = slowest[int(partial and slowest[0][0] == first_index)][1]
            high = fastest[int(partial and fastest[0][0] == first_index)][1]
            # Neighboring samples need to agree to within ordinary GPS noise.
            # This rejects erratic clusters without imposing a maximum speed.
            if high > 1.5 * low + 0.5:
                continue
        estimate = max(0.0, distance - first.speed * excess) / window
        peak = estimate if peak is None else max(peak, estimate)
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
    accepted: list[tuple[list[_Leg], float, set[int]]] = []
    intact_runs: list[tuple[list[_Leg], float]] = []
    for points in _timed_segments(segments, config.max_gap_s):
        legs = _legs(points)
        segment_max = max(leg.speed for leg in legs)
        raw_max = segment_max if raw_max is None else max(raw_max, segment_max)
        cadence = median(leg.seconds for leg in legs)
        cleaned, excursions = _remove_excursions(points, legs, cadence)
        if excursions:
            legs = _legs(cleaned)
        unstable = (
            _unstable_peak_legs(legs) if config.window_s > 2.1 * cadence else set()
        )
        runs, spikes = _screen_speeds(legs, config.max_gap_s)
        accepted.extend((run, cadence, unstable) for run in runs)
        if not (excursions or spikes or unstable) and len(runs) == 1:
            intact_runs.append((runs[0], cadence))
        dropped += excursions + spikes
    ordered_speeds = sorted(leg.speed for run, _, _ in accepted for leg in run)
    top = None
    p99 = None
    multi_regime = False
    if ordered_speeds:
        # Evaluate both endpoints so where the sampler lands does not bias the peak.
        for run, cadence, unstable in accepted:
            window = max(config.window_s, 2 * cadence)
            for candidate in (
                _rolling_peak(run, window, cadence, unstable),
                _rolling_peak(reversed(run), window, cadence, unstable),
            ):
                if candidate is not None and (top is None or candidate > top):
                    top = candidate
        if top is None:
            # A genuinely short recording can still report its average. Isolated
            # scraps left after spike removal are not independent peak evidence.
            top = max(
                (
                    sum(leg.distance for leg in run) / sum(leg.seconds for leg in run)
                    for run, cadence in intact_runs
                    if sum(leg.seconds for leg in run)
                    < max(config.window_s, 2 * cadence)
                ),
                default=None,
            )
        p99 = ordered_speeds[ceil(0.99 * len(ordered_speeds)) - 1]
        typical_cadence = median(leg.seconds for run, _, _ in accepted for leg in run)
        multi_regime = _regime_warning(
            [run for run, _, _ in accepted],
            4 * max(config.window_s, 2 * typical_cadence),
        )
    moving_distance = moving_time = 0.0
    for run, _, _ in accepted:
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
        moving_time,
    )
