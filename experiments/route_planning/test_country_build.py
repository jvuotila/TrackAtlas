"""Public build orchestration tests; Docker and the decoder are boundaries."""

import hashlib
import json
import subprocess

import pytest
import yaml

from experiments.route_planning import run_country_map as builder


@pytest.mark.parametrize("failure", [None, "generator", "decoder", "changed-input"])
def test_publish_only_a_successful_unchanged_build(tmp_path, monkeypatch, failure):
    source = tmp_path / "finland.osm.pbf"
    source.write_bytes(b"synthetic public source fixture")
    work = tmp_path / "build"
    work.mkdir()
    commands = []

    def docker_output(*args):
        if args[0] == "inspect":
            return "false"
        if args[0] == "wait":
            return "1" if failure == "generator" else "0"
        return "6 CPUs, 8192000000 bytes, aarch64"

    def run(command, **kwargs):
        commands.append(command)
        if command[:3] == ["docker", "run", "-d"]:
            (work / "map_cache" / "container.id").write_text("test-container-id")
            (work / "map_cache" / "building.pmtiles").write_bytes(b"fake map artifact")
            if failure == "changed-input":
                source.write_bytes(b"new source")
        return subprocess.CompletedProcess(command, 0)

    def check_output(command, **kwargs):
        if command[0] == "node":
            if failure == "decoder":
                raise subprocess.CalledProcessError(1, command)
            # This tests publication mechanics, not the PMTiles validator.
            return json.dumps({"test_report": True})
        assert command[0] == "du"
        return "16\tcache"

    def extract_boundary(source, cache):
        output = cache / "boundary.geojson"
        output.write_text(json.dumps(builder.boundary_lines(boundary_fixture())))
        return output

    monkeypatch.setattr(builder, "extract_finland_boundary", extract_boundary)
    monkeypatch.setattr(builder, "docker_output", docker_output)
    monkeypatch.setattr(builder.subprocess, "run", run)
    monkeypatch.setattr(builder.subprocess, "check_output", check_output)
    if failure:
        with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
            builder.build_map(source, work)
        assert not (work / "map_cache" / "finland.pmtiles").exists()
        assert not (work / "map.json").exists()
    else:
        builder.build_map(source, work)
        archive = work / "map_cache" / "finland.pmtiles"
        manifest = json.loads((work / "map.json").read_text())
        assert archive.read_bytes() == b"fake map artifact"
        assert (
            manifest["archive"]["sha256"]
            == hashlib.sha256(archive.read_bytes()).hexdigest()
        )
        assert (
            manifest["source"]["sha256"]
            == hashlib.sha256(source.read_bytes()).hexdigest()
        )
        assert manifest["generator"]["image"] == builder.IMAGE
        assert manifest["schema"]["version"] == 5
        assert not (work / "map_cache" / "building.pmtiles").exists()
    run_command = next(cmd for cmd in commands if cmd[:2] == ["docker", "run"])
    assert f"{source}:/input/finland.osm.pbf:ro" in run_command
    assert run_command[run_command.index("--network") + 1] == "none"
    assert ["docker", "rm", "-f", "test-container-id"] in commands


def test_country_schema_preserves_raw_tags_and_detail():
    schema = yaml.safe_load((builder.HERE / "country_schema.yml").read_text())
    assert schema["args"]["minzoom"] == 4
    assert schema["version"] == 5
    assert schema["args"]["maxzoom"] == 16
    layers = {layer["id"]: layer["features"][0] for layer in schema["layers"]}
    roads = layers["roads"]
    assert roads["min_zoom"]["default_value"] == 12
    overview = roads["min_zoom"]["overrides"]
    assert set(overview[4]["highway"]) == {
        "motorway",
        "motorway_link",
        "trunk",
        "trunk_link",
        "primary",
        "primary_link",
    }
    assert "secondary_link" in overview[6]["highway"]
    assert "unclassified" in overview[8]["highway"]
    assert "track" in overview[10]["highway"]
    assert roads["min_size"]["overrides"][0]["highway"]
    assert layers["water"]["min_zoom"] == 4
    assert layers["land"]["min_zoom"] == 4
    assert layers["coastline"]["include_when"]["natural"] == "coastline"
    assert layers["coastline"]["min_zoom"] == 4
    assert layers["country_boundaries"]["source"] == "finland_boundary"
    assert layers["country_boundaries"]["include_when"]["boundary"] == "administrative"
    assert schema["sources"]["finland_boundary"]["type"] == "geojson"
    assert layers["country_boundaries"]["min_zoom"] == 4
    places = layers["places"]
    assert places["min_zoom"]["overrides"][4]["place"] == "city"
    assert {"key": "name", "tag_value": "name"} in places["attributes"]
    tags = {attr["key"]: attr["tag_value"] for attr in roads["attributes"]}
    for tag in ("surface", "tracktype", "smoothness", "access", "motorcycle", "oneway"):
        assert tags[tag] == tag
    assert {"track", "path"} <= set(roads["include_when"]["highway"])
    barriers = layers["barriers"]
    assert "gate" in barriers["include_when"]["barrier"]
    assert barriers["min_zoom"] == 12


def boundary_fixture():
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "@type": "relation",
                    "@id": 54224,
                    "ISO3166-1": "FI",
                    "admin_level": "2",
                    "boundary": "administrative",
                },
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [
                        [[[24, 60], [25, 60], [25, 61], [24, 60]]],
                        [[[26, 60], [27, 60], [27, 61], [26, 60]]],
                    ],
                },
            }
        ],
    }


def test_boundary_uses_complete_relation_rings_without_inventing_edges():
    fixture = boundary_fixture()
    result = builder.boundary_lines(fixture)
    assert [feature["geometry"] for feature in result["features"]] == [
        {"type": "LineString", "coordinates": polygon[0]}
        for polygon in fixture["features"][0]["geometry"]["coordinates"]
    ]
    assert all(
        feature["properties"] == {"boundary": "administrative"}
        for feature in result["features"]
    )


@pytest.mark.parametrize("failure", ["wrong_country", "open_ring", "missing_relation"])
def test_boundary_rejects_missing_or_incomplete_geometry(failure):
    fixture = boundary_fixture()
    if failure == "wrong_country":
        fixture["features"][0]["properties"]["ISO3166-1"] = "SE"
    elif failure == "open_ring":
        fixture["features"][0]["geometry"]["coordinates"][0][0][-1] = [24, 61]
    else:
        fixture["features"] = []
    with pytest.raises(ValueError):
        builder.boundary_lines(fixture)
