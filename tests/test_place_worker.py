"""Place Worker: conversational CRUD extraction + GPS-gated saves.

Proves the regex extractor only fires on real place declarations (not casual
mentions), and that handle() writes/deletes via personal_places using the event's
GPS — with no I/O in the extractor itself.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant.events.events import ConversationFinishedEvent  # noqa: E402
from navigation import place_worker  # noqa: E402


class ExtractPlaceCommandTests(unittest.TestCase):
    def test_set_variants(self):
        for text, slot in [
            ("this is my home", "home"),
            ("save this as my office", "office"),
            ("this is my new gym", "gym"),
            ("make this my favourite cafe", "favourite_cafe"),
            ("remember this as my house", "home"),
            ("this location is my workplace", "office"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(
                    place_worker.extract_place_command(text), {"op": "set", "slot": slot})

    def test_delete_variants(self):
        for text, slot in [
            ("forget my home", "home"),
            ("delete my office", "office"),
            ("remove my gym", "gym"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(
                    place_worker.extract_place_command(text), {"op": "delete", "slot": slot})

    def test_casual_mentions_do_nothing(self):
        # No save/delete cue, or no "my <slot>" -> must NOT trigger a place op.
        for text in [
            "I'm going home now",
            "let's ride to the gym",
            "take me home",           # navigation intent, not a save
            "my home is where the heart is",  # no save cue
            "hello",
            "",
            "this is a nice place",   # no slot
        ]:
            with self.subTest(text=text):
                self.assertIsNone(place_worker.extract_place_command(text))


class PlaceWorkerHandleTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self._orig_set = place_worker.personal_places.set_place
        self._orig_del = place_worker.personal_places.delete
        place_worker.personal_places.set_place = self._fake_set
        place_worker.personal_places.delete = self._fake_delete

    def tearDown(self):
        place_worker.personal_places.set_place = self._orig_set
        place_worker.personal_places.delete = self._orig_del

    def _fake_set(self, slot, name, lat, lon, **kw):
        self.calls.append(("set", slot, round(lat, 4), round(lon, 4)))
        return {"name": name, "latitude": lat, "longitude": lon}

    def _fake_delete(self, slot):
        self.calls.append(("delete", slot))
        return True

    def _event(self, text, connected=True, lat=17.36, lon=78.43):
        return ConversationFinishedEvent(
            user_text=text, assistant_reply="ok",
            gps={"connected": connected, "latitude": lat, "longitude": lon})

    def test_set_uses_gps(self):
        place_worker.handle(self._event("this is my home"))
        self.assertEqual(self.calls, [("set", "home", 17.36, 78.43)])

    def test_set_skipped_without_gps(self):
        place_worker.handle(self._event("this is my home", connected=False, lat=None, lon=None))
        self.assertEqual(self.calls, [])  # no coordinates -> no write

    def test_delete_ignores_gps(self):
        place_worker.handle(self._event("forget my gym", connected=False, lat=None, lon=None))
        self.assertEqual(self.calls, [("delete", "gym")])

    def test_casual_turn_is_noop(self):
        place_worker.handle(self._event("I'm bored, let's ride"))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
