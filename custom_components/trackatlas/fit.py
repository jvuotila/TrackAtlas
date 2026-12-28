"""Decode FIT activities into the existing lap, track and measurement model."""

from bisect import bisect_left, bisect_right
from datetime import UTC, datetime, timedelta
from io import BytesIO
from math import isfinite
from struct import error as StructError

import fitdecode

from .gpx import MAX_GPX_BYTES, MAX_POINTS, MAX_SEGMENTS, GPXError, GPXLimitError, Point
from .speed_analysis import MOVING_SPEED_MPS
from .tcx import MAX_TCX_ACTIVITIES, TCXActivity, TCXLap

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_SENSOR_FIELDS = {
    "heart_rate": "heartRate",
    "cadence": "cadence",
    "power": "power",
    "temperature": "temperature",
}
_SUMMARY_FIELDS = {
    "avg_heart_rate": ("heartRate", "average"),
    "max_heart_rate": ("heartRate", "maximum"),
    "avg_cadence": ("cadence", "average"),
    "max_cadence": ("cadence", "maximum"),
    "avg_power": ("power", "average"),
    "max_power": ("power", "maximum"),
}
_MAX_MESSAGES = 500_000
_RESTING_ENERGY_FACTOR = 1.2
_SECONDS_PER_DAY = 86_400
_STOP_EVENTS = {"stop", "stop_all", "stop_disable", "stop_disable_all"}
_MAX_SPEED_SAMPLE_GAP_US = 60_000_000
_MIN_SPEED_COVERAGE = 0.95

type Fields = dict[str, object]
type Sample = tuple[int, Point | None, dict[str, float]]


def _device_name(fields: Fields) -> str | None:
    name = fields.get("product_name")
    if isinstance(name, str):
        name = " ".join(name.split())
        if name and name.isprintable():
            return name[:120]
    garmin_product = fields.get("garmin_product")
    if isinstance(garmin_product, str):
        return garmin_product.replace("_", " ").title()
    return None


def _instant(value: object) -> int | None:
    if isinstance(value, datetime):
        return (value - _EPOCH) // timedelta(microseconds=1)
    return None


def _finite(value: object, *, signed: bool = False) -> float | None:
    if isinstance(value, (int, float)) and isfinite(value) and (signed or value >= 0):
        return float(value)
    return None


def _resting_energy_per_day(fields: Fields) -> float | None:
    """Estimate daily resting energy from a complete FIT user profile."""
    age = _finite(fields.get("age"))
    height_m = _finite(fields.get("height"))
    weight_kg = _finite(fields.get("weight"))
    gender = fields.get("gender")
    if not (age and height_m and weight_kg and gender in ("male", "female")):
        return None
    sex_offset = 5 if gender == "male" else -161
    # Mifflin–St Jeor uses height in centimetres.
    basal_energy = 10 * weight_kg + 625 * height_m - 5 * age + sex_offset
    return basal_energy * _RESTING_ENERGY_FACTOR if basal_energy > 0 else None


def _sample(fields: Fields, instant: int) -> Sample:
    values = {}
    for field, key in _SENSOR_FIELDS.items():
        value = _finite(fields.get(field), signed=field == "temperature")
        if value is not None and (key != "heartRate" or value > 0):
            values[key] = value
    lat = _finite(fields.get("position_lat"), signed=True)
    lon = _finite(fields.get("position_long"), signed=True)
    point = None
    if lat is not None and lon is not None:
        latitude, longitude = lat * 180 / 2**31, lon * 180 / 2**31
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise GPXError
        elevation = _finite(fields.get("enhanced_altitude"), signed=True)
        if elevation is None:
            elevation = _finite(fields.get("altitude"), signed=True)
        point = Point(latitude, longitude, elevation, instant)
    speed = _finite(fields.get("enhanced_speed"))
    if speed is None:
        speed = _finite(fields.get("speed"))
    if speed is not None:
        values["speed"] = speed
    if (distance := _finite(fields.get("distance"))) is not None:
        values["distance"] = distance
    return instant, point, values


def _fill_lap(lap: TCXLap, fields: Fields) -> None:
    lap.duration_s = _finite(fields.get("total_timer_time"))
    lap.distance_m = _finite(fields.get("total_distance"))
    top_speed = _finite(fields.get("enhanced_max_speed"))
    if top_speed is None:
        top_speed = _finite(fields.get("max_speed"))
    if top_speed is not None:
        lap.detail_summary["reported_top_speed_mps"] = top_speed
    for field, key in _SUMMARY_FIELDS.items():
        value = _finite(fields.get(field))
        if value is not None and (key[0] != "heartRate" or value > 0):
            lap.sensor_summary[key] = value
    for field, detail_key in (
        ("total_calories", "total_calories"),
        ("active_calories", "active_calories"),
        ("avg_temperature", "average_temperature_c"),
    ):
        value = _finite(fields.get(field), signed=field == "avg_temperature")
        if value is not None:
            lap.detail_summary[detail_key] = value


def _timer_intervals(
    events: list[tuple[int, str]], start: int, end: int, duration: float | None
) -> list[tuple[int, int]]:
    if duration is None:
        return []
    intervals = []
    opened = None
    for instant, event in events:
        if event == "start" and opened is None:
            opened = instant
        elif event in _STOP_EVENTS and opened is not None:
            clipped_start, clipped_end = max(start, opened), min(end, instant)
            if clipped_start < clipped_end:
                intervals.append((clipped_start, clipped_end))
            opened = None
    measured = sum(stop - begin for begin, stop in intervals) / 1e6
    # FIT event stamps have second resolution. Only use complete timer coverage.
    if not intervals or abs(measured - duration) > len(intervals) + 1:
        return []
    return intervals


def _moving_time_from_speed(
    samples: list[Sample],
    intervals: list[tuple[int, int]],
    start: int,
    end: int,
    timer_duration_s: float | None,
) -> float | None:
    """Count speed sample intervals within the known running timer time."""
    if not intervals:
        # Without timer events, use the whole session only if its timer agrees.
        if timer_duration_s is None or abs((end - start) / 1e6 - timer_duration_s) > 1:
            return None
        intervals = [(start, end)]
    active_us = sum(stop - begin for begin, stop in intervals)
    stamps = [stamp for stamp, _, _ in samples]
    covered_us = moving_us = 0
    for begin, stop in intervals:
        first = max(0, bisect_right(stamps, begin) - 1)
        last = min(len(samples) - 1, bisect_left(stamps, stop))
        for index in range(first, last):
            previous, current = stamps[index], stamps[index + 1]
            # Use the ending sample's speed, including zero at a stop.
            speed = samples[index + 1][2].get("speed")
            if (
                speed is None
                or "speed" not in samples[index][2]
                or not 0 < current - previous <= _MAX_SPEED_SAMPLE_GAP_US
            ):
                continue
            overlap = min(current, stop) - max(previous, begin)
            covered_us += overlap
            if speed >= MOVING_SPEED_MPS:
                moving_us += overlap
    if active_us <= 0 or covered_us < active_us * _MIN_SPEED_COVERAGE:
        return None
    return moving_us / 1e6


def _recording(
    fields: Fields,
    start: int,
    end: int,
    samples: list[Sample],
    laps: list[tuple[int, Fields]],
    events: list[tuple[int, str]],
    *,
    include_sensors: bool,
) -> TCXActivity:
    sport = fields.get("sport")
    activity = TCXActivity(
        "Biking"
        if sport == "cycling"
        else "Running"
        if sport == "running"
        else "Other",
        start_us=start,
        last_sample_us=end,
    )
    if not laps:
        laps = [(start, fields)]
    starts = [stamp for stamp, _ in laps]
    for stamp, lap_fields in laps:
        lap = TCXLap(stamp)
        _fill_lap(lap, lap_fields)
        activity.laps.append(lap)
    summary = TCXLap(start)
    _fill_lap(summary, fields)
    activity.detail_summary.update(summary.detail_summary)
    activity.timer_intervals_us = _timer_intervals(
        events, start, end, summary.duration_s
    )
    activity.timer_duration_s = summary.duration_s
    activity.recorded_elapsed_s = _finite(fields.get("total_elapsed_time"))
    if include_sensors:
        activity.fit_moving_time_s = _moving_time_from_speed(
            samples, activity.timer_intervals_us, start, end, summary.duration_s
        )
    activity.recorded_distance_m = summary.distance_m
    timer_starts = [begin for begin, _ in activity.timer_intervals_us]
    previous = None
    segment: list[Point] | None = None
    track: list[tuple[int | None, dict[str, float], tuple[float, float] | None]] = []
    previous_run = None
    segment_count = 0
    for instant, point, values in samples:
        lap_index = max(0, bisect_right(starts, instant) - 1)
        timer_index = bisect_right(timer_starts, instant) - 1
        run = lap_index, timer_index
        lap = activity.laps[lap_index]
        if (
            run != previous_run
            or previous is None
            or not 0 < instant - previous <= 60_000_000
        ):
            segment = None
            if include_sensors:
                track = []
                lap.sensor_tracks.append(track)
        previous_run = run
        previous = instant
        activity.measurements.update(values)
        if include_sensors:
            coords = (point.latitude, point.longitude) if point is not None else None
            track.append(
                (
                    instant,
                    {
                        key: values[key]
                        for key in _SENSOR_FIELDS.values()
                        if key in values
                    },
                    coords,
                )
            )
        if point is None:
            segment = None
            continue
        if point.elevation_m is not None:
            activity.measurements.add("elevation")
        if segment is None:
            segment_count += 1
            if segment_count > MAX_SEGMENTS:
                raise GPXLimitError
            segment = []
            lap.tracks.append(segment)
        segment.append(point)
    return activity


def parse_fit(
    content: bytes, *, sensor_ordinal: int | None = None
) -> list[TCXActivity]:
    """Read bounded, CRC-validated FIT Activity messages without retaining IDs."""
    if len(content) > MAX_GPX_BYTES:
        raise GPXLimitError
    sessions: list[tuple[int, int, Fields]] = []
    laps: list[tuple[int, Fields]] = []
    events: list[tuple[int, str]] = []
    samples: list[Sample] = []
    headers = 0
    activity_file = False
    file_device = None
    creator_device = None
    resting_rates: set[float] = set()
    try:
        with fitdecode.FitReader(
            BytesIO(content),
            check_crc=fitdecode.CrcCheck.RAISE,
            error_handling=fitdecode.ErrorHandling.RAISE,
        ) as reader:
            for index, frame in enumerate(reader):
                if index >= _MAX_MESSAGES:
                    raise GPXLimitError
                if isinstance(frame, fitdecode.FitHeader):
                    headers += 1
                    if headers != 1:
                        raise GPXError
                if not isinstance(frame, fitdecode.FitDataMessage):
                    continue
                name = frame.name
                if name not in (
                    "file_id",
                    "device_info",
                    "session",
                    "lap",
                    "record",
                    "event",
                    "user_profile",
                ):
                    continue
                fields: Fields = {field.name: field.value for field in frame.fields}
                if name == "file_id":
                    activity_file = fields.get("type") == "activity"
                    file_device = _device_name(fields)
                elif name == "device_info":
                    # Other indices can identify paired sensors.
                    if creator_device is None and fields.get("device_index") in (
                        "creator",
                        0,
                    ):
                        creator_device = _device_name(fields)
                elif name == "user_profile":
                    if sensor_ordinal is not None and len(resting_rates) < 2:
                        if (rate := _resting_energy_per_day(fields)) is not None:
                            resting_rates.add(rate)
                elif name == "record":
                    if len(samples) >= MAX_POINTS:
                        raise GPXLimitError
                    if (stamp := _instant(fields.get("timestamp"))) is not None:
                        samples.append(_sample(fields, stamp))
                elif name == "event":
                    kind = fields.get("event_type")
                    stamp = _instant(fields.get("timestamp"))
                    if (
                        fields.get("event") == "timer"
                        and isinstance(kind, str)
                        and stamp is not None
                    ):
                        events.append((stamp, kind))
                        if len(events) > MAX_SEGMENTS * 2:
                            raise GPXLimitError
                else:
                    start = _instant(fields.get("start_time"))
                    if start is None:
                        continue
                    if name == "session":
                        elapsed = _finite(fields.get("total_elapsed_time"))
                        if elapsed is None or elapsed > 3155760000:
                            raise GPXError
                        if len(sessions) >= MAX_TCX_ACTIVITIES:
                            raise GPXLimitError
                        sessions.append((start, start + round(elapsed * 1e6), fields))
                    else:
                        if len(laps) >= MAX_SEGMENTS:
                            raise GPXLimitError
                        laps.append((start, fields))
    except GPXError:
        raise
    except (
        fitdecode.FitError,
        IndexError,
        KeyError,
        ValueError,
        OverflowError,
        TypeError,
        StructError,
    ):
        raise GPXError from None
    if not activity_file or not sessions:
        raise GPXError
    sessions.sort(key=lambda item: item[0])
    laps.sort(key=lambda item: item[0])
    events.sort(key=lambda item: item[0])
    recordings = []
    for ordinal, (start, end, fields) in enumerate(sessions):
        next_start = (
            sessions[ordinal + 1][0] if ordinal + 1 < len(sessions) else end + 1
        )
        if next_start <= start:
            raise GPXError
        limit = min(next_start, end + 1)
        activity = _recording(
            fields,
            start,
            end,
            [sample for sample in samples if start <= sample[0] < limit],
            [lap for lap in laps if start <= lap[0] < limit],
            events,
            include_sensors=ordinal == sensor_ordinal,
        )
        activity.device_name = creator_device or file_device
        timer_seconds = activity.timer_duration_s
        if (
            ordinal == sensor_ordinal
            and len(resting_rates) == 1
            and timer_seconds is not None
            and 0 < timer_seconds <= (end - start) / 1e6
        ):
            (daily_rate,) = resting_rates
            activity.resting_calories_estimate = (
                daily_rate * timer_seconds / _SECONDS_PER_DAY
            )
        recordings.append(activity)
    return recordings
