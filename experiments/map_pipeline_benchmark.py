"""Measure the private map pipeline with generated GPX in a temporary vault."""

from argparse import ArgumentParser
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from json import dumps
from math import sin
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from custom_components.trackatlas import storage
from custom_components.trackatlas.activity_query import activity_speeds, library_map
from custom_components.trackatlas.road_matching import road_source, save_road_matches
from custom_components.trackatlas.storage import create_vault, import_gpx, open_vault

OWNER = "syntheticbenchmark"
PASSPHRASE = "synthetic map benchmark passphrase"


def synthetic_gpx(track: int, points: int) -> bytes:
    """Generate uneven, dated geometry across two disjoint map regions."""
    anchor = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=track)
    longitude = 24.0 if track % 4 == 0 else 28.0
    segments = []
    for start in range(0, points, 250):
        segment = []
        for index in range(start, min(points, start + 250)):
            latitude = 61 + track * 0.001 + sin(index / 20) * 0.01
            lon = longitude + index * 0.00015
            instant = anchor + timedelta(seconds=index)
            segment.append(
                f'<trkpt lat="{latitude:.7f}" lon="{lon:.7f}">'
                f"<time>{instant.isoformat()}</time></trkpt>"
            )
        segments.append("<trkseg>" + "".join(segment) + "</trkseg>")
    start_tag = '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1"><trk>'
    return (start_tag + "".join(segments) + "</trk></gpx>").encode()


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--tracks", type=int, default=24)
    parser.add_argument("--points", type=int, default=1_000)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--fallback", action="store_true", help="Disable the R*Tree.")
    parser.add_argument(
        "--road-matches",
        action="store_true",
        help="Use synthetic matched paths derived from each generated segment.",
    )
    parser.add_argument(
        "--legacy-overview",
        action="store_true",
        help="Clear imported overviews before the first map request.",
    )
    args = parser.parse_args()
    if args.fallback:
        storage.install_spatial_index = lambda connection: None
    if args.tracks < 1 or args.points < 2 or args.repeats < 1:
        parser.error("Provide at least one track, two points and one repeat.")

    with TemporaryDirectory(prefix="trackatlas-bench-") as root:
        vault = Path(root) / "vault"
        create_vault(vault, OWNER, PASSPHRASE)
        with closing(open_vault(vault, OWNER, PASSPHRASE)) as db:
            measurements: dict[str, list[float]] = {}

            def record(name: str, started: float) -> None:
                measurements.setdefault(name, []).append(perf_counter() - started)

            for track in range(args.tracks):
                content = synthetic_gpx(track, args.points)
                started = perf_counter()
                import_gpx(db, f"synthetic-{track}.gpx", content)
                record("Import per file", started)

            if args.road_matches:
                activity_ids = db.execute(
                    "SELECT activity_id FROM activity_source"
                ).fetchall()
                for (activity_id,) in activity_ids:
                    paths = road_source(db, activity_id)
                    matches = {key: [points] for key, points in paths.items()}
                    assert save_road_matches(db, activity_id, "auto", matches)

            has_rtree = bool(
                db.execute(
                    "SELECT 1 FROM sqlite_temp_schema WHERE name = 'segment_rtree'"
                ).fetchone()
            )
            if args.legacy_overview:
                with db:
                    db.execute("DELETE FROM activity_overview")
            activity_id = db.execute(
                "SELECT activity_id FROM activity_source ORDER BY rowid DESC LIMIT 1"
            ).fetchone()[0]
            filters = {
                "groups": {"category": [], "equipment": [], "tag": []},
                "missing": frozenset(),
                "search": None,
                "rating": None,
                "favorite": False,
                "period": "all",
                "anchor": None,
                "start": None,
                "end": None,
            }
            today = date(2026, 12, 21)
            previous = None
            previous_speed = None
            for attempt in range(args.repeats + 1):
                started = perf_counter()
                import_gpx(db, "synthetic-duplicate.gpx", content)
                record("Exact duplicate", started)
                started = perf_counter()
                overview = library_map(
                    db, filters, UTC, today, False, use_road_matches=args.road_matches
                )
                record("Overview repeats" if attempt else "Overview first", started)
                if previous is not None:
                    assert overview == previous
                previous = overview
                started = perf_counter()
                detail = library_map(
                    db,
                    filters,
                    UTC,
                    today,
                    False,
                    (61, 24, 8, 8),
                    use_road_matches=args.road_matches,
                )
                record("Buffered viewport", started)
                started = perf_counter()
                speed = activity_speeds(db, activity_id)
                record("Speed card warm" if attempt else "Speed card cold", started)
                if previous_speed is not None:
                    assert speed == previous_speed
                previous_speed = speed
                started = perf_counter()
                library_map(db, filters, UTC, today, False, speed_bounds=True)
                record("Speed bounds warm" if attempt else "Speed bounds cold", started)
                started = perf_counter()
                payload = dumps(overview).encode()
                record("Overview JSON serialization", started)

            print(f"{args.tracks} synthetic tracks × {args.points} vertices")
            print(f"R*Tree enabled: {has_rtree}")
            print(f"Road-matched paths: {args.road_matches}")
            print(f"Overview JSON: {len(payload):,} bytes")
            print(f"Overview routes: {len(overview['routes'])}")
            print(f"Viewport routes: {len(detail['routes'])}")
            for name, elapsed in measurements.items():
                print(f"{name:28} {median(elapsed) * 1_000:9.2f} ms")


if __name__ == "__main__":
    main()
