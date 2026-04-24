#!/usr/bin/env python3
"""Entry point for chompmaze-tui."""

from __future__ import annotations

import argparse
import sys

from chompmaze_tui.app import run


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="chompmaze-tui",
        description=(
            "Terminal maze-chase game in the Pac-Man tradition "
            "(clean-room reimplementation)."
        ),
    )
    ap.add_argument("--level", "-l", type=int, default=1,
                    help="starting level (default 1)")
    ap.add_argument("--tick-ms", type=int, default=125,
                    help="ms per tick (default 125 ≈ 8 Hz)")
    args = ap.parse_args()
    run(level=args.level, tick_ms=args.tick_ms)
    return 0


if __name__ == "__main__":
    sys.exit(main())
