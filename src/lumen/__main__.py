"""Entry point: python -m lumen"""

from __future__ import annotations

import asyncio
import sys

from .orchestrator import Orchestrator


def main() -> None:
    fps = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    orc = Orchestrator(target_fps=fps)
    asyncio.run(orc.run())


if __name__ == "__main__":
    main()
