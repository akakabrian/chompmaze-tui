"""RL exposure hooks for chompmaze-tui.

Headless — wraps engine.Game. No Textual involved.

State vector is compact (not full maze — 28×31 is 868 cells and would
blow past the 500-dim budget if flattened). Instead we encode:

    [0:2]    chaser xy normalised (x/WIDTH, y/HEIGHT)
    [2:6]    chaser facing one-hot (U,D,L,R)
    [6:22]   each ghost (4): x/W, y/H, mode-index/4, in_pen flag
    [22]     score / 10000
    [23]     lives / 5
    [24]     level / 10
    [25]     pellets_remaining / 244   (starts ~240)
    [26]     power_pellets_remaining / 4
    [27]     mode index (scatter=0, chase=1)/1 (normalised to 1)
    [28]     frightened_ticks_left / 100
    [29]     fruit_present flag
    [30]     won flag
    [31]     dead flag
    [32]     tick_count / 1000

Total: 33 dims.

Actions: Discrete(5)
    0 up  1 down  2 left  3 right  4 noop (keep current)

Reward:
    score_delta / 50.0     (pellets = +0.2, ghost eat big bonus)
    -1.0 on life loss (including terminal)
    +2.0 on level win (prev not won and now won)
    -0.005 per tick
"""

from __future__ import annotations

import numpy as np

from . import maze as M
from .engine import (
    D_DOWN, D_LEFT, D_NONE, D_RIGHT, D_UP,
    Game, GHOST_NAMES,
)


STATE_DIM = 33

_FACING_INDEX = {D_UP: 0, D_DOWN: 1, D_LEFT: 2, D_RIGHT: 3, D_NONE: -1}
_MODE_INDEX = {"scatter": 0, "chase": 1, "frightened": 2, "eaten": 3}


def state_vector_len() -> int:
    return STATE_DIM


def state_vector(game: Game) -> np.ndarray:
    out = np.zeros(STATE_DIM, dtype=np.float32)
    c = game.chaser
    out[0] = c.x / float(M.WIDTH)
    out[1] = c.y / float(M.HEIGHT)
    fi = _FACING_INDEX.get(c.facing, -1)
    if fi >= 0:
        out[2 + fi] = 1.0
    # Ghosts (fixed order by GHOST_NAMES).
    for i, name in enumerate(GHOST_NAMES):
        g = next((gh for gh in game.ghosts if gh.name == name), None)
        base = 6 + i * 4
        if g is None:
            continue
        out[base + 0] = g.x / float(M.WIDTH)
        out[base + 1] = g.y / float(M.HEIGHT)
        mode = game.effective_mode(g)
        out[base + 2] = _MODE_INDEX.get(mode, 0) / 4.0
        out[base + 3] = 1.0 if g.in_pen else 0.0
    out[22] = game.score / 10000.0
    out[23] = game.lives / 5.0
    out[24] = game.level / 10.0
    out[25] = len(game.pellets) / 244.0
    out[26] = len(game.power_pellets) / 4.0
    out[27] = _MODE_INDEX.get(game.mode, 0) / 4.0
    out[28] = min(1.0, game.frightened_ticks_left / 100.0)
    out[29] = 1.0 if game.fruit_position is not None else 0.0
    out[30] = 1.0 if game.won else 0.0
    out[31] = 1.0 if game.dead else 0.0
    out[32] = min(1.0, game.tick_count / 1000.0)
    return out


ACTIONS = (D_UP, D_DOWN, D_LEFT, D_RIGHT, D_NONE)


def apply_action(game: Game, action_idx: int) -> None:
    d = ACTIONS[int(action_idx) % len(ACTIONS)]
    if d != D_NONE:
        game.queue_direction(d)


def compute_reward(prev_score: int, prev_lives: int, prev_won: bool,
                   game: Game) -> float:
    score_delta = game.score - prev_score
    life_loss = max(0, prev_lives - game.lives)
    level_win = (game.won and not prev_won)
    return float(score_delta / 50.0
                 + (-1.0 * life_loss)
                 + (2.0 if level_win else 0.0)
                 - 0.005)


def is_terminal(game: Game) -> bool:
    return bool(game.dead)
