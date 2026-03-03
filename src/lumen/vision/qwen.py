"""Qwen35VisionModel — local vision-to-text via Ollama."""

from __future__ import annotations

import io

from ollama import AsyncClient
from PIL import Image

from lumen.config import config
from lumen.vision.base import VisionModel

_SYSTEM_PROMPT = """\
You are a screen-state parser. Given a screenshot, output a concise, machine-readable \
structured description of the current screen state. Use this format:

app: <application name>
window: <window title or type>
<element>: <state or value>
...

Focus on actionable UI state: open windows, focused fields, text content, button states, \
cursor position. Be terse — one line per element. No prose."""


class Qwen35VisionModel(VisionModel):
    """Calls a local Qwen 3.5 model via Ollama to describe screen frames."""

    def __init__(self, model: str | None = None, host: str | None = None) -> None:
        self.model = model or config.vision_model
        self._client = AsyncClient(host=host or config.ollama_host)

    async def describe(self, frame: Image.Image) -> str:
        """Return a structured text description of *frame* via local Qwen 3.5."""
        image_bytes = _encode_image(frame)

        try:
            response = await self._client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": "Describe the current screen state.",
                        "images": [image_bytes],
                    },
                ],
            )
            return response.message.content.strip()
        except Exception as exc:
            return f"[vision error: {exc}]"


def _encode_image(frame: Image.Image, max_side: int = 512) -> bytes:
    """Resize *frame* to fit within *max_side* pixels, then encode as PNG bytes for Ollama."""
    w, h = frame.size
    if max(w, h) > max_side:
        scale = max_side / max(w, h)
        frame = frame.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    frame.save(buf, format="PNG")
    return buf.getvalue()
