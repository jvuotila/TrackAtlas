"""Display estimates must not confuse scheduled work with measured condition."""

from copy import deepcopy
from datetime import date
from pathlib import Path
from runpy import run_path

import pytest

MODULE = run_path(
    str(
        Path(__file__).parents[1]
        / "custom_components/trackatlas/valhalla_finland/condition_estimate.py"
    )
)
estimate = MODULE["estimate"]
valid_reference = MODULE["valid_reference"]
reference_member = MODULE["reference_member"]
TODAY = date(2027, 1, 2)


def reference():
    return {
        "road": 54,
        "aosa": 1,
        "aet": 100,
        "losa": 1,
        "let": 200,
        "lane": 11,
        "condition": 2,
        "osm_id": "w123",
        "observed": "",
        "coordinates": [[24.5, 60.8], [24.501, 60.8]],
    }


def works():
    return [
        {
            "kind": "roads",
            "year": 2026,
            "geometry": {
                "type": "LineString",
                "coordinates": [[24.499, 60.8], [24.502, 60.8]],
            },
            "properties": {
                "tienumero": 54,
                "ajorata": 0,
                "aosa": 1,
                "aet": 0,
                "losa": 1,
                "let": 300,
                "kaista": lane,
                "paallystys_valmis_date": "2026-09-10Z",
            },
        }
        for lane in sorted(MODULE["MAIN_LANES"])
    ]


def test_past_paving_both_directions_estimates_without_overwriting_measurement():
    observation = reference()
    result = estimate(observation, works(), TODAY)
    assert result["properties"]["estimated_condition"] == 4
    assert result["properties"]["condition"] == 2
    assert result["properties"]["observed"] == ""
    assert observation["condition"] == 2
    assert result["geometry"]["coordinates"] == observation["coordinates"]
    assert valid_reference(observation, reference_member(54))


@pytest.mark.parametrize(
    "value", [None, "2027-01-02Z", "2027-04-04Z", "2026-02-30", "2026"]
)
def test_failed_or_unpassed_completion_is_not_an_estimate(value):
    work = works()
    work[0]["properties"]["paallystys_valmis_date"] = value
    assert estimate(reference(), work, TODAY) is None


@pytest.mark.parametrize("observed", ["2026-09-10", "2026-09-11", "unknown"])
def test_same_day_newer_or_invalid_measurement_order_preserves_original(observed):
    ref = reference()
    ref["observed"] = observed
    assert estimate(ref, works(), TODAY) is None


@pytest.mark.parametrize(
    "change",
    [
        "partial",
        "parallel",
        "one_lane",
        "conversion",
        "ongoing",
        "other_carriageway",
        "cycle_only",
        "conflict",
    ],
)
def test_ambiguous_or_inappropriate_evidence_is_not_green(change):
    work = works()
    if change == "partial":
        work[0]["properties"]["aet"] = 150
    elif change == "parallel":
        work[0]["geometry"]["coordinates"] = [[24.499, 60.8002], [24.502, 60.8002]]
    elif change == "one_lane":
        work.pop()
    elif change == "conversion":
        conversion = deepcopy(work[0])
        conversion["kind"] = "gravel"
        conversion["properties"]["paallystys_valmis_date"] = None
        work.append(conversion)
    elif change == "ongoing":
        work[0]["properties"]["status"] = "ongoing"
    elif change == "other_carriageway":
        work[0]["properties"]["ajorata"] = 1
    elif change == "cycle_only":
        work = []
    elif change == "conflict":
        other = deepcopy(work[0])
        other["properties"]["paallystys_valmis_date"] = "2026-09-11"
        work.append(other)
    assert estimate(reference(), work, TODAY) is None


def test_earlier_measurement_can_be_improved_but_good_is_not_worsened():
    ref = reference()
    ref["observed"] = "2026-09-09"
    assert estimate(ref, works(), TODAY)
    ref["condition"] = 5
    assert estimate(ref, works(), TODAY) is None


def test_invalid_reference_is_not_a_valid_local_index_record():
    ref = reference()
    assert not valid_reference(ref, reference_member(55))
    ref["coordinates"][0] = [float("nan"), 60.8]
    assert not valid_reference(ref, reference_member(54))
