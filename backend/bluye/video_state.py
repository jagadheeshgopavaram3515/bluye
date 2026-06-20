"""
Video / Avatar State Manager — PLACEHOLDER.

Planned role: own the avatar's animation state machine (which clip/expression is
playing, transitions, frame cadence ~30fps) and keep it in sync with the
DragonEmotionEngine output, pushing frames/states to the Chromium dashboard.

Not implemented yet.
"""
from __future__ import annotations


class VideoStateManager:
    """TODO: drive avatar animation states to the display at ~30fps."""

    def set_state(self, state: str):
        raise NotImplementedError("Video State Manager not implemented yet.")
