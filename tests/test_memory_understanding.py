"""Memory Understanding Layer: canonical multilingual extraction."""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from assistant.events.dispatcher import EventDispatcher  # noqa: E402
from assistant.events.events import ConversationFinishedEvent, MemoryUnderstoodEvent  # noqa: E402
from assistant.memory import routines, understanding  # noqa: E402
from assistant.memory.schema import MemoryObject  # noqa: E402
from navigation import place_worker  # noqa: E402

_HINDI_GYM_ROUTINE = (
    "\u092e\u0948\u0902 \u0930\u094b\u091c\u093c 5:30 "
    "\u092c\u091c\u0947 \u091c\u093f\u092e "
    "\u091c\u093e\u0924\u093e \u0939\u0942\u0901"
)
_TELUGU_GYM_ROUTINE = (
    "\u0c28\u0c47\u0c28\u0c41 \u0c2a\u0c4d\u0c30\u0c24\u0c3f\u0c30\u0c4b\u0c1c\u0c41 "
    "5:30\u0c15\u0c3f \u0c1c\u0c3f\u0c2e\u0c4d\u200c\u0c15\u0c3f "
    "\u0c35\u0c46\u0c33\u0c4d\u0c24\u0c3e\u0c28\u0c41"
)
_TELUGU_NEW_GYM = (
    "\u0c07\u0c26\u0c3f \u0c28\u0c3e "
    "\u0c15\u0c4a\u0c24\u0c4d\u0c24 \u0c1c\u0c3f\u0c2e\u0c4d"
)


class MemoryUnderstandingTests(unittest.TestCase):
    def _wait(self, cond, timeout=2.0):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.01)
        return False

    def test_routine_extracts_across_languages(self):
        cases = [
            ("I usually go to the gym at 5:30 PM", "en"),
            ("main roz 5:30 baje gym jaata hoon", "hinglish"),
            (_HINDI_GYM_ROUTINE, "hi"),
            (_TELUGU_GYM_ROUTINE, "te"),
        ]
        for text, language in cases:
            with self.subTest(language=language):
                memories = understanding.extract_memories(text)
                routine = next(m for m in memories if m.type == "routine")
                self.assertEqual(routine.payload["activity"], "gym")
                self.assertEqual(routine.payload["time24"], "17:30")
                self.assertEqual(routine.payload["frequency"], "daily")
                self.assertGreaterEqual(routine.confidence, 0.9)

    def test_casual_text_does_not_create_memory(self):
        self.assertEqual(understanding.extract_memories("let's go to the gym at 6"), [])

    def test_time_less_routine_is_still_canonical(self):
        memories = understanding.extract_memories("I usually go to gym")
        routine = next(m for m in memories if m.type == "routine")
        self.assertEqual(routine.payload["activity"], "gym")
        self.assertNotIn("time24", routine.payload)
        self.assertEqual(routine.payload["frequency"], "daily")

    def test_forget_gym_emits_lifecycle_delete(self):
        memories = understanding.extract_memories("forget my gym")
        routine = next(m for m in memories if m.type == "routine")
        place = next(m for m in memories if m.type == "personal_place")
        self.assertEqual(routine.payload["action"], "delete")
        self.assertEqual(place.payload["action"], "delete")

    def test_personal_place_extracts_canonical_slot(self):
        memories = understanding.extract_memories("this is my new gym")
        place = next(m for m in memories if m.type == "personal_place")
        self.assertEqual(place.payload["slot"], "gym")
        self.assertEqual(place.payload["action"], "set")

    def test_understanding_publishes_on_same_dispatcher(self):
        dispatcher = EventDispatcher()
        seen = []
        understanding.register(dispatcher)
        dispatcher.subscribe(MemoryUnderstoodEvent, lambda e: seen.extend(e.memories), name="seen")
        dispatcher.start()
        try:
            dispatcher.publish(ConversationFinishedEvent(
                user_text="main roz 5:30 baje gym jaata hoon"))
            self.assertTrue(self._wait(lambda: len(seen) == 1))
            self.assertEqual(seen[0].payload["activity"], "gym")
        finally:
            dispatcher.stop()


class CanonicalWorkerConsumptionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp.close()
        self._orig_routines = config.ROUTINES_FILE
        config.ROUTINES_FILE = self._tmp.name

        self.place_calls = []
        self._orig_set = place_worker.personal_places.set_place
        self._orig_del = place_worker.personal_places.delete
        place_worker.personal_places.set_place = self._fake_set
        place_worker.personal_places.delete = self._fake_delete

    def tearDown(self):
        config.ROUTINES_FILE = self._orig_routines
        os.unlink(self._tmp.name)
        place_worker.personal_places.set_place = self._orig_set
        place_worker.personal_places.delete = self._orig_del

    def _fake_set(self, slot, name, lat, lon, **kw):
        self.place_calls.append(("set", slot, round(lat, 4), round(lon, 4), kw.get("source")))
        return {"name": name, "latitude": lat, "longitude": lon}

    def _fake_delete(self, slot):
        self.place_calls.append(("delete", slot))
        return True

    def test_routine_worker_consumes_canonical_memory(self):
        memory = MemoryObject(type="routine", language="hi", confidence=0.95, payload={
            "activity": "gym",
            "time": "5:30 PM",
            "time24": "17:30",
            "days": routines._ALL_DAYS,
            "frequency": "daily",
            "action": "create",
        })
        event = MemoryUnderstoodEvent(
            conversation=ConversationFinishedEvent(user_text=_HINDI_GYM_ROUTINE),
            memories=[memory],
        )
        routines.handle_understood(event)
        self.assertEqual(routines.get_all()["gym"]["time24"], "17:30")
        self.assertEqual(routines.get_all()["gym"]["source"], "canonical:hi")

    def test_routine_worker_ignores_low_confidence(self):
        memory = MemoryObject(type="routine", confidence=0.2, payload={
            "activity": "gym", "time": "5:30 PM", "time24": "17:30",
        })
        routines.handle_understood(MemoryUnderstoodEvent(
            conversation=ConversationFinishedEvent(user_text="maybe gym"),
            memories=[memory],
        ))
        self.assertEqual(routines.get_all(), {})

    def test_place_worker_consumes_canonical_memory(self):
        memory = MemoryObject(type="personal_place", language="te", confidence=0.96, payload={
            "slot": "gym",
            "action": "set",
        })
        event = MemoryUnderstoodEvent(
            conversation=ConversationFinishedEvent(
                user_text=_TELUGU_NEW_GYM,
                gps={"connected": True, "latitude": 17.36, "longitude": 78.43},
            ),
            memories=[memory],
        )
        place_worker.handle_understood(event)
        self.assertEqual(self.place_calls, [("set", "gym", 17.36, 78.43, "canonical:te")])


if __name__ == "__main__":
    unittest.main()
