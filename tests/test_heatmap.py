"""Synthetic distance and sampling limit checks for the local heatmap."""

from contextlib import closing
from importlib import import_module
from sqlite3 import connect

import pytest


@pytest.fixture
def heatmap(hass, enable_custom_integrations):
    return import_module("custom_components.trackatlas.heatmap")


def test_distance_sampling_ignores_recording_density_and_stationary_points(heatmap):
    sparse = [(0.0, 0.0), (0.0, 0.001)]
    dense = [(0.0, 0.0), (0.0, 0.0004), (0.0, 0.0004), (0.0, 0.001)]
    sparse_samples = list(heatmap.distance_samples(sparse, 25))
    dense_samples = list(heatmap.distance_samples(dense, 25))

    assert len(sparse_samples) == len(dense_samples) == 5
    for coarse, fine in zip(sparse_samples, dense_samples, strict=True):
        assert fine == pytest.approx(coarse)
    assert sum(sample[2] for sample in dense_samples) == pytest.approx(
        111.195, abs=0.01
    )
    assert list(heatmap.distance_samples([(0, 0)] * 10, 25)) == []


def test_distance_sampling_uses_wrapped_longitude(heatmap):
    samples = list(heatmap.distance_samples([(0, 179.999), (0, -179.999)], 25))
    assert len(samples) == 9
    assert all(abs(longitude) > 179.99 for _, longitude, _ in samples)
    assert sum(weight for _, _, weight in samples) == pytest.approx(222.39, abs=0.01)


def test_heatmap_preserves_segments_and_reports_processing_limits(heatmap, monkeypatch):
    with closing(connect(":memory:")) as connection:
        connection.execute(
            """
            CREATE TABLE activity_point(
                activity_id TEXT, track_index INT, segment_index INT, point_index INT,
                latitude REAL, longitude REAL
            )
            """
        )
        connection.executemany(
            "INSERT INTO activity_point VALUES ('synthetic', ?, ?, ?, ?, ?)",
            [
                (0, 0, 0, 0, 0),
                (0, 0, 1, 0, 0.001),
                (0, 1, 0, 0, 0.01),
                (0, 1, 1, 0, 0.011),
                (1, 0, 0, 0, 25),
            ],
        )
        full = heatmap.activity_heatmap(connection, ["synthetic"], 111)
        assert not full["truncated"]
        [[first, second]] = full["heat"]
        assert len(first) == len(second) == 6
        assert (first[0], first[-1]) == ((0, 0), (0, 0.001))
        assert (second[0], second[-1]) == ((0, 0.01), (0, 0.011))

        monkeypatch.setattr(heatmap, "HEAT_SAMPLE_LIMIT", 2)
        limited = heatmap.activity_heatmap(connection, ["synthetic"], 0)
        assert limited["truncated"] and len(limited["heat"][0][0]) == 2

        monkeypatch.setattr(heatmap, "HEAT_INPUT_LIMIT", 1)
        limited = heatmap.activity_heatmap(connection, ["synthetic"], 0)
        assert limited["truncated"] and not limited["heat"]
