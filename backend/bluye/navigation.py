"""Deterministic mock navigation state machine for the Bluye dashboard.

No maps, GPS, coordinates, network route service, Gemini call, or TTS engine is
implemented here. The simulator only publishes fixed route snapshots and asks
its caller to deliver four guidance lines through Bluye's existing voice path.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from api import trace

GuidanceCallback = Callable[[str], Awaitable[None]]
NAV_CLEAR_SIGNAL = "__BLUYE_NAV_CLEAR__"

IDLE_NAVIGATION = {
    "status": "idle",
    "destination": "",
    "next_turn": "",
    "distance": "",
    "road": "",
    "remaining": "",
    "eta": "",
    "progress": 0,
    "current_segment": "",
}

_STAGES = (
    (5, "Attapur", 10, "Head north", "1.2 km", "PV Narasimha Rao Expressway", "8.4 km", "14 min"),
    (10, "Mehdipatnam", 35, "Continue straight", "2.1 km", "Mehdipatnam Main Road", "6.2 km", "10 min"),
    (10, "Jubilee Hills", 70, "Turn left", "300 m", "Road No. 45", "2.7 km", "5 min"),
    (10, "Mini Tirupati", 100, "Destination ahead", "100 m", "Mini Tirupati Road", "0.1 km", "1 min"),
)


class NavigationSimulator:
    """Own one process-wide mock route and publish immutable state snapshots."""

    def __init__(self, dashboard: Any, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self._dashboard = dashboard
        self._sleep = sleep
        self._task: asyncio.Task | None = None
        self._guidance: GuidanceCallback | None = None
        self._generation = 0
        self._arrival_done: asyncio.Event | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self, destination: str, guidance: GuidanceCallback) -> None:
        await self._cancel_task()
        self._generation += 1
        generation = self._generation
        self._arrival_done = asyncio.Event()
        destination = (destination or "Mini Tirupati").strip() or "Mini Tirupati"
        self._guidance = guidance
        self._publish(
            True,
            status="starting",
            destination=destination,
            next_turn="Head north",
            distance="1.2 km",
            road="Attapur",
            remaining="9.6 km",
            eta="16 min",
            progress=0,
            current_segment="",
        )
        trace.log("NAV START", destination=destination)
        await self._guide(f"Starting navigation to {destination}.", generation)
        if generation != self._generation:
            return
        self._task = asyncio.create_task(self._run(destination, generation), name="mock-navigation")

    async def cancel(self, guidance: GuidanceCallback | None = None) -> None:
        self._generation += 1
        await self._cancel_task()
        self._dashboard.set(
            nav_active=False,
            navigation={**IDLE_NAVIGATION, "status": "cancelled"},
        )
        if self._arrival_done is not None:
            self._arrival_done.set()
        trace.log("NAV CANCELLED")
        if guidance is not None:
            await self._safe_guidance(guidance, NAV_CLEAR_SIGNAL)
        self._guidance = None

    async def complete_arrival(self, guidance: GuidanceCallback | None = None) -> None:
        """Hide the map after the arrival line has finished playing."""
        current = self._dashboard.snapshot().get("navigation", {})
        if current.get("status") != "arrived":
            return
        self._dashboard.set(
            nav_active=False,
            navigation={**IDLE_NAVIGATION, "status": "arrived"},
        )
        if self._arrival_done is not None:
            self._arrival_done.set()
        trace.log("NAV ARRIVAL CLEANUP")
        if guidance is not None:
            await self._safe_guidance(guidance, NAV_CLEAR_SIGNAL)
        self._guidance = None

    async def wait(self) -> None:
        """Wait for the active simulation; primarily useful for verification."""
        task = self._task
        if task is not None:
            await task

    async def _run(self, destination: str, generation: int) -> None:
        this_task = asyncio.current_task()
        try:
            for delay, segment, progress, next_turn, distance, road, remaining, eta in _STAGES:
                await self._sleep(delay)
                if generation != self._generation:
                    return
                display_segment = destination if progress == 100 else segment
                self._publish(
                    True,
                    status="navigating",
                    destination=destination,
                    next_turn=next_turn,
                    distance=distance,
                    road=road,
                    remaining=remaining,
                    eta=eta,
                    progress=progress,
                    current_segment=display_segment,
                )
                trace.log("NAV UPDATE", segment=display_segment, progress=progress)
                if progress == 70:
                    await self._guide("Turn left in 300 meters.", generation)
                elif progress == 100:
                    await self._guide("Almost there. Destination is just ahead.", generation)

            await self._sleep(5)
            if generation != self._generation:
                return
            self._publish(
                True,
                status="arrived",
                destination=destination,
                next_turn="Arrived",
                distance="0 m",
                road=destination,
                remaining="0 km",
                eta="0 min",
                progress=100,
                current_segment=destination,
            )
            trace.log("NAV ARRIVED")
            await self._guide(
                f"We've arrived at {destination}. One of Hyderabad's landmarks. Enjoy the visit.",
                generation,
            )
            if generation != self._generation:
                return
            try:
                arrival_done = self._arrival_done
                if arrival_done is not None:
                    await asyncio.wait_for(arrival_done.wait(), timeout=30.0)
            except asyncio.TimeoutError:
                await self.complete_arrival(None)
        except asyncio.CancelledError:
            raise
        finally:
            if self._task is this_task:
                self._task = None
            if generation == self._generation:
                self._guidance = None

    def _publish(self, active: bool, **navigation: Any) -> None:
        self._dashboard.set(
            nav_active=active,
            navigation={**IDLE_NAVIGATION, **navigation},
        )

    async def _guide(self, text: str, generation: int) -> None:
        if generation == self._generation and self._guidance is not None:
            await self._safe_guidance(self._guidance, text)

    @staticmethod
    async def _safe_guidance(callback: GuidanceCallback, text: str) -> None:
        try:
            await callback(text)
        except Exception as exc:
            # Dashboard progress must survive a closed voice socket/TTS client.
            trace.failure("NAV GUIDANCE", exc)

    async def _cancel_task(self) -> None:
        task = self._task
        self._task = None
        if task is None or task.done() or task is asyncio.current_task():
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
