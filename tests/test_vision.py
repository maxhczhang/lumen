"""Tests for Qwen35VisionModel — mocks Ollama client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import numpy as np
from PIL import Image

from lumen.vision.qwen import Qwen35VisionModel, _encode_image


def _make_frame() -> Image.Image:
    arr = np.zeros((100, 100, 3), dtype=np.uint8)
    return Image.fromarray(arr, "RGB")


def test_encode_image_returns_png_bytes():
    frame = _make_frame()
    data = _encode_image(frame)
    assert isinstance(data, bytes)
    # PNG magic bytes
    assert data[:4] == b"\x89PNG"


async def test_describe_calls_ollama_and_returns_text():
    frame = _make_frame()

    mock_response = MagicMock()
    mock_response.message.content = "app: Chrome\nwindow: Gmail\nfield: to=empty"

    mock_client = MagicMock()
    mock_client.chat = AsyncMock(return_value=mock_response)

    model = Qwen35VisionModel(model="qwen3.5:4b", host="http://localhost:11434")
    model._client = mock_client

    result = await model.describe(frame)

    assert result == "app: Chrome\nwindow: Gmail\nfield: to=empty"
    mock_client.chat.assert_awaited_once()

    call_kwargs = mock_client.chat.call_args.kwargs
    assert call_kwargs["model"] == "qwen3.5:4b"
    messages = call_kwargs["messages"]
    system_msg = next(m for m in messages if m["role"] == "system")
    user_msg = next(m for m in messages if m["role"] == "user")
    assert "screen-state parser" in system_msg["content"]
    assert "images" in user_msg
    assert isinstance(user_msg["images"][0], bytes)


async def test_describe_handles_error_gracefully():
    frame = _make_frame()

    mock_client = MagicMock()
    mock_client.chat = AsyncMock(side_effect=ConnectionRefusedError("Ollama not running"))

    model = Qwen35VisionModel(model="qwen3.5:4b", host="http://localhost:11434")
    model._client = mock_client

    result = await model.describe(frame)
    assert result.startswith("[vision error:")
