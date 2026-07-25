"""Proves ambiguous local landmarks are disambiguated before geocoding.

"Golkonda" used to geocode to a place near Mumbai; the alias table rewrites it
to "Golconda Fort Hyderabad Telangana India" so the route lands at the fort.
geocode() itself is not exercised here (it hits the network) — we assert on the
pure alias-resolution step and that geocode() feeds it the resolved string.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from navigation import geocoder  # noqa: E402
from navigation.geocoder import resolve_alias  # noqa: E402


class DestinationAliasTests(unittest.TestCase):
    def test_golkonda_resolves_to_golconda_fort_hyderabad(self):
        self.assertEqual(
            resolve_alias("Golkonda"),
            "Golconda Fort Hyderabad Telangana India",
        )

    def test_alias_is_case_insensitive(self):
        for spelling in ("golkonda", "GOLKONDA", "GolKonda", "  golconda  "):
            self.assertEqual(
                resolve_alias(spelling),
                "Golconda Fort Hyderabad Telangana India",
                msg=f"failed for {spelling!r}",
            )

    def test_other_aliases(self):
        self.assertEqual(
            resolve_alias("charminar"),
            "Charminar Hyderabad Telangana India",
        )
        self.assertEqual(
            resolve_alias("Hitech City"),
            "Hitech City Hyderabad Telangana India",
        )
        self.assertEqual(
            resolve_alias("Hussain Sagar"),
            "Hussain Sagar Junction Necklace Road Hyderabad",
        )
        self.assertEqual(
            resolve_alias("Hussain Sagar, Hyderabad, Telangana, India"),
            "Hussain Sagar Junction Necklace Road Hyderabad",
        )
        self.assertEqual(
            resolve_alias("Tank Bund"),
            "Lower Tank Bund Hyderabad Telangana India",
        )
        self.assertEqual(
            resolve_alias("Airport"),
            "Airport Approach Road Shamshabad",
        )
        self.assertEqual(
            resolve_alias("Rajiv Gandhi International Airport, Hyderabad, Telangana, India"),
            "Airport Approach Road Shamshabad",
        )

    def test_unknown_destination_passes_through(self):
        self.assertEqual(resolve_alias("Some Random Place"), "Some Random Place")

    def test_empty_query(self):
        self.assertEqual(resolve_alias(""), "")
        self.assertEqual(resolve_alias(None), "")

    def test_geocode_falls_back_to_alias_when_resolver_unsure(self):
        """When the AI resolver is unavailable/low-confidence, geocode() must
        query with the manual-alias string, not the raw one."""
        captured = {}

        class _FakeResp:
            def raise_for_status(self):
                pass

            def json(self):
                return [{"lat": "17.3833", "lon": "78.4011",
                         "display_name": "Golconda Fort, Hyderabad"}]

        def fake_get(url, params=None, headers=None, timeout=None):
            captured["q"] = params["q"]
            return _FakeResp()

        # Force the fallback path: resolver returns zero confidence (as if the LLM
        # were offline), so geocode() must use the manual alias table.
        orig_get = geocoder.requests.get
        orig_resolve = geocoder.resolve_destination
        geocoder.requests.get = fake_get
        geocoder.resolve_destination = lambda t, ctx=None: {"resolved_name": t, "confidence": 0.0}
        try:
            result = geocoder.geocode("Golkonda")
        finally:
            geocoder.requests.get = orig_get
            geocoder.resolve_destination = orig_resolve

        self.assertEqual(captured["q"], "Golconda Fort Hyderabad Telangana India")
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.latitude, 17.3833, places=3)

    def test_geocode_uses_ai_resolution_when_confident(self):
        """A confident AI resolution wins over the raw text and the alias table."""
        captured = {}

        class _FakeResp:
            def raise_for_status(self):
                pass

            def json(self):
                return [{"lat": "17.3833", "lon": "78.4011",
                         "display_name": "Golconda Fort, Hyderabad"}]

        def fake_get(url, params=None, headers=None, timeout=None):
            captured["q"] = params["q"]
            return _FakeResp()

        orig_get = geocoder.requests.get
        orig_resolve = geocoder.resolve_destination
        geocoder.requests.get = fake_get
        geocoder.resolve_destination = lambda t, ctx=None: {
            "resolved_name": "Golconda Fort Hyderabad Telangana India",
            "confidence": 0.97,
        }
        try:
            result = geocoder.geocode("golkonda fort thingy")  # not in alias table
        finally:
            geocoder.requests.get = orig_get
            geocoder.resolve_destination = orig_resolve

        self.assertEqual(captured["q"], "Golconda Fort Hyderabad Telangana India")
        self.assertIsNotNone(result)

    def test_confident_ai_resolution_is_still_alias_normalized(self):
        """Gemini can over-qualify RGIA into a string Nominatim rejects; the
        known local alias must still normalize that confident result to a
        routable approach road."""
        captured = {}

        class _FakeResp:
            def raise_for_status(self):
                pass

            def json(self):
                return [{"lat": "17.2403", "lon": "78.4294",
                         "display_name": "Airport Approach Road, Shamshabad"}]

        def fake_get(url, params=None, headers=None, timeout=None):
            captured["q"] = params["q"]
            return _FakeResp()

        orig_get = geocoder.requests.get
        orig_resolve = geocoder.resolve_destination
        geocoder.requests.get = fake_get
        geocoder.resolve_destination = lambda t, ctx=None: {
            "resolved_name": "Rajiv Gandhi International Airport, Hyderabad, Telangana, India",
            "confidence": 1.0,
        }
        try:
            result = geocoder.geocode("Airport")
        finally:
            geocoder.requests.get = orig_get
            geocoder.resolve_destination = orig_resolve

        self.assertEqual(captured["q"], "Airport Approach Road Shamshabad")
        self.assertIsNotNone(result)


if __name__ == "__main__":
    unittest.main()
