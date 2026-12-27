"""Read Garmin TCX v2 activities from bounded XML without inventing GPS points."""

from dataclasses import dataclass, field
from math import isfinite
from typing import cast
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

MAX_TCX_ACTIVITIES = 32
_NS = "{http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2}"
_EXT = "{http://www.garmin.com/xmlschemas/ActivityExtension/v2}"
_ROOT = _NS + "TrainingCenterDatabase"
_ACTIVITY = (_ROOT, _NS + "Activities", _NS + "Activity")
_LAP = (*_ACTIVITY, _NS + "Lap")
_TRACK = (*_LAP, _NS + "Track")
_POINT = (*_TRACK, _NS + "Trackpoint")


class TCXUnsupported(GPXError):
    """The TCX document contains courses or workouts instead of recordings."""


@dataclass(slots=True)
class TCXLap:
    """Recorded lap summaries and the geometry from its tracks."""

    start_us: int | None
    tracks: list[list[Point]] = field(default_factory=list)
    distance_m: float | None = None
    duration_s: float | None = None


@dataclass(slots=True)
class TCXActivity:
    """A recording may have timed samples or lap summaries without geometry."""

    sport: str | None
    start_us: int | None = None
    last_sample_us: int | None = None
    laps: list[TCXLap] = field(default_factory=list)
    measurements: set[str] = field(default_factory=set)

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


class _TCXReader:
    """Retain at most one XML trackpoint tree at a time."""

    def __init__(self) -> None:
        self.path: list[str] = []
        self.elements = self.points = self.segments = 0
        self.activities: list[TCXActivity] = []
        self.point: ET.TreeBuilder | None = None
        self.text: list[str] = []
        self.text_length = 0
        self.track: list[Point] | None = None
        self.unsupported = False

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
        elif path == _LAP:
            self.segments += 1
            if self.segments > MAX_SEGMENTS:
                raise GPXLimitError
            start = attributes.get("StartTime")
            self.activities[-1].laps.append(
                TCXLap(_instant_us(start) if start else None)
            )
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
        self.text_length += len(text)
        if self.text_length > 4096 and (
            self.point is not None or self._summary_field(tuple(self.path))
        ):
            raise GPXLimitError
        if self.point is not None:
            self.point.data(text)
        elif self._summary_field(tuple(self.path)):
            self.text.append(text)

    @staticmethod
    def _summary_field(path: tuple[str, ...]) -> bool:
        return path in (
            (*_ACTIVITY, _NS + "Id"),
            (*_LAP, _NS + "DistanceMeters"),
            (*_LAP, _NS + "TotalTimeSeconds"),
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
        elif self._summary_field(path):
            value = "".join(self.text).strip()
            if not value:
                raise GPXError
            activity = self.activities[-1]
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
        for key, path in (
            ("distance", _NS + "DistanceMeters"),
            ("elevation", _NS + "AltitudeMeters"),
            ("heartRate", f"{_NS}HeartRateBpm/{_NS}Value"),
            ("cadence", _NS + "Cadence"),
            ("cadence", f"{_NS}Extensions/{_EXT}TPX/{_EXT}RunCadence"),
            ("power", f"{_NS}Extensions/{_EXT}TPX/{_EXT}Watts"),
            ("speed", f"{_NS}Extensions/{_EXT}TPX/{_EXT}Speed"),
        ):
            if _number(node.findtext(path), signed=key == "elevation") is not None:
                activity.measurements.add(key)
        position = node.find(_NS + "Position")
        if position is None:
            # Missing positions break geometry rather than connecting across a gap.
            self.track = None
            return
        latitude = _number(position.findtext(_NS + "LatitudeDegrees"), signed=True)
        longitude = _number(position.findtext(_NS + "LongitudeDegrees"), signed=True)
        if latitude is None or longitude is None:
            raise GPXError
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise GPXError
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


def parse_tcx(content: bytes) -> list[TCXActivity]:
    """Parse TCX v2 without resolving entities or external resources."""
    if len(content) > MAX_GPX_BYTES:
        raise GPXLimitError
    parser = ET.XMLParser(target=_TCXReader())
    try:
        for offset in range(0, len(content), 64 * 1024):
            parser.feed(content[offset : offset + 64 * 1024])
        return cast(list[TCXActivity], parser.close())
    except GPXError:
        raise
    except ET.ParseError, ValueError, OverflowError, LookupError:
        raise GPXError from None
