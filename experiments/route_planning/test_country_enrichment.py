"""Nationwide reconciliation: genuine local index, seams and checkpoints."""

import gzip
import json
import sqlite3
from contextlib import closing

import pytest

from experiments.route_planning import run_country_enrichment as country
from experiments.route_planning.road_enrichment import LocalProjection, reconcile


def line(identifier, coordinates, **properties):
    return {
        "type": "Feature",
        "id": identifier,
        "properties": properties,
        "geometry": {"type": "LineString", "coordinates": coordinates},
    }


def test_fixed_grid_covers_finland_and_samples():
    regions = list(country.regions())
    assert len(regions) == 1170
    assert len(set(regions)) == len(regions)
    assert regions[0][:2] == country.BOUNDS[:2]
    assert regions[-1][2:] == country.BOUNDS[2:]
    assert country.SAMPLE_REGIONS <= {bounds[:2] for bounds in regions}


def test_country_seams_count_crossing_and_boundary_roads_once():
    west = (24.0, 60.0, 24.5, 60.25)
    east = (24.5, 60.0, 25.0, 60.25)
    roads = [
        line("crossing", [[24.499, 60.125], [24.501, 60.125]], highway="road"),
        line("boundary", [[24.5, 60.13], [24.5, 60.131]], highway="road"),
    ]
    reports = [reconcile(roads, {}, bounds=b)[0] for b in (west, east)]
    overall, _ = reconcile(roads, {}, bounds=(24.0, 60.0, 25.0, 60.25))
    assert sum(r["road_length_km"]["total"] for r in reports) == pytest.approx(
        overall["road_length_km"]["total"], abs=0.001
    )
    assert reports[0]["road_length_km"]["total"] < 0.06


def test_parallel_road_across_northern_seam_remains_ambiguous():
    bounds = (27.0, 68.75, 27.5, 69.0)
    projection = LocalProjection(bounds)
    north = projection.project([27.0, 69.0])[1]

    def coords(y):
        return [projection.geographic((100, y)), projection.geographic((200, y))]

    roads = [
        line("inside", coords(north - 2), highway="road"),
        line("outside", coords(north + 2), highway="road"),
    ]
    layers = {"surface": [line("source", coords(north), arvo=3)]}
    report, features = reconcile(roads, layers, bounds=bounds)
    assert report["source_matching_km"]["surface"] == {"ambiguous": 0.1}
    assert features == []


def test_compact_candidates_keep_raw_properties_and_join_only_contiguous_lines():
    bounds = (27.0, 68.75, 27.5, 69.0)
    projection = LocalProjection(bounds)
    coords = [projection.geographic((100, 100)), projection.geographic((200, 100))]
    roads = [line("road", coords, highway="road")]
    sources = {"surface": [line("source", coords, arvo=3)]}
    report, features = reconcile(roads, sources, bounds=bounds, compact=True)
    assert report["road_length_km"]["candidate_unpaved"] == 0.1
    assert len(features) == 1
    assert features[0]["properties"]["supplemental"]["surface"]["id"] == "source"
    assert len(features[0]["geometry"]["coordinates"]) > 2


def make_index(tmp_path, roads):
    seq = tmp_path / "roads.geojsonseq"
    seq.write_bytes(
        b"".join(b"\x1e" + json.dumps(road).encode() + b"\n" for road in roads)
    )
    index = tmp_path / "roads.sqlite"
    assert country.build_road_index(seq, index) == len(roads)
    return index


def test_index_resume_and_candidate_checksum(tmp_path, monkeypatch):
    bounds = (24.5, 60.75, 25.0, 61.0)
    coordinates = [[24.6, 60.8], [24.601, 60.8]]
    roads = [
        line("road", coordinates, highway="road"),
        line("elsewhere", [[28, 65], [28.01, 65]], highway="road"),
    ]
    index = make_index(tmp_path, roads)
    downloaded = []

    def fetch(collection, path, query_bounds, **kwargs):
        downloaded.append(collection)
        if collection == country.SOURCES["width"] and len(downloaded) == 2:
            raise OSError("temporary API failure")
        features = (
            [line("source", coordinates, arvo=3)]
            if collection == country.SOURCES["surface"]
            else []
        )
        path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
        return {
            "collection": collection,
            "bbox": query_bounds,
            **country.file_record(path),
        }

    monkeypatch.setattr(country, "fetch_collection", fetch)
    monkeypatch.setattr(country, "MIN_FREE_BYTES", 0)
    with closing(sqlite3.connect(index)) as conn:
        assert country.region_roads(conn, bounds) == [roads[0]]
        with pytest.raises(OSError):
            country.process_region(conn, bounds, tmp_path)
        region = tmp_path / country.region_id(bounds)
        assert not (region / "report.json").exists()
        report = country.process_region(conn, bounds, tmp_path)[0]
        assert downloaded.count(country.SOURCES["surface"]) == 1
        assert report["road_length_km"]["candidate_unpaved"] > 0
        candidate = region / "candidate.geojson.gz"
        with gzip.open(candidate, "rt") as stream:
            assert len(json.load(stream)["features"]) == 1
        assert country.process_region(conn, bounds, tmp_path) == [
            json.loads((region / "report.json").read_text())
        ]
        candidate.write_bytes(b"corrupt")
        with pytest.raises(ValueError, match="verification failed"):
            country.process_region(conn, bounds, tmp_path)


def test_empty_grid_cell_does_not_query_provider(tmp_path, monkeypatch):
    index = make_index(
        tmp_path, [line("road", [[24.6, 60.8], [24.601, 60.8]], highway="road")]
    )
    monkeypatch.setattr(country, "MIN_FREE_BYTES", 0)

    def no_fetch(*args, **kwargs):
        pytest.fail("empty regions must not request source data")

    monkeypatch.setattr(country, "fetch_collection", no_fetch)
    with closing(sqlite3.connect(index)) as conn:
        reports = country.process_region(conn, (30.0, 69.0, 30.5, 69.25), tmp_path)
    assert country.aggregate(reports)["empty_regions"] == 1


def test_region_limit_splits_without_counting_parent(tmp_path, monkeypatch):
    bounds = (24.5, 60.75, 25.0, 61.0)
    monkeypatch.setattr(country, "MIN_FREE_BYTES", 0)

    def roads(conn, region):
        if region == bounds:
            raise country.RegionCapacityError("too dense")
        return []

    monkeypatch.setattr(country, "region_roads", roads)
    reports = country.process_region(None, bounds, tmp_path)
    assert len(reports) == 4
    assert (tmp_path / country.region_id(bounds) / "split.json").is_file()
    assert not (tmp_path / country.region_id(bounds) / "report.json").exists()


def test_resume_only_migrates_exact_compatible_empty_crs_fix(tmp_path):
    old = {
        "osm_source": {"sha256": "public-fixture"},
        "bounds": list(country.BOUNDS),
        "code": country.PRE_EMPTY_CRS_FIX_CODE,
    }
    current = {
        **old,
        "code": {
            **old["code"],
            "run_enrichment_pilot.py": "fixed",
            "run_country_enrichment.py": "fixed-runner",
        },
    }
    manifest = tmp_path / "plan.json"
    manifest.write_text(json.dumps(old))
    country.ensure_plan(tmp_path, current)
    assert json.loads(manifest.read_text()) == current
    country.ensure_plan(tmp_path, current)

    for incompatible in (
        {**old, "osm_source": {"sha256": "changed"}},
        {**old, "code": {**old["code"], "run_enrichment_pilot.py": "unknown"}},
    ):
        manifest.write_text(json.dumps(incompatible))
        with pytest.raises(ValueError, match="processing version changed"):
            country.ensure_plan(tmp_path, current)
        assert json.loads(manifest.read_text()) == incompatible

    manifest.write_text(json.dumps(old))
    changed_algorithm = {
        **current,
        "code": {**current["code"], "road_enrichment.py": "changed"},
    }
    with pytest.raises(ValueError, match="processing version changed"):
        country.ensure_plan(tmp_path, changed_algorithm)
    assert json.loads(manifest.read_text()) == old
