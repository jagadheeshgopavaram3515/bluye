import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from navigation.navigation_state import Route, RouteStep, navigation_state  # noqa: E402


class NavigationMonitoringTests(unittest.TestCase):
    def setUp(self):
        navigation_state.clear()
        self._orig_off_route = config.NAVIGATION_OFF_ROUTE_M
        self._orig_arrival = config.NAVIGATION_ARRIVAL_RADIUS_M
        config.NAVIGATION_OFF_ROUTE_M = 55
        config.NAVIGATION_ARRIVAL_RADIUS_M = 35
        navigation_state.set_route(Route(
            destination="Test Destination",
            destination_lat=17.002,
            destination_lon=78.0,
            polyline=[(17.0, 78.0), (17.001, 78.0), (17.002, 78.0)],
            distance=222.0,
            duration=120.0,
            steps=[RouteStep("Continue straight", 222.0, 120.0, wp_start=0, wp_end=2)],
            bbox=(17.0, 78.0, 17.002, 78.0),
            cumulative=[0.0, 111.0, 222.0],
        ))

    def tearDown(self):
        config.NAVIGATION_OFF_ROUTE_M = self._orig_off_route
        config.NAVIGATION_ARRIVAL_RADIUS_M = self._orig_arrival
        navigation_state.clear()

    def test_on_route_snapshot_reports_navigating(self):
        snap = navigation_state.snapshot({"connected": True, "latitude": 17.001, "longitude": 78.0})

        self.assertEqual(snap["route_status"], "navigating")
        self.assertFalse(snap["off_route"])
        self.assertFalse(snap["arrived"])
        self.assertLess(snap["route_deviation_m"], 5)

    def test_off_route_snapshot_reports_deviation(self):
        snap = navigation_state.snapshot({"connected": True, "latitude": 17.001, "longitude": 78.001})

        self.assertEqual(snap["route_status"], "off_route")
        self.assertTrue(snap["off_route"])
        self.assertGreater(snap["route_deviation_m"], 55)

    def test_arrival_snapshot_reports_arrived(self):
        snap = navigation_state.snapshot({"connected": True, "latitude": 17.002, "longitude": 78.0})

        self.assertEqual(snap["route_status"], "arrived")
        self.assertTrue(snap["arrived"])
        self.assertLessEqual(snap["destination_distance_m"], 35)


if __name__ == "__main__":
    unittest.main()
