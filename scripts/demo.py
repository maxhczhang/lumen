#!/usr/bin/env python
"""Standalone demo: capture → Qwen 3.5 vision → print structured text stream."""

from __future__ import annotations

import asyncio
import datetime
import sys
from pathlib import Path

# Allow running as `python scripts/demo.py` without installing the package
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from lumen.capture.daemon import ScreenCaptureDaemon
from lumen.vision.qwen import Qwen35VisionModel


async def main() -> None:
    vision = Qwen35VisionModel()
    print("=== Lumen fast-loop demo ===")
    print("Watching screen for changes — press Ctrl+C to stop\n")

    async def on_frame(frame, diff):
        ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        description = await vision.describe(frame)
        print(f"[{ts}] Δ={diff.change_ratio:.2%}")
        print(description)
        print("-" * 60)

    daemon = ScreenCaptureDaemon()
    await daemon.start(on_frame)

    try:
        while True:
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await daemon.stop()
        print("\nDemo stopped.")


if __name__ == "__main__":
    asyncio.run(main())
