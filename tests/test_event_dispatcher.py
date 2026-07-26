"""EventDispatcher: non-blocking publish, priority order, failure isolation.

These prove the zero-regression guarantees: publish never raises, a crashing
worker never stops another worker, and events reach subscribers off-thread.
"""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant.events.dispatcher import EventDispatcher, Priority  # noqa: E402
from assistant.events.events import ConversationFinishedEvent  # noqa: E402


class EventDispatcherTests(unittest.TestCase):
    def _wait(self, cond, timeout=2.0):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.01)
        return False

    def test_publish_delivers_to_subscriber(self):
        d = EventDispatcher()
        seen = []
        d.subscribe(ConversationFinishedEvent, lambda e: seen.append(e.user_text),
                    name="a")
        d.start()
        try:
            d.publish(ConversationFinishedEvent(user_text="hello"))
            self.assertTrue(self._wait(lambda: seen == ["hello"]))
        finally:
            d.stop()

    def test_publish_never_raises_and_is_nonblocking(self):
        d = EventDispatcher(max_queue=1)
        # Not started -> nothing drains the queue; publishing past capacity must
        # NOT raise or block (the hot path can never be harmed).
        d.publish(ConversationFinishedEvent(user_text="1"))
        d.publish(ConversationFinishedEvent(user_text="2"))  # queue full -> drop
        d.publish(ConversationFinishedEvent(user_text="3"))  # dropped, no raise

    def test_crashing_worker_is_isolated(self):
        d = EventDispatcher()
        survived = []

        def boom(_e):
            raise RuntimeError("worker exploded")

        d.subscribe(ConversationFinishedEvent, boom, priority=Priority.HIGH, name="boom")
        d.subscribe(ConversationFinishedEvent, lambda e: survived.append(True),
                    priority=Priority.LOW, name="ok")
        d.start()
        try:
            d.publish(ConversationFinishedEvent(user_text="x"))
            # The second worker still runs despite the first one crashing.
            self.assertTrue(self._wait(lambda: survived == [True]))
        finally:
            d.stop()

    def test_priority_order(self):
        d = EventDispatcher()
        order = []
        d.subscribe(ConversationFinishedEvent, lambda e: order.append("low"),
                    priority=Priority.LOW, name="low")
        d.subscribe(ConversationFinishedEvent, lambda e: order.append("high"),
                    priority=Priority.HIGH, name="high")
        d.start()
        try:
            d.publish(ConversationFinishedEvent(user_text="x"))
            self.assertTrue(self._wait(lambda: len(order) == 2))
            self.assertEqual(order, ["high", "low"])
        finally:
            d.stop()

    def test_runs_off_the_publishing_thread(self):
        d = EventDispatcher()
        worker_thread = {}
        d.subscribe(ConversationFinishedEvent,
                    lambda e: worker_thread.setdefault("t", threading.get_ident()),
                    name="a")
        d.start()
        try:
            d.publish(ConversationFinishedEvent(user_text="x"))
            self.assertTrue(self._wait(lambda: "t" in worker_thread))
            self.assertNotEqual(worker_thread["t"], threading.get_ident())
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
