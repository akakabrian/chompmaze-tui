"""Glyph + style tables for rendering the Pac-Man-style board."""

from __future__ import annotations

from rich.style import Style

from . import maze as M

# --- glyphs ---------------------------------------------------------

GLYPH_PELLET = "·"
GLYPH_POWER = "●"
GLYPH_WALL_A = "▒"
GLYPH_WALL_B = "░"
GLYPH_DOOR = "─"
GLYPH_TUNNEL = " "
GLYPH_EMPTY = " "

# Chaser glyphs for each facing (for visual feedback). Fallback is ◉.
GLYPH_CHASER = {
    (0, 0):  "◉",
    (-1, 0): "◖",
    (1, 0):  "◗",
    (0, -1): "◓",
    (0, 1):  "◒",
}

GLYPH_GHOST = "▲"
GLYPH_GHOST_FRIGHT = "▼"
GLYPH_GHOST_EYES = "•"
GLYPH_FRUIT = "※"

# --- backgrounds ----------------------------------------------------
BG_DEFAULT = "rgb(4,4,10)"
BG_WALL = "rgb(0,0,48)"
BG_DOOR = "rgb(20,10,20)"

# --- styles ---------------------------------------------------------
S_EMPTY = Style.parse(f"on {BG_DEFAULT}")
S_WALL_A = Style.parse(f"rgb(60,90,210) on {BG_WALL}")
S_WALL_B = Style.parse(f"rgb(40,70,180) on {BG_WALL}")
S_DOOR = Style.parse(f"rgb(255,180,220) on {BG_DOOR}")

S_PELLET = Style.parse(f"rgb(255,220,180) on {BG_DEFAULT}")
S_POWER = Style.parse(f"bold rgb(255,255,120) on {BG_DEFAULT}")
S_CHASER = Style.parse(f"bold rgb(255,230,0) on {BG_DEFAULT}")
S_FRUIT = Style.parse(f"bold rgb(255,140,80) on {BG_DEFAULT}")

# Per-ghost colours (in chase/scatter).
S_GHOST = {
    "blinky": Style.parse(f"bold rgb(255,80,80) on {BG_DEFAULT}"),
    "pinky":  Style.parse(f"bold rgb(255,180,220) on {BG_DEFAULT}"),
    "inky":   Style.parse(f"bold rgb(120,220,255) on {BG_DEFAULT}"),
    "clyde":  Style.parse(f"bold rgb(255,180,90) on {BG_DEFAULT}"),
}

# Frightened ghost (flashing handled by game.frightened_ticks_left in
# the renderer).
S_GHOST_FRIGHT = Style.parse(f"bold rgb(60,120,255) on {BG_DEFAULT}")
S_GHOST_FRIGHT_FLASH = Style.parse(f"bold rgb(240,240,255) on rgb(0,0,80)")
S_GHOST_EYES = Style.parse(f"rgb(240,240,255) on {BG_DEFAULT}")


def wall_style(x: int, y: int) -> Style:
    return S_WALL_A if (x + y) & 1 else S_WALL_B


def wall_glyph(x: int, y: int) -> str:
    return GLYPH_WALL_A if (x + y) & 1 else GLYPH_WALL_B


def terrain_glyph_and_style(
    t: str, x: int, y: int
) -> tuple[str, Style]:
    if t == M.WALL:
        return wall_glyph(x, y), wall_style(x, y)
    if t == M.DOOR:
        return GLYPH_DOOR, S_DOOR
    return GLYPH_EMPTY, S_EMPTY
