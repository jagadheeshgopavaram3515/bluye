"""Routine Worker: deterministic routine extraction + upsert/delete.

Proves the extractor fires only on real routines (habit cue + time + activity),
parses time/days correctly, and that handle() stores exactly one routine per
activity (no duplicates).
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from assistant.events.events import ConversationFinishedEvent  # noqa: E402
from assistant.memory import routines  # noqa: E402


class ExtractRoutineTests(unittest.TestCase):
    def test_extracts_gym_evening(self):
        r = routines.extract_routine("I usually go to the gym at 5:30 PM")
        self.assertIsNotNone(r)
        self.assertEqual(r["activity"], "gym")
        self.assertEqual(r["time24"], "17:30")
        self.assertEqual(r["frequency"], "daily")

    def test_extracts_office_weekdays_24h(self):
        r = routines.extract_routine("I go to office at 9:00 every weekday")
        self.assertIsNotNone(r)
        self.assertEqual(r["activity"], "office")
        self.assertEqual(r["time24"], "09:00")
        self.assertEqual(r["days"], ["mon", "tue", "wed", "thu", "fri"])
        self.assertEqual(r["frequency"], "weekdays")

    def test_extracts_bare_activity(self):
        r = routines.extract_routine("gym at 6 am, every day")
        self.assertIsNotNone(r)
        self.assertEqual(r["activity"], "gym")
        self.assertEqual(r["time24"], "06:00")

    def test_requires_habit_cue(self):
        # A one-off plan with a time but NO habit cue must not become a routine.
        self.assertIsNone(routines.extract_routine("meet me at 5 pm today"))
        self.assertIsNone(routines.extract_routine("let's go to the gym at 6"))

    def test_requires_time(self):
        self.assertIsNone(routines.extract_routine("I usually go to the gym"))

    def test_casual_is_none(self):
        for t in ["hello", "I'm bored", "", "take me home"]:
            self.assertIsNone(routines.extract_routine(t))


class RoutineStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp.close()
        self._orig = config.ROUTINES_FILE
        config.ROUTINES_FILE = self._tmp.name

    def tearDown(self):
        config.ROUTINES_FILE = self._orig
        os.unlink(self._tmp.name)

    def test_upsert_then_update_no_duplicate(self):
        routines.upsert("gym", "5:30 PM", "17:30", ["mon"], "weekly")
        routines.upsert("gym", "6:00 AM", "06:00", routines._ALL_DAYS, "daily")
        allr = routines.get_all()
        self.assertEqual(len(allr), 1)  # one active routine per activity
        self.assertEqual(allr["gym"]["time24"], "06:00")
        self.assertEqual(allr["gym"]["frequency"], "daily")

    def test_handle_learns_and_deletes(self):
        routines.handle(ConversationFinishedEvent(user_text="I usually hit the gym at 5:30 pm"))
        self.assertIn("gym", routines.get_all())
        routines.handle(ConversationFinishedEvent(user_text="forget my gym routine"))
        self.assertNotIn("gym", routines.get_all())

    def test_handle_ignores_casual(self):
        routines.handle(ConversationFinishedEvent(user_text="I'm hungry, let's ride"))
        self.assertEqual(routines.get_all(), {})


if __name__ == "__main__":
    unittest.main()
