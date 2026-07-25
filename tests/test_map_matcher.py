"""Proves road snapping (map matching) closes the GPS-to-route gap safely.

The ORS Snap HTTP call is stubbed (no network), so these tests are deterministic.
We verify:
  * a nearby snap is accepted and becomes the route origin,
  * a snap beyond MAP_MATCH_MAX_SNAP_M is rejected → raw GPS is used,
  * an API failure / empty result falls back to raw GPS,
  * a missing key or a disabled layer falls back to raw GPS,
  * the request sends [lon, lat] and the result is returned as (lat, lon).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from navigation import map_matcher as mm  # noqa: E402

RAW_LAT, RAW_LON = 17.441000, 78.391000


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        if isinstance(self._payload, Exception):
            raise self._payload

    def json(self):
        return self._payload


def _snap_response(lat, lon):
    """An ORS Snap success body placing the road point at (lat, lon)."""
    return {"locations": [{"location": [lon, lat], "snapped_distance": 0.0,
                           "name": "Test Road"}]}


class MapMatcherTests(unittest.TestCase):
    def setUp(self):
        self._orig_post = mm.requests.post
        self._orig_key = mm._api_key
        self._orig_enabled = config.MAP_MATCH_ENABLED
        self._orig_max = config.MAP_MATCH_MAX_SNAP_M
        config.MAP_MATCH_ENABLED = True
        mm._api_key = lambda: "TEST-KEY"  # pretend a key is configured

    def tearDown(self):
        mm.requests.post = self._orig_post
        mm._api_key = self._orig_key
        config.MAP_MATCH_ENABLED = self._orig_enabled
        config.MAP_MATCH_MAX_SNAP_M = self._orig_max

    def _install_post(self, payload, capture=None):
        def fake_post(url, json=None, headers=None, timeout=None):
            if capture is not None:
                capture["url"] = url
                capture["body"] = json
            return _FakeResp(payload)
        mm.requests.post = fake_post

    def test_nearby_snap_is_used_as_origin(self):
        # ~11 m north of the raw fix — comfortably within the 50 m guard.
        snap_lat, snap_lon = RAW_LAT + 0.0001, RAW_LON
        capture = {}
        self._install_post(_snap_response(snap_lat, snap_lon), capture)

        result = mm.match(RAW_LAT, RAW_LON)

        self.assertTrue(result.snapped)
        self.assertAlmostEqual(result.lat, snap_lat, places=6)
        self.assertAlmostEqual(result.lon, snap_lon, places=6)
        self.assertEqual((result.raw_lat, result.raw_lon), (RAW_LAT, RAW_LON))
        self.assertLess(result.snap_distance_m, 50)
        # Request must send [lon, lat], ORS order.
        self.assertEqual(capture["body"]["locations"], [[RAW_LON, RAW_LAT]])

    def test_far_snap_is_rejected_and_raw_used(self):
        # ~0.01 deg ≈ 1.1 km away — well beyond the 50 m guard.
        self._install_post(_snap_response(RAW_LAT + 0.01, RAW_LON + 0.01))

        result = mm.match(RAW_LAT, RAW_LON)

        self.assertFalse(result.snapped)
        self.assertEqual((result.lat, result.lon), (RAW_LAT, RAW_LON))

    def test_threshold_is_configurable(self):
        # A snap ~11 m away is normally accepted; drop the max below that and it
        # must be rejected instead.
        config.MAP_MATCH_MAX_SNAP_M = 5.0
        self._install_post(_snap_response(RAW_LAT + 0.0001, RAW_LON))

        result = mm.match(RAW_LAT, RAW_LON)

        self.assertFalse(result.snapped)
        self.assertEqual((result.lat, result.lon), (RAW_LAT, RAW_LON))

    def test_http_error_falls_back_to_raw(self):
        self._install_post(RuntimeError("ORS 503"))
        result = mm.match(RAW_LAT, RAW_LON)
        self.assertFalse(result.snapped)
        self.assertEqual((result.lat, result.lon), (RAW_LAT, RAW_LON))

    def test_empty_result_falls_back_to_raw(self):
        self._install_post({"locations": [None]})  # ORS: no road within radius
        result = mm.match(RAW_LAT, RAW_LON)
        self.assertFalse(result.snapped)
        self.assertEqual((result.lat, result.lon), (RAW_LAT, RAW_LON))

    def test_missing_key_falls_back_without_calling_api(self):
        called = {"n": 0}

        def boom(*a, **k):
            called["n"] += 1
            raise AssertionError("should not hit the network without a key")
        mm.requests.post = boom
        mm._api_key = lambda: None

        result = mm.match(RAW_LAT, RAW_LON)

        self.assertFalse(result.snapped)
        self.assertEqual((result.lat, result.lon), (RAW_LAT, RAW_LON))
        self.assertEqual(called["n"], 0)

    def test_disabled_layer_returns_raw_without_calling_api(self):
        config.MAP_MATCH_ENABLED = False

        def boom(*a, **k):
            raise AssertionError("disabled layer must not call the Snap API")
        mm.requests.post = boom

        result = mm.match(RAW_LAT, RAW_LON)

        self.assertFalse(result.snapped)
        self.assertEqual((result.lat, result.lon), (RAW_LAT, RAW_LON))


if __name__ == "__main__":
    unittest.main()
