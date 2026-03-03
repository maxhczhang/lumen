"""Abstract VisionModel interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from PIL import Image


class VisionModel(ABC):
    """Convert a screen frame into a structured text description."""

    @abstractmethod
    async def describe(self, frame: Image.Image) -> str:
        """Return a structured text description of *frame*."""
        ...
