"""Bounded GPX 1.0 and 1.1 track parsing for the synthetic import workflow."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite
from re import compile
from xml.etree import ElementTree as ET

MAX_GPX_BYTES = 4 * 1024 * 1024
MAX_POINTS = 25_000
MAX_ELEMENTS = 150_000
MAX_DEPTH = 32
_NAMESPACES = {
    "{http://www.topografix.com/GPX/1/0}": "1.0",
    "{http://www.topografix.com/GPX/1/1}": "1.1",
}
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_TIMESTAMP = compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:0[0-9]|1[0-4]):[0-5][0-9])"
)


class GPXError(ValueError):
    """The input is invalid or exceeds the supported GPX limits."""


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


class _BoundedTree(ET.TreeBuilder):
    def __init__(self) -> None:
        super().__init__()
        self.depth = 0
        self.elements = 0

    def start(self, tag: str, attrs: dict[str, str]) -> ET.Element:
        self.depth += 1
        self.elements += 1
        if self.depth > MAX_DEPTH or self.elements > MAX_ELEMENTS:
            raise GPXError
        return super().start(tag, attrs)

    def end(self, tag: str) -> ET.Element:
        self.depth -= 1
        return super().end(tag)

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        """Reject DTDs before processing any entities from the document."""
        raise GPXError


def _optional_text(element: ET.Element, tag: str) -> str | None:
    children = element.findall(tag)
    if not children:
        return None
    if len(children) != 1 or len(children[0]) or children[0].text is None:
        raise GPXError
    return children[0].text.strip()


def _point(element: ET.Element, namespace: str) -> Point:
    latitude = float(element.attrib["lat"])
    longitude = float(element.attrib["lon"])
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise GPXError
    elevation = _optional_text(element, namespace + "ele")
    elevation_m = float(elevation) if elevation is not None else None
    if elevation_m is not None and not isfinite(elevation_m):
        raise GPXError
    timestamp = _optional_text(element, namespace + "time")
    recorded_at_us = None
    if timestamp is not None:
        # A recorded instant must have an explicit offset and time of day.
        if not _TIMESTAMP.fullmatch(timestamp):
            raise GPXError
        instant = datetime.fromisoformat(timestamp)
        recorded_at_us = (instant - _EPOCH) // timedelta(microseconds=1)
    return Point(latitude, longitude, elevation_m, recorded_at_us)


def parse_gpx(content: bytes) -> ParsedGPX:
    """Parse GPX track points from memory without resolving external resources."""
    if not 0 < len(content) <= MAX_GPX_BYTES:
        raise GPXError
    try:
        root = ET.fromstring(content, parser=ET.XMLParser(target=_BoundedTree()))
        namespace = root.tag.removesuffix("gpx")
        if (
            root.tag != namespace + "gpx"
            or namespace not in _NAMESPACES
            or root.get("version") != _NAMESPACES[namespace]
        ):
            raise GPXError

        tracks = []
        name = None
        point_count = 0
        for track in root.findall(namespace + "trk"):
            if name is None:
                name = _optional_text(track, namespace + "name") or None
            segments = []
            for segment in track.findall(namespace + "trkseg"):
                points = segment.findall(namespace + "trkpt")
                point_count += len(points)
                if not points or point_count > MAX_POINTS:
                    raise GPXError
                segments.append([_point(point, namespace) for point in points])
            if not segments:
                raise GPXError
            tracks.append(segments)
        if not tracks:
            raise GPXError
        return ParsedGPX(name, tracks)
    except ET.ParseError, KeyError, ValueError, OverflowError, LookupError:
        raise GPXError from None
