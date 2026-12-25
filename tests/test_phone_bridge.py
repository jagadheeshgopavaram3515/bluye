"""Phone command bridge: intent detection, spoken replies, and send/correlate.

Covers the Pi side of the Android companion bridge — no phone needed.
"""
import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from api import bridge  # noqa: E402
from api.phone_bridge import PhoneCommandBridge  # noqa: E402
from api.websocket import _phone_command_reply  # noqa: E402


class DetectPhoneCommandTests(unittest.TestCase):
    def test_music(self):
        cases = {
            "play music": "music.play",
            "put on some music": "music.play",
            "pause": "music.pause",
            "next song": "music.next",
            "skip this song": "music.next",
            "previous track": "music.previous",
            "stop the music": "music.stop",
            "increase volume": "music.volume_up",
            "turn it down": "music.volume_down",
            "louder": "music.volume_up",
        }
        for text, action in cases.items():
            with self.subTest(text=text):
                got = bridge.detect_phone_command(text)
                self.assertIsNotNone(got, text)
                self.assertEqual(got["action"], action)

    def test_calls(self):
        self.assertEqual(bridge.detect_phone_command("answer the call")["action"], "call.answer")
        self.assertEqual(bridge.detect_phone_command("reject it")["action"], "call.reject")
        self.assertEqual(bridge.detect_phone_command("hang up")["action"], "call.end")
        dial = bridge.detect_phone_command("call Mom")
        self.assertEqual(dial["action"], "call.dial")
        self.assertEqual(dial["params"]["target"], "Mom")

    def test_battery_and_contacts(self):
        self.assertEqual(bridge.detect_phone_command("what is my phone battery")["action"], "battery.status")
        who = bridge.detect_phone_command("who is Raj?")
        self.assertEqual(who["action"], "contacts.search")
        self.assertEqual(who["params"]["query"], "Raj")

    def test_conversation_not_hijacked(self):
        for text in [
            "I'll call you later",
            "play it cool",
            "let's go to the next town",
            "I need to charge my energy",
            "hello",
            "what's the plan",
            "",
        ]:
            with self.subTest(text=text):
                self.assertIsNone(bridge.detect_phone_command(text))


class PhoneReplyTests(unittest.TestCase):
    def test_battery_reply(self):
        line = _phone_command_reply("battery.status", {}, {"status": "success", "battery": 82, "charging": True})
        self.assertIn("82 percent", line)
        self.assertIn("charging", line)

    def test_error_statuses(self):
        self.assertIn("isn't connected", _phone_command_reply("music.play", {}, {"status": "not_connected"}))
        self.assertIn("permission", _phone_command_reply("contacts.search", {}, {"status": "permission_denied"}))
        self.assertIn("isn't available", _phone_command_reply("music.play", {}, {"status": "not_available"}))

    def test_dial_not_found(self):
        line = _phone_command_reply("call.dial", {"target": "Zzz"}, {"status": "success", "matched": False})
        self.assertIn("couldn't find", line)

    def test_music_ack(self):
        self.assertEqual(_phone_command_reply("music.pause", {}, {"status": "success"}), "Paused.")


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_json(self, payload):
        self.sent.append(payload)


class BridgeRoundtripTests(unittest.IsolatedAsyncioTestCase):
    async def test_not_connected(self):
        b = PhoneCommandBridge()
        self.assertFalse(b.is_active())
        res = await b.send_command("battery.status")
        self.assertEqual(res["status"], "not_connected")

    async def test_command_correlated_result(self):
        b = PhoneCommandBridge()
        ws = FakeWS()
        b.register(ws)
        self.assertTrue(b.is_active())

        async def responder():
            while not ws.sent:
                await asyncio.sleep(0.005)
            b.resolve(ws.sent[-1]["cmd_id"], {"status": "success", "battery": 64})

        res, _ = await asyncio.gather(b.send_command("battery.status"), responder())
        self.assertEqual(res["battery"], 64)
        self.assertEqual(ws.sent[-1]["action"], "battery.status")

    async def test_timeout(self):
        b = PhoneCommandBridge()
        b.register(FakeWS())
        res = await b.send_command("music.play", timeout=0.1)  # never resolved
        self.assertEqual(res["status"], "timeout")

    async def test_disconnect_fails_pending(self):
        b = PhoneCommandBridge()
        ws = FakeWS()
        b.register(ws)

        async def dropper():
            while not ws.sent:
                await asyncio.sleep(0.005)
            b.unregister(ws)  # phone drops mid-command

        res, _ = await asyncio.gather(b.send_command("music.play", timeout=5), dropper())
        self.assertEqual(res["status"], "not_connected")


if __name__ == "__main__":
    unittest.main()
