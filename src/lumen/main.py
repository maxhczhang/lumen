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
    serve_p.add_argument("--port", type=int, default=None, help="MCP server port (default: 8765)")

    # capture
    sub.add_parser("capture", help="Debug: print live structured descriptions to stdout")

    # demo
    sub.add_parser("demo", help="Print structured text stream to terminal (no MCP)")

    args = parser.parse_args()

    if args.command == "serve":
        asyncio.run(_serve(port=args.port))
    elif args.command == "capture":
        asyncio.run(_capture())
    elif args.command == "demo":
        asyncio.run(_demo())


# ---------------------------------------------------------------------------
# Subcommand implementations
# ---------------------------------------------------------------------------

async def _serve(port: int | None = None) -> None:
    """Full system: MCP server + capture daemon + vision model."""
    import uvicorn

    from lumen.capture.daemon import ScreenCaptureDaemon
    from lumen.mcp_server.server import LumenMCPServer
    from lumen.vision.qwen import Qwen35VisionModel

    vision = Qwen35VisionModel()
    mcp = LumenMCPServer(port=port)
    app = mcp.build_starlette_app()

    async def on_frame(frame, diff):
        description = await vision.describe(frame)
        logger.info("screen: %s", description[:120])
        await mcp.push_state(description)

    daemon = ScreenCaptureDaemon()
    await daemon.start(on_frame)
    logger.info("Lumen MCP server starting on port %d …", mcp.port)

    cfg = uvicorn.Config(app, host="0.0.0.0", port=mcp.port, log_level="warning")
    server = uvicorn.Server(cfg)
    try:
        await server.serve()
    finally:
        await daemon.stop()


async def _capture() -> None:
    """Debug mode: print structured descriptions to stdout."""
    import datetime

    from lumen.capture.daemon import ScreenCaptureDaemon
    from lumen.vision.qwen import Qwen35VisionModel

    vision = Qwen35VisionModel()

    async def on_frame(frame, diff):
        description = await vision.describe(frame)
        ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"[{ts}] (Δ={diff.change_ratio:.2%})\n{description}\n")

    daemon = ScreenCaptureDaemon()
    await daemon.start(on_frame)
    logger.info("Capture mode — press Ctrl+C to stop")
    try:
        while True:
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await daemon.stop()


async def _demo() -> None:
    """Demo mode: same as capture but with a friendlier header."""
    import datetime

    from lumen.capture.daemon import ScreenCaptureDaemon
    from lumen.vision.qwen import Qwen35VisionModel

    vision = Qwen35VisionModel()
    print("=== Lumen demo — structured text stream ===")
    print("Press Ctrl+C to stop\n")

    async def on_frame(frame, diff):
        description = await vision.describe(frame)
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"── {ts} ── (changed {diff.change_ratio:.1%})")
        print(description)
        print()

    daemon = ScreenCaptureDaemon()
    await daemon.start(on_frame)
    try:
        while True:
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await daemon.stop()
        print("\nLumen stopped.")
