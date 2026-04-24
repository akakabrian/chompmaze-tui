"""Textual TUI for chompmaze-tui.

Panels: Board / Status / Controls / Log.

Real-time ticking via `set_interval`; pause toggles the ticker. Key
bindings queue a direction on the chaser; the engine handles the
turn-on-intersection logic.
"""

from __future__ import annotations

from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.geometry import Size
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Footer, Header, RichLog, Static

from . import maze as M
from . import tiles
from .engine import (
    D_DOWN, D_LEFT, D_NONE, D_RIGHT, D_UP, Direction, Game,
)
from .screens import GameOverScreen, HelpScreen, PausedScreen, WinScreen

# --------------------------------------------------------------------
# Key → direction table
# --------------------------------------------------------------------

_KEY_DIRS: dict[str, Direction] = {
    "left":  D_LEFT,  "h": D_LEFT,  "a": D_LEFT,
    "right": D_RIGHT, "l": D_RIGHT, "d": D_RIGHT,
    "up":    D_UP,    "k": D_UP,    "w": D_UP,
    "down":  D_DOWN,  "j": D_DOWN,  "s": D_DOWN,
}


# --------------------------------------------------------------------
# Board renderer
# --------------------------------------------------------------------


class BoardView(Widget):
    """Renders the 28×31 maze plus chaser, ghosts, pellets, fruit."""

    DEFAULT_CSS = ""

    def __init__(self, app_ref: "PacManApp", **kw) -> None:
        super().__init__(**kw)
        self._app = app_ref

    def get_content_width(self, container: Size, viewport: Size) -> int:
        return M.WIDTH + 2

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        return M.HEIGHT + 2

    def render_line(self, y: int) -> Strip:
        g = self._app.game
        if g is None:
            return Strip.blank(self.size.width)

        widget_w = self.size.width
        widget_h = self.size.height
        pad_x = max(0, (widget_w - g.parsed.width) // 2)
        pad_y = max(0, (widget_h - g.parsed.height) // 2)

        board_y = y - pad_y
        if board_y < 0 or board_y >= g.parsed.height:
            return Strip.blank(widget_w, tiles.S_EMPTY)

        segments: list[Segment] = []
        if pad_x > 0:
            segments.append(Segment(" " * pad_x, tiles.S_EMPTY))

        row_segs: list[Segment] = []
        for x in range(g.parsed.width):
            glyph, style = _compose_cell(g, x, board_y)
            row_segs.append(Segment(glyph, style))
        segments.extend(_rle(row_segs))

        used = pad_x + g.parsed.width
        if used < widget_w:
            segments.append(Segment(" " * (widget_w - used), tiles.S_EMPTY))
        return Strip(segments)


def _compose_cell(g: Game, x: int, y: int) -> tuple[str, Style]:
    """Return (glyph, style) for cell (x,y), composing terrain + objects."""
    # Chaser first (highest priority).
    if (g.chaser.x, g.chaser.y) == (x, y):
        return (tiles.GLYPH_CHASER.get(g.chaser.facing, "◉"),
                tiles.S_CHASER)
    # Ghosts.
    ghost = g.ghost_at(x, y)
    if ghost is not None:
        mode = g.effective_mode(ghost)
        if mode == "eaten":
            return tiles.GLYPH_GHOST_EYES, tiles.S_GHOST_EYES
        if mode == "frightened":
            # flash white when about to expire
            flash = (g.frightened_ticks_left <= 16
                     and g.frightened_ticks_left > 0
                     and (g.frightened_ticks_left // 2) % 2 == 0)
            if flash:
                return (tiles.GLYPH_GHOST_FRIGHT,
                        tiles.S_GHOST_FRIGHT_FLASH)
            return tiles.GLYPH_GHOST_FRIGHT, tiles.S_GHOST_FRIGHT
        return tiles.GLYPH_GHOST, tiles.S_GHOST[ghost.name]
    # Fruit.
    if g.fruit_position == (x, y):
        return tiles.GLYPH_FRUIT, tiles.S_FRUIT
    # Pellets.
    if (x, y) in g.pellets:
        return tiles.GLYPH_PELLET, tiles.S_PELLET
    if (x, y) in g.power_pellets:
        # Pulse the power pellet.
        if (g.tick_count // 2) % 2 == 0:
            return tiles.GLYPH_POWER, tiles.S_POWER
        return "·", tiles.S_PELLET
    # Terrain.
    t = g.parsed.grid[y][x]
    return tiles.terrain_glyph_and_style(t, x, y)


def _rle(segs: list[Segment]) -> list[Segment]:
    if not segs:
        return segs
    out = [segs[0]]
    for s in segs[1:]:
        last = out[-1]
        if s.style == last.style:
            out[-1] = Segment(last.text + s.text, last.style)
        else:
            out.append(s)
    return out


# --------------------------------------------------------------------
# Side panels
# --------------------------------------------------------------------


# Public-facing ghost labels (so we don't trademark-squat).
UI_GHOST_LABEL = {
    "blinky": "Red   (chaser)",
    "pinky":  "Pink  (ambush)",
    "inky":   "Cyan  (vector)",
    "clyde":  "Orang (shy)",
}


class StatusPanel(Static):
    def __init__(self, app_ref: "PacManApp") -> None:
        super().__init__("", id="status")
        self._app = app_ref
        self._last: tuple | None = None

    def refresh_panel(self) -> None:
        a = self._app
        g = a.game
        if g is None:
            return
        snap = (g.score, g.lives, g.level, g.tick_count,
                len(g.pellets), len(g.power_pellets), g.mode,
                g.frightened_ticks_left, g.won, g.dead,
                g.fruit_position is not None, a.paused)
        if snap == self._last:
            return
        self._last = snap
        t = Text()
        t.append("SCORE  ", style="rgb(150,150,170)")
        t.append(f"{g.score:>8}\n", style="bold rgb(255,230,0)")
        t.append("LIVES  ", style="rgb(150,150,170)")
        t.append("◉ " * g.lives, style="bold rgb(255,230,0)")
        t.append("\n")
        t.append("LEVEL  ", style="rgb(150,150,170)")
        t.append(f"{g.level}\n", style="bold rgb(230,230,240)")
        remaining = len(g.pellets) + len(g.power_pellets)
        t.append("DOTS   ", style="rgb(150,150,170)")
        t.append(f"{remaining}\n", style="rgb(220,220,235)")
        t.append("\n")

        # Mode / phase
        t.append("Mode   ", style="rgb(150,150,170)")
        if g.frightened_ticks_left > 0:
            t.append(f"FRIGHT {g.frightened_ticks_left}\n",
                     style="bold rgb(120,180,255)")
        else:
            color = ("bold rgb(255,120,120)" if g.mode == "chase"
                     else "bold rgb(120,230,200)")
            t.append(f"{g.mode.upper():<7}\n", style=color)
        t.append("Phase  ", style="rgb(150,150,170)")
        t.append(f"{g.phase_index + 1}/{len(g.phase_cycle)} "
                 f"(-{g.phase_ticks_left})\n",
                 style="rgb(220,220,235)")
        t.append("Tick   ", style="rgb(150,150,170)")
        t.append(f"{g.tick_count}\n", style="rgb(220,220,235)")

        t.append("\nGhosts\n", style="bold rgb(180,200,240)")
        for gh in g.ghosts:
            # label
            t.append(f"  {UI_GHOST_LABEL[gh.name]:<16}",
                     style=tiles.S_GHOST[gh.name])
            mode = g.effective_mode(gh)
            tag = "pen" if gh.in_pen else mode
            t.append(f"{tag}\n", style="rgb(200,200,215)")

        if a.paused:
            t.append("\n‖ PAUSED", style="bold rgb(255,220,80)")
        elif g.won:
            t.append("\n★ LEVEL CLEAR", style="bold rgb(120,230,120)")
        elif g.dead:
            t.append("\n✗ GAME OVER", style="bold rgb(255,120,120)")

        self.update(t)


class ControlsPanel(Static):
    def __init__(self) -> None:
        t = Text()
        t.append("Controls\n", style="bold rgb(180,200,240)")
        rows = [
            ("←→↑↓ / hjkl",  "move"),
            ("space",         "pause"),
            ("r",             "restart level"),
            ("n",             "next level (dbg)"),
            ("?",             "help"),
            ("q",             "quit"),
        ]
        for k, desc in rows:
            t.append(f"  {k:<14}", style="bold rgb(255,220,80)")
            t.append(f"{desc}\n", style="rgb(200,200,215)")
        super().__init__(t, id="controls")


# --------------------------------------------------------------------
# The App
# --------------------------------------------------------------------


class PacManApp(App):
    CSS_PATH = "tui.tcss"
    TITLE = "Pac-Man TUI"
    SUB_TITLE = "a maze-chase in the Namco tradition"

    BINDINGS = [
        *[Binding(k, f"queue('{k}')", show=False, priority=True)
          for k in _KEY_DIRS.keys()],
        Binding("space", "toggle_pause", "pause"),
        Binding("r", "restart", "restart"),
        Binding("n", "next_level", "next"),
        Binding("question_mark", "help", "help"),
        Binding("q", "quit", "quit"),
    ]

    def __init__(self, level: int = 1, tick_ms: int = 125) -> None:
        super().__init__()
        self.game: Game | None = None
        self.board: BoardView | None = None
        self.status_panel: StatusPanel | None = None
        self.message_log: RichLog | None = None
        self.flash_bar: Static | None = None
        self._tick_ms = tick_ms
        self._initial_level = level
        self.paused = False
        self._tick_timer = None

    # ---- RL hooks (headless; no Textual required) ----------------------

    def game_state_vector(self):
        from . import rl_hooks
        if self.game is None:
            self.reset_game()
        return rl_hooks.state_vector(self.game)

    def game_reward(self, prev_score: int = 0, prev_lives: int = 3,
                    prev_won: bool = False) -> float:
        from . import rl_hooks
        return rl_hooks.compute_reward(
            prev_score, prev_lives, prev_won, self.game)

    def is_terminal(self) -> bool:
        from . import rl_hooks
        if self.game is None:
            return False
        return rl_hooks.is_terminal(self.game)

    def reset_game(self) -> None:
        self.game = Game.new(level=self._initial_level)

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        self.board = BoardView(self, id="board")
        self.status_panel = StatusPanel(self)
        self.flash_bar = Static("ready!", id="flash")
        self.message_log = RichLog(id="log", max_lines=500, wrap=True,
                                   markup=True)
        with Vertical(id="left"):
            yield self.board
            yield self.flash_bar
        with Vertical(id="right"):
            yield self.status_panel
            yield ControlsPanel()
            yield self.message_log
        yield Footer()

    def on_mount(self) -> None:
        self.game = Game.new(level=self._initial_level)
        self._log(
            f"[bold rgb(180,200,240)]▶ level {self.game.level}[/] — "
            f"{len(self.game.pellets) + len(self.game.power_pellets)} dots"
        )
        self._start_ticker()
        self._refresh_all()

    def _start_ticker(self) -> None:
        if self._tick_timer is not None:
            self._tick_timer.stop()
        self._tick_timer = self.set_interval(
            self._tick_ms / 1000, self._on_tick
        )

    # ---- the tick ----------------------------------------------------

    def _on_tick(self) -> None:
        if self.paused or self.game is None:
            return
        if self.game.won or self.game.dead:
            return
        r = self.game.tick()
        if r.power_eaten:
            self._flash("POWER!  ghosts frightened")
        if r.ghosts_eaten:
            pts = 200 << (self.game.frightened_stack - 1)
            self._flash(f"+{pts}  ghost eaten")
        if r.fruit_eaten:
            self._flash("+fruit")
        if r.extra_life:
            self._log("[bold rgb(255,230,0)]1UP[/] — extra life!")
        if r.phase_changed:
            self._log(f"[rgb(200,200,240)]phase → {r.phase_changed}[/]")
        self._refresh_all()
        if r.won:
            self._on_win()
        elif r.died:
            self._on_dead()

    def _refresh_all(self) -> None:
        if self.board:
            self.board.refresh()
        if self.status_panel:
            self.status_panel.refresh_panel()

    def _flash(self, msg: str) -> None:
        if self.flash_bar:
            self.flash_bar.update(msg)

    def _log(self, msg: str) -> None:
        if self.message_log:
            self.message_log.write(msg)

    # ---- actions -----------------------------------------------------

    def action_queue(self, key: str) -> None:
        if self.game is None:
            return
        d = _KEY_DIRS.get(key, D_NONE)
        self.game.queue_direction(d)

    def action_toggle_pause(self) -> None:
        if self.game is None:
            return
        self.paused = not self.paused
        if self.paused:
            self._flash("‖ paused")
            self.push_screen(PausedScreen())
        else:
            self._flash("resumed")
            # PausedScreen closes itself on space/escape; clear anyway.
            if self.screen.__class__.__name__ == "PausedScreen":
                self.pop_screen()
        if self.status_panel:
            self.status_panel.refresh_panel()

    def action_restart(self) -> None:
        if self.game is None:
            return
        # full restart: new game at current level.
        lvl = self.game.level
        self.game = Game.new(level=lvl)
        self._log("[rgb(220,180,90)]↺ restart[/]")
        self._flash("restart")
        self._refresh_all()

    def action_next_level(self) -> None:
        if self.game is None:
            return
        self.game.advance_level()
        # speed up a touch each level.
        new_ms = max(40, self._tick_ms - 8)
        self._tick_ms = new_ms
        self._start_ticker()
        self._log(
            f"[bold rgb(120,230,120)]→ level {self.game.level}[/]  "
            f"tick={new_ms}ms"
        )
        self._flash(f"level {self.game.level}")
        self._refresh_all()

    def action_help(self) -> None:
        self.paused = True
        self.push_screen(HelpScreen())

    # ---- win / lose --------------------------------------------------

    def _on_win(self) -> None:
        if self.game is None:
            return
        self._log(
            f"[bold rgb(120,230,120)]★ LEVEL CLEAR[/] — "
            f"score {self.game.score}"
        )
        self.push_screen(
            WinScreen(score=self.game.score,
                      level=self.game.level)
        )

    def _on_dead(self) -> None:
        if self.game is None:
            return
        self._log(
            f"[bold rgb(255,120,120)]✗ GAME OVER[/] — "
            f"final score {self.game.score}"
        )
        self.push_screen(
            GameOverScreen(score=self.game.score)
        )


def run(level: int = 1, tick_ms: int = 125) -> None:
    PacManApp(level=level, tick_ms=tick_ms).run()
