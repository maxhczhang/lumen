"""HaikuVisionModel — uses Claude Haiku as the vision-to-text stand-in."""

from __future__ import annotations

import base64
import io

import anthropic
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


class HaikuVisionModel(VisionModel):
    """Calls the Anthropic API with a base64-encoded PNG to get a structured description."""

    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        self.model = model or config.vision_model
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key or config.anthropic_api_key or None
        )

    async def describe(self, frame: Image.Image) -> str:
        """Return a structured text description of *frame* via Claude Haiku."""
        image_data = _encode_image(frame)

        try:
            message = await self._client.messages.create(
                model=self.model,
                max_tokens=256,
                system=_SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": image_data,
                                },
                            },
                            {
                                "type": "text",
                                "text": "Describe the current screen state.",
                            },
                        ],
                    }
                ],
            )
            return message.content[0].text.strip()
        except anthropic.APIError as exc:
            return f"[vision error: {exc}]"


def _encode_image(frame: Image.Image) -> str:
    """Encode a PIL Image as a base64 PNG string."""
    buf = io.BytesIO()
    frame.save(buf, format="PNG")
    return base64.standard_b64encode(buf.getvalue()).decode("ascii")
