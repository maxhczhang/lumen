"""Selective vision inference via Ollama (Qwen 3.5 4B)."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import urllib.request

from PIL import Image

from ..config import config

logger = logging.getLogger(__name__)

OLLAMA_URL = config.ollama_host
DEFAULT_MODEL = config.vision_model
DEFAULT_NUM_PREDICT = 48

VISION_PROMPT = (
    "Describe the visual content on this screen that cannot be determined "
    "from UI element labels alone. Focus on: images, charts, graphs, "
    "diagrams, canvas content, video frames, custom rendered content. "
    "Ignore standard UI chrome. Be concise."
)


def _encode_image(img: Image.Image, max_dim: int = 1024) -> str:
    """Resize + JPEG encode + base64. ~28ms for a full-res screenshot."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    if max(w, h) > max_dim:
        scale = max_dim / max(w, h)
        resized = rgb.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        del rgb  # free the full-size RGB copy immediately
        rgb = resized
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=75)
    del rgb
    encoded = base64.b64encode(buf.getvalue()).decode()
    buf.close()
    return encoded


def _call_ollama(
    image_b64: str,
    prompt: str = VISION_PROMPT,
    model: str = DEFAULT_MODEL,
    num_predict: int = DEFAULT_NUM_PREDICT,
) -> str:
    """Blocking Ollama chat API call with think=false."""
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "user", "content": prompt, "images": [image_b64]},
            ],
            "stream": False,
            "think": False,
            "options": {"num_predict": num_predict},
        }
    ).encode()

    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode())
        return result.get("message", {}).get("content", "")
    except urllib.error.URLError as e:
        logger.warning("Ollama unreachable at %s: %s", OLLAMA_URL, e)
        return "[vision unavailable: Ollama not running]"
    except Exception as e:
        logger.warning("Ollama call failed: %s", e)
        return f"[vision error: {e}]"


async def describe_screen(
    img: Image.Image,
    prompt: str = VISION_PROMPT,
    model: str = DEFAULT_MODEL,
    num_predict: int = DEFAULT_NUM_PREDICT,
) -> str:
    """Async vision description. Runs blocking HTTP call in thread pool."""
    image_b64 = _encode_image(img)
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, _call_ollama, image_b64, prompt, model, num_predict
    )
