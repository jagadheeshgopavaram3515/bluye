"""
BLE (Bluetooth Low Energy) manager — PLACEHOLDER.

Planned role: manage Bluetooth links for the Bluye deployment — helmet audio
pairing status, and (future) a multipoint helmet connecting directly to the Pi.
Likely backed by `bleak` on the Pi.

Not implemented yet.
"""
from __future__ import annotations


class BLEManager:
    """TODO: discover/connect/monitor BLE devices (helmet, sensors)."""

    async def scan(self):
        raise NotImplementedError("BLE manager not implemented yet.")
