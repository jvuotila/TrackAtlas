"""Canonical fingerprints for fully timed normalized GPX samples."""

from collections.abc import Iterable
from hashlib import sha256
from struct import Struct

from .gpx import Point

FINGERPRINT_VERSION = 1
_POINT = Struct(">IIIqdd?d")
type IndexedPoint = tuple[int, int, int, Point]


def fingerprint_gpx(points: Iterable[IndexedPoint]) -> bytes | None:
    """Hash ordered geometry and measurements only when the times are reliable."""
    digest = sha256(b"TrackAtlas normalized GPX v1\0")
    first = previous = None
    for track_index, segment_index, point_index, point in points:
        instant = point.recorded_at_us
        if instant is None or (previous is not None and instant < previous):
            return None
        if first is None:
            first = instant
        previous = instant
        # Canonicalize signed zero and distinguish missing from zero elevation.
        digest.update(
            _POINT.pack(
                track_index,
                segment_index,
                point_index,
                instant,
                point.latitude or 0.0,
                point.longitude or 0.0,
                point.elevation_m is not None,
                point.elevation_m or 0.0,
            )
        )
    return digest.digest() if previous != first else None
