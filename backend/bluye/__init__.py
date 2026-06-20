"""Bluye-specific subsystems (motorcycle companion) — placeholder package.

Scaffolds for hardware/motorcycle features from the Bluye design doc that do NOT
exist in the Jarvis V2 base: the dragon avatar, bike telemetry, BLE, navigation,
and the Android bridge. They slot into the existing architecture as additive
layers (telemetry/nav/calls become tools in assistant.tools; the avatar consumes
Bus gui events). Nothing here is wired in yet — the voice engine runs unchanged.
"""
