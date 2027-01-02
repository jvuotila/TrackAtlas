"""National enrichment package verification and publication tests."""

import gzip
import json
import sqlite3
import subprocess

import pytest
import yaml

from experiments.route_planning import run_country_digiroad as builder

BOUNDS = (24.5, 60.75, 25.0, 61.0)


def feature(original=None, surface=3, effective="unpaved"):
    return {
        "type": "Feature",
        "geometry": {
            "type": "LineString",
            "coordinates": [[24.6, 60.8], [24.7, 60.8]],
        },
        "properties": {
            "osm_id": "w123",
            "highway": "unclassified",
            "osm_surface": original,
            "osm_tracktype": None,
            "candidate_surface": effective,
            "supplemental": {
                "surface": {"properties": {"arvo": surface}},
                "width": {"properties": {"arvo": 450}},
                "condition": {"properties": {"kunto_lk_nro": 2}},
            },
        },
    }


@pytest.mark.parametrize(
    ("original", "surface", "effective", "change"),
    [
        (None, 3, "unpaved", "added"),
        ("asphalt", 3, "unknown", "conflict"),
        ("asphalt", 4, "paved", "unchanged"),
        (None, 4, "unknown", "unchanged"),
        ("gravel", 3, "unpaved", "unchanged"),
    ],
)
def test_surface_semantics(original, surface, effective, change):
    result = builder.flatten(feature(original, surface, effective), BOUNDS)
    p = result["properties"]
    assert p["surface_change"] == change
    assert p["candidate_surface"] == effective
    assert p["width_cm"] == 450
    assert p["condition"] == 2
    assert p["seasonal_code"] == ""
    assert p["matched_sources"] == "condition,surface,width"


def test_invalid_candidate_rejected():
    with pytest.raises(ValueError, match="reconciliation"):
        builder.flatten(feature(effective="paved"), BOUNDS)
    invalid = feature()
    invalid["geometry"]["coordinates"][-1] = [26.0, 60.8]
    with pytest.raises(ValueError, match="outside"):
        builder.flatten(invalid, BOUNDS)


def shard(root, features):
    root.mkdir(exist_ok=True)
    file = root / "candidate.geojson.gz"
    with gzip.open(file, "wt") as stream:
        json.dump({"type": "FeatureCollection", "features": features}, stream)
    report = {
        "status": "candidate",
        "bbox": list(BOUNDS),
        "sources": {
            name: {"collection": collection, "retrieved_at": "2026-12-29"}
            for name, collection in builder.SOURCES.items()
        },
        "candidate_features": len(features),
        "candidate": builder.file_record(file),
    }
    builder.write_json(root / "report.json", report)
    return report


def test_shard_validation_and_exact_merge(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "require_space", lambda _: None)
    root = tmp_path / builder.region_id(BOUNDS)
    second = feature()
    second["geometry"]["coordinates"] = [[24.7, 60.8], [24.8, 60.8]]
    third = feature()
    third["geometry"]["coordinates"] = [[24.81, 60.8], [24.82, 60.8]]
    report = shard(root, [feature(), second, third])
    leaves = list(builder.leaf_reports(tmp_path, BOUNDS))
    output = tmp_path / "roads.geojsonseq.gz"
    counts = builder.prepare_sequence(leaves, output)
    assert counts["input_features"] == 3
    assert counts["output_features"] == 2
    with gzip.open(output, "rt") as stream:
        rows = [json.loads(line) for line in stream]
    assert len(rows[0]["geometry"]["coordinates"]) == 3
    assert rows[1]["geometry"] == third["geometry"]
    assert report == leaves[0][1]
    (root / "candidate.geojson.gz").write_bytes(b"bad")
    with pytest.raises(ValueError, match="verification"):
        list(builder.leaf_reports(tmp_path, BOUNDS))


@pytest.mark.parametrize("fail", [False, True])
def test_publication_and_resume(tmp_path, monkeypatch, fail):
    source = tmp_path / "source"
    report = shard(source, [feature()])
    provenance = {"osm_source": {}, "sources": {}}
    monkeypatch.setattr(
        builder, "validate_source", lambda _: ([(source, report)], provenance)
    )
    monkeypatch.setattr(builder, "require_space", lambda _: None)
    work = tmp_path / "work"
    work.mkdir()
    cache = work / "map_cache"
    calls = []

    def run(command, **_):
        calls.append(command)
        if command[:2] == ["docker", "run"]:
            if "--network" in command:
                assert command[command.index("--network") + 1] == "none"
                (cache / "building.pmtiles").write_bytes(b"archive")
            else:
                with sqlite3.connect(cache / "building.gpkg") as conn:
                    conn.executescript("""
                        CREATE TABLE gpkg_geometry_columns (
                            table_name TEXT, geometry_type_name TEXT, srs_id INTEGER
                        );
                        INSERT INTO gpkg_geometry_columns
                            VALUES ('roads', 'LINESTRING', 4326);
                        CREATE TABLE roads (id INTEGER);
                        INSERT INTO roads VALUES (1);
                    """)

    def inspect(command, **_):
        if fail:
            raise subprocess.CalledProcessError(1, command)
        return '{"samples": []}'

    monkeypatch.setattr(builder.subprocess, "run", run)
    monkeypatch.setattr(builder.subprocess, "check_output", inspect)
    if fail:
        with pytest.raises(subprocess.CalledProcessError):
            builder.build(source, work)
        assert not (cache / "digiroad.pmtiles").exists()
        assert not (cache / "digiroad.json").exists()
    else:
        builder.build(source, work)
        saved = builder.read_json(cache / "digiroad.json")
        assert saved["archive"] == builder.file_record(cache / "digiroad.pmtiles")
        count = len(calls)
        builder.build(source, work)
        assert len(calls) == count
        (cache / "digiroad.pmtiles").write_bytes(b"bad")
        with pytest.raises(ValueError, match="verification"):
            builder.build(source, work)


def test_schema_zoom_and_numeric_fields():
    schema = yaml.safe_load((builder.HERE / "digiroad_country_schema.yml").read_text())
    assert schema["args"] == {"minzoom": 10, "maxzoom": 14}
    assert schema["is_overlay"] is True
    assert schema["sources"]["roads"]["projection"] == "EPSG:4326"
    feature = schema["layers"][0]["features"][0]
    assert feature["min_zoom"]["default_value"] == 12
    fields = {a["key"]: a.get("type") for a in feature["attributes"]}
    assert fields["condition"] == fields["width_cm"] == "integer"


@pytest.mark.parametrize("issue", [None, "checksum", "other-recipe", "completed"])
def test_gdal_fix_only_migrates_verified_old_sequence(tmp_path, issue):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    sequence = cache / "roads.geojsonseq.gz"
    sequence.write_bytes(b"finished sequence")
    builder.write_json(
        tmp_path / "sequence.json", {"artifact": builder.file_record(sequence)}
    )
    old = {"script": builder.PRE_GDAL_FIX_SCRIPT, "schema": "same"}
    new = {
        "script": {"bytes": 1, "sha256": "new"},
        "schema": "same",
        "converter": {"bytes": 2, "sha256": "converter"},
    }
    plan = tmp_path / "package-plan.json"
    builder.write_json(plan, old)
    if issue == "checksum":
        sequence.write_bytes(b"corrupt")
    elif issue == "other-recipe":
        new["schema"] = "different"
    elif issue == "completed":
        (tmp_path / "gpkg.json").write_text("{}")
    if issue:
        with pytest.raises(ValueError):
            builder.ensure_package_plan(tmp_path, new)
        assert builder.read_json(plan) == old
    else:
        builder.ensure_package_plan(tmp_path, new)
        assert builder.read_json(plan) == new
        assert sequence.read_bytes() == b"finished sequence"
        builder.ensure_package_plan(tmp_path, new)


def test_schema_two_preserves_condition_address_and_adds_only_complete_way(tmp_path):
    candidate = feature(original="asphalt", surface=1, effective="paved")
    observation = candidate["properties"]["supplemental"]["condition"]["properties"]
    observation.update(tie=54, ajr=0, kaista=11, aosa=1, aet=0, losa=1, let=100)
    flattened = builder.flatten(candidate, BOUNDS, reconciled=True)
    p = flattened["properties"]
    assert p["condition_start_distance"] == 0
    assert p["condition_carriageway"] == 0
    assert p["condition_road"] == 54
    assert p["record_kind"] == "observation"
    seq = tmp_path / "roads.geojsonseq.gz"
    with gzip.open(seq, "wt") as stream:
        stream.write(json.dumps(flattened) + "\n")
    index = tmp_path / "roads.sqlite"
    complete = {
        "id": "w123",
        "geometry": candidate["geometry"],
        "properties": {"highway": "unclassified", "surface": "asphalt"},
    }
    with sqlite3.connect(index) as db:
        db.execute("CREATE TABLE roads (osm_id TEXT, geojson TEXT, eligible INTEGER)")
        db.execute(
            "INSERT INTO roads VALUES (?, ?, ?)", ("w123", json.dumps(complete), 1)
        )
    counts = {"output_features": 1}
    builder.append_whole_ways(seq, index, counts)
    assert counts["whole_ways"] == 1
    with gzip.open(seq, "rt") as stream:
        rows = [json.loads(line) for line in stream]
    assert len(rows) == 2
    assert rows[1]["geometry"] == complete["geometry"]
    assert rows[1]["properties"]["record_kind"] == "whole_way"
    assert rows[1]["properties"]["condition"] == 0
