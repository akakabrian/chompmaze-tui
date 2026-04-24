"""Deterministic headless playtest — drive the engine with a scripted
sequence of directions to verify a normal game session doesn't crash.

Not a fitness test (no AI agent). Just a smoke test that N ticks of a
simple pattern produces legal state transitions and final metrics.
"""

from __future__ import annotations

from chompmaze_tui.engine import D_DOWN, D_LEFT, D_RIGHT, D_UP, Game


def play(n_ticks: int = 500) -> dict:
    g = Game.new()
    dirs = [D_LEFT, D_LEFT, D_LEFT, D_DOWN, D_RIGHT, D_RIGHT, D_UP, D_UP]
    i = 0
    for t in range(n_ticks):
        if t % 4 == 0:
            g.queue_direction(dirs[i % len(dirs)])
            i += 1
        r = g.tick()
        if g.dead or g.won:
            break
    return {
        "ticks": g.tick_count,
        "score": g.score,
        "lives": g.lives,
        "pellets_left": len(g.pellets) + len(g.power_pellets),
        "mode": g.mode,
        "frightened": g.frightened_ticks_left,
        "dead": g.dead,
        "won": g.won,
    }


def main() -> None:
    print("playtest — 500 ticks of simple pattern")
    res = play(500)
    for k, v in res.items():
        print(f"  {k:<16} {v}")


if __name__ == "__main__":
    main()
