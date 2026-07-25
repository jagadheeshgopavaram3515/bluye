import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from api.websocket import _is_self_echo_transcript  # noqa: E402


class VoiceSelfEchoTests(unittest.TestCase):
    def test_filters_recent_assistant_reply_echo(self):
        spoken = "I found Golconda Fort. Calculating the route now."

        self.assertTrue(_is_self_echo_transcript(
            "found Golconda Fort calculating the route",
            spoken,
        ))

    def test_filters_close_partial_echo(self):
        spoken = "Hey, I'm here. Where are we headed?"

        self.assertTrue(_is_self_echo_transcript("where are we headed", spoken))

    def test_does_not_filter_new_user_navigation_command(self):
        spoken = "I found Charminar. Calculating the route now."

        self.assertFalse(_is_self_echo_transcript("Take me to Tank Bund", spoken))

    def test_does_not_filter_short_confirmation(self):
        spoken = "Should I start navigation?"

        self.assertFalse(_is_self_echo_transcript("yes", spoken))


if __name__ == "__main__":
    unittest.main()
