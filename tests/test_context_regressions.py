from types import SimpleNamespace
from unittest.mock import patch

from assistant import config
from assistant.memory.engine import MemoryEngine
from assistant.realtime.manager import RealTimeManager
from assistant.time_context import now as local_now


def test_local_clock_is_ist():
    value = local_now()
    assert value.utcoffset().total_seconds() == 5.5 * 60 * 60


def test_local_time_and_casual_now_do_not_trigger_web():
    with patch.object(config, "REALTIME_ENABLED", True):
        manager = RealTimeManager.__new__(RealTimeManager)
        assert not manager.needs_realtime("Hey, what is the time right now?")
        assert not manager.needs_realtime("Are you able to hear me now?")
        assert manager.needs_realtime("What is the weather right now?")
        assert manager.needs_realtime("What is the time in London?")


class _Render:
    def __init__(self, value):
        self.value = value

    def render(self, *args, **kwargs):
        return self.value


def _memory_engine_for_read_test():
    engine = MemoryEngine.__new__(MemoryEngine)
    engine.relationship = _Render("bond")
    engine.profile = _Render("location: near Golconda\nlikes: food")
    engine.projects = SimpleNamespace(find_mentioned=lambda query: [], active=lambda limit: [])
    engine.episodic = SimpleNamespace(
        recent=lambda limit, min_importance: [{"summary": "Golconda trip"}],
        render=lambda episode: "- Golconda trip",
    )
    engine.emotional = _Render("")
    engine.working = _Render("")
    engine._index_if_ready = lambda: None
    return engine


def test_casual_memory_context_does_not_dump_old_profile_or_milestones():
    context = _memory_engine_for_read_test().build_context("How are you today?")
    assert "Relationship:" in context
    assert "Golconda" not in context
    assert "food" not in context


def test_explicit_recall_still_includes_profile_and_milestones():
    context = _memory_engine_for_read_test().build_context(
        "Do you remember where I live?", recall=True,
    )
    assert "location: near Golconda" in context
    assert "Recent milestones:" in context
