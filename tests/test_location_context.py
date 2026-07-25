"""Proves rider location context reverse-geocodes once and caches until >1km move.

The Nominatim reverse call is stubbed (no network), so tests are deterministic.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from navigation import location_context as lc  # noqa: E402

HYD_LAT, HYD_LON = 17.4200, 78.4700


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _addr(city, state="Telangana", country="India"):
    return {"address": {"city": city, "state": state, "country": country}}


class LocationContextTests(unittest.TestCase):
    def setUp(self):
        lc.clear_cache()
        self._orig_get = lc.requests.get
        self._calls = {"n": 0}

    def tearDown(self):
        lc.requests.get = self._orig_get
        lc.clear_cache()

    def _install(self, city):
        def fake_get(url, params=None, headers=None, timeout=None):
            self._calls["n"] += 1
            return _FakeResp(_addr(city))
        lc.requests.get = fake_get

    def test_reverse_geocodes_city_state_country(self):
        self._install("Hyderabad")
        ctx = lc.get_location_context(HYD_LAT, HYD_LON)
        self.assertEqual(ctx["city"], "Hyderabad")
        self.assertEqual(ctx["state"], "Telangana")
        self.assertEqual(ctx["country"], "India")
        self.assertEqual(ctx["latitude"], HYD_LAT)

    def test_cached_within_1km_no_second_call(self):
        self._install("Hyderabad")
        lc.get_location_context(HYD_LAT, HYD_LON)
        # ~200 m away — must reuse the cached context, no new reverse call.
        lc.get_location_context(HYD_LAT + 0.0018, HYD_LON)
        self.assertEqual(self._calls["n"], 1)

    def test_cache_invalidated_beyond_1km(self):
        self._install("Hyderabad")
        lc.get_location_context(HYD_LAT, HYD_LON)
        # ~3 km away — must refresh (second reverse call).
        lc.get_location_context(HYD_LAT + 0.03, HYD_LON)
        self.assertEqual(self._calls["n"], 2)

    def test_no_gps_uses_region_hint(self):
        ctx = lc.get_location_context(None, None)
        # DEST_RESOLVER_REGION_HINT default: "Hyderabad, Telangana, India".
        self.assertEqual(ctx["city"], "Hyderabad")
        self.assertIsNone(ctx["latitude"])

    def test_reverse_failure_falls_back_to_hint(self):
        def boom(url, params=None, headers=None, timeout=None):
            raise RuntimeError("nominatim down")
        lc.requests.get = boom
        ctx = lc.get_location_context(HYD_LAT, HYD_LON)
        self.assertEqual(ctx["city"], "Hyderabad")  # region hint
        self.assertEqual(ctx["latitude"], HYD_LAT)


if __name__ == "__main__":
    unittest.main()
