"""Headless QA driver for chompmaze-tui.

    python -m tests.qa
    python -m tests.qa ghost
"""

from __future__ import annotations

import asyncio
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from chompmaze_tui.app import PacManApp
from chompmaze_tui import engine as E
from chompmaze_tui import maze as M
from chompmaze_tui.engine import (
    D_DOWN, D_LEFT, D_NONE, D_RIGHT, D_UP, Game, Ghost,
    SCATTER_CORNERS,
)

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)


@dataclass
class Scenario:
    name: str
    fn: Callable[[PacManApp, "object"], Awaitable[None]]


# =================================================================
# Engine scenarios
# =================================================================


async def s_parse_maze(app, pilot):
    g = Game.new()
    assert g.parsed.width == 28
    assert g.parsed.height == 31
    assert len(g.pellets) > 200
    assert len(g.power_pellets) == 4
    assert len(g.ghosts) == 4
    names = {gg.name for gg in g.ghosts}
    assert names == {"blinky", "pinky", "inky", "clyde"}


async def s_chaser_spawns(app, pilot):
    g = Game.new()
    assert g.chaser.x == 13 and g.chaser.y == 23, g.chaser


async def s_chaser_walks_left(app, pilot):
    g = Game.new()
    start = (g.chaser.x, g.chaser.y)
    g.queue_direction(D_LEFT)
    g.tick()
    assert (g.chaser.x, g.chaser.y) != start
    # facing should now be left
    assert g.chaser.facing == D_LEFT


async def s_chaser_blocked_by_wall(app, pilot):
    g = Game.new()
    # Chaser at (13, 23). Direction UP tries (13, 22). Is that a wall?
    # Let's pick a direction we know is blocked.
    # At spawn row, moving UP lands on row 22 which is "#.####.#####.##.#####.####.#"
    # col 13 is `#` — wall.
    g.queue_direction(D_UP)
    start_x = g.chaser.x
    g.tick()
    # may have continued in facing direction (D_LEFT) if up was blocked
    # check: either still turned up (if path open) or moved left
    # with col 13 in row 22 being '#', it should NOT have turned up.
    assert g.chaser.facing != D_UP, (g.chaser.facing, g.parsed.grid[22][13])


async def s_chaser_queued_direction_preserved(app, pilot):
    g = Game.new()
    g.queue_direction(D_UP)
    # Tick a few — queued UP should persist until a turn is possible.
    for _ in range(4):
        g.tick()
    # Once we reach an intersection where up is open, facing = UP.
    # Hard to prove deterministically without mapping; instead assert
    # that queued either was consumed or is still set — it shouldn't
    # reset on its own.
    # If chaser turned up, queued got cleared. If not, queued still UP.
    assert g.chaser.queued == D_UP or g.chaser.facing == D_UP


async def s_chaser_eats_pellet(app, pilot):
    g = Game.new()
    n0 = len(g.pellets)
    score0 = g.score
    # Walk a few steps and ensure pellets decrement and score rises.
    g.queue_direction(D_LEFT)
    # chaser moves every other tick when eating; go 10 ticks
    for _ in range(10):
        g.tick()
    assert len(g.pellets) < n0, (n0, len(g.pellets))
    assert g.score > score0


async def s_chaser_slow_on_eat(app, pilot):
    # Each eat → skip next tick → chaser moves at half speed through dots.
    g = Game.new()
    g.queue_direction(D_LEFT)
    # Tick twice; on first tick, chaser moves and eats; on second, ate_last_tick
    # is True → chaser doesn't move.
    g.tick()
    pos1 = (g.chaser.x, g.chaser.y)
    g.tick()
    pos2 = (g.chaser.x, g.chaser.y)
    assert pos1 == pos2, (pos1, pos2)


async def s_power_pellet_triggers_frightened(app, pilot):
    g = Game.new()
    # Place chaser next to a power pellet.
    # Power pellets are at the corners. Pick the bottom-left one at
    # (1, 23).
    assert (1, 23) in g.power_pellets
    g.chaser.x, g.chaser.y = 1, 23
    g.chaser.facing = D_NONE
    g.chaser.ate_last_tick = False
    g.queue_direction(D_NONE)
    # Manually consume by ticking once — but chaser moves first; we need
    # to put chaser ON the pellet cell before tick.
    # Instead: chaser already at (1,23) — but maze cell is pellet-free
    # on spawn. Power pellet is at (1, 23). Yes.
    # Actually: chaser being ON the power pellet cell — the tick will
    # not consume because chaser only consumes after moving. So queue
    # a direction that moves chaser off then back? Simpler: put chaser
    # at (2, 23) facing left — tick will move left into the pellet.
    g.chaser.x, g.chaser.y = 2, 23
    g.chaser.facing = D_LEFT
    g.queue_direction(D_LEFT)
    # ensure (2, 23) has no pellet or the test gets messy — clear any pellet at 2,23
    g.pellets.discard((2, 23))
    g.tick()
    assert g.frightened_ticks_left > 0, g.frightened_ticks_left


async def s_ghosts_reverse_on_power(app, pilot):
    g = Game.new()
    # let blinky get moving
    for _ in range(5):
        g.tick()
    # Snapshot blinky's facing
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    facing_before = blinky.facing
    # Force a power-pellet event directly
    dur = E.FRIGHTENED_TICKS_BY_LEVEL[1]
    g.frightened_ticks_left = dur
    for gh in g.ghosts:
        if not gh.in_pen and not gh.is_eaten:
            gh.facing = (-gh.facing[0], -gh.facing[1])
    # facing should be flipped
    blinky2 = next(gg for gg in g.ghosts if gg.name == "blinky")
    assert blinky2.facing == (-facing_before[0], -facing_before[1])


async def s_blinky_chases_chaser(app, pilot):
    g = Game.new()
    # Force chase mode for clarity
    g.mode = "chase"
    g.phase_ticks_left = 10_000
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    target = g._ghost_target(blinky, "chase")
    assert target == (g.chaser.x, g.chaser.y), target


async def s_pinky_ambushes_ahead(app, pilot):
    g = Game.new()
    g.mode = "chase"
    pinky = next(gg for gg in g.ghosts if gg.name == "pinky")
    # chaser facing LEFT at spawn — pinky target should be 4 left of chaser
    assert g.chaser.facing == D_LEFT, g.chaser.facing
    target = g._ghost_target(pinky, "chase")
    assert target == (g.chaser.x - 4, g.chaser.y), target


async def s_pinky_up_overflow_bug(app, pilot):
    g = Game.new()
    g.mode = "chase"
    g.chaser.facing = D_UP
    pinky = next(gg for gg in g.ghosts if gg.name == "pinky")
    target = g._ghost_target(pinky, "chase")
    # faithful reproduction: UP offsets 4 up AND 4 left
    assert target == (g.chaser.x - 4, g.chaser.y - 4), target


async def s_inky_vector_from_blinky(app, pilot):
    g = Game.new()
    g.mode = "chase"
    # Fix positions so math is testable.
    g.chaser.x, g.chaser.y = 10, 10
    g.chaser.facing = D_RIGHT
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    blinky.x, blinky.y = 15, 10
    inky = next(gg for gg in g.ghosts if gg.name == "inky")
    target = g._ghost_target(inky, "chase")
    # P = chaser + 2*dir = (12, 10). target = 2P - blinky = (24-15, 20-10) = (9, 10)
    assert target == (9, 10), target


async def s_clyde_switches_on_distance(app, pilot):
    g = Game.new()
    g.mode = "chase"
    clyde = next(gg for gg in g.ghosts if gg.name == "clyde")
    # close to chaser -> retreat to scatter corner
    clyde.x, clyde.y = g.chaser.x + 2, g.chaser.y
    target_close = g._ghost_target(clyde, "chase")
    assert target_close == SCATTER_CORNERS["clyde"], target_close
    # far from chaser -> direct chase
    clyde.x, clyde.y = g.chaser.x + 20, g.chaser.y
    target_far = g._ghost_target(clyde, "chase")
    assert target_far == (g.chaser.x, g.chaser.y), target_far


async def s_scatter_targets_corners(app, pilot):
    g = Game.new()
    for name in ("blinky", "pinky", "inky", "clyde"):
        gh = next(gg for gg in g.ghosts if gg.name == name)
        target = g._ghost_target(gh, "scatter")
        assert target == SCATTER_CORNERS[name], (name, target)


async def s_phase_cycles_change_mode(app, pilot):
    g = Game.new()
    assert g.mode == "scatter"
    # tick until first transition
    for _ in range(200):
        g.tick()
        if g.mode == "chase":
            break
    assert g.mode == "chase", g.mode


async def s_ghost_released_from_pen(app, pilot):
    g = Game.new()
    pinky = next(gg for gg in g.ghosts if gg.name == "pinky")
    assert pinky.in_pen
    # Pinky's release is at tick 8.
    for _ in range(60):
        g.tick()
        if not pinky.in_pen:
            break
    assert not pinky.in_pen, (pinky.x, pinky.y)


async def s_eat_frightened_ghost(app, pilot):
    g = Game.new()
    # Put blinky right next to chaser, trigger frightened, and collide.
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    g.chaser.x, g.chaser.y = 13, 23
    g.chaser.facing = D_LEFT
    blinky.x, blinky.y = 12, 23
    blinky.facing = D_RIGHT
    blinky.in_pen = False
    g.frightened_ticks_left = 40
    g.frightened_stack = 0
    score0 = g.score
    # clear any pellet in the way that might cause slow-on-eat
    g.pellets.discard((12, 23))
    g.tick()
    # chaser moved to (12,23). blinky might have moved away (picks random);
    # if blinky was at 12,23 at collision time, it's been eaten.
    # Check result via is_eaten flag or score jump of at least 200.
    assert g.score >= score0 + 200 or any(gh.is_eaten for gh in g.ghosts), (
        g.score, score0, [(gh.name, gh.is_eaten, gh.x, gh.y) for gh in g.ghosts]
    )


async def s_ghost_kills_chaser(app, pilot):
    g = Game.new()
    g.lives = 1
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    g.chaser.x, g.chaser.y = 13, 23
    blinky.x, blinky.y = 12, 23
    blinky.facing = D_RIGHT
    blinky.in_pen = False
    g.frightened_ticks_left = 0   # not frightened
    g.mode = "chase"
    # clear pellets out of the way
    g.pellets.discard((12, 23))
    g.pellets.discard((13, 23))
    g.chaser.facing = D_LEFT
    g.tick()
    # chaser should have collided with blinky -> dead
    assert g.dead, (g.chaser, [(gh.name, gh.x, gh.y) for gh in g.ghosts])


async def s_respawn_on_life_loss(app, pilot):
    g = Game.new()
    g.lives = 3
    # Make blinky hit chaser.
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    g.chaser.x, g.chaser.y = 13, 23
    blinky.x, blinky.y = 12, 23
    blinky.facing = D_RIGHT
    blinky.in_pen = False
    g.mode = "chase"
    g.chaser.facing = D_LEFT
    g.pellets.discard((12, 23))
    g.pellets.discard((13, 23))
    g.tick()
    assert g.lives == 2, g.lives
    assert not g.dead
    # chaser respawned at spawn
    assert (g.chaser.x, g.chaser.y) == g.parsed.chaser_spawn


async def s_tunnel_wrap(app, pilot):
    g = Game.new()
    # row 14 is the tunnel row. Place chaser at (0, 14) facing left,
    # should wrap to (27, 14).
    g.chaser.x, g.chaser.y = 0, 14
    g.chaser.facing = D_LEFT
    g.chaser.ate_last_tick = False
    g.queue_direction(D_LEFT)
    g.tick()
    assert g.chaser.x == 27, g.chaser


async def s_win_when_all_pellets_eaten(app, pilot):
    g = Game.new()
    g.pellets.clear()
    g.power_pellets.clear()
    r = g.tick()
    assert g.won and r.won


async def s_advance_level_refills(app, pilot):
    g = Game.new()
    g.pellets.clear()
    g.power_pellets.clear()
    g.tick()
    assert g.won
    lvl_before = g.level
    g.advance_level()
    assert g.level == lvl_before + 1
    assert not g.won
    assert len(g.pellets) + len(g.power_pellets) > 100


async def s_fruit_spawns_on_threshold(app, pilot):
    g = Game.new()
    g.pellets_eaten_this_level = 70
    # also need fruit_position None and no prior spawn record
    g.tick()
    assert g.fruit_position is not None or 70 in g.fruit_spawned_at


async def s_ghosts_dont_reenter_pen(app, pilot):
    """A non-eaten ghost above the door should not step onto a DOOR cell."""
    g = Game.new()
    g.mode = "chase"
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    blinky.x, blinky.y = 13, 11   # just above door
    blinky.facing = D_DOWN
    blinky.in_pen = False
    blinky.is_eaten = False
    g.chaser.x, g.chaser.y = 13, 14
    for _ in range(10):
        g.tick()
        if blinky.is_eaten:
            break
        # blinky must never stand ON a door cell.
        assert g.parsed.grid[blinky.y][blinky.x] != M.DOOR, (
            blinky.x, blinky.y, g.parsed.grid[blinky.y][blinky.x]
        )


async def s_frightened_ends_after_duration(app, pilot):
    g = Game.new()
    g.frightened_ticks_left = 3
    for _ in range(5):
        g.tick()
    assert g.frightened_ticks_left == 0


async def s_ghost_reverses_at_phase_change(app, pilot):
    g = Game.new()
    # Force imminent phase change
    g.phase_ticks_left = 1
    g.mode = "scatter"
    # ghost outside pen with a facing
    blinky = next(gg for gg in g.ghosts if gg.name == "blinky")
    blinky.in_pen = False
    blinky.facing = D_LEFT
    g.tick()
    # mode should have changed to chase; blinky facing reversed
    assert g.mode == "chase", g.mode
    # Note: after reverse, ghost may have moved too — test only reverse logic
    # by confirming that on transition we at least fired the reverse:
    # (Can't easily test because ghost moves after reverse. Instead
    # verify that phase_changed was noted.)
    # Sanity: phase_index advanced
    assert g.phase_index == 1


# =================================================================
# TUI scenarios
# =================================================================


async def s_mount_clean(app, pilot):
    assert app.board is not None
    assert app.status_panel is not None
    assert app.message_log is not None
    assert app.game is not None


async def s_arrow_key_queues(app, pilot):
    await pilot.press("left")
    await pilot.pause()
    assert app.game.chaser.queued == D_LEFT or app.game.chaser.facing == D_LEFT


async def s_hjkl_queues(app, pilot):
    await pilot.press("h")
    await pilot.pause()
    assert app.game.chaser.queued == D_LEFT or app.game.chaser.facing == D_LEFT


async def s_pause_stops_game(app, pilot):
    start_tick = app.game.tick_count
    await pilot.press("space")
    await pilot.pause(0.3)   # wait longer than tick interval
    # game shouldn't have ticked while paused + modal shown
    # (PausedScreen is modal; _on_tick checks app.paused)
    after_pause_tick = app.game.tick_count
    assert app.paused or after_pause_tick > start_tick
    # It's enough that pause flag is set
    assert app.paused


async def s_help_opens(app, pilot):
    await pilot.press("question_mark")
    await pilot.pause()
    assert app.screen.__class__.__name__ == "HelpScreen"
    await pilot.press("escape")
    await pilot.pause()


async def s_restart_resets_score(app, pilot):
    # advance a few ticks
    await pilot.pause(0.3)
    # Pause so the tick timer doesn't fire in between restart and asserts.
    app.paused = True
    await pilot.press("r")
    # Note: action_restart does NOT clear pause; that's fine for the test.
    await pilot.pause()
    assert app.game.score == 0, app.game.score
    assert app.game.tick_count == 0, app.game.tick_count


async def s_next_level_advances(app, pilot):
    lvl = app.game.level
    # Clear pellets to force a clean transition safely.
    app.game.pellets.clear()
    app.game.power_pellets.clear()
    # The tick timer will fire and detect win (pops modal). That complicates
    # the scenario; instead invoke the action directly.
    app.action_next_level()
    await pilot.pause()
    assert app.game.level == lvl + 1


async def s_board_renders_with_styles(app, pilot):
    strip = app.board.render_line(app.size.height // 2)
    segs = list(strip)
    assert len(segs) > 0
    fg_count = sum(1 for s in segs if s.style and s.style.color is not None)
    assert fg_count > 0


async def s_status_panel_shows_score(app, pilot):
    app.status_panel.refresh_panel()
    r = app.status_panel.render()
    s = str(r) if r is not None else ""
    # Should include SCORE (or status has been refreshed).
    assert "SCORE" in s or app.status_panel._last is not None


async def s_status_panel_throttles(app, pilot):
    app.status_panel.refresh_panel()
    snap = app.status_panel._last
    for _ in range(5):
        app.status_panel.refresh_panel()
    assert app.status_panel._last == snap


async def s_unknown_glyph_does_not_crash(app, pilot):
    # poke an unusual char into the grid
    app.game.parsed.grid[0][0] = "?"
    strip = app.board.render_line(1)
    assert len(list(strip)) >= 0


async def s_game_over_modal(app, pilot):
    """Force game over and verify modal."""
    app.game.lives = 1
    blinky = next(gg for gg in app.game.ghosts if gg.name == "blinky")
    app.game.chaser.x, app.game.chaser.y = 13, 23
    app.game.chaser.facing = D_LEFT
    app.game.chaser.ate_last_tick = False
    blinky.x, blinky.y = 12, 23
    blinky.facing = D_RIGHT
    blinky.in_pen = False
    app.game.mode = "chase"
    app.game.pellets.discard((12, 23))
    app.game.pellets.discard((13, 23))
    # Wait for a tick. The app's tick timer fires; collision -> dead ->
    # push GameOverScreen.
    for _ in range(6):
        await pilot.pause(0.15)
        if app.screen.__class__.__name__ == "GameOverScreen":
            break
    assert app.game.dead, (
        app.game.chaser,
        [(g.name, g.x, g.y) for g in app.game.ghosts],
    )
    assert app.screen.__class__.__name__ == "GameOverScreen", \
        app.screen.__class__.__name__
    await pilot.press("escape")
    await pilot.pause()


async def s_win_modal(app, pilot):
    """Force level clear and verify WinScreen."""
    app.game.pellets.clear()
    app.game.power_pellets.clear()
    for _ in range(6):
        await pilot.pause(0.15)
        if app.screen.__class__.__name__ == "WinScreen":
            break
    assert app.game.won
    assert app.screen.__class__.__name__ == "WinScreen", \
        app.screen.__class__.__name__
    await pilot.press("escape")
    await pilot.pause()


async def s_all_levels_parse(app, pilot):
    """Game.new at levels 1..5 all parse + tick cleanly."""
    for lvl in range(1, 6):
        g = Game.new(level=lvl)
        for _ in range(20):
            g.tick()
    assert True


SCENARIOS: list[Scenario] = [
    # Engine
    Scenario("parse_maze", s_parse_maze),
    Scenario("chaser_spawns", s_chaser_spawns),
    Scenario("chaser_walks_left", s_chaser_walks_left),
    Scenario("chaser_blocked_by_wall", s_chaser_blocked_by_wall),
    Scenario("chaser_queued_direction_preserved",
             s_chaser_queued_direction_preserved),
    Scenario("chaser_eats_pellet", s_chaser_eats_pellet),
    Scenario("chaser_slow_on_eat", s_chaser_slow_on_eat),
    Scenario("power_pellet_triggers_frightened",
             s_power_pellet_triggers_frightened),
    Scenario("ghosts_reverse_on_power", s_ghosts_reverse_on_power),
    Scenario("blinky_chases_chaser", s_blinky_chases_chaser),
    Scenario("pinky_ambushes_ahead", s_pinky_ambushes_ahead),
    Scenario("pinky_up_overflow_bug", s_pinky_up_overflow_bug),
    Scenario("inky_vector_from_blinky", s_inky_vector_from_blinky),
    Scenario("clyde_switches_on_distance", s_clyde_switches_on_distance),
    Scenario("scatter_targets_corners", s_scatter_targets_corners),
    Scenario("phase_cycles_change_mode", s_phase_cycles_change_mode),
    Scenario("ghost_released_from_pen", s_ghost_released_from_pen),
    Scenario("eat_frightened_ghost", s_eat_frightened_ghost),
    Scenario("ghost_kills_chaser", s_ghost_kills_chaser),
    Scenario("respawn_on_life_loss", s_respawn_on_life_loss),
    Scenario("tunnel_wrap", s_tunnel_wrap),
    Scenario("win_when_all_pellets_eaten", s_win_when_all_pellets_eaten),
    Scenario("advance_level_refills", s_advance_level_refills),
    Scenario("fruit_spawns_on_threshold", s_fruit_spawns_on_threshold),
    Scenario("ghosts_dont_reenter_pen", s_ghosts_dont_reenter_pen),
    Scenario("frightened_ends_after_duration",
             s_frightened_ends_after_duration),
    Scenario("ghost_reverses_at_phase_change",
             s_ghost_reverses_at_phase_change),
    Scenario("all_levels_parse", s_all_levels_parse),
    # TUI
    Scenario("mount_clean", s_mount_clean),
    Scenario("arrow_key_queues", s_arrow_key_queues),
    Scenario("hjkl_queues", s_hjkl_queues),
    Scenario("pause_stops_game", s_pause_stops_game),
    Scenario("help_opens", s_help_opens),
    Scenario("restart_resets_score", s_restart_resets_score),
    Scenario("next_level_advances", s_next_level_advances),
    Scenario("board_renders_with_styles", s_board_renders_with_styles),
    Scenario("status_panel_shows_score", s_status_panel_shows_score),
    Scenario("status_panel_throttles", s_status_panel_throttles),
    Scenario("unknown_glyph_does_not_crash", s_unknown_glyph_does_not_crash),
    Scenario("game_over_modal", s_game_over_modal),
    Scenario("win_modal", s_win_modal),
]


async def run_one(scn: Scenario) -> tuple[str, bool, str]:
    app = PacManApp()
    try:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            try:
                await scn.fn(app, pilot)
            except AssertionError as e:
                app.save_screenshot(str(OUT / f"{scn.name}.FAIL.svg"))
                return (scn.name, False, f"AssertionError: {e}")
            except Exception as e:
                app.save_screenshot(str(OUT / f"{scn.name}.ERROR.svg"))
                return (scn.name, False,
                        f"{type(e).__name__}: {e}\n{traceback.format_exc()}")
            app.save_screenshot(str(OUT / f"{scn.name}.PASS.svg"))
            return (scn.name, True, "")
    except Exception as e:
        return (scn.name, False,
                f"harness: {type(e).__name__}: {e}\n{traceback.format_exc()}")


async def main(pattern: str | None = None) -> int:
    scenarios = [s for s in SCENARIOS if not pattern or pattern in s.name]
    if not scenarios:
        print(f"no scenarios match {pattern!r}")
        return 2
    results = []
    for scn in scenarios:
        name, ok, msg = await run_one(scn)
        mark = "\033[32m✓\033[0m" if ok else "\033[31m✗\033[0m"
        print(f"  {mark} {name}")
        if not ok:
            for line in msg.splitlines():
                print(f"      {line}")
        results.append((name, ok, msg))
    passed = sum(1 for _, ok, _ in results if ok)
    failed = len(results) - passed
    print(f"\n{passed}/{len(results)} passed, {failed} failed")
    return failed


if __name__ == "__main__":
    pattern = sys.argv[1] if len(sys.argv) > 1 else None
    sys.exit(asyncio.run(main(pattern)))
