"""Derive distance and elapsed duration from normalized GPX samples."""

from collections.abc import Iterable
from datetime import UTC, tzinfo
from math import isfinite
from typing import Literal, NamedTuple, TypedDict

from homeassistant.util.location import vincenty

from .fit import parse_fit
from .gpx import GPXError, Point, parse_gpx, recorded_date
from .tcx import TCXActivity, parse_tcx

ALGORITHM_VERSION = 1


class ActivityMetrics(NamedTuple):
    """Values stored in meters and integer UTC microseconds."""

    recorded_start_us: int | None
    recorded_end_us: int | None
    distance_m: float | None
    elapsed_us: int | None


def calculate_metrics(segments: Iterable[Iterable[Point]]) -> ActivityMetrics:
    """Sum geodesic legs inside segments and use recorded endpoints for elapsed time."""
    start = end = last_timestamp = None
    forward = True
    point_count = 0
    distance = None
    recoverable_distance = True

    for segment in segments:
        previous: Point | None = None
        for point in segment:
            end = point.recorded_at_us
            if point_count == 0:
                start = end
            point_count += 1
            if end is not None:
                if last_timestamp is not None and end < last_timestamp:
                    forward = False
                last_timestamp = end

            if previous is not None and recoverable_distance:
                # The HA distance wrapper caches coordinates. Use its uncached
                # WGS84 calculation so samples do not outlive the vault operation.
                leg_km = vincenty(
                    (previous.latitude, previous.longitude),
                    (point.latitude, point.longitude),
                )
                if leg_km is None:
                    # An unmeasurable leg must not silently shorten the route.
                    recoverable_distance = False
                    distance = None
                else:
                    distance = (distance or 0.0) + leg_km * 1000
            previous = point

    elapsed = None
    if point_count >= 2 and forward and start is not None and end is not None:
        elapsed = end - start
    return ActivityMetrics(start, end, distance, elapsed)


class GPXPreview(TypedDict):
    """Short-lived summary of a GPX file that has not been imported."""

    name: str | None
    tracks: int
    segments: int
    points: int
    distance_m: float | None
    elapsed_us: int | None
    gpx_year: str | None


def preview_gpx(content: bytes, zone: tzinfo) -> GPXPreview:
    """Parse and summarize a selected file without opening a database."""
    gpx = parse_gpx(content)
    segments = [segment for track in gpx.tracks for segment in track]
    metrics = calculate_metrics(segments)
    return {
        "name": gpx.name[:255] if gpx.name is not None else None,
        "tracks": len(gpx.tracks),
        "segments": len(segments),
        "points": sum(len(segment) for segment in segments),
        "distance_m": metrics.distance_m,
        "elapsed_us": metrics.elapsed_us,
        "gpx_year": (
            recorded_date(metrics.recorded_start_us, zone)[:4]
            if metrics.recorded_start_us is not None
            else None
        ),
    }


class TCXActivityPreview(GPXPreview):
    """Activity-level preview using declared laps and recognized measurements."""

    sport: str | None
    laps: int
    measurements: list[str]
    has_route: bool


class TCXPreview(TypedDict):
    """TCX preview includes each distinct activity in document order."""

    format: Literal["tcx", "fit"]
    activities: list[TCXActivityPreview]


def tcx_metrics(activity: TCXActivity) -> ActivityMetrics:
    """Use complete lap totals, falling back to recorded point metrics."""
    geometry = calculate_metrics(
        segment for track in activity.tracks for segment in track
    )
    starts = [lap.start_us for lap in activity.laps if lap.start_us is not None]
    start = activity.start_us
    if start is None:
        start = min(starts, default=geometry.recorded_start_us)
    end = activity.last_sample_us
    if end is not None and start is not None and end < start:
        end = None
    elapsed = end - start if start is not None and end is not None else None
    durations = [lap.duration_s for lap in activity.laps]
    if all(duration is not None for duration in durations):
        elapsed = round(
            sum(value for value in durations if value is not None) * 1_000_000
        )
    if end is None and start is not None and elapsed is not None:
        end = start + elapsed
    # Keep derived timestamps representable throughout the date/calendar views.
    if end is not None:
        try:
            recorded_date(end, UTC)
        except OverflowError:
            raise GPXError from None
    distances = [lap.distance_m for lap in activity.laps]
    distance = geometry.distance_m
    if all(value is not None for value in distances):
        distance = sum(value for value in distances if value is not None)
        if not isfinite(distance):
            raise GPXError
    if activity.recorded_elapsed_s is not None:
        elapsed = round(activity.recorded_elapsed_s * 1e6)
    if activity.recorded_distance_m is not None:
        distance = activity.recorded_distance_m
    return ActivityMetrics(start, end, distance, elapsed)


def preview_recording(
    content: bytes, zone: tzinfo, source_format: Literal["tcx", "fit"]
) -> TCXPreview:
    """Read each member, including indoor recordings, without mutating the vault."""
    result: TCXPreview = {"format": source_format, "activities": []}
    activities = parse_fit(content) if source_format == "fit" else parse_tcx(content)
    for activity in activities:
        tracks = activity.tracks
        segments = [segment for track in tracks for segment in track]
        metrics = tcx_metrics(activity)
        result["activities"].append(
            {
                "name": None,
                "tracks": len(tracks),
                "segments": len(segments),
                "points": sum(len(segment) for segment in segments),
                "distance_m": metrics.distance_m,
                "elapsed_us": metrics.elapsed_us,
                "gpx_year": (
                    recorded_date(metrics.recorded_start_us, zone)[:4]
                    if metrics.recorded_start_us is not None
                    else None
                ),
                "sport": activity.sport,
                "laps": len(activity.laps),
                "measurements": sorted(activity.measurements),
                "has_route": any(len(segment) > 1 for segment in segments),
            }
        )
    return result
