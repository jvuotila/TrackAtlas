"""Synthetic WFS fixture: no external calls or personal geometry."""

import hashlib
import json
from pathlib import Path
from runpy import run_path
from threading import Event

import pytest

MODULE = run_path(
    str(
        Path(__file__).parents[1]
        / "custom_components/trackatlas/valhalla_finland/pavement_source.py"
    )
)
refresh_snapshot = MODULE["refresh_snapshot"]
download_snapshot = MODULE["download_snapshot"]
encode = MODULE["encode"]
RefreshCancelled = MODULE["RefreshCancelled"]


def feature(fid, **properties):
    return {
        "type": "Feature",
        "id": f"paallystystyot_tiet_edellinen_vuosi.{fid}",
        "properties": {"fid": fid, "tienumero": 54, "aet": 0, **properties},
        "geometry": {
            "type": "LineString",
            "coordinates": [[24.0, 60.0], [24.01, 60.01]],
        },
    }


class Source:
    def __init__(self, features):
        self.features = features
        self.counts = [len(features), len(features)]
        self.title = "Maanteiden päällystystyöt 2026"
        self.calls = []

    def __call__(self, **params):
        self.calls.append(params)
        if params["request"] == "GetCapabilities":
            return f"""<WFS_Capabilities><FeatureTypeList><FeatureType>
            <Name>hanketiedot:paallystystyot_tiet_edellinen_vuosi</Name>
            <Title>{self.title}</Title>
            </FeatureType></FeatureTypeList></WFS_Capabilities>""".encode()
        if params.get("resultType") == "hits":
            return f'<FeatureCollection numberMatched="{self.counts.pop(0)}"/>'.encode()
        start = params["startIndex"]
        # Simulate a source returning fewer records than requested.
        return encode(
            {"type": "FeatureCollection", "features": self.features[start : start + 1]}
        )


def test_pages_preserve_source_fields_and_metadata(tmp_path):
    records = [feature(3, nimi="Test", paallystys_valmis=None), feature(9)]
    source = Source(records)
    result = refresh_snapshot(tmp_path, "roads", 2026, Event(), source)
    snapshot = json.loads(result.read_bytes())
    assert snapshot["features"] == records
    metadata = snapshot["pavement"]
    assert metadata["year"] == 2026
    assert metadata["feature_count"] == 2
    assert (
        metadata["sha256"]
        == hashlib.sha256(
            encode({"type": "FeatureCollection", "features": records})
        ).hexdigest()
    )
    pages = [call for call in source.calls if "startIndex" in call]
    assert [page["startIndex"] for page in pages] == [0, 1]
    assert all(page["sortBy"] == "fid A" for page in pages)
    assert all(page["srsName"] == "EPSG:4326" for page in pages)


@pytest.mark.parametrize(
    "records",
    [
        [],
        [feature(1), feature(1)],
        [feature(2), feature(1)],
        [feature(1, tienumero="54")],
        [feature(1, unknown_schema_field="bad")],
    ],
)
def test_failed_refresh_does_not_replace_accepted_snapshot(tmp_path, records):
    result = refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(3)]))
    previous = result.read_bytes()
    with pytest.raises(ValueError):
        refresh_snapshot(tmp_path, "roads", 2026, Event(), Source(records))
    assert result.read_bytes() == previous


def test_new_year_empty_preserves_previous_year(tmp_path):
    result = refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(3)]))
    source = Source([])
    source.title = "Maanteiden päällystystyöt 2027"
    with pytest.raises(ValueError, match="Empty"):
        refresh_snapshot(tmp_path, "roads", 2027, Event(), source)
    assert result.exists()
    assert not (result.parent / "2027.geojson").exists()


def test_source_count_changes_during_download():
    source = Source([feature(3)])
    source.counts = [1, 2]
    with pytest.raises(ValueError, match="changed"):
        download_snapshot(source, "roads", 2026, Event())


def test_wrong_year_is_not_accepted():
    with pytest.raises(ValueError, match="year"):
        download_snapshot(Source([feature(3)]), "roads", 2027, Event())


def test_cancellation_prevents_publication(tmp_path):
    cancel = Event()
    source = Source([feature(3)])

    def cancelled_after_page(**params):
        result = source(**params)
        if "startIndex" in params:
            cancel.set()
        return result

    with pytest.raises(RefreshCancelled):
        refresh_snapshot(tmp_path, "roads", 2026, cancel, cancelled_after_page)
    assert not list(tmp_path.rglob("*.geojson"))


def test_successful_refresh_retains_recoverable_previous(tmp_path):
    read_snapshot = MODULE["read_snapshot"]
    target = refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(3)]))
    original = read_snapshot(target, "roads", 2026)
    refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(5)]))
    assert read_snapshot(target.with_suffix(".previous"), "roads", 2026) == original
    assert json.loads(read_snapshot(target, "roads", 2026))["features"] == [feature(5)]


def test_cache_checksum_detects_modified_features(tmp_path):
    target = refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(3)]))
    data = json.loads(target.read_bytes())
    data["features"][0]["properties"]["nimi"] = "Modified"
    target.write_bytes(encode(data))
    with pytest.raises(ValueError, match="checksum"):
        MODULE["read_snapshot"](target, "roads", 2026)


def test_invalid_coordinates_are_rejected():
    record = feature(3)
    record["geometry"]["coordinates"] = [[60.0, 24.0], [60.1, 24.1]]
    with pytest.raises(ValueError, match="WGS84"):
        download_snapshot(Source([record]), "roads", 2026, Event())


def test_partial_response_is_not_accepted():
    source = Source([feature(3)])
    source.counts = [2, 2]
    with pytest.raises(ValueError, match="Empty"):
        download_snapshot(source, "roads", 2026, Event())


def test_dtd_is_rejected():
    with pytest.raises(ValueError, match="XML"):
        MODULE["xml_response"](b'<!DOCTYPE test [<!ENTITY x "test">]><test>&x;</test>')


def test_wrong_family_identifier_is_rejected():
    record = feature(3)
    record["id"] = "another_layer.3"
    with pytest.raises(ValueError, match="identifier"):
        download_snapshot(Source([record]), "roads", 2026, Event())


def test_family_inventory_selects_newest_valid_year_and_retains_history(tmp_path):
    module = refresh_snapshot.__globals__
    previous_year = refresh_snapshot(
        tmp_path, "roads", 2026, Event(), Source([feature(3)])
    )
    source = Source([feature(5)])
    source.title = "Maanteiden päällystystyöt 2027"
    newer = refresh_snapshot(tmp_path, "roads", 2027, Event(), source)
    from unittest.mock import patch

    with patch.dict(module, {"current_year": lambda: 2027}):
        rows = MODULE["snapshot_rows"](tmp_path)
        assert [row["kind"] for row in rows] == ["roads", "cycling", "gravel"]
        assert rows[0]["active"]["year"] == 2027
        assert rows[0]["years"][1]["year"] == 2026
        assert rows[1]["active"] is None
        newer.write_bytes(b"corrupt")
        assert MODULE["snapshot_rows"](tmp_path)[0]["active"]["year"] == 2026
        assert previous_year.exists()


def test_version_checked_source_restore_and_removal(tmp_path, monkeypatch):
    module = refresh_snapshot.__globals__
    monkeypatch.setitem(module, "current_year", lambda: 2027)
    path = refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(3)]))
    original = path.read_bytes()
    refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(5)]))
    version = hashlib.sha256(path.read_bytes()).hexdigest()
    candidate = hashlib.sha256(original).hexdigest()
    change = MODULE["change_snapshot"]
    with pytest.raises(ValueError, match="version"):
        change(tmp_path, "roads", 2026, "source_remove", "a" * 64, Event())
    with pytest.raises(ValueError, match="version"):
        change(tmp_path, "roads", 2026, "source_restore", version, Event(), "b" * 64)
    change(tmp_path, "roads", 2026, "source_restore", version, Event(), candidate)
    assert path.read_bytes() == original
    change(tmp_path, "roads", 2026, "source_remove", candidate, Event())
    assert not path.exists()
    assert not path.with_suffix(".previous").exists()


def test_failed_explicit_refresh_records_attempt_without_replacing_data(
    tmp_path, monkeypatch
):
    module = refresh_snapshot.__globals__
    monkeypatch.setitem(module, "current_year", lambda: 2027)
    path = refresh_snapshot(tmp_path, "roads", 2026, Event(), Source([feature(3)]))
    original = path.read_bytes()
    monkeypatch.setitem(module, "source_fetch", lambda cancel: Source([]))
    with pytest.raises(ValueError, match="Empty"):
        MODULE["change_snapshot"](
            tmp_path,
            "roads",
            2026,
            "source_refresh",
            hashlib.sha256(original).hexdigest(),
            Event(),
        )
    assert path.read_bytes() == original
    assert json.loads(path.with_suffix(".attempt").read_bytes())["state"] == "failed"
