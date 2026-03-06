#!/usr/bin/env python
"""Standalone demo: OCR the largest window, print structured text."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Allow running as `python scripts/demo.py` without installing the package
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from lumen.ocr.engine import ocr_result_to_text, ocr_window
from lumen.windows import list_windows


async def main() -> None:
    print("=== Lumen OCR demo ===")
    print("Press Ctrl+C to stop\n")

    try:
        while True:
            windows = list_windows()
            if not windows:
                print("No windows found")
                await asyncio.sleep(1)
                continue

            w = max(windows, key=lambda w: w.bounds[2] * w.bounds[3])
            result = ocr_window(w, "fast")
            text = ocr_result_to_text(result)
            del result
            print(f"── {w.owner_name}: {w.window_name} ──")
            print(text)
            print()
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    print("\nDemo stopped.")


if __name__ == "__main__":
    asyncio.run(main())
