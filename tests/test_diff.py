"""Tests for DiffResult thresholds."""

import numpy as np
from PIL import Image

from lumen.capture.diff import FrameDiffer


def _solid(color: tuple[int, int, int], size: tuple[int, int] = (100, 100)) -> Image.Image:
    arr = np.full((*size, 3), color, dtype=np.uint8)
    return Image.fromarray(arr, "RGB")


def test_first_frame_always_changed():
    differ = FrameDiffer(threshold=0.02)
    frame = _solid((128, 128, 128))
    result = differ.update(frame)
    assert result.has_changed is True
    assert result.change_ratio == 1.0
    assert result.prev_frame is None


def test_identical_frames_no_change():
    differ = FrameDiffer(threshold=0.02)
    frame = _solid((128, 128, 128))
    differ.update(frame)  # seed
    result = differ.update(frame)
    assert result.has_changed is False
    assert result.change_ratio == 0.0


def test_completely_different_frames_changed():
    differ = FrameDiffer(threshold=0.02)
    differ.update(_solid((0, 0, 0)))
    result = differ.update(_solid((255, 255, 255)))
    assert result.has_changed is True
    assert result.change_ratio == 1.0


def test_threshold_boundary():
    # Create a frame where exactly 1% of pixels differ from a baseline.
    size = (100, 100)  # 10 000 pixels
    differ = FrameDiffer(threshold=0.02)

    base = _solid((100, 100, 100), size)
    differ.update(base)

    # Make 1% (100 pixels) differ — top row
    arr = np.full((*size, 3), (100, 100, 100), dtype=np.uint8)
    arr[0, :, :] = (200, 200, 200)  # 100 px changed → 1%
    frame = Image.fromarray(arr, "RGB")

    result = differ.update(frame)
    assert result.change_ratio == pytest.approx(0.01, abs=0.001)
    assert result.has_changed is False  # below 2% threshold


def test_above_threshold():
    size = (100, 100)
    differ = FrameDiffer(threshold=0.02)

    base = _solid((100, 100, 100), size)
    differ.update(base)

    arr = np.full((*size, 3), (100, 100, 100), dtype=np.uint8)
    arr[:3, :, :] = (200, 200, 200)  # 300 px → 3%
    frame = Image.fromarray(arr, "RGB")

    result = differ.update(frame)
    assert result.change_ratio == pytest.approx(0.03, abs=0.001)
    assert result.has_changed is True


import pytest  # noqa: E402 — imported here to match test body order
