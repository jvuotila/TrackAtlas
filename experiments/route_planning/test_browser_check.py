"""Socket-free tests for the browser smoke check's origin classification."""

import unittest

from experiments.route_planning.browser_check import ORIGIN, is_local_request


class BrowserCheckTests(unittest.TestCase):
    def test_preview_http_and_own_blob_are_local(self):
        self.assertTrue(is_local_request(f"{ORIGIN}/sample.pmtiles"))
        self.assertTrue(is_local_request(f"blob:{ORIGIN}/worker-id"))

    def test_other_origins_and_opaque_blobs_are_not_local(self):
        for url in (
            "https://example.com/tiles",
            "blob:https://example.com/worker-id",
            "blob:null/worker-id",
            "http://127.0.0.1:8767/status",
            "http://127.0.0.1:87650/sample.pmtiles",
            f"{ORIGIN}@example.com/tiles",
        ):
            with self.subTest(url=url):
                self.assertFalse(is_local_request(url))


if __name__ == "__main__":
    unittest.main()
