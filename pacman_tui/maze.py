"""Canonical 28 x 31 maze layout (clean-room reconstruction).

Tile glyphs in the source string:

    ' '  empty walkable path (no pellet; rare — mostly tunnels + pen)
    '.'  small pellet (10 pts)
    'o'  power pellet (50 pts; frightens ghosts)
    '#'  wall
    '-'  ghost-house door (passable for ghosts; impassable for chaser)
    'T'  tunnel cell (walkable; horizontal wrap)
    'P'  chaser spawn (becomes empty walkable at parse)
    'B'  Blinky spawn  (becomes empty inside pen)
    'K'  Pinky spawn   (becomes empty inside pen)
    'I'  Inky spawn    (becomes empty inside pen)
    'C'  Clyde spawn   (becomes empty inside pen)

Row indices 0..30; column indices 0..27. Tunnels are row 14 (0-indexed),
the only row that extends past the normal 28-column bounds via wrap.

This layout is our clean-room interpretation of the arcade maze
topology documented in Jamey Pittman's publicly-available "Pac-Man
Dossier". It has:

  * 4 power pellets (corners)
  * 240 small pellets (target total; we count at parse time)
  * ghost house at rows 13..16, cols 10..17
  * horizontal tunnel on row 14
  * intersection spacing approximating the arcade (short/long halls)

We prioritise playability and symmetry over pixel-perfect match to
the arcade. The legendary ghost AI quirks are implemented against
this maze topology faithfully.
"""

from __future__ import annotations

from dataclasses import dataclass

WIDTH = 28
HEIGHT = 31

# The maze string. Each row is exactly 28 characters.
#
# Design notes:
# - Walls are `#`. Pellets fill every non-wall non-tunnel non-pen cell
#   that isn't the chaser spawn row's immediate neighbourhood.
# - Power pellets `o` in the 4 corners (classic positions).
# - Ghost pen `---` door at top of the pen (row 12, cols 13-14).
# - Inside the pen cells are plain walkable ' ' so ghosts can move.
# - Tunnel row uses 'T' on the far ends so the parser marks wrap cells.
MAZE = [
    "############################",   # 0
    "#............##............#",   # 1
    "#.####.#####.##.#####.####.#",   # 2
    "#o####.#####.##.#####.####o#",   # 3
    "#.####.#####.##.#####.####.#",   # 4
    "#..........................#",   # 5
    "#.####.##.########.##.####.#",   # 6
    "#.####.##.########.##.####.#",   # 7
    "#......##....##....##......#",   # 8
    "######.#####.##.#####.######",   # 9
    "######.#####.##.#####.######",   # 10
    "######.##.....B....##.######",   # 11
    "######.##.###--###.##.######",   # 12
    "######.##.#      #.##.######",   # 13
    "TTTTTT....#  KIC #....TTTTTT",   # 14  tunnel row
    "######.##.#      #.##.######",   # 15
    "######.##.########.##.######",   # 16
    "######.##..........##.######",   # 17
    "######.##.########.##.######",   # 18
    "######.##.########.##.######",   # 19
    "#............##............#",   # 20
    "#.####.#####.##.#####.####.#",   # 21
    "#.####.#####.##.#####.####.#",   # 22
    "#o..##.......P........##..o#",   # 23
    "###.##.##.########.##.##.###",   # 24
    "###.##.##.########.##.##.###",   # 25
    "#......##....##....##......#",   # 26
    "#.##########.##.##########.#",   # 27
    "#.##########.##.##########.#",   # 28
    "#..........................#",   # 29
    "############################",   # 30
]


# ---- parsed model ---------------------------------------------------


EMPTY = " "
PELLET = "."
POWER = "o"
WALL = "#"
DOOR = "-"
TUNNEL = "T"


@dataclass
class ParsedMaze:
    """Parsed maze — the *static* layer only. Pellets are dynamic."""

    grid: list[list[str]]          # WALL / DOOR / EMPTY / TUNNEL
    pellets: set[tuple[int, int]]
    power_pellets: set[tuple[int, int]]
    chaser_spawn: tuple[int, int]
    ghost_spawns: dict[str, tuple[int, int]]   # name -> (x, y)
    width: int
    height: int
    tunnel_rows: set[int]          # rows on which tunnel wrap applies

    @property
    def total_pellets(self) -> int:
        return len(self.pellets) + len(self.power_pellets)


def parse(rows: list[str] | None = None) -> ParsedMaze:
    """Parse the maze into a ParsedMaze. Uses the module default if None."""
    src = list(MAZE if rows is None else rows)
    if len(src) != HEIGHT:
        raise ValueError(
            f"maze must have {HEIGHT} rows, got {len(src)}"
        )
    for y, row in enumerate(src):
        if len(row) != WIDTH:
            raise ValueError(
                f"row {y} has width {len(row)}, expected {WIDTH}"
            )

    grid: list[list[str]] = [[EMPTY] * WIDTH for _ in range(HEIGHT)]
    pellets: set[tuple[int, int]] = set()
    power: set[tuple[int, int]] = set()
    chaser_spawn: tuple[int, int] | None = None
    ghosts: dict[str, tuple[int, int]] = {}
    tunnel_rows: set[int] = set()

    name_map = {
        "B": "blinky", "K": "pinky", "I": "inky", "C": "clyde",
    }

    for y, row in enumerate(src):
        for x, ch in enumerate(row):
            if ch == WALL:
                grid[y][x] = WALL
            elif ch == DOOR:
                grid[y][x] = DOOR
            elif ch == PELLET:
                pellets.add((x, y))
                grid[y][x] = EMPTY
            elif ch == POWER:
                power.add((x, y))
                grid[y][x] = EMPTY
            elif ch == TUNNEL:
                grid[y][x] = EMPTY
                tunnel_rows.add(y)
            elif ch == "P":
                chaser_spawn = (x, y)
                grid[y][x] = EMPTY
            elif ch in name_map:
                ghosts[name_map[ch]] = (x, y)
                grid[y][x] = EMPTY
            elif ch == EMPTY:
                grid[y][x] = EMPTY
            else:
                # unknown glyph: treat as empty, don't crash
                grid[y][x] = EMPTY

    if chaser_spawn is None:
        # default chaser spawn — row 23 centre
        chaser_spawn = (13, 23)

    # All four ghosts must exist. If the maze elides one, spawn it at
    # the pen centre so the engine still runs.
    pen_centre = (13, 14)
    for nm in ("blinky", "pinky", "inky", "clyde"):
        ghosts.setdefault(nm, pen_centre)

    return ParsedMaze(
        grid=grid,
        pellets=pellets,
        power_pellets=power,
        chaser_spawn=chaser_spawn,
        ghost_spawns=ghosts,
        width=WIDTH,
        height=HEIGHT,
        tunnel_rows=tunnel_rows,
    )
