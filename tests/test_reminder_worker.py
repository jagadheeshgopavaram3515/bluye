"""Companion Reminder Worker: due-window logic, text, and the speech bridge.

Pure-function tests for the firing decision (no clock/network needed) plus the
SpeechBridge registry contract (speaks only when a frontend is connected).
"""
import asyncio
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from assistant.reminders import companion  # noqa: E402
from api.speech_bridge import SpeechBridge  # noqa: E402


def _routine(time24="17:30", days=None, activity="gym"):
    return {"activity": activity, "time": "5:30 PM", "time24": time24,
            "days": days or list(companion._WEEKDAY), "frequency": "daily",
            "active": True}


class ShouldFireTests(unittest.TestCase):
    def setUp(self):
        # Deterministic window/buffer regardless of env.
        self._b, self._w = config.REMINDER_BUFFER_MIN, config.REMINDER_WINDOW_MIN
        config.REMINDER_BUFFER_MIN = 10.0
        config.REMINDER_WINDOW_MIN = 20.0
        # A Monday at various times; routine runs every day so weekday is neutral.
        self.base = datetime(2026, 7, 27, 0, 0)

    def tearDown(self):
        config.REMINDER_BUFFER_MIN, config.REMINDER_WINDOW_MIN = self._b, self._w

    def at(self, hh, mm):
        return self.base.replace(hour=hh, minute=mm)

    def test_not_yet(self):
        # gym 17:30, travel 0 -> reminder at 17:20; 17:15 is too early.
        self.assertIsNone(companion.should_fire(self.at(17, 15), _routine(), 0))

    def test_fires_in_window(self):
        got = companion.should_fire(self.at(17, 22), _routine(), 0)
        self.assertIsNotNone(got)
        self.assertAlmostEqual(got, 8.0, delta=0.1)  # 8 min until leave (17:30)

    def test_travel_shifts_reminder_earlier(self):
        # travel 20 -> leave 17:10, reminder 17:00. At 17:05 it should fire.
        got = companion.should_fire(self.at(17, 5), _routine(), 20)
        self.assertIsNotNone(got)
        self.assertAlmostEqual(got, 5.0, delta=0.1)  # 5 min until leave (17:10)

    def test_missed_window(self):
        # reminder at 17:20, window 20 min -> after 17:40 it's skipped.
        self.assertIsNone(companion.should_fire(self.at(17, 45), _routine(), 0))

    def test_wrong_day(self):
        other = companion._WEEKDAY[(self.at(17, 22).weekday() + 1) % 7]
        self.assertIsNone(companion.should_fire(self.at(17, 22), _routine(days=[other]), 0))

    def test_inactive_routine(self):
        r = _routine(); r["active"] = False
        self.assertIsNone(companion.should_fire(self.at(17, 22), r, 0))


class ReminderTextTests(unittest.TestCase):
    def test_lead_text(self):
        t = companion.reminder_text("gym", "5:30 PM", 8)
        self.assertIn("gym", t)
        self.assertIn("8 minutes", t)
        self.assertIn("5:30 PM", t)

    def test_now_text(self):
        t = companion.reminder_text("gym", "5:30 PM", 0)
        self.assertIn("head out", t)


class SpeechBridgeTests(unittest.TestCase):
    def test_speak_noop_when_no_frontend(self):
        b = SpeechBridge()
        self.assertFalse(b.is_active())
        self.assertFalse(asyncio.run(b.speak("hi")))

    def test_speak_calls_registered_speaker(self):
        b = SpeechBridge()
        said = []

        async def speaker(text):
            said.append(text)

        b.register(speaker)
        self.assertTrue(b.is_active())
        self.assertTrue(asyncio.run(b.speak("leave for gym")))
        self.assertEqual(said, ["leave for gym"])

        b.unregister(speaker)
        self.assertFalse(b.is_active())


if __name__ == "__main__":
    unittest.main()
