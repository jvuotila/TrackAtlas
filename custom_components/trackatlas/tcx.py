"""Read Garmin TCX v2 activities from bounded XML without inventing GPS points."""

from dataclasses import dataclass, field
from itertools import groupby
from math import ceil, fsum, isfinite
from typing import NotRequired, TypedDict, cast
from xml.etree import ElementTree as ET

from .gpx import (
    MAX_DEPTH,
    MAX_ELEMENTS,
    MAX_GPX_BYTES,
    MAX_POINTS,
    MAX_SEGMENTS,
    GPXError,
    GPXLimitError,
    Point,
    _instant_us,
)
from .speed_analysis import sensor_recording_intervals

MAX_TCX_ACTIVITIES = 32
_NS = "{http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2}"
_EXT = "{http://www.garmin.com/xmlschemas/ActivityExtension/v2}"
_ROOT = _NS + "TrainingCenterDatabase"
_ACTIVITY = (_ROOT, _NS + "Activities", _NS + "Activity")
_CREATOR = (*_ACTIVITY, _NS + "Creator")
_DEVICE_NAME = (*_CREATOR, _NS + "Name")
_XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
_MAX_DEVICE_NAME = 100
_LAP = (*_ACTIVITY, _NS + "Lap")
_TRACK = (*_LAP, _NS + "Track")
_POINT = (*_TRACK, _NS + "Trackpoint")
_SENSOR_KEYS = ("heartRate", "cadence", "power")
_LAP_EXTENSION = (*_LAP, _NS + "Extensions", _EXT + "LX")
_LAP_SENSORS = {
    (*_LAP, _NS + "AverageHeartRateBpm", _NS + "Value"): ("heartRate", "average"),
    (*_LAP, _NS + "MaximumHeartRateBpm", _NS + "Value"): ("heartRate", "maximum"),
    (*_LAP, _NS + "Cadence"): ("cadence", "average"),
    (*_LAP_EXTENSION, _EXT + "AvgRunCadence"): ("cadence", "average"),
    (*_LAP_EXTENSION, _EXT + "MaxBikeCadence"): ("cadence", "maximum"),
    (*_LAP_EXTENSION, _EXT + "MaxRunCadence"): ("cadence", "maximum"),
    (*_LAP_EXTENSION, _EXT + "AvgWatts"): ("power", "average"),
    (*_LAP_EXTENSION, _EXT + "MaxWatts"): ("power", "maximum"),
}
_DETAIL_FIELDS = {
    "ActiveCalories": "active_calories",
    "TotalCalories": "total_calories",
    "AvgTemperatureCelsius": "average_temperature_c",
}
_TEMPERATURE_PATHS = (
    f"{_NS}Extensions/{{*}}TemperatureCelsius",
    f"{_NS}Extensions/{_EXT}TPX/{{*}}TemperatureCelsius",
    f"{_NS}Extensions/{{http://www.garmin.com/xmlschemas/TrackPointExtension/v1}}TrackPointExtension/"
    "{http://www.garmin.com/xmlschemas/TrackPointExtension/v1}atemp",
    f"{_NS}Extensions/{{http://www.garmin.com/xmlschemas/TrackPointExtension/v2}}TrackPointExtension/"
    "{http://www.garmin.com/xmlschemas/TrackPointExtension/v2}atemp",
)
_MAX_CHART_POINTS = 600
_MAX_CHART_GAP_US = 60_000_000
_MAX_HEART_RATE_DROPOUT_US = 10_000_000

type SensorCoordinate = tuple[float, float] | None
type SensorSample = tuple[int | None, dict[str, float], SensorCoordinate]
type ChartPoint = tuple[float, float]


class RecordingTiming(TypedDict):
    duration_s: float
    time_origin_us: NotRequired[int]
    timer_intervals_us: NotRequired[list[tuple[int, int]]]
    timer_duration_s: NotRequired[float]
    chart_intervals_us: NotRequired[list[tuple[int, int]]]


class SensorSeries(TypedDict):
    """Sample summaries and time series in the recorded units."""

    average: NotRequired[float]
    maximum: NotRequired[float]
    paths: list[list[ChartPoint]]
    coordinates: NotRequired[list[list[SensorCoordinate]]]
    timing: NotRequired[RecordingTiming]
    source_filename: NotRequired[str]


class LapDetails(TypedDict):
    number: int
    distance_m: NotRequired[float]
    elapsed_us: NotRequired[int]
    averages: NotRequired[dict[str, float]]


class TCXDetails(RecordingTiming):
    sensors: dict[str, SensorSeries]
    laps: list[LapDetails]
    measurement_sources: NotRequired[dict[str, str]]
    active_calories: NotRequired[float]
    estimated_active_calories: NotRequired[float]
    reported_top_speed_mps: NotRequired[float]
    reported_top_speed_format: NotRequired[str]
    total_calories: NotRequired[float]
    average_temperature_c: NotRequired[float]
    device_name: NotRequired[str]


class TCXUnsupported(GPXError):
    """The TCX document contains courses or workouts instead of recordings."""


@dataclass(slots=True)
class TCXLap:
    """Recorded lap summaries and the geometry from its tracks."""

    start_us: int | None
    tracks: list[list[Point]] = field(default_factory=list)
    distance_m: float | None = None
    duration_s: float | None = None
    sensor_tracks: list[list[SensorSample]] = field(default_factory=list)
    sensor_summary: dict[tuple[str, str], float] = field(default_factory=dict)
    detail_summary: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class TCXActivity:
    """A recording may have timed samples or lap summaries without geometry."""

    sport: str | None
    start_us: int | None = None
    last_sample_us: int | None = None
    laps: list[TCXLap] = field(default_factory=list)
    measurements: set[str] = field(default_factory=set)
    detail_summary: dict[str, float] = field(default_factory=dict)
    device_name: str | None = None
    timer_intervals_us: list[tuple[int, int]] = field(default_factory=list)
    timer_duration_s: float | None = None
    recorded_elapsed_s: float | None = None
    fit_moving_time_s: float | None = None
    recorded_distance_m: float | None = None
    resting_calories_estimate: float | None = None

    @property
    def tracks(self) -> list[list[list[Point]]]:
        """Retain laps and track breaks as independent geometry."""
        return [lap.tracks for lap in self.laps if lap.tracks]


def _number(value: str | None, *, signed: bool = False) -> float | None:
    if value is None:
        return None
    result = float(value)
    if not isfinite(result) or (not signed and result < 0):
        raise GPXError
    return result


def _optional_number(value: str | None, *, signed: bool = False) -> float | None:
    try:
        return _number(value, signed=signed)
    except GPXError, ValueError:
        return None


def _detail_field(path: tuple[str, ...]) -> str | None:
    if path == (*_LAP, _NS + "Calories"):
        return "recorded_calories"
    if path == (*_LAP, _NS + "MaximumSpeed"):
        return "reported_top_speed_mps"
    if path[:-1] in (
        (*_ACTIVITY, _NS + "Extensions"),
        (*_LAP, _NS + "Extensions"),
        _LAP_EXTENSION,
    ):
        return _DETAIL_FIELDS.get(path[-1].rsplit("}", 1)[-1])
    return None


class _TCXReader:
    """Retain at most one XML trackpoint tree at a time."""

    def __init__(self, sensor_ordinal: int | None) -> None:
        self.sensor_ordinal = sensor_ordinal
        self.path: list[str] = []
        self.elements = self.points = self.segments = 0
        self.activities: list[TCXActivity] = []
        self.point: ET.TreeBuilder | None = None
        self.text: list[str] = []
        self.text_length = 0
        self.track: list[Point] | None = None
        self.unsupported = False
        self.device_creator = False

    def start(self, tag: str, attributes: dict[str, str]) -> None:
        self.elements += 1
        self.path.append(tag)
        if self.elements > MAX_ELEMENTS or len(self.path) > MAX_DEPTH:
            raise GPXLimitError
        path = tuple(self.path)
        if len(path) == 1 and tag != _ROOT:
            raise GPXError
        if self.point is not None:
            self.point.start(tag, attributes)
        elif path == _ACTIVITY:
            if len(self.activities) >= MAX_TCX_ACTIVITIES:
                raise GPXLimitError
            sport = attributes.get("Sport")
            self.activities.append(
                TCXActivity(sport if sport in ("Biking", "Running", "Other") else None)
            )
        elif path == _CREATOR:
            self.device_creator = (
                self.sensor_ordinal == len(self.activities) - 1
                and attributes.get(_XSI_TYPE, "").rsplit(":", 1)[-1] == "Device_t"
            )
        elif path == _LAP:
            self.segments += 1
            if self.segments > MAX_SEGMENTS:
                raise GPXLimitError
            start = attributes.get("StartTime")
            self.activities[-1].laps.append(
                TCXLap(_instant_us(start) if start else None)
            )
        elif path == _TRACK and self.sensor_ordinal == len(self.activities) - 1:
            self.activities[-1].laps[-1].sensor_tracks.append([])
        elif path == _POINT:
            self.points += 1
            if self.points > MAX_POINTS:
                raise GPXLimitError
            self.point = ET.TreeBuilder()
            self.point.start(tag, attributes)
        elif path in ((_ROOT, _NS + "Courses"), (_ROOT, _NS + "Workouts")):
            self.unsupported = True
        self.text.clear()
        self.text_length = 0

    def data(self, text: str) -> None:
        path = tuple(self.path)
        if self.device_creator and path == _DEVICE_NAME:
            remaining = _MAX_DEVICE_NAME - self.text_length
            if remaining > 0:
                self.text.append(text[:remaining])
                self.text_length += len(text)
            return
        self.text_length += len(text)
        if self.text_length > 4096 and (
            self.point is not None or self._summary_field(path)
        ):
            raise GPXLimitError
        if self.point is not None:
            self.point.data(text)
        elif self._summary_field(path):
            self.text.append(text)

    def _summary_field(self, path: tuple[str, ...]) -> bool:
        return path in (
            (*_ACTIVITY, _NS + "Id"),
            (*_LAP, _NS + "DistanceMeters"),
            (*_LAP, _NS + "TotalTimeSeconds"),
        ) or (
            self.sensor_ordinal == len(self.activities) - 1
            and (path in _LAP_SENSORS or _detail_field(path) is not None)
        )

    def end(self, tag: str) -> None:
        path = tuple(self.path)
        self.path.pop()
        if self.point is not None:
            self.point.end(tag)
            if path == _POINT:
                self._read_point(self.point.close())
                self.point = None
        elif path == _TRACK:
            self.track = None
        elif self.device_creator and path == _DEVICE_NAME:
            name = " ".join("".join(self.text).split())
            self.activities[-1].device_name = name or None
        elif self._summary_field(path):
            value = "".join(self.text).strip()
            activity = self.activities[-1]
            if sensor := _LAP_SENSORS.get(path):
                try:
                    number = _number(value)
                except GPXError, ValueError:
                    return
                if number is not None and (sensor[0] != "heartRate" or number > 0):
                    activity.laps[-1].sensor_summary[sensor] = number
                return
            if key := _detail_field(path):
                number = _optional_number(value, signed=key == "average_temperature_c")
                if number is not None:
                    summary = (
                        activity.laps[-1].detail_summary
                        if path[: len(_LAP)] == _LAP
                        else activity.detail_summary
                    )
                    summary[key] = number
                return
            if not value:
                raise GPXError
            if path[:-1] == _ACTIVITY:
                activity.start_us = _instant_us(value)
            elif tag == _NS + "DistanceMeters":
                activity.laps[-1].distance_m = _number(value)
            else:
                duration = _number(value)
                if duration is not None and duration > 3155760000:
                    raise GPXError
                activity.laps[-1].duration_s = duration

    def _read_point(self, node: ET.Element) -> None:
        activity = self.activities[-1]
        timestamp = node.findtext(_NS + "Time")
        instant = _instant_us(timestamp.strip()) if timestamp else None
        if instant is not None:
            if activity.start_us is None:
                activity.start_us = instant
            activity.last_sample_us = instant
        sensors: dict[str, float] = {}
        collect_sensors = self.sensor_ordinal == len(self.activities) - 1
        for key, path in (
            ("distance", _NS + "DistanceMeters"),
            ("elevation", _NS + "AltitudeMeters"),
            ("heartRate", f"{_NS}HeartRateBpm/{_NS}Value"),
            ("cadence", _NS + "Cadence"),
            ("cadence", f"{_NS}Extensions/{_EXT}TPX/{_EXT}RunCadence"),
            ("power", f"{_NS}Extensions/{_EXT}TPX/{_EXT}Watts"),
            ("speed", f"{_NS}Extensions/{_EXT}TPX/{_EXT}Speed"),
        ):
            value = _number(node.findtext(path), signed=key == "elevation")
            if value is not None and (key != "heartRate" or value > 0):
                activity.measurements.add(key)
                if collect_sensors and key in _SENSOR_KEYS:
                    sensors.setdefault(key, value)
        if collect_sensors:
            for path in _TEMPERATURE_PATHS:
                temperature = _optional_number(node.findtext(path), signed=True)
                if temperature is not None:
                    sensors["temperature"] = temperature
                    break
        position = node.find(_NS + "Position")
        if position is None:
            if collect_sensors:
                activity.laps[-1].sensor_tracks[-1].append((instant, sensors, None))
            # Missing positions break geometry rather than connecting across a gap.
            self.track = None
            return
        latitude = _number(position.findtext(_NS + "LatitudeDegrees"), signed=True)
        longitude = _number(position.findtext(_NS + "LongitudeDegrees"), signed=True)
        if latitude is None or longitude is None:
            raise GPXError
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise GPXError
        if collect_sensors:
            activity.laps[-1].sensor_tracks[-1].append(
                (instant, sensors, (latitude, longitude))
            )
        if self.track is None:
            self.segments += 1
            if self.segments > MAX_SEGMENTS:
                raise GPXLimitError
            self.track = []
            activity.laps[-1].tracks.append(self.track)
        self.track.append(
            Point(
                latitude,
                longitude,
                _number(node.findtext(_NS + "AltitudeMeters"), signed=True),
                instant,
            )
        )

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise GPXError

    def close(self) -> list[TCXActivity]:
        if not self.activities:
            if self.unsupported:
                raise TCXUnsupported
            raise GPXError
        if any(not activity.laps for activity in self.activities):
            raise GPXError
        return self.activities


def parse_tcx(
    content: bytes, *, sensor_ordinal: int | None = None
) -> list[TCXActivity]:
    """Parse TCX v2 without resolving entities or external resources."""
    if len(content) > MAX_GPX_BYTES:
        raise GPXLimitError
    parser = ET.XMLParser(target=_TCXReader(sensor_ordinal))
    try:
        for offset in range(0, len(content), 64 * 1024):
            parser.feed(content[offset : offset + 64 * 1024])
        return cast(list[TCXActivity], parser.close())
    except GPXError:
        raise
    except ET.ParseError, ValueError, OverflowError, LookupError:
        raise GPXError from None


def _sample_average(values: list[float]) -> float:
    # Normalize first so even finite values near the float limit cannot overflow.
    scale = max(map(abs, values))
    return (
        scale * (fsum(value / scale for value in values) / len(values))
        if scale
        else 0.0
    )


def _chart_series(
    tracks: list[list[SensorSample]], key: str, origin_us: int
) -> SensorSeries:
    samples: list[tuple[int, float, float, SensorCoordinate]] = []
    values_seen: list[float] = []
    run = 0
    for track in tracks:
        previous = None
        missing_heart_rate = False
        for instant, values, coordinate in track:
            value = values.get(key)
            if value is not None:
                values_seen.append(value)
            if instant is None:
                previous = None
                continue
            if value is None:
                if key == "heartRate":
                    missing_heart_rate = True
                else:
                    previous = None
                continue
            # A brief heart-rate dropout can join the measured endpoints.
            # Keep the samples and summaries free of invented measurements.
            maximum_gap = (
                _MAX_HEART_RATE_DROPOUT_US if missing_heart_rate else _MAX_CHART_GAP_US
            )
            if previous is None or not 0 < instant - previous <= maximum_gap:
                run += 1
            samples.append((run, (instant - origin_us) / 1e6, value, coordinate))
            previous = instant
            missing_heart_rate = False

    if len(samples) > _MAX_CHART_POINTS:
        # Keep each bucket's extremes in recording order and retain run IDs so
        # reducing the payload cannot draw lines across unrecorded intervals.
        bucket_count = (_MAX_CHART_POINTS - 2) // 2
        bucket_size = ceil((len(samples) - 2) / bucket_count)
        reduced = [samples[0]]
        for offset in range(1, len(samples) - 1, bucket_size):
            bucket = samples[offset : min(offset + bucket_size, len(samples) - 1)]
            indices = range(len(bucket))
            lowest = min(indices, key=lambda index: bucket[index][2])
            highest = max(indices, key=lambda index: bucket[index][2])
            reduced.extend(bucket[index] for index in sorted({lowest, highest}))
        reduced.append(samples[-1])
        samples = reduced
    series: SensorSeries = {"paths": []}
    if not values_seen:
        return series
    series["average"] = _sample_average(values_seen)
    series["maximum"] = max(values_seen)
    coordinates = []
    for _, path in groupby(samples, key=lambda sample: sample[0]):
        points = list(path)
        series["paths"].append([(seconds, value) for _, seconds, value, _ in points])
        coordinates.append([coordinate for _, _, _, coordinate in points])
    if any(coordinate is not None for path in coordinates for coordinate in path):
        series["coordinates"] = coordinates
    return series


def _lap_average(laps: list[TCXLap], averages: list[float | None]) -> float | None:
    if len(averages) == 1:
        return averages[0]
    durations = [lap.duration_s for lap in laps]
    if any(value is None for value in averages) or any(
        seconds is None or seconds <= 0 for seconds in durations
    ):
        return None
    values = cast(list[float], averages)
    weights = cast(list[float], durations)
    duration = fsum(weights)
    scale = max(map(abs, values))
    if scale == 0:
        return 0.0
    ratio = fsum(
        value / scale * (weight / duration)
        for value, weight in zip(values, weights, strict=True)
    )
    return scale * max(-1.0, min(1.0, ratio))


def _calorie_total(activity: TCXActivity, key: str) -> float | None:
    if key in activity.detail_summary:
        return activity.detail_summary[key]
    # The standard lap Calories field is the recorded energy for the lap.
    # An explicit total takes precedence. Missing laps cannot count as zero.
    calories = [
        lap.detail_summary.get(
            key,
            lap.detail_summary.get("recorded_calories")
            if key == "total_calories"
            else None,
        )
        for lap in activity.laps
    ]
    if any(value is None for value in calories):
        return None
    total = sum(cast(list[float], calories))
    return total if isfinite(total) else None


def tcx_details(content: bytes, ordinal: int) -> TCXDetails:
    """Summarize one saved recording, including samples without a GPS position."""
    activities = parse_tcx(content, sensor_ordinal=ordinal)
    if not 0 <= ordinal < len(activities):
        raise GPXError
    return recording_details(activities[ordinal])


def recording_details(activity: TCXActivity) -> TCXDetails:
    """Summarize the common recording model for activity details."""
    tracks = [track for lap in activity.laps for track in lap.sensor_tracks]
    instants = [
        instant for track in tracks for instant, _, _ in track if instant is not None
    ]
    origin = min(instants, default=0)
    if activity.start_us is not None and instants:
        origin = min(origin, activity.start_us)
    sensors: dict[str, SensorSeries] = {}
    sources: dict[str, str] = {}
    for key in _SENSOR_KEYS:
        summary = _chart_series(tracks, key, origin)
        if "average" in summary:
            sensors[key] = summary
            sources[f"{key}.average"] = "samples"
            sources[f"{key}.maximum"] = "samples"
            continue
        lap_averages = [
            lap.sensor_summary.get((key, "average")) for lap in activity.laps
        ]
        if (average := _lap_average(activity.laps, lap_averages)) is not None:
            summary["average"] = average
            sources[f"{key}.average"] = (
                "recorded" if len(activity.laps) == 1 else "lap_summaries"
            )
        peaks = [
            lap.sensor_summary[key, "maximum"]
            for lap in activity.laps
            if (key, "maximum") in lap.sensor_summary
        ]
        if peaks:
            summary["maximum"] = max(peaks)
            sources[f"{key}.maximum"] = (
                "recorded" if len(peaks) == 1 else "lap_summaries"
            )
        if "average" in summary or "maximum" in summary:
            sensors[key] = summary
    laps: list[LapDetails] = []
    for number, lap in enumerate(activity.laps, start=1):
        row: LapDetails = {"number": number}
        if lap.distance_m is not None:
            row["distance_m"] = lap.distance_m
        if lap.duration_s is not None:
            row["elapsed_us"] = round(lap.duration_s * 1e6)
        averages = {}
        for key in _SENSOR_KEYS:
            values = [
                sample[key]
                for track in lap.sensor_tracks
                for _, sample, _ in track
                if key in sample
            ]
            if (average := lap.sensor_summary.get((key, "average"))) is not None:
                averages[key] = average
            elif values:
                averages[key] = _sample_average(values)
        if averages:
            row["averages"] = averages
        laps.append(row)
    details: TCXDetails = {
        "duration_s": (max(instants, default=origin) - origin) / 1e6,
        "sensors": sensors,
        "laps": laps,
    }
    if instants:
        details["time_origin_us"] = origin
    if activity.timer_intervals_us:
        details["timer_intervals_us"] = activity.timer_intervals_us
        details["timer_duration_s"] = (
            activity.timer_duration_s
            if activity.timer_duration_s is not None
            else sum(stop - start for start, stop in activity.timer_intervals_us) / 1e6
        )
    elif intervals := sensor_recording_intervals(instants):
        details["chart_intervals_us"] = intervals
    if activity.device_name:
        details["device_name"] = activity.device_name
    if (active := _calorie_total(activity, "active_calories")) is not None:
        details["active_calories"] = active
        sources["active_calories"] = (
            "recorded"
            if "active_calories" in activity.detail_summary or len(activity.laps) == 1
            else "lap_summaries"
        )
    if (total := _calorie_total(activity, "total_calories")) is not None:
        details["total_calories"] = total
        sources["total_calories"] = (
            "recorded"
            if "total_calories" in activity.detail_summary or len(activity.laps) == 1
            else "lap_summaries"
        )
        resting = activity.resting_calories_estimate
        if active is None and resting is not None and resting <= total:
            details["estimated_active_calories"] = total - resting
            sources["estimated_active_calories"] = "estimate"
    reported_top_speed = activity.detail_summary.get("reported_top_speed_mps")
    if reported_top_speed is None:
        lap_top_speeds = [
            lap.detail_summary["reported_top_speed_mps"]
            for lap in activity.laps
            if "reported_top_speed_mps" in lap.detail_summary
        ]
        if lap_top_speeds and len(lap_top_speeds) == len(activity.laps):
            reported_top_speed = max(lap_top_speeds)
    if reported_top_speed is not None:
        details["reported_top_speed_mps"] = reported_top_speed
        sources["reported_top_speed_mps"] = (
            "recorded"
            if "reported_top_speed_mps" in activity.detail_summary
            or len(activity.laps) == 1
            else "lap_summaries"
        )
    temperature_series = _chart_series(tracks, "temperature", origin)
    if temperature_series["paths"]:
        sensors["temperature"] = temperature_series
    temperature = activity.detail_summary.get("average_temperature_c")
    temperature_source = "recorded"
    if temperature is None:
        temperature = temperature_series.get("average")
        temperature_source = "samples"
    if temperature is None:
        lap_averages = [
            lap.detail_summary.get("average_temperature_c") for lap in activity.laps
        ]
        temperature = _lap_average(activity.laps, lap_averages)
        temperature_source = "recorded" if len(activity.laps) == 1 else "lap_summaries"
    if temperature is not None:
        details["average_temperature_c"] = temperature
        sources["average_temperature_c"] = temperature_source
    if sources:
        details["measurement_sources"] = sources
    return details
