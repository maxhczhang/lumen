"""Configuration via environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


@dataclass
class LumenConfig:
    ollama_host: str = field(
        default_factory=lambda: os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    )
    capture_fps: int = field(default_factory=lambda: int(os.environ.get("LUMEN_CAPTURE_FPS", "20")))
    diff_threshold: float = field(
        default_factory=lambda: float(os.environ.get("LUMEN_DIFF_THRESHOLD", "0.02"))
    )
    vision_model: str = field(
        default_factory=lambda: os.environ.get("LUMEN_VISION_MODEL", "qwen3.5:4b")
    )
    mcp_port: int = field(
        default_factory=lambda: int(os.environ.get("LUMEN_MCP_PORT", "8765"))
    )
    vision_cooldown: float = field(
        default_factory=lambda: float(os.environ.get("LUMEN_VISION_COOLDOWN", "5.0"))
    )


# Singleton config instance
config = LumenConfig()
