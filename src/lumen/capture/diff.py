"""Frame diffing — detect meaningful screen changes."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image


@dataclass
class DiffResult:
    has_changed: bool
    change_ratio: float
    prev_frame: Image.Image | None
    curr_frame: Image.Image


class FrameDiffer:
    """Compare consecutive frames and report pixel-level change ratio."""

    def __init__(self, threshold: float = 0.02) -> None:
        self.threshold = threshold
        self._prev: np.ndarray | None = None

    def update(self, frame: Image.Image) -> DiffResult:
        """Compare *frame* against the previous frame and return a DiffResult."""
        curr_arr = np.asarray(frame.convert("RGB"), dtype=np.int16)

        if self._prev is None:
            self._prev = curr_arr
            return DiffResult(
                has_changed=True,
                change_ratio=1.0,
                prev_frame=None,
                curr_frame=frame,
            )

        diff = np.abs(curr_arr - self._prev)
        # A pixel "changed" if any channel moved by more than 10/255
        changed_pixels = np.any(diff > 10, axis=2)
        change_ratio = float(changed_pixels.mean())

        prev_image = Image.fromarray(self._prev.astype(np.uint8))
        result = DiffResult(
            has_changed=change_ratio >= self.threshold,
            change_ratio=change_ratio,
            prev_frame=prev_image,
            curr_frame=frame,
        )
        self._prev = curr_arr
        return result
