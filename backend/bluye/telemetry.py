"""
Bike Telemetry (OBD2 / CAN bus) — PLACEHOLDER.

Planned role: read live speed, RPM, fuel and engine temperature from the Yamaha
R15 V3 over a USB OBD2 adapter (python-obd) and publish them onto the Bus so the
dashboard, dragon mood, and voice answers ("what's my speed?") can use them.

These will be exposed to the LLM as TOOLS via the existing assistant.tools
registry (e.g. get_speed / get_fuel), so no engine change is needed — just new
ToolSpecs. Not implemented yet.
"""
from __future__ import annotations


class TelemetryReader:
    """TODO: poll OBD2/CAN at ~10Hz and push readings to the Bus."""

    def read(self) -> dict:
        raise NotImplementedError("Bike telemetry not implemented yet.")
