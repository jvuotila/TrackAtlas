"""Bounded GPX 1.0 and 1.1 track parsing for synthetic import."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from math import isfinite
from re import compile
from typing import cast
from xml.etree import ElementTree as ET

MAX_GPX_BYTES = 16 * 1024 * 1024
MAX_POINTS = 150_000
MAX_SEGMENTS = 4_096
MAX_ELEMENTS = 600_000
MAX_DEPTH = 32
_MAX_FIELD_LENGTH = 4096
_XML_CHUNK_BYTES = 64 * 1024
_NAMESPACES = {
    "{http://www.topografix.com/GPX/1/0}": "1.0",
    "{http://www.topografix.com/GPX/1/1}": "1.1",
}
_CHILDREN = {
    "gpx": {"trk"},
    "trk": {"name", "trkseg"},
    "trkseg": {"trkpt"},
    "trkpt": {"ele", "time"},
}
_TEXT_FIELDS = {"name", "ele", "time"}
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def recorded_date(instant: int, zone: tzinfo) -> str:
    """Return the Home Assistant local date of a GPX sample."""
    value = _EPOCH + timedelta(microseconds=instant)
    try:
        return value.astimezone(zone).date().isoformat()
    except OverflowError:
        return value.date().isoformat()


_TIMESTAMP = compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))"
)


class GPXError(ValueError):
    """The input is invalid or exceeds the supported GPX limits."""


class GPXLimitError(GPXError):
    """A GPX file exceeded the parser's resource limits."""


@dataclass(frozen=True, slots=True)
class Point:
    """One recorded point with optional measurements."""

    latitude: float
    longitude: float
    elevation_m: float | None
    recorded_at_us: int | None


@dataclass(frozen=True, slots=True)
class ParsedGPX:
    """Tracks contain ordered segments, which contain ordered points."""

    name: str | None
    tracks: list[list[list[Point]]]


def _instant_us(timestamp: str) -> int:
    if not _TIMESTAMP.fullmatch(timestamp):
        raise GPXError
    return (datetime.fromisoformat(timestamp) - _EPOCH) // timedelta(microseconds=1)


class _TrackReader:
    """Build normalized tracks directly from XML events, without an XML tree."""

    def __init__(self) -> None:
        self.namespace = ""
        self.path: list[str] = []
        self.elements = 0
        self.point_count = 0
        self.segment_count = 0
        self.tracks: list[list[list[Point]]] = []
        self.name: str | None = None
        self._track_has_name = False
        self._field_text: list[str] = []
        self._field_length = 0
        self._measurements: dict[str, str] = {}
        self._coordinates = (0.0, 0.0)

    def start(self, tag: str, attrs: dict[str, str]) -> None:
        self.elements += 1
        if len(self.path) >= MAX_DEPTH or self.elements > MAX_ELEMENTS:
            raise GPXLimitError
        if not self.path:
            self.namespace = tag.removesuffix("gpx")
            if (
                tag != self.namespace + "gpx"
                or self.namespace not in _NAMESPACES
                or attrs.get("version") != _NAMESPACES[self.namespace]
            ):
                raise GPXError
            self.path.append("gpx")
            return

        parent = self.path[-1]
        if parent in _TEXT_FIELDS:
            raise GPXError
        local = tag.removeprefix(self.namespace)
        if not tag.startswith(self.namespace) or local not in _CHILDREN.get(parent, ()):
            # An extension and all of its descendants are outside the track model.
            self.path.append("")
            return
        self.path.append(local)
        if local == "trk":
            self.tracks.append([])
            self._track_has_name = False
        elif local == "trkseg":
            self.segment_count += 1
            if self.segment_count > MAX_SEGMENTS:
                raise GPXLimitError
            self.tracks[-1].append([])
        elif local == "trkpt":
            self.point_count += 1
            if self.point_count > MAX_POINTS:
                raise GPXLimitError
            latitude, longitude = float(attrs["lat"]), float(attrs["lon"])
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise GPXError
            self._coordinates = (latitude, longitude)
            self._measurements.clear()
        elif local in _TEXT_FIELDS:
            self._field_text.clear()
            self._field_length = 0

    def data(self, text: str) -> None:
        if self.path and self.path[-1] in _TEXT_FIELDS:
            self._field_length += len(text)
            if self._field_length > _MAX_FIELD_LENGTH:
                raise GPXLimitError
            self._field_text.append(text)

    def end(self, tag: str) -> None:
        local = self.path.pop()
        if local in _TEXT_FIELDS:
            value = "".join(self._field_text).strip()
            if local == "name":
                if self._track_has_name:
                    raise GPXError
                self._track_has_name = True
                if self.name is None and value:
                    self.name = value
            else:
                if local in self._measurements or not value:
                    raise GPXError
                self._measurements[local] = value
        elif local == "trkpt":
            elevation = self._measurements.get("ele")
            elevation_m = float(elevation) if elevation is not None else None
            if elevation_m is not None and not isfinite(elevation_m):
                raise GPXError
            timestamp = self._measurements.get("time")
            instant = _instant_us(timestamp) if timestamp is not None else None
            self.tracks[-1][-1].append(Point(*self._coordinates, elevation_m, instant))
        elif (local == "trkseg" and not self.tracks[-1][-1]) or (
            local == "trk" and not self.tracks[-1]
        ):
            raise GPXError

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        """Reject DTDs before processing any entities from the document."""
        raise GPXError

    def close(self) -> ParsedGPX:
        if not self.tracks:
            raise GPXError
        return ParsedGPX(self.name, self.tracks)


def parse_gpx(content: bytes) -> ParsedGPX:
    """Read GPX from memory without constructing an XML tree or resolving URLs."""
    if not content:
        raise GPXError
    if len(content) > MAX_GPX_BYTES:
        raise GPXLimitError
    reader = _TrackReader()
    parser = ET.XMLParser(target=reader)
    try:
        # Keep parser feeds small, including when a file contains large extensions.
        for offset in range(0, len(content), _XML_CHUNK_BYTES):
            parser.feed(content[offset : offset + _XML_CHUNK_BYTES])
        return cast(ParsedGPX, parser.close())
    except GPXError:
        raise
    except (ET.ParseError, ValueError, OverflowError, LookupError):
        raise GPXError from None
