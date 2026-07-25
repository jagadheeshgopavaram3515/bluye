"""Proves the AI destination resolver normalises messy spoken place names.

The LLM is stubbed (no network) so these tests are deterministic. We verify:
  * a confident resolution returns the canonical name + clamped confidence,
  * successful resolutions are cached (one LLM call for a repeated destination),
  * low confidence / malformed / empty replies degrade to a zero-confidence
    fallback so the caller uses the raw geocoder,
  * a raised LLM error never propagates.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from navigation import destination_resolver as dr  # noqa: E402


class _FakeLLM:
    """Stands in for _ResolverLLM: returns a canned JSON string and counts calls."""

    def __init__(self, reply):
        self._reply = reply
        self.calls = 0

    def resolve(self, user_text, context=None):
        self.calls += 1
        self.last_context = context
        if isinstance(self._reply, Exception):
            raise self._reply
        return self._reply


class DestinationResolverTests(unittest.TestCase):
    def setUp(self):
        dr.clear_cache()
        # Force _get_llm() to return our stub without importing the SDK.
        self._orig_llm = dr._llm
        self._orig_failed = dr._llm_failed
        self._orig_enabled = config.DEST_RESOLVER_ENABLED
        config.DEST_RESOLVER_ENABLED = True
        dr._llm_failed = False

    def tearDown(self):
        dr._llm = self._orig_llm
        dr._llm_failed = self._orig_failed
        config.DEST_RESOLVER_ENABLED = self._orig_enabled
        dr.clear_cache()

    def _install(self, reply):
        fake = _FakeLLM(reply)
        dr._llm = fake
        return fake

    def test_confident_resolution_returns_canonical_name(self):
        self._install(
            '{"resolved_name": "Golconda Fort Hyderabad Telangana India", '
            '"confidence": 0.97}')
        result = dr.resolve_destination("Golkonda")
        self.assertEqual(result["resolved_name"],
                         "Golconda Fort Hyderabad Telangana India")
        self.assertAlmostEqual(result["confidence"], 0.97)

    def test_fenced_json_is_parsed(self):
        self._install(
            '```json\n{"resolved_name": "Charminar Hyderabad Telangana India", '
            '"confidence": 0.98}\n```')
        result = dr.resolve_destination("Charminar")
        self.assertEqual(result["resolved_name"],
                         "Charminar Hyderabad Telangana India")

    def test_successful_resolution_is_cached(self):
        fake = self._install(
            '{"resolved_name": "Hitech City Hyderabad Telangana India", '
            '"confidence": 0.95}')
        first = dr.resolve_destination("Hitech City")
        second = dr.resolve_destination("hitech city")  # case-insensitive key
        self.assertEqual(first, second)
        self.assertEqual(fake.calls, 1)  # second answer came from cache

    def test_low_confidence_is_not_cached(self):
        fake = self._install(
            '{"resolved_name": "Somewhere", "confidence": 0.10}')
        dr.resolve_destination("mumble")
        dr.resolve_destination("mumble")
        self.assertEqual(fake.calls, 2)  # retried, not cached

    def test_confidence_is_clamped(self):
        self._install('{"resolved_name": "X City India", "confidence": 5}')
        self.assertEqual(dr.resolve_destination("X")["confidence"], 1.0)

    def test_empty_name_yields_zero_confidence(self):
        self._install('{"resolved_name": "", "confidence": 0.9}')
        result = dr.resolve_destination("???")
        self.assertEqual(result["confidence"], 0.0)
        self.assertEqual(result["resolved_name"], "???")

    def test_malformed_json_falls_back(self):
        self._install("not json at all")
        result = dr.resolve_destination("Golkonda")
        self.assertEqual(result, {"resolved_name": "Golkonda", "confidence": 0.0})

    def test_llm_error_falls_back(self):
        self._install(RuntimeError("gemini down"))
        result = dr.resolve_destination("Golkonda")
        self.assertEqual(result, {"resolved_name": "Golkonda", "confidence": 0.0})

    def test_empty_input_short_circuits(self):
        fake = self._install('{"resolved_name": "x", "confidence": 1}')
        result = dr.resolve_destination("   ")
        self.assertEqual(result, {"resolved_name": "", "confidence": 0.0})
        self.assertEqual(fake.calls, 0)  # never hits the LLM

    def test_disabled_layer_falls_back_without_calling_llm(self):
        fake = self._install('{"resolved_name": "x", "confidence": 1}')
        config.DEST_RESOLVER_ENABLED = False
        result = dr.resolve_destination("Golkonda")
        self.assertEqual(result, {"resolved_name": "Golkonda", "confidence": 0.0})
        self.assertEqual(fake.calls, 0)


if __name__ == "__main__":
    unittest.main()
