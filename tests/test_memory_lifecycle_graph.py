"""Canonical memory registry, lifecycle, and graph tests."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

from pathlib import Path

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant import config  # noqa: E402
from assistant.events.events import ConversationFinishedEvent, MemoryUnderstoodEvent  # noqa: E402
from assistant.memory.canonical_worker import CanonicalMemoryWorker  # noqa: E402
from assistant.memory import registry  # noqa: E402
from assistant.memory.graph import MemoryGraph  # noqa: E402
from assistant.memory.lifecycle import CanonicalMemoryStore  # noqa: E402
from assistant.memory.schema import MemoryObject  # noqa: E402


class MemoryRegistryTests(unittest.TestCase):
    def test_supported_types_include_phase_6_registry(self):
        expected = {
            "routine", "personal_place", "reminder", "goal", "project",
            "preference", "identity", "relationship", "skill", "habit",
            "profile", "emotion", "episode", "calendar",
        }
        self.assertTrue(expected.issubset(registry.supported_types()))

    def test_stable_key_uses_type_specific_field(self):
        key = registry.stable_key("routine", {"activity": "Gym"})
        self.assertEqual(key, "routine:gym")


class MemoryLifecycleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp.close()
        self.store = CanonicalMemoryStore(self._tmp.name)

    def tearDown(self):
        os.unlink(self._tmp.name)

    def test_update_preserves_single_record_with_version_history(self):
        first = MemoryObject(type="personal_place", confidence=0.95, payload={
            "slot": "gym", "action": "set", "name": "Gym A",
        })
        second = MemoryObject(type="personal_place", confidence=0.96, payload={
            "slot": "gym", "action": "set", "name": "Gym B",
        })
        self.store.apply(first)
        updated = self.store.apply(second)
        data = self.store.store.load()
        self.assertEqual(len(data["records"]), 1)
        self.assertEqual(updated["version"], 2)
        self.assertEqual(len(data["history"]), 2)
        self.assertEqual(data["history"][1]["previous"]["payload"]["name"], "Gym A")

    def test_delete_marks_record_inactive(self):
        memory = MemoryObject(type="routine", confidence=0.95, payload={
            "activity": "gym", "action": "delete",
        })
        record = self.store.apply(memory)
        self.assertFalse(record["active"])

    def test_restore_marks_record_active(self):
        self.store.apply(MemoryObject(type="routine", confidence=0.95, payload={
            "activity": "gym", "action": "delete",
        }))
        record = self.store.apply(MemoryObject(type="routine", confidence=0.95, payload={
            "activity": "gym", "action": "restore",
        }))
        self.assertTrue(record["active"])


class MemoryGraphTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp.close()
        self.graph = MemoryGraph(self._tmp.name)

    def tearDown(self):
        os.unlink(self._tmp.name)

    def test_gym_routine_links_place_reminder_and_fitness_goal(self):
        self.graph.update_from(MemoryObject(type="routine", confidence=0.95, payload={
            "activity": "gym", "action": "create",
        }))
        data = self.graph.load()
        edges = {(e["from"], e["to"], e["relationship"]) for e in data["edges"]}
        self.assertIn(("routine:gym", "personal_place:gym", "uses_destination"), edges)
        self.assertIn(("routine:gym", "reminder:gym", "drives"), edges)
        self.assertIn(("routine:gym", "goal:fitness", "supports"), edges)

    def test_place_links_navigation_and_travel_reminder(self):
        self.graph.update_from(MemoryObject(type="personal_place", confidence=0.95, payload={
            "slot": "office", "action": "set",
        }))
        data = self.graph.load()
        edges = {(e["from"], e["to"], e["relationship"]) for e in data["edges"]}
        self.assertIn(("personal_place:office", "navigation:office", "syncs_to"), edges)
        self.assertIn(("personal_place:office", "reminder:office", "updates_travel_time"), edges)


class CanonicalMemoryWorkerTests(unittest.TestCase):
    def test_process_persists_lifecycle_graph_and_queues_indexing(self):
        with tempfile.TemporaryDirectory() as tmp:
            orig_dir = config.MEMORY_DIR
            config.MEMORY_DIR = tmp
            queued = []

            class FakeEngine:
                def record_canonical_memories(self, memories, original_text="", turn_id=None):
                    queued.append((memories, original_text, turn_id))

            try:
                worker = CanonicalMemoryWorker()
                event = MemoryUnderstoodEvent(
                    conversation=ConversationFinishedEvent(
                        user_text="main roz gym jaata hoon", turn_id="turn-1"),
                    memories=[MemoryObject(type="routine", language="hinglish", confidence=0.95,
                                           payload={"activity": "gym", "action": "create"})],
                )
                with patch("assistant.memory.engine.get_engine", return_value=FakeEngine()):
                    worker._process(event)

                self.assertTrue(Path(tmp, "canonical_memories.json").exists())
                self.assertTrue(Path(tmp, "memory_graph.json").exists())
                self.assertEqual(queued[0][1], "main roz gym jaata hoon")
                self.assertEqual(queued[0][2], "turn-1")
                self.assertEqual(queued[0][0][0].payload["activity"], "gym")
            finally:
                config.MEMORY_DIR = orig_dir


if __name__ == "__main__":
    unittest.main()
