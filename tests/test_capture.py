"""Unit tests for FrameDiffer with synthetic images."""

import numpy as np
import pytest
from PIL import Image

from lumen.capture.diff import FrameDiffer


def _make_frame(color: tuple[int, int, int], size: tuple[int, int] = (200, 200)) -> Image.Image:
    arr = np.full((*size, 3), color, dtype=np.uint8)
    return Image.fromarray(arr, "RGB")


def test_first_update_is_always_changed():
    differ = FrameDiffer(threshold=0.02)
    result = differ.update(_make_frame((0, 0, 0)))
    assert result.has_changed is True


def test_same_frame_no_change():
    differ = FrameDiffer(threshold=0.02)
    frame = _make_frame((50, 100, 150))
    differ.update(frame)
    result = differ.update(frame)
    assert result.has_changed is False
    assert result.change_ratio == pytest.approx(0.0, abs=1e-6)


def test_different_frames_detected():
    differ = FrameDiffer(threshold=0.02)
    differ.update(_make_frame((0, 0, 0)))
    result = differ.update(_make_frame((200, 200, 200)))
    assert result.has_changed is True
    assert result.change_ratio > 0.9


def test_prev_frame_stored():
    differ = FrameDiffer(threshold=0.02)
    f1 = _make_frame((10, 20, 30))
    f2 = _make_frame((11, 21, 31))  # minimal change
    differ.update(f1)
    result = differ.update(f2)
    assert result.prev_frame is not None
    assert result.curr_frame is f2


def test_custom_threshold():
    differ = FrameDiffer(threshold=0.50)  # 50% required
    f1 = _make_frame((0, 0, 0), (100, 100))
    f2_arr = np.zeros((100, 100, 3), dtype=np.uint8)
    f2_arr[:30, :, :] = 255  # 30% changed
    f2 = Image.fromarray(f2_arr, "RGB")

    differ.update(f1)
    result = differ.update(f2)
    assert result.has_changed is False  # 30% < 50% threshold
