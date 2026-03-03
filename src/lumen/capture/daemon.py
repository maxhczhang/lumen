"""Screen capture daemon — async 20-30fps capture loop."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import mss
import mss.tools
from PIL import Image

from lumen.capture.diff import DiffResult, FrameDiffer
from lumen.config import config


class ScreenCaptureDaemon:
    """Captures the primary monitor at *fps* and fires *callback* on changed frames."""

    def __init__(
        self,
        fps: int | None = None,
        diff_threshold: float | None = None,
    ) -> None:
        self.fps = fps if fps is not None else config.capture_fps
        self.diff_threshold = (
            diff_threshold if diff_threshold is not None else config.diff_threshold
        )
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(
        self, callback: Callable[[Image.Image, DiffResult], Awaitable[None]]
    ) -> None:
        """Start the capture loop; call *callback* whenever a significant change occurs."""
        self._running = True
        self._task = asyncio.create_task(self._loop(callback))

    async def stop(self) -> None:
        """Stop the capture loop."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(
        self, callback: Callable[[Image.Image, DiffResult], Awaitable[None]]
    ) -> None:
        differ = FrameDiffer(threshold=self.diff_threshold)
        interval = 1.0 / self.fps

        with mss.mss() as sct:
            monitor = sct.monitors[1]  # primary monitor
            while self._running:
                start = asyncio.get_event_loop().time()

                # Capture runs synchronously — offload to thread to avoid blocking event loop
                raw = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: sct.grab(monitor)
                )
                frame = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

                diff = differ.update(frame)
                if diff.has_changed:
                    await callback(frame, diff)

                elapsed = asyncio.get_event_loop().time() - start
                sleep_time = max(0.0, interval - elapsed)
                await asyncio.sleep(sleep_time)

    # --- async context manager support ---

    async def __aenter__(self) -> ScreenCaptureDaemon:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.stop()
