# chompmaze-tui — Design Decisions

## Licensing: clean-room, discrete code names

Pac-Man (1980, Namco) is active IP owned by Bandai Namco. We **ship no
Namco assets**: no sprites, no maze images, no audio, no manual text.
The maze layout, ghost AI logic, and pellet rules are reconstructed from
publicly-documented design analysis (Jamey Pittman's "Pac-Man Dossier" is
the canonical reference), which is permissible — gameplay mechanics and
factual layouts are not copyrightable in the US; only expression is.

UI is discrete:

- The player is labelled "CHASER" on screens and in the log.
- Ghosts are labelled by their **personality initials** in code
  (BLINKY, PINKY, INKY, CLYDE — these are documented internal names
  from the Pittman dossier, aka SHADOW/SPEEDY/BASHFUL/POKEY).
  Internally-documented AI personality identifiers are facts, not
  characters; but the UI exposes them as generic "Red/Pink/Cyan/Orange
  Ghost" labels so the game can ship publicly without a trademark
  clearance discussion.
- Glyphs are generic Unicode (`◉` for chaser, `▲` ghosts, `·` pellets,
  `●` power pellets, `█`/`▒` walls).

If Bandai Namco sends a takedown we rename to "MAZE CHASE" and swap the
palette; the engine is independent.

## Pattern alignment with sibling projects

- **sokoban-tui, loderunner-tui, crimson-fields-tui**: pure-Python
  engine (no native vendor). chompmaze-tui joins them.
- 4-panel Textual TUI (Board / Status / Controls / Log).
- QA harness via `App.run_test()` + `Pilot` — 30+ scenarios before
  polish.
- Makefile with `venv`, `run`, `test`, `test-only PAT=…`, `perf`.

## Maze: 28 × 31 classic layout

From the Pittman dossier: the original maze is 28 columns × 31 rows of
"tiles", each representing an 8×8-pixel block on the arcade. Tiles are:

| tile | meaning                                   | glyph   |
|------|-------------------------------------------|---------|
| ` `  | empty path (walkable, no pellet)          | ` `     |
| `.`  | small pellet (walk to eat; 10 points)     | `·`     |
| `o`  | power pellet (walk to eat; 50 points;     | `●`     |
|      |   ghosts enter frightened mode for ~8s)   |         |
| `#`  | wall (double-line block style)            | `▒`/`█` |
| `-`  | ghost-house door (ghosts pass; chaser no) | `═`     |
| `T`  | tunnel tile (wraparound, no pellet)       | ` `     |

Two horizontal tunnels on row 17 (0-indexed 14) — cells at the far
left and far right wrap to each other. Chaser and ghosts slow down in
tunnels (not modelled v0 — we keep uniform speed and call out the
omission).

Ghost house (pen) at rows 14-16, columns 10-17 (approximately), with
a one-tile door at the top.

## Movement semantics (discrete, one tile per tick)

- Classic arcade Pac-Man uses sub-tile motion at 60 Hz with variable
  speeds per actor and per level. We collapse that to **one tile per
  tick** for TUI cadence, with an asymmetric tick ratio via
  `move_every` counters per actor:

  | actor            | ticks-between-steps (L1) |
  |------------------|-------------------------:|
  | chaser           | 1                        |
  | chaser eating dot| 2 (classic slowdown)     |
  | ghosts (normal)  | 1                        |
  | ghosts frightened| 2                        |
  | ghosts eaten     | 1 (returning to pen)     |

  We tick at **~8 Hz** (125 ms / tick) so the game is readable but
  still feels like Pac-Man. Progressive speed-ups per level reduce the
  tick interval by 10 ms per level, floor 40 ms.

- **Turn-on-intersection**: the chaser has a `queued_dir` — pressing a
  direction key queues it, and on each tick the engine tries the
  queued direction first. If blocked, it falls back to the current
  direction. This matches Pac-Man's input buffer, which is what makes
  the game feel responsive on intersections.

## Ghost AI — the legendary design detail

Each ghost has two targeting modes:

- **Scatter**: head for a fixed corner.
  - Blinky → top-right.
  - Pinky  → top-left.
  - Inky   → bottom-right.
  - Clyde  → bottom-left.
- **Chase**: personality-specific target.
  - **Blinky (red)**: target = chaser's current tile. Pure pursuit.
  - **Pinky (pink)**: target = 4 tiles ahead of chaser in its current
    facing. (The original has a UP-direction overflow bug that also
    offsets 4 tiles left; we **faithfully reproduce** the bug.)
  - **Inky (cyan)**: target = a vector extended from Blinky through
    a point 2 tiles ahead of chaser. Formally: let P = chaser + 2 *
    dir; target = Blinky + 2 * (P - Blinky) = 2P - Blinky.
  - **Clyde (orange)**: if distance(clyde, chaser) > 8 tiles, target
    = chaser (like Blinky); else target = scatter corner (retreat).

On each tick a ghost at an intersection picks the neighbour tile
(up / left / down / right, in that preference order for tie-breaks,
classic arcade) with the **smallest Euclidean-squared distance** to
the target. Ghosts may **not reverse** direction at will — only when a
mode change forces it.

**Frightened mode** (triggered by power pellet): ghosts reverse
direction, move at half speed, pick a pseudo-random neighbour that's
not a reversal, and render in blue. Lasts `frightened_ticks[level]`
(default 48 ticks ≈ 6 s, tapering shorter per level). Chaser eats a
frightened ghost → 200/400/800/1600 bonus stacking per pellet, ghost
becomes "eaten" (eyes only) and heads back to the pen.

**Phase cycle (scatter ↔ chase)**: level 1 sequence is
[scatter 7s, chase 20s, scatter 7s, chase 20s, scatter 5s, chase 20s,
 scatter 5s, chase forever]. Stored as a list of
`(mode, ticks)` tuples we walk through.

## Scoring + progression

- Small pellet: 10 pts.
- Power pellet: 50 pts.
- Frightened ghost: 200, 400, 800, 1600 (resets each power pellet).
- Fruit bonus: spawns at dot-count 70 and 170 per level; 100 pts L1,
  300 L2, 500 L3+, per arcade chart.
- Extra life at 10 000 pts.
- Level complete = all pellets eaten → load same maze with speed-ups.

## Controls

| key            | action          |
|----------------|-----------------|
| ← / h / a      | queue left      |
| → / l / d      | queue right     |
| ↑ / k / w      | queue up        |
| ↓ / j / s      | queue down      |
| space          | pause / resume  |
| r              | restart level   |
| n              | next level (dbg)|
| ?              | help            |
| q              | quit            |

## Target scope for final stage

- Playable Level 1 with authentic ghost AI quirks (Pinky's up-bug,
  Inky's vector, Clyde's distance switch) — verified by QA scenarios.
- Score + lives + level + phase-timer + frightened-timer in status.
- Multi-level progression with speed-ups.
- Pause modal + Game-over modal + Win modal.
- QA harness (30+ scenarios), perf harness, headless playtest.

## Intentionally NOT in MVP

- Sub-tile motion / per-frame animation (arcade 60 Hz).
- Tunnel slowdown, level-specific speed tables beyond a simple ramp.
- Fruit animation; fruit is a static `※` glyph that vanishes on pickup
  or after 10 seconds.
- Sound (Phase D candidate; stdlib-synth only, no Namco samples).
- Save/load.
- Cruise-Elroy mode for Blinky (speed-up at low pellet count).

## Layout

```
chompmaze-tui/
├── pacman.py                    # entry
├── pyproject.toml
├── Makefile
├── DECISIONS.md
├── chompmaze_tui/
│   ├── __init__.py
│   ├── engine.py                # Game, tick, ghost AI, modes
│   ├── maze.py                  # canonical maze string + parser
│   ├── tiles.py                 # glyph/style tables
│   ├── app.py                   # PacManApp, BoardView, panels
│   ├── screens.py               # Help, Paused, GameOver, Win
│   └── tui.tcss
└── tests/
    ├── qa.py
    ├── playtest.py
    └── perf.py
```

## Performance baseline and polish recheck (2026-04-23)

Measured with `tests/perf.py` on the build commit (`7a538a5`) and this
polish pass:

| metric                  | build baseline | polish recheck | delta |
|-------------------------|---------------:|---------------:|------:|
| `Game.new()`            | 112.4 µs       | 119.0 µs       | +5.9% |
| `Game.tick()`           | 1.6 µs         | 1.6 µs         | +0.0% |
| `BoardView.render_line` | 52.0 µs        | 56.1 µs        | +7.9% |

No regressions exceed the polish threshold of 20%.
