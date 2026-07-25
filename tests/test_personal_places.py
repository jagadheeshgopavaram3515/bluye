"""Proves personal places store/resolve and short-circuit the search pipeline."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from navigation import personal_places as pp  # noqa: E402
from navigation.navigation_state import Geocoded  # noqa: E402


class PersonalPlacesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(
            suffix=".json", delete=False, mode="w")
        self._tmp.close()
        os.unlink(self._tmp.name)  # start with no file
        self._orig_file = config.PERSONAL_PLACES_FILE
        config.PERSONAL_PLACES_FILE = self._tmp.name

    def tearDown(self):
        config.PERSONAL_PLACES_FILE = self._orig_file
        if os.path.exists(self._tmp.name):
            os.unlink(self._tmp.name)

    def test_set_get_roundtrip_and_persistence(self):
        pp.set_place("home", "Home", 17.44, 78.39)
        rec = pp.get("home")
        self.assertEqual(rec["name"], "Home")
        self.assertAlmostEqual(rec["latitude"], 17.44)
        # A fresh read (simulating a new process) still sees it.
        self.assertIn("home", pp.get_all())

    def test_aliases_normalise_to_slots(self):
        pp.set_place("work", "My Office", 17.45, 78.38)   # work -> office
        self.assertIsNotNone(pp.get("office"))
        pp.set_place("cafe", "Beans", 17.43, 78.46)       # cafe -> favourite_cafe
        self.assertIsNotNone(pp.get("favourite_cafe"))

    def test_unknown_slot_rejected(self):
        with self.assertRaises(ValueError):
            pp.set_place("spaceship", "X", 1.0, 2.0)

    def test_delete(self):
        pp.set_place("gym", "Gym", 17.4, 78.4)
        self.assertTrue(pp.delete("gym"))
        self.assertFalse(pp.delete("gym"))  # already gone
        self.assertIsNone(pp.get("gym"))

    def test_match_returns_saved_coordinates(self):
        pp.set_place("home", "Home", 17.441, 78.391)
        for phrase in ("home", "my home", "to home"):
            geo = pp.match(phrase)
            self.assertIsInstance(geo, Geocoded, msg=phrase)
            self.assertAlmostEqual(geo.latitude, 17.441, places=3)

    def test_office_and_gym_phrases(self):
        pp.set_place("office", "Office", 17.45, 78.38)
        pp.set_place("gym", "Gym", 17.46, 78.37)
        self.assertAlmostEqual(pp.match("navigate to office").latitude, 17.45, places=2)
        self.assertAlmostEqual(pp.match("my gym").latitude, 17.46, places=2)

    def test_unsaved_slot_falls_through(self):
        # Detected as a personal place, but nothing saved → None (pipeline handles).
        self.assertIsNone(pp.match("office"))

    def test_non_personal_place_is_none(self):
        pp.set_place("home", "Home", 1.0, 2.0)
        self.assertIsNone(pp.match("Charminar"))
        self.assertIsNone(pp.match("Tank Bund"))

    def test_generic_cafe_is_not_personal(self):
        # A plain "cafe" should go to place search, not the favourite-cafe slot.
        pp.set_place("favourite_cafe", "Beans", 17.43, 78.46)
        self.assertIsNone(pp.detect_slot("cafe"))
        self.assertIsNotNone(pp.detect_slot("my favourite cafe"))


if __name__ == "__main__":
    unittest.main()
