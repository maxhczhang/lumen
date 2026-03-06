"""Orchestrator: ties capture, AX, vision, and MCP layers together."""

from __future__ import annotations

import asyncio
import gc
import logging
import time
from concurrent.futures import ThreadPoolExecutor

from .ax.differ import diff_snapshots
from .ax.reader import read_frontmost_app
from .capture.diff import FrameDiffer
from .capture.frame import capture_frame, capture_hash_only
from .config import config
from .mcp_server.server import mcp, set_state_bus
from .types import AXSnapshot, ChangeSet, FrameHash, ScreenState

logger = logging.getLogger(__name__)

# Apps with deep/slow AX trees — use shallow depth to avoid multi-second walks.
_SHALLOW_AX_APPS = frozenset(
    {
        "electron",
        "code",
        "cursor",
        "vscode",
        "discord",
        "slack",
        "chrome",
        "google chrome",
        "firefox",
        "safari",
        "arc",
        "brave browser",
        "microsoft edge",
    }
)

# Force a full GC sweep every N capture iterations to reclaim fragmented memory.
_GC_EVERY_N_FRAMES = 50


class StateBus:
    """Thread-safe shared state between the capture loop and MCP server."""

    def __init__(self) -> None:
        self.latest_state: ScreenState | None = None
        self.latest_changeset: ChangeSet | None = None
        self._change_event = asyncio.Event()
        self._ax_trigger = asyncio.Event()

    async def update(self, state: ScreenState) -> None:
        self.latest_state = state
        if state.changeset:
            self.latest_changeset = state.changeset
        self._change_event.set()
        self._change_event.clear()

    async def trigger_ax_read(self) -> None:
        """Signal the capture loop to do a fresh AX read."""
        self._ax_trigger.set()
        await asyncio.sleep(0.15)  # wait for the read to complete

    async def wait_for_change(self, timeout: float = 60.0) -> ChangeSet | None:
        try:
            await asyncio.wait_for(self._change_event.wait(), timeout=timeout)
            return self.latest_changeset
        except asyncio.TimeoutError:
            return None


class Orchestrator:
    """Four-layer pipeline coordinator.

    Layer 0: capture at target_fps, pixel hash diff
    Layer 1: AX tree read on change (with cooldown)
    Layer 2: vision inference (selective, with cooldown)
    Layer 3: MCP server (async, stdio)
    """

    def __init__(
        self,
        target_fps: float = 4.0,
        ax_cooldown_s: float = 0.1,
        vision_cooldown_s: float | None = None,
    ) -> None:
        self.frame_interval = 1.0 / target_fps
        self.ax_cooldown_s = ax_cooldown_s
        self.vision_cooldown_s = vision_cooldown_s if vision_cooldown_s is not None else config.vision_cooldown

        self._differ = FrameDiffer()
        self._bus = StateBus()
        self._executor = ThreadPoolExecutor(
            max_workers=2, thread_name_prefix="lumen"
        )

        self._prev_snapshot: AXSnapshot | None = None
        self._last_ax_ts = 0.0
        self._last_vision_ts = 0.0
        self._vision_task: asyncio.Task | None = None
        self._frame_count = 0

        set_state_bus(self._bus)

    async def run(self) -> None:
        """Start capture loop and MCP server concurrently."""
        await asyncio.gather(
            self._capture_loop(),
            mcp.run_stdio_async(),
        )

    async def _capture_loop(self) -> None:
        loop = asyncio.get_event_loop()

        while True:
            t0 = time.perf_counter()

            # Layer 0: lightweight hash-only capture — no full PIL Image retained.
            try:
                frame_hash = await loop.run_in_executor(
                    self._executor, capture_hash_only
                )
            except RuntimeError:
                # No display attached — sleep and retry
                await asyncio.sleep(1.0)
                continue

            changed = self._differ.push(frame_hash)

            # Also check if an on-demand AX read was triggered
            force_ax = self._bus._ax_trigger.is_set()
            if force_ax:
                self._bus._ax_trigger.clear()

            now = time.perf_counter()
            ax_ready = (now - self._last_ax_ts) >= self.ax_cooldown_s

            if (changed or force_ax) and ax_ready:
                await self._do_ax_read(frame_hash, loop)

            # Layer 2: vision inference on cooldown.
            # Skip for browsers — OCR handles them better and vision adds
            # 1-3s latency with no value for text-heavy web content.
            app_name_lower = (
                self._prev_snapshot.app_name if self._prev_snapshot else ""
            ).lower()
            is_browser = app_name_lower in _SHALLOW_AX_APPS and app_name_lower in {
                "chrome", "google chrome", "firefox", "safari", "arc",
                "brave browser", "microsoft edge",
            }
            vision_due = (now - self._last_vision_ts) >= self.vision_cooldown_s
            vision_idle = self._vision_task is None or self._vision_task.done()
            if changed and vision_due and vision_idle and not is_browser:
                self._vision_task = asyncio.create_task(self._do_vision(loop))
                self._last_vision_ts = now

            # Periodic GC to reclaim ObjC autoreleased objects and fragmented
            # Python memory that the refcount collector alone won't reclaim.
            self._frame_count += 1
            if self._frame_count % _GC_EVERY_N_FRAMES == 0:
                gc.collect()

            elapsed = time.perf_counter() - t0
            await asyncio.sleep(max(0.0, self.frame_interval - elapsed))

    async def _do_ax_read(
        self, frame_hash: FrameHash, loop: asyncio.AbstractEventLoop
    ) -> None:
        self._last_ax_ts = time.perf_counter()

        app_name = (
            self._prev_snapshot.app_name if self._prev_snapshot else ""
        ).lower()
        max_depth = 4 if app_name in _SHALLOW_AX_APPS else 6

        snapshot = await loop.run_in_executor(
            self._executor, read_frontmost_app, max_depth
        )

        changeset = None
        if self._prev_snapshot is not None:
            changeset = diff_snapshots(self._prev_snapshot, snapshot)
        self._prev_snapshot = snapshot

        state = ScreenState(
            timestamp=snapshot.timestamp,
            ax_snapshot=snapshot,
            changeset=changeset,
            vision_description=(
                self._bus.latest_state.vision_description
                if self._bus.latest_state
                else None
            ),
            frame_hash=frame_hash.hash_hex,
        )
        await self._bus.update(state)

    async def _do_vision(self, loop: asyncio.AbstractEventLoop) -> None:
        try:
            # Capture a fresh full frame just for this vision pass.
            frame_hash, frame_img = await loop.run_in_executor(
                self._executor, capture_frame
            )

            from .vision.ollama import describe_screen

            description = await describe_screen(frame_img)
            del frame_img  # free the large image as soon as encoding is done

            if self._bus.latest_state:
                prev = self._bus.latest_state
                updated = ScreenState(
                    timestamp=prev.timestamp,
                    ax_snapshot=prev.ax_snapshot,
                    changeset=prev.changeset,
                    vision_description=description,
                    frame_hash=prev.frame_hash,
                )
                await self._bus.update(updated)
        except Exception as e:
            logger.warning("Vision inference failed: %s", e)
