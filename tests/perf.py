"""Performance baseline for chompmaze-tui.

Times the hot paths:
  * Game.new() — full maze parse + actor init
  * Game.tick() — one tick including ghost AI
  * BoardView.render_line() — one row render

Run with `make perf`.
"""

from __future__ import annotations

import time

from chompmaze_tui.engine import D_LEFT, Game
from chompmaze_tui.app import BoardView, PacManApp


def _time(fn, n: int) -> float:
    t0 = time.perf_counter()
    for _ in range(n):
        fn()
    return (time.perf_counter() - t0) / n


def bench_new(n: int = 200) -> float:
    return _time(lambda: Game.new(), n)


def bench_tick(n: int = 5000) -> float:
    g = Game.new()
    g.queue_direction(D_LEFT)
    return _time(g.tick, n)


def bench_render_line(n: int = 3000) -> float:
    import asyncio
    # Use run_test to get a real compositor-backed widget.
    async def _inner():
        app = PacManApp()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            # Time each row render.
            b = app.board
            if b is None:
                return 0.0
            t0 = time.perf_counter()
            for _ in range(n):
                b.render_line(15)
            return (time.perf_counter() - t0) / n
    return asyncio.run(_inner())


def main() -> None:
    print("Benchmark results (mean per op):\n")
    print(f"  Game.new()              {bench_new() * 1_000_000:>8.1f} µs")
    print(f"  Game.tick()             {bench_tick() * 1_000_000:>8.1f} µs")
    print(f"  BoardView.render_line() {bench_render_line() * 1_000_000:>8.1f} µs")
    print()
    print("Targets (v0):")
    print("  Game.new()              < 1500 µs")
    print("  Game.tick()             <  200 µs  (≈8Hz needs 125000 µs/tick)")
    print("  BoardView.render_line() <  500 µs")


if __name__ == "__main__":
    main()
