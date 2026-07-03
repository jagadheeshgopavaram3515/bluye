"""Verifies the navigation-intent → REAL route engine handoff (Phase 4B).

Complements test_mock_navigation.py (which covers the mock simulator). Here we
prove that saying "Map my way to Charminar":
  1. is parsed as a start intent for "Charminar",
  2. actually reaches route_manager.start(), and
  3. flips GET /api/navigation/route to {"active": true, ...} on success,
while the no-GPS path fails cleanly (active stays false) — the exact condition
that made the real route look like it "never activated".
"""
import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

import importlib  # noqa: E402

# navigation/__init__ exports the `route_manager` singleton, which shadows the
# submodule name — grab the real module object so we can stub geocode/route.
rm_mod = importlib.import_module("navigation.route_manager")

from api import bridge  # noqa: E402
from api import websocket as ws  # noqa: E402
from navigation.navigation_state import (  # noqa: E402
    Geocoded, Route, RouteStep, navigation_state,
)
from navigation.route_manager import RouteManager  # noqa: E402


class FakeGps:
    def __init__(self, snapshot):
        self._snap = snapshot

    def snapshot(self):
        return dict(self._snap)


CONNECTED_GPS = {"connected": True, "latitude": 17.36, "longitude": 78.47}
NO_GPS = {"connected": False, "latitude": None, "longitude": None}

CHARMINAR = Geocoded(latitude=17.3616, longitude=78.4747, display_name="Charminar, Hyderabad")


def _fake_route(lat, lon, geo, label):
    poly = [(lat, lon), (geo.latitude, geo.longitude)]
    return Route(
        destination=label,
        destination_lat=geo.latitude,
        destination_lon=geo.longitude,
        polyline=poly,
        distance=4200.0,
        duration=900.0,
        steps=[RouteStep(instruction="Head to Charminar", distance=4200.0, duration=900.0)],
        bbox=(17.36, 78.47, 17.37, 78.48),
        cumulative=[0.0, 4200.0],
    )


class RouteHandoffTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        navigation_state.clear()
        self._orig_geocode = rm_mod.geocode
        self._orig_route = rm_mod.calculate_route

    def tearDown(self):
        rm_mod.geocode = self._orig_geocode
        rm_mod.calculate_route = self._orig_route
        navigation_state.clear()

    def test_charminar_is_a_start_intent(self):
        result = bridge.detect_navigation_intent("Map my way to Charminar")
        self.assertIsNotNone(result)
        self.assertEqual(result["action"], "start")
        self.assertEqual(result["destination"], "Charminar")

    async def test_start_activates_real_route(self):
        rm_mod.geocode = lambda q: CHARMINAR
        rm_mod.calculate_route = _fake_route
        rm = RouteManager(gps_provider=FakeGps(CONNECTED_GPS))

        activated = await rm.start("Charminar")

        self.assertTrue(activated)
        # GET /api/navigation/route payload now reports an active route.
        snap = rm.snapshot()
        self.assertTrue(snap["active"])
        self.assertEqual(snap["destination"], "Charminar")
        self.assertTrue(snap["polyline"])
        # The process-wide singleton (what the real endpoint reads) sees it too.
        self.assertTrue(navigation_state.snapshot(CONNECTED_GPS)["active"])

    async def test_no_gps_fails_without_activating(self):
        rm_mod.geocode = lambda q: CHARMINAR
        rm_mod.calculate_route = _fake_route
        rm = RouteManager(gps_provider=FakeGps(NO_GPS))

        activated = await rm.start("Charminar")

        self.assertFalse(activated)
        self.assertFalse(rm.snapshot()["active"])

    async def test_supervised_handoff_calls_route_manager(self):
        """The websocket handoff must actually invoke route_manager.start()."""
        called = {}

        async def fake_start(destination):
            called["destination"] = destination
            return True

        orig = ws.route_manager.start
        ws.route_manager.start = fake_start
        try:
            await ws._supervised_route_start("Charminar", "TURN-0001")
        finally:
            ws.route_manager.start = orig

        self.assertEqual(called.get("destination"), "Charminar")

    async def test_supervised_handoff_swallows_failure(self):
        """A False result / raised error must not crash the turn (only logs)."""
        async def boom(destination):
            raise RuntimeError("route engine down")

        orig = ws.route_manager.start
        ws.route_manager.start = boom
        try:
            # Must not raise.
            await ws._supervised_route_start("Charminar", "TURN-0002")
        finally:
            ws.route_manager.start = orig


if __name__ == "__main__":
    unittest.main()
