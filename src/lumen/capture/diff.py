"""Frame-level change detection via hash comparison."""

from __future__ import annotations

from collections import deque

from ..types import FrameHash


class FrameDiffer:
    """Ring buffer of recent frame hashes. Reports whether the screen changed."""

    def __init__(self, history_size: int = 5) -> None:
        self._history: deque[FrameHash] = deque(maxlen=history_size)
        self._last_change_ts: float = 0.0

    def push(self, frame: FrameHash) -> bool:
        """Push a new frame hash. Returns True if screen content changed."""
        if not self._history:
            self._history.append(frame)
            return True

        changed = frame.hash_hex != self._history[-1].hash_hex
        self._history.append(frame)
        if changed:
            self._last_change_ts = frame.timestamp
        return changed

    @property
    def last_change_ts(self) -> float:
        return self._last_change_ts
