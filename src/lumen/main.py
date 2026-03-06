"""CLI entry point for Lumen."""

from __future__ import annotations

import argparse
import asyncio
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("lumen")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="lumen",
        description="Real-time MCP vision layer — screen state as structured text",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # serve
    serve_p = sub.add_parser("serve", help="Start MCP server + capture daemon + vision model")
    serve_p.add_argument("--fps", type=float, default=10.0, help="Capture loop FPS (default: 10)")

    # capture
    sub.add_parser("capture", help="Debug: OCR the focused app and print to stdout")

    # demo
    sub.add_parser("demo", help="Print structured text stream to terminal (no MCP)")

    args = parser.parse_args()

    if args.command == "serve":
        asyncio.run(_serve(fps=args.fps))
    elif args.command == "capture":
        asyncio.run(_capture())
    elif args.command == "demo":
        asyncio.run(_demo())


# ---------------------------------------------------------------------------
# Subcommand implementations
# ---------------------------------------------------------------------------

async def _serve(fps: float = 10.0) -> None:
    """Full system: MCP server + capture loop + vision model."""
    from .orchestrator import Orchestrator

    orc = Orchestrator(target_fps=fps)
    logger.info("Starting Lumen MCP server (capture @ %.1f fps)", fps)
    await orc.run()


async def _capture() -> None:
    """Debug mode: OCR the focused app window and print structured text."""
    from .ocr.engine import ocr_result_to_text, ocr_window
    from .windows import list_windows

    logger.info("Capture mode — press Ctrl+C to stop")
    try:
        while True:
            windows = list_windows()
            if not windows:
                print("No windows found")
                await asyncio.sleep(1)
                continue

            # OCR the largest window
            w = max(windows, key=lambda w: w.bounds[2] * w.bounds[3])
            result = ocr_window(w, "fast")
            text = ocr_result_to_text(result)
            del result  # free OCR regions
            print(f"\n── {w.owner_name}: {w.window_name} ──")
            print(text)
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    print("\nLumen stopped.")


async def _demo() -> None:
    """Demo mode: vision model description of the screen."""
    from .capture.frame import capture_frame
    from .vision.ollama import describe_screen

    print("=== Lumen demo — vision model descriptions ===")
    print("Press Ctrl+C to stop\n")

    try:
        while True:
            _, frame = capture_frame()
            description = await describe_screen(frame)
            del frame  # free the large image
            print(description)
            print()
            await asyncio.sleep(3)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    print("\nLumen stopped.")
