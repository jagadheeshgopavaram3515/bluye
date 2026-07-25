"""Proves V3 place search ranks ambiguous destinations against the rider.

The Nominatim HTTP calls and the Gemini resolver are stubbed (no network), so the
tests are deterministic. We verify:
  * an ambiguous name ("Tank Bund") picks the candidate in the rider's city over a
    more "important" one in another city,
  * a far-but-valid candidate still wins when it's the only city match,
  * required candidate fields are captured (display_name/lat/lon/importance/type),
  * an empty search result falls back to the direct geocoder,
  * a search error falls back to the direct geocoder,
  * a disabled layer routes straight to the geocoder.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from navigation import clarification_agent  # noqa: E402
from navigation import learning_agent  # noqa: E402
from navigation import place_search as ps  # noqa: E402
from navigation.navigation_state import Geocoded  # noqa: E402

# Rider standing in Hyderabad.
RIDER_LAT, RIDER_LON = 17.4200, 78.4700


def _row(name, lat, lon, importance, typ, city):
    return {
        "display_name": name,
        "lat": str(lat),
        "lon": str(lon),
        "importance": importance,
        "type": typ,
        "address": {"city": city},
    }


class PlaceSearchTests(unittest.TestCase):
    def setUp(self):
        self._orig_search = ps._search_nominatim
        self._orig_resolve = ps.resolve_search_text
        self._orig_context = ps._get_context
        self._orig_geocode = ps.geocode
        self._orig_pp_match = ps.personal_places.match
        self._orig_enabled = config.PLACE_SEARCH_ENABLED
        self._orig_confidence = config.PLACE_SEARCH_CONFIDENCE_THRESHOLD
        self._orig_history_file = config.NAVIGATION_HISTORY_FILE
        self._history_tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._history_tmp.close()
        os.unlink(self._history_tmp.name)
        config.NAVIGATION_HISTORY_FILE = self._history_tmp.name
        config.PLACE_SEARCH_ENABLED = True
        learning_agent.clear()
        ps.clear_cache()
        # Deterministic resolver + context (no Gemini / reverse-geocode network),
        # and no saved personal places interfering with the search path.
        ps.resolve_search_text = lambda q, ctx=None: q
        ps._get_context = lambda lat, lon: {
            "latitude": lat, "longitude": lon,
            "city": "Hyderabad", "state": "Telangana", "country": "India"}
        ps.personal_places.match = lambda text: None
        ps.geocode = lambda q: Geocoded(0.0, 0.0, f"GEOCODER_FALLBACK:{q}")

    def tearDown(self):
        ps._search_nominatim = self._orig_search
        ps.resolve_search_text = self._orig_resolve
        ps._get_context = self._orig_context
        ps.geocode = self._orig_geocode
        ps.personal_places.match = self._orig_pp_match
        config.PLACE_SEARCH_ENABLED = self._orig_enabled
        config.PLACE_SEARCH_CONFIDENCE_THRESHOLD = self._orig_confidence
        config.NAVIGATION_HISTORY_FILE = self._orig_history_file
        if os.path.exists(self._history_tmp.name):
            os.unlink(self._history_tmp.name)
        ps.clear_cache()

    def _parse(self, rows):
        # Reuse the real parser by feeding rows through a fake response object.
        out = []
        for r in rows:
            out.append(ps.Candidate(
                display_name=r["display_name"],
                latitude=float(r["lat"]),
                longitude=float(r["lon"]),
                importance=ps._as_importance(r.get("importance")),
                type=str(r.get("type") or ""),
                category=str(r.get("category") or ""),
                city=str((r.get("address") or {}).get("city") or ""),
            ))
        return out

    def test_city_match_beats_more_important_elsewhere(self):
        # A "Tank Bund" in the rider's city vs a more important one in Mumbai.
        rows = [
            _row("Tank Bund, Mumbai, Maharashtra, India", 19.05, 72.90, 0.80, "road", "Mumbai"),
            _row("Tank Bund, Hyderabad, Telangana, India", 17.42, 78.47, 0.40, "road", "Hyderabad"),
        ]
        ps._search_nominatim = lambda q, limit: self._parse(rows)

        result = ps.search_destination("Tank Bund", RIDER_LAT, RIDER_LON)

        self.assertIsNotNone(result)
        self.assertIn("Hyderabad", result.display_name)
        self.assertAlmostEqual(result.latitude, 17.42, places=2)

    def test_far_but_only_city_match_is_chosen(self):
        # Airport is ~30 km away but it's the sole Hyderabad candidate.
        rows = [
            _row("Airport, Bengaluru, Karnataka, India", 13.20, 77.70, 0.70, "aeroway", "Bengaluru"),
            _row("Rajiv Gandhi Intl Airport, Hyderabad, Telangana", 17.24, 78.43, 0.65, "aeroway", "Hyderabad"),
        ]
        ps._search_nominatim = lambda q, limit: self._parse(rows)

        result = ps.search_destination("Airport", RIDER_LAT, RIDER_LON)

        self.assertIsNotNone(result)
        self.assertIn("Hyderabad", result.display_name)

    def test_candidate_fields_are_captured(self):
        rows = [_row("Hussain Sagar, Hyderabad", 17.42, 78.47, 0.55, "water", "Hyderabad")]
        candidates = self._parse(rows)
        c = candidates[0]
        self.assertEqual(c.display_name, "Hussain Sagar, Hyderabad")
        self.assertAlmostEqual(c.latitude, 17.42, places=2)
        self.assertAlmostEqual(c.longitude, 78.47, places=2)
        self.assertAlmostEqual(c.importance, 0.55, places=2)
        self.assertEqual(c.type, "water")
        self.assertEqual(c.city, "Hyderabad")

    def test_empty_results_fall_back_to_geocoder(self):
        ps._search_nominatim = lambda q, limit: []
        result = ps.search_destination("Nowhereville", RIDER_LAT, RIDER_LON)
        self.assertEqual(result.display_name, "GEOCODER_FALLBACK:Nowhereville")

    def test_search_error_falls_back_to_geocoder(self):
        def boom(q, limit):
            raise RuntimeError("nominatim down")
        ps._search_nominatim = boom
        result = ps.search_destination("Charminar", RIDER_LAT, RIDER_LON)
        self.assertEqual(result.display_name, "GEOCODER_FALLBACK:Charminar")

    def test_disabled_layer_uses_geocoder(self):
        config.PLACE_SEARCH_ENABLED = False

        def boom(q, limit):
            raise AssertionError("disabled layer must not search")
        ps._search_nominatim = boom

        result = ps.search_destination("Charminar", RIDER_LAT, RIDER_LON)
        self.assertEqual(result.display_name, "GEOCODER_FALLBACK:Charminar")

    def test_empty_query_returns_none(self):
        self.assertIsNone(ps.search_destination("   ", RIDER_LAT, RIDER_LON))

    def test_category_match_prefers_matching_kind(self):
        # Two Hyderabad "Airport" hits: an aeroway and an unrelated road of the
        # same name. The category signal must favour the aeroway.
        rows = [
            _row("Airport Road, Hyderabad", 17.44, 78.46, 0.50, "residential", "Hyderabad"),
            _row("Rajiv Gandhi Intl Airport, Hyderabad", 17.24, 78.43, 0.45, "aerodrome", "Hyderabad"),
        ]
        # Tag the aerodrome row with an aeroway category (jsonv2 'category').
        rows[1]["category"] = "aeroway"
        ps._search_nominatim = lambda q, limit: self._parse(rows)

        result = ps.search_destination("Airport", RIDER_LAT, RIDER_LON)
        self.assertIn("Airport", result.display_name)
        self.assertAlmostEqual(result.latitude, 17.24, places=2)

    def test_proximity_guard_drops_faraway_namesake(self):
        # A nearby Tank Bund plus a 600 km one; the guard removes the distant one.
        rows = [
            _row("Tank Bund, Hyderabad", 17.42, 78.47, 0.40, "road", "Hyderabad"),
            _row("Tank Bund, Mumbai", 19.05, 72.90, 0.90, "road", "Mumbai"),
        ]
        ps._search_nominatim = lambda q, limit: self._parse(rows)
        result = ps.search_destination("Tank Bund", RIDER_LAT, RIDER_LON)
        self.assertAlmostEqual(result.latitude, 17.42, places=2)

    def test_personal_place_short_circuits(self):
        # A saved personal place must bypass resolver + Nominatim entirely.
        ps.personal_places.match = lambda text: Geocoded(17.441, 78.391, "Home")

        def boom(q, limit):
            raise AssertionError("personal place must skip place search")
        ps._search_nominatim = boom

        result = ps.search_destination("home", RIDER_LAT, RIDER_LON)
        self.assertEqual(result.display_name, "Home")
        self.assertAlmostEqual(result.latitude, 17.441, places=3)

    def test_successful_search_is_cached(self):
        calls = {"n": 0}

        def counting(q, limit):
            calls["n"] += 1
            return self._parse([_row("Tank Bund, Hyderabad", 17.42, 78.47, 0.4, "road", "Hyderabad")])
        ps._search_nominatim = counting

        ps.search_destination("Tank Bund", RIDER_LAT, RIDER_LON)
        ps.search_destination("Tank Bund", RIDER_LAT, RIDER_LON)
        self.assertEqual(calls["n"], 1)  # second call served from cache

    def test_nearby_search_expands_before_global(self):
        calls = []

        def expanding(q, limit, rider_lat=None, rider_lon=None, radius_km=None, timer=None):
            calls.append(radius_km)
            if radius_km == 10:
                return self._parse([_row("Mehfil Hotel, Tolichowki, Hyderabad", 17.40, 78.41, 0.4, "restaurant", "Hyderabad")])
            return []

        ps._search_nominatim = expanding
        result = ps.search_destination("Mehfil Hotel", RIDER_LAT, RIDER_LON)

        self.assertIn("Tolichowki", result.display_name)
        self.assertEqual(calls[:2], [5.0, 10.0])

    def test_learning_bias_breaks_same_city_tie(self):
        rows = [
            _row("Mehfil Hotel A, Hyderabad", 17.41, 78.42, 0.4, "restaurant", "Hyderabad"),
            _row("Mehfil Hotel B, Hyderabad", 17.41, 78.43, 0.4, "restaurant", "Hyderabad"),
        ]
        for _ in range(18):
            learning_agent.record_visit(Geocoded(17.41, 78.43, "Mehfil Hotel B, Hyderabad"))
        ps._search_nominatim = lambda q, limit: self._parse(rows)

        result = ps.search_destination("Mehfil Hotel", RIDER_LAT, RIDER_LON)

        self.assertIn("Hotel B", result.display_name)

    def test_min_score_threshold_falls_back(self):
        # Force the min score above anything achievable → fall back to geocoder.
        orig_min = config.PLACE_SEARCH_MIN_SCORE
        config.PLACE_SEARCH_MIN_SCORE = 99.0
        try:
            rows = [_row("Tank Bund, Hyderabad", 17.42, 78.47, 0.4, "road", "Hyderabad")]
            ps._search_nominatim = lambda q, limit: self._parse(rows)
            result = ps.search_destination("Tank Bund", RIDER_LAT, RIDER_LON)
            self.assertEqual(result.display_name, "GEOCODER_FALLBACK:Tank Bund")
        finally:
            config.PLACE_SEARCH_MIN_SCORE = orig_min

    def test_low_confidence_autopicks_nearby_over_geocoder(self):
        # A below-threshold best candidate records a clarification (for the UI),
        # but a NEARBY ranked candidate must win over the distant geocoder
        # namesake — the "Mehfil hotel 7 km away beats London Mehfil Hotel" rule.
        # The map opens on the nearby place, not a GEOCODER_FALLBACK.
        config.PLACE_SEARCH_CONFIDENCE_THRESHOLD = 0.98
        rows = [
            _row("Mehfil Hotel A, Hyderabad", 17.41, 78.42, 0.2, "restaurant", "Hyderabad"),
            _row("Mehfil Hotel B, Hyderabad", 17.43, 78.44, 0.2, "restaurant", "Hyderabad"),
        ]
        ps._search_nominatim = lambda q, limit: self._parse(rows)

        result = ps.search_destination("Mehfil Hotel", RIDER_LAT, RIDER_LON)
        pending = clarification_agent.snapshot()

        # Auto-picked the nearby candidate (NOT the geocoder), so the map opens
        # on the local place rather than a far namesake.
        self.assertIsNotNone(result)
        self.assertIn("Mehfil Hotel", result.display_name)
        self.assertNotIn("GEOCODER_FALLBACK", result.display_name)
        # Clarification is still recorded so the rider can switch options.
        self.assertTrue(pending["active"])
        self.assertEqual(len(pending["options"]), 2)


if __name__ == "__main__":
    unittest.main()
