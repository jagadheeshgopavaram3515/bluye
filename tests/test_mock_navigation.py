"""Focused regression tests for Bluye's deterministic mock navigation."""
import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from api.bridge import detect_navigation_intent  # noqa: E402
from bluye.navigation import NavigationSimulator  # noqa: E402


class FakeDashboard:
    def __init__(self):
        self.data = {"nav_active": False, "navigation": {}}
        self.history = []

    def set(self, **values):
        self.data.update(values)
        self.history.append({**self.data, "navigation": dict(self.data["navigation"])})
        return self.snapshot()

    def snapshot(self):
        return {**self.data, "navigation": dict(self.data["navigation"])}


class NavigationIntentTests(unittest.TestCase):
    def test_multilingual_navigation_intents(self):
        cases = [
            ("navigate to Mini Tirupati", "start", "Mini Tirupati"),
            ("route to Mini Tirupati", "start", "Mini Tirupati"),
            ("take me to Mini Tirupati", "start", "Mini Tirupati"),
            ("map my way to Mini Tirupati from my home", "start", "Mini Tirupati"),
            ("show route to Mini Tirupati", "start", "Mini Tirupati"),
            ("దారి చూపించు మినీ తిరుపతి", "start", "మినీ తిరుపతి"),
            ("నన్ను తీసుకెళ్ళు మినీ తిరుపతి", "start", "మినీ తిరుపతి"),
            ("मुझे ले चलो मिनी तिरुपति", "start", "मिनी तिरुपति"),
            ("रास्ता दिखाओ मिनी तिरुपति", "start", "मिनी तिरुपति"),
            ("మ్యాప్ ఓపెన్ చేయి", "start", "Mini Tirupati"),
            ("मैप खोलो", "start", "Mini Tirupati"),
            ("stop navigation", "stop", None),
            ("మ్యాప్ మూసివేయి", "stop", None),
            ("नेविगेशन बंद करो", "stop", None),
        ]
        for message, action, destination in cases:
            with self.subTest(message=message):
                result = detect_navigation_intent(message)
                self.assertIsNotNone(result)
                self.assertEqual(result["action"], action)
                if destination is not None:
                    self.assertEqual(result["destination"], destination)


@unittest.skip("legacy mock navigation simulator retired; production uses real route_manager")
class NavigationSimulatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_simulator_publishes_full_timeline_and_guidance(self):
        dashboard = FakeDashboard()
        delays = []
        spoken = []

        async def fake_sleep(seconds):
            delays.append(seconds)
            await asyncio.sleep(0)

        async def guide(text):
            spoken.append(text)

        simulator = NavigationSimulator(dashboard, sleep=fake_sleep)
        await simulator.start("Mini Tirupati", guide)
        await simulator.wait()

        self.assertEqual(delays, [5, 10, 10, 10, 5])
        self.assertEqual(
            [entry["navigation"]["progress"] for entry in dashboard.history],
            [0, 10, 35, 70, 100, 100],
        )
        self.assertFalse(dashboard.data["nav_active"])
        self.assertEqual(dashboard.data["navigation"]["status"], "arrived")
        self.assertEqual(spoken, [
            "Starting navigation to Mini Tirupati.",
            "Continue straight.",
            "Turn left in 300 meters.",
            "We have arrived at Mini Tirupati.",
        ])

    async def test_cancel_stops_task_hides_map_and_speaks(self):
        dashboard = FakeDashboard()
        blocker = asyncio.Event()
        spoken = []

        async def blocked_sleep(_seconds):
            await blocker.wait()

        async def guide(text):
            spoken.append(text)

        simulator = NavigationSimulator(dashboard, sleep=blocked_sleep)
        await simulator.start("Mini Tirupati", guide)
        self.assertTrue(simulator.running)

        await simulator.cancel(guide)

        self.assertFalse(simulator.running)
        self.assertFalse(dashboard.data["nav_active"])
        self.assertEqual(dashboard.data["navigation"]["status"], "cancelled")
        self.assertEqual(spoken[-1], "Navigation cancelled.")


if __name__ == "__main__":
    unittest.main()
