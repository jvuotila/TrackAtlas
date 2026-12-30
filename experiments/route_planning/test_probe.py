"""Unit tests for the RP01 request/summary contract, not engine accuracy."""

import argparse
import unittest
from unittest.mock import patch

from experiments.route_planning import probe_valhalla


class ValhallaProbeTests(unittest.TestCase):
    @patch.object(probe_valhalla.http.client, "HTTPConnection")
    def test_http_error_preserves_engine_diagnostic(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 400
        response.read.return_value = (
            b'{"error_code":442,"error":"No path could be found for input"}'
        )
        with self.assertRaisesRegex(
            ValueError, r"route returned HTTP 400 \(Valhalla 442\): No path"
        ):
            probe_valhalla.request(8002, "route", {})
        connection.return_value.close.assert_called_once()

    @patch.object(probe_valhalla.http.client, "HTTPConnection")
    def test_non_json_http_error_retains_status(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 502
        response.read.return_value = b"Bad gateway"
        with self.assertRaisesRegex(ValueError, "route returned HTTP 502"):
            probe_valhalla.request(8002, "route", {})

    def test_coordinate_validation(self):
        self.assertEqual(
            probe_valhalla.coordinate("60.29,24.54"), {"lat": 60.29, "lon": 24.54}
        )
        for coordinate in ["nan,20", "20,inf", "91,20", "20,-181", "20"]:
            with self.subTest(coordinate=coordinate):
                with self.assertRaises(argparse.ArgumentTypeError):
                    probe_valhalla.coordinate(coordinate)

    @patch.object(probe_valhalla, "request")
    def test_profiles_report_observed_attributes_not_inferred_gravel(self, request):
        def respond(port, action, payload):
            self.assertEqual(port, 8002)
            if action == "route":
                self.assertTrue(
                    all(p["search_cutoff"] == 50 for p in payload["locations"])
                )
                return {
                    "trip": {
                        "summary": {"length": 1.2, "time": 100},
                        "legs": [{"shape": "fixture"}],
                    }
                }
            self.assertEqual(action, "trace_attributes")
            self.assertEqual(payload["shape_match"], "edge_walk")
            self.assertEqual(payload["encoded_polyline"], "fixture")
            return {"edges": [{"surface": "gravel", "use": "road", "way_id": 101}, {}]}

        request.side_effect = respond
        points = [{"lat": 60.29, "lon": 24.545}, {"lat": 60.29, "lon": 24.575}]
        results = probe_valhalla.compare(8002, points)
        self.assertEqual(
            results["adventure"]["matched_edge_surface_counts"],
            {"gravel": 1, "unknown": 1},
        )
        self.assertEqual(results["adventure"]["matched_way_ids"], [101])
        options = [
            call.args[2]["costing_options"]["motorcycle"]
            for call in request.call_args_list
            if call.args[1] == "route"
        ]
        self.assertEqual(options, list(probe_valhalla.PROFILES.values()))

    @patch.object(probe_valhalla, "request", side_effect=ConnectionRefusedError)
    def test_unavailable_service_does_not_invent_routes(self, _request):
        results = probe_valhalla.compare(8002, [])
        self.assertTrue(
            all(
                result == {"error": "ConnectionRefusedError"}
                for result in results.values()
            )
        )


if __name__ == "__main__":
    unittest.main()
