"""Pure-Python Pac-Man-style engine (clean-room).

One tile per tick. The tick interval is set by the UI (~8 Hz default);
the engine itself is frame-rate-agnostic — it just advances discrete
state.

Actors:
  * chaser (the player). Keyboard buffers a `queued_dir`; each tick
    the chaser tries to turn to that direction, else continues its
    current `facing`. Walls block.
  * 4 ghosts with distinct AI personalities (see DECISIONS.md):
      - blinky (red)    — direct chase: target = chaser tile.
      - pinky (pink)    — ambush: 4 tiles ahead of chaser.
                          Faithful UP-direction 4-left overflow bug.
      - inky (cyan)     — vector from blinky through 2-ahead point.
                          target = 2 * (chaser + 2*dir) - blinky.
      - clyde (orange)  — if dist > 8 tiles, chase; else retreat to
                          scatter corner.

Modes:
  * scatter — each ghost heads for its corner.
  * chase   — personality target.
  * frightened — chaser ate a power pellet; ghosts reverse, wander,
    rendered blue; edible.
  * eaten — a frightened ghost was eaten; reduced to eyes; path back
    to pen; resumes normal mode on arrival.

Intersection choice:
  At a junction (≥2 non-reverse exits) the ghost picks the exit whose
  NEXT tile minimises Euclidean-squared distance to the target. Tie
  break order: up, left, down, right (classic arcade up-left bias).
  Ghosts never reverse direction except at mode transitions.

Frightened movement: at every choice point, ghost picks any non-reverse
neighbour pseudo-randomly (LCG seeded on tick + name hash).

Win: all pellets eaten.
Lose: chaser shares a tile with a non-frightened, non-eaten ghost, and
      no lives remain.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from . import maze as M

# --- Direction constants --------------------------------------------

# We use (dx, dy) tuples. NONE = not moving.
D_NONE = (0, 0)
D_UP = (0, -1)
D_DOWN = (0, 1)
D_LEFT = (-1, 0)
D_RIGHT = (1, 0)

DIRS = (D_UP, D_LEFT, D_DOWN, D_RIGHT)   # classic up-left tie priority

Direction = tuple[int, int]

Mode = Literal["scatter", "chase", "frightened", "eaten"]

# Ghost personalities / scatter corners.
#   corners are (x, y) target tiles outside/at the play area.
GHOST_NAMES = ("blinky", "pinky", "inky", "clyde")

SCATTER_CORNERS: dict[str, tuple[int, int]] = {
    "blinky": (M.WIDTH - 3, 0),     # top-right
    "pinky":  (2, 0),                # top-left
    "inky":   (M.WIDTH - 1, M.HEIGHT - 1),  # bottom-right
    "clyde":  (0, M.HEIGHT - 1),     # bottom-left
}

# Ghost pen cell & exit.
PEN_CENTRE = (13, 14)
PEN_EXIT = (13, 12)     # one tile above the door

# Phase cycle for level 1 (ticks, not seconds; ~8Hz → 7s=56 ticks).
# [(mode, ticks)]
PHASE_CYCLE_L1: list[tuple[str, int]] = [
    ("scatter", 56),
    ("chase",  160),
    ("scatter", 56),
    ("chase",  160),
    ("scatter", 40),
    ("chase",  160),
    ("scatter", 40),
    ("chase",  10_000),   # effectively forever
]

# Frightened duration per level (ticks).
FRIGHTENED_TICKS_BY_LEVEL: dict[int, int] = {
    1: 48, 2: 40, 3: 32, 4: 24, 5: 20, 6: 40, 7: 16,
    8: 16, 9: 8, 10: 40, 11: 16, 12: 8,
}

# Fruit scoring.
FRUIT_SCORE_BY_LEVEL: dict[int, int] = {
    1: 100, 2: 300, 3: 500, 4: 500, 5: 700, 6: 700,
    7: 1000, 8: 1000, 9: 2000, 10: 2000, 11: 3000, 12: 5000,
}

POINTS_PELLET = 10
POINTS_POWER = 50
POINTS_EATEN_GHOST = (200, 400, 800, 1600)  # stacks per power pellet
POINTS_EXTRA_LIFE = 10_000

FRUIT_SPAWN_AT = (70, 170)   # pellets-eaten thresholds
FRUIT_LIFETIME = 80          # ticks


# --- Actor classes --------------------------------------------------


@dataclass
class Chaser:
    x: int
    y: int
    facing: Direction = D_LEFT   # classic initial facing
    queued: Direction = D_NONE
    # slow-on-eat: if we ate a pellet last tick, skip next move half the
    # time (integer counter).
    ate_last_tick: bool = False


@dataclass
class Ghost:
    name: str
    x: int
    y: int
    facing: Direction = D_LEFT
    mode: Mode = "scatter"
    # Ghost is "in pen" — waits until its release timer fires, then
    # rises out the door. While in_pen, ghost bobs up/down harmlessly.
    in_pen: bool = True
    release_at: int = 0           # tick when it exits the pen
    # When eaten (blue ghost eaten by chaser), becomes eyes heading back
    # to the pen. When returned, in_pen=True again for a short re-release.
    is_eaten: bool = False
    slow_counter: int = 0         # ticks-since-last-move, for speed cap


@dataclass
class TickResult:
    moved: bool = False
    pellets_eaten: int = 0
    power_eaten: bool = False
    ghosts_eaten: int = 0
    fruit_eaten: bool = False
    died: bool = False
    won: bool = False
    extra_life: bool = False
    phase_changed: str | None = None


# --- Game -----------------------------------------------------------


@dataclass
class Game:
    """Live Pac-Man-style position."""

    parsed: M.ParsedMaze
    chaser: Chaser
    ghosts: list[Ghost]
    pellets: set[tuple[int, int]]
    power_pellets: set[tuple[int, int]]
    # Score / lives / level.
    score: int = 0
    lives: int = 3
    level: int = 1
    # Phase cycle state.
    phase_cycle: list[tuple[str, int]] = field(
        default_factory=lambda: list(PHASE_CYCLE_L1)
    )
    phase_index: int = 0
    phase_ticks_left: int = 56
    mode: Mode = "scatter"
    # Frightened mode (overrides base mode).
    frightened_ticks_left: int = 0
    frightened_stack: int = 0          # index into POINTS_EATEN_GHOST
    # Fruit.
    fruit_position: tuple[int, int] | None = None
    fruit_ticks_left: int = 0
    pellets_eaten_this_level: int = 0
    fruit_spawned_at: set[int] = field(default_factory=set)
    # Misc.
    tick_count: int = 0
    won: bool = False
    dead: bool = False
    # Next-extra-life threshold.
    next_extra_life: int = POINTS_EXTRA_LIFE
    # For QA/reset.
    _initial: dict | None = None

    # ---- construction ----------------------------------------------

    @classmethod
    def new(cls, rows: list[str] | None = None, level: int = 1) -> "Game":
        parsed = M.parse(rows)
        chaser = Chaser(parsed.chaser_spawn[0], parsed.chaser_spawn[1])
        ghosts: list[Ghost] = []
        # Release schedule (ticks after level start).
        release_at = {"blinky": 0, "pinky": 8, "inky": 32, "clyde": 64}
        for name in GHOST_NAMES:
            gx, gy = parsed.ghost_spawns[name]
            g = Ghost(
                name=name, x=gx, y=gy,
                facing=D_UP if name == "blinky" else D_NONE,
                mode="scatter",
                in_pen=(name != "blinky"),
                release_at=release_at[name],
            )
            ghosts.append(g)
        g = cls(
            parsed=parsed,
            chaser=chaser,
            ghosts=ghosts,
            pellets=set(parsed.pellets),
            power_pellets=set(parsed.power_pellets),
            level=level,
        )
        g.phase_cycle = list(PHASE_CYCLE_L1)  # same cycle for all levels (v0)
        g.phase_index = 0
        g.phase_ticks_left = g.phase_cycle[0][1]
        g.mode = g.phase_cycle[0][0]
        g._snapshot_initial()
        return g

    def _snapshot_initial(self) -> None:
        self._initial = self._state()

    # ---- (de)serialization for reset -------------------------------

    def _state(self) -> dict:
        return {
            "chaser": Chaser(**self.chaser.__dict__),
            "ghosts": [Ghost(**g.__dict__) for g in self.ghosts],
            "pellets": set(self.pellets),
            "power_pellets": set(self.power_pellets),
            "score": self.score,
            "lives": self.lives,
            "level": self.level,
            "phase_cycle": list(self.phase_cycle),
            "phase_index": self.phase_index,
            "phase_ticks_left": self.phase_ticks_left,
            "mode": self.mode,
            "frightened_ticks_left": self.frightened_ticks_left,
            "frightened_stack": self.frightened_stack,
            "fruit_position": self.fruit_position,
            "fruit_ticks_left": self.fruit_ticks_left,
            "pellets_eaten_this_level": self.pellets_eaten_this_level,
            "fruit_spawned_at": set(self.fruit_spawned_at),
            "tick_count": self.tick_count,
            "won": self.won,
            "dead": self.dead,
            "next_extra_life": self.next_extra_life,
        }

    def _restore(self, snap: dict) -> None:
        self.chaser = Chaser(**snap["chaser"].__dict__)
        self.ghosts = [Ghost(**g.__dict__) for g in snap["ghosts"]]
        self.pellets = set(snap["pellets"])
        self.power_pellets = set(snap["power_pellets"])
        self.score = snap["score"]
        self.lives = snap["lives"]
        self.level = snap["level"]
        self.phase_cycle = list(snap["phase_cycle"])
        self.phase_index = snap["phase_index"]
        self.phase_ticks_left = snap["phase_ticks_left"]
        self.mode = snap["mode"]
        self.frightened_ticks_left = snap["frightened_ticks_left"]
        self.frightened_stack = snap["frightened_stack"]
        self.fruit_position = snap["fruit_position"]
        self.fruit_ticks_left = snap["fruit_ticks_left"]
        self.pellets_eaten_this_level = snap["pellets_eaten_this_level"]
        self.fruit_spawned_at = set(snap["fruit_spawned_at"])
        self.tick_count = snap["tick_count"]
        self.won = snap["won"]
        self.dead = snap["dead"]
        self.next_extra_life = snap["next_extra_life"]

    def reset_level(self) -> None:
        """Respawn the chaser and ghosts after a death, keeping pellets
        eaten so the player doesn't re-grind. Fruit is cleared."""
        # chaser back to spawn, facing left
        cx, cy = self.parsed.chaser_spawn
        self.chaser = Chaser(cx, cy)
        # ghosts back to pen, staggered release
        release_at = {"blinky": 0, "pinky": 4, "inky": 16, "clyde": 32}
        for g in self.ghosts:
            gx, gy = self.parsed.ghost_spawns[g.name]
            g.x, g.y = gx, gy
            g.facing = D_UP if g.name == "blinky" else D_NONE
            g.mode = "scatter"
            g.in_pen = (g.name != "blinky")
            # Re-release relative to now.
            g.release_at = self.tick_count + release_at[g.name]
            g.is_eaten = False
            g.slow_counter = 0
        self.mode = "scatter"
        self.phase_index = 0
        self.phase_ticks_left = self.phase_cycle[0][1]
        self.frightened_ticks_left = 0
        self.frightened_stack = 0
        self.fruit_position = None
        self.fruit_ticks_left = 0

    def advance_level(self) -> None:
        """Load next level — same maze, refill pellets, speed up."""
        self.level += 1
        self.pellets = set(self.parsed.pellets)
        self.power_pellets = set(self.parsed.power_pellets)
        self.pellets_eaten_this_level = 0
        self.fruit_spawned_at = set()
        self.won = False
        self.reset_level()

    # ---- queries ---------------------------------------------------

    def is_wall(self, x: int, y: int, *, for_ghost: bool = False) -> bool:
        """A wall for the actor type. Chaser can't cross the door; ghosts
        can cross the door only when leaving/entering the pen. We model
        the door as 'passable for any ghost' in this API — pen state is
        tracked separately."""
        if y < 0 or y >= self.parsed.height:
            return True
        if x < 0 or x >= self.parsed.width:
            return True   # tunnel wrap handled by caller (wrap_xy)
        t = self.parsed.grid[y][x]
        if t == M.WALL:
            return True
        if t == M.DOOR:
            return not for_ghost
        return False

    def wrap_xy(self, x: int, y: int) -> tuple[int, int]:
        """Apply tunnel wrap if this row is a tunnel and x is off-grid."""
        if y in self.parsed.tunnel_rows:
            if x < 0:
                return (self.parsed.width - 1, y)
            if x >= self.parsed.width:
                return (0, y)
        return (x, y)

    def tile_of(self, x: int, y: int) -> str:
        if 0 <= x < self.parsed.width and 0 <= y < self.parsed.height:
            return self.parsed.grid[y][x]
        return M.WALL

    def effective_mode(self, ghost: Ghost) -> Mode:
        """The mode a ghost is actually behaving as this tick."""
        if ghost.is_eaten:
            return "eaten"
        if self.frightened_ticks_left > 0 and not ghost.in_pen:
            return "frightened"
        return self.mode

    def ghost_at(self, x: int, y: int) -> Ghost | None:
        for g in self.ghosts:
            if g.x == x and g.y == y:
                return g
        return None

    # ---- public API ------------------------------------------------

    def queue_direction(self, d: Direction) -> None:
        """Queue a direction from player input."""
        if d in DIRS or d == D_NONE:
            self.chaser.queued = d

    def tick(self) -> TickResult:
        """Advance one tick."""
        res = TickResult()
        if self.won or self.dead:
            return res

        self.tick_count += 1

        # ---- 1. Phase timer ---------------------------------------
        if self.frightened_ticks_left > 0:
            self.frightened_ticks_left -= 1
            if self.frightened_ticks_left == 0:
                # Back to the base mode; no forced reverse
                self.frightened_stack = 0
        else:
            self.phase_ticks_left -= 1
            if self.phase_ticks_left <= 0:
                old = self.mode
                self.phase_index = min(self.phase_index + 1,
                                       len(self.phase_cycle) - 1)
                nm, n = self.phase_cycle[self.phase_index]
                self.mode = nm  # type: ignore[assignment]
                self.phase_ticks_left = n
                if nm != old:
                    # force reverse on all active ghosts
                    for g in self.ghosts:
                        if not g.in_pen and not g.is_eaten:
                            g.facing = _reverse(g.facing)
                    res.phase_changed = nm

        # ---- 2. Chaser move ---------------------------------------
        chaser_prev = (self.chaser.x, self.chaser.y)
        self._chaser_step(res)
        chaser_now = (self.chaser.x, self.chaser.y)

        # ---- 2a. Early collision check: chaser stepped INTO a ghost.
        # We resolve this before the ghost takes its turn, otherwise the
        # ghost may move away and the collision goes undetected.
        self._resolve_collision(res, chaser_prev=None, ghost_prev=None)
        if self.dead or self.won:
            return res

        # ---- 3. Capture ghost positions BEFORE they move ----------
        ghost_prev = [(g.x, g.y) for g in self.ghosts]

        # ---- 4. Ghost releases / moves ----------------------------
        for g in self.ghosts:
            if g.in_pen and not g.is_eaten:
                # release when the release-tick fires
                if self.tick_count >= g.release_at:
                    # move toward pen exit
                    g.in_pen = self._step_pen_exit(g)
                    if not g.in_pen:
                        g.facing = D_LEFT
                continue
            if g.is_eaten:
                # eyes heading back to pen
                self._step_ghost_return(g)
                continue

            mode = self.effective_mode(g)
            # Frightened + tunnel slowdowns etc. — simple speed cap.
            g.slow_counter += 1
            needed = 2 if mode == "frightened" else 1
            if g.slow_counter < needed:
                continue
            g.slow_counter = 0

            self._step_ghost(g, mode)

        # ---- 5. Collision after movement --------------------------
        # Pass previous ghost positions to detect tile-swap collisions
        # (the arcade's bidirectional pass-through detection).
        self._resolve_collision(res, chaser_prev, ghost_prev)

        # ---- 6. Fruit lifecycle -----------------------------------
        if self.fruit_position is not None:
            self.fruit_ticks_left -= 1
            if self.fruit_ticks_left <= 0:
                self.fruit_position = None
        # Spawn fruit on thresholds.
        for thresh in FRUIT_SPAWN_AT:
            if (self.pellets_eaten_this_level >= thresh
                    and thresh not in self.fruit_spawned_at
                    and self.fruit_position is None):
                self.fruit_position = (13, 17)  # classic fruit spot
                self.fruit_ticks_left = FRUIT_LIFETIME
                self.fruit_spawned_at.add(thresh)

        # ---- 7. Win check -----------------------------------------
        if not self.pellets and not self.power_pellets:
            self.won = True
            res.won = True
        return res

    # ---- chaser ----------------------------------------------------

    def _chaser_step(self, res: TickResult) -> None:
        c = self.chaser
        # Slow when eating: skip move every other tick if ate last
        # tick.
        if c.ate_last_tick:
            c.ate_last_tick = False
            # still try to turn? Classic arcade: chaser doesn't move
            # this tick. Simpler: just don't move.
            return
        # Try the queued direction first.
        chosen = c.facing
        if c.queued != D_NONE:
            nx, ny = self.wrap_xy(c.x + c.queued[0], c.y + c.queued[1])
            if not self.is_wall(nx, ny, for_ghost=False):
                chosen = c.queued
                c.queued = D_NONE
        if chosen == D_NONE:
            return
        nx, ny = self.wrap_xy(c.x + chosen[0], c.y + chosen[1])
        if self.is_wall(nx, ny, for_ghost=False):
            return
        c.x, c.y = nx, ny
        c.facing = chosen
        res.moved = True

        # pellet?
        if (c.x, c.y) in self.pellets:
            self.pellets.discard((c.x, c.y))
            self.score += POINTS_PELLET
            self.pellets_eaten_this_level += 1
            res.pellets_eaten += 1
            c.ate_last_tick = True
        elif (c.x, c.y) in self.power_pellets:
            self.power_pellets.discard((c.x, c.y))
            self.score += POINTS_POWER
            self.pellets_eaten_this_level += 1
            res.pellets_eaten += 1
            res.power_eaten = True
            c.ate_last_tick = True
            # frightened mode: reverse all active ghosts and reset chain
            dur = FRIGHTENED_TICKS_BY_LEVEL.get(self.level, 8)
            self.frightened_ticks_left = dur
            self.frightened_stack = 0
            for g in self.ghosts:
                if not g.in_pen and not g.is_eaten:
                    g.facing = _reverse(g.facing)
        # fruit?
        if self.fruit_position == (c.x, c.y):
            self.score += FRUIT_SCORE_BY_LEVEL.get(self.level, 100)
            self.fruit_position = None
            self.fruit_ticks_left = 0
            res.fruit_eaten = True

        # extra life?
        if self.score >= self.next_extra_life:
            self.lives += 1
            self.next_extra_life += POINTS_EXTRA_LIFE
            res.extra_life = True

    # ---- ghost movement -------------------------------------------

    def _step_pen_exit(self, g: Ghost) -> bool:
        """Move a ghost one tile toward the door exit. Returns True if
        still in pen, False if now out (at PEN_EXIT or above)."""
        tx, ty = PEN_EXIT
        # If we're above the door already, we're out.
        if g.y <= ty:
            return False
        dx = tx - g.x
        dy = ty - g.y
        # Prefer vertical first (head up toward the door).
        if dy < 0:
            # try up
            if not self._is_pen_blocked(g.x, g.y - 1):
                g.y -= 1
                g.facing = D_UP
                return g.y > ty
        if dx != 0:
            step = 1 if dx > 0 else -1
            if not self._is_pen_blocked(g.x + step, g.y):
                g.x += step
                g.facing = (step, 0)
                return True
        # nothing to do
        return True

    def _is_pen_blocked(self, x: int, y: int) -> bool:
        """For pen-exit movement: walls block, door does not."""
        if y < 0 or y >= self.parsed.height:
            return True
        if x < 0 or x >= self.parsed.width:
            return True
        t = self.parsed.grid[y][x]
        return t == M.WALL

    def _step_ghost_return(self, g: Ghost) -> None:
        """'Eyes' ghost heading back to the pen. Straight-line BFS step."""
        tx, ty = PEN_CENTRE
        step = self._bfs_step((g.x, g.y), (tx, ty), for_ghost=True)
        if step is None:
            # already there — re-enter pen mode with short wait
            g.is_eaten = False
            g.in_pen = True
            g.release_at = self.tick_count + 8
            g.slow_counter = 0
            return
        g.x, g.y = step
        # Once we touch the pen cell, reset.
        if (g.x, g.y) == (tx, ty):
            g.is_eaten = False
            g.in_pen = True
            g.release_at = self.tick_count + 8

    def _step_ghost(self, g: Ghost, mode: Mode) -> None:
        """One tick of normal ghost AI (not in-pen, not eaten)."""
        target = self._ghost_target(g, mode)

        # Pick best non-reverse neighbour. Ghosts also can't pass walls
        # (ghost flag = True; lets them cross the door when needed).
        rev = _reverse(g.facing) if g.facing != D_NONE else D_NONE

        # Tunnel wrap: if we're at edge, consider the wrap neighbour.
        candidates: list[tuple[Direction, tuple[int, int]]] = []
        for d in DIRS:
            if d == rev:
                continue
            nx, ny = self.wrap_xy(g.x + d[0], g.y + d[1])
            # Ghosts should not re-enter pen while mode is normal;
            # treat door as wall when above the pen approaching down.
            if self._ghost_cant_enter(nx, ny, g):
                continue
            if self.is_wall(nx, ny, for_ghost=True):
                continue
            candidates.append((d, (nx, ny)))
        if not candidates:
            # dead end — reverse is the only option
            nx, ny = self.wrap_xy(g.x + rev[0], g.y + rev[1])
            if not self.is_wall(nx, ny, for_ghost=True):
                g.x, g.y = nx, ny
                g.facing = rev
            return

        if mode == "frightened":
            # pseudo-random pick, not target-minimising
            idx = _lcg(self.tick_count + hash(g.name)) % len(candidates)
            d, (nx, ny) = candidates[idx]
        else:
            # pick min-distance; DIRS order is up,left,down,right for
            # the tie break.
            def key(item):
                d, (nx, ny) = item
                # Classic arcade uses Euclidean-squared; we match.
                return ((nx - target[0]) ** 2 + (ny - target[1]) ** 2,
                        DIRS.index(d))
            candidates.sort(key=key)
            d, (nx, ny) = candidates[0]
        g.x, g.y = nx, ny
        g.facing = d

    def _ghost_cant_enter(self, x: int, y: int, g: Ghost) -> bool:
        """Prevent ghost from re-entering pen through the door in normal
        play (only eaten ghosts return via _step_ghost_return)."""
        # Door cells — forbid crossing back into the pen from above.
        if (0 <= y < self.parsed.height and 0 <= x < self.parsed.width
                and self.parsed.grid[y][x] == M.DOOR):
            return True
        return False

    def _ghost_target(self, g: Ghost, mode: Mode) -> tuple[int, int]:
        if mode == "scatter":
            return SCATTER_CORNERS[g.name]
        if mode == "frightened":
            # not used (we random-pick), but return chaser as fallback
            return (self.chaser.x, self.chaser.y)
        # chase
        c = self.chaser
        if g.name == "blinky":
            return (c.x, c.y)
        if g.name == "pinky":
            # 4 ahead — with faithful UP overflow: if facing up, also
            # offset 4 LEFT (Toru Iwatani bug).
            dx, dy = c.facing
            tx = c.x + dx * 4
            ty = c.y + dy * 4
            if c.facing == D_UP:
                tx -= 4
            return (tx, ty)
        if g.name == "inky":
            # vector from blinky through 2-ahead of chaser
            dx, dy = c.facing
            px = c.x + dx * 2
            py = c.y + dy * 2
            if c.facing == D_UP:
                px -= 2   # same overflow
            bx, by = _find_blinky(self.ghosts)
            return (2 * px - bx, 2 * py - by)
        if g.name == "clyde":
            d2 = (g.x - c.x) ** 2 + (g.y - c.y) ** 2
            if d2 > 64:   # > 8 tiles
                return (c.x, c.y)
            return SCATTER_CORNERS["clyde"]
        return (c.x, c.y)

    # ---- collision --------------------------------------------------

    def _resolve_collision(
        self,
        res: TickResult,
        chaser_prev: tuple[int, int] | None = None,
        ghost_prev: list[tuple[int, int]] | None = None,
    ) -> None:
        cx, cy = self.chaser.x, self.chaser.y
        for i, g in enumerate(self.ghosts):
            same_tile = (g.x, g.y) == (cx, cy)
            swapped = False
            if (chaser_prev is not None and ghost_prev is not None
                    and i < len(ghost_prev)):
                # classic pass-through: both swapped between two tiles
                swapped = (
                    (g.x, g.y) == chaser_prev
                    and ghost_prev[i] == (cx, cy)
                )
            if not (same_tile or swapped):
                continue
            mode = self.effective_mode(g)
            if mode == "frightened":
                # eat ghost
                pts = POINTS_EATEN_GHOST[
                    min(self.frightened_stack, len(POINTS_EATEN_GHOST) - 1)
                ]
                self.score += pts
                self.frightened_stack += 1
                g.is_eaten = True
                g.slow_counter = 0
                res.ghosts_eaten += 1
            elif mode == "eaten":
                # eyes; pass through harmlessly
                continue
            else:
                # death
                self.lives -= 1
                if self.lives <= 0:
                    self.dead = True
                    res.died = True
                else:
                    self.reset_level()
                    res.died = False   # died but respawned
                return

    # ---- helpers ---------------------------------------------------

    def _bfs_step(self, start: tuple[int, int], target: tuple[int, int],
                  *, for_ghost: bool) -> tuple[int, int] | None:
        if start == target:
            return None
        from collections import deque
        seen: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        q: deque[tuple[int, int]] = deque([start])
        while q:
            x, y = q.popleft()
            for d in DIRS:
                nx, ny = self.wrap_xy(x + d[0], y + d[1])
                if (nx, ny) in seen:
                    continue
                if self.is_wall(nx, ny, for_ghost=for_ghost):
                    continue
                seen[(nx, ny)] = (x, y)
                if (nx, ny) == target:
                    # walk back to first step
                    prev: tuple[int, int] | None = (nx, ny)
                    while True:
                        parent = seen[prev]    # type: ignore[index]
                        if parent == start or parent is None:
                            return prev
                        prev = parent
                q.append((nx, ny))
        return None


# --- module helpers -------------------------------------------------


def _reverse(d: Direction) -> Direction:
    return (-d[0], -d[1])


def _find_blinky(gs: list[Ghost]) -> tuple[int, int]:
    for g in gs:
        if g.name == "blinky":
            return (g.x, g.y)
    return (0, 0)


def _lcg(seed: int) -> int:
    """Tiny linear-congruential generator for deterministic 'random'."""
    seed = (seed * 1103515245 + 12345) & 0x7FFF_FFFF
    return seed
