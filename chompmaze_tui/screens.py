"""Modal screens: Help, Paused, Win (level cleared), GameOver."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

if TYPE_CHECKING:
    from .app import PacManApp


class HelpScreen(ModalScreen):
    BINDINGS = [
        Binding("escape", "close", "close"),
        Binding("question_mark", "close", "close"),
        Binding("q", "close", "close"),
    ]

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("Pac-Man TUI — Controls\n\n",
                 style="bold rgb(255,220,80)")
        rows = [
            ("Move left",   "←  /  h  /  a"),
            ("Move right",  "→  /  l  /  d"),
            ("Move up",     "↑  /  k  /  w"),
            ("Move down",   "↓  /  j  /  s"),
            ("Pause",       "space"),
            ("Restart",     "r"),
            ("Next level",  "n"),
            ("Quit",        "q"),
        ]
        for desc, keys in rows:
            t.append(f"  {desc:<14}", style="rgb(200,200,220)")
            t.append(f"{keys}\n", style="bold rgb(255,255,255)")
        t.append("\nGlyphs\n", style="bold rgb(180,200,240)")
        t.append("  ◉ chaser   ▲ ghost   ▼ frightened ghost\n",
                 style="rgb(220,220,235)")
        t.append("  · pellet   ● power   ※ fruit\n",
                 style="rgb(220,220,235)")
        t.append("\nGhost AI\n", style="bold rgb(180,200,240)")
        t.append("  Red   — direct pursuit\n", style="rgb(255,120,120)")
        t.append("  Pink  — ambush, 4 tiles ahead\n",
                 style="rgb(255,180,220)")
        t.append("  Cyan  — flank vector via Red\n",
                 style="rgb(120,220,255)")
        t.append("  Orang — chase afar, retreat close\n",
                 style="rgb(255,180,90)")
        t.append("\nesc / ? to close", style="rgb(150,150,170)")
        yield Vertical(Static(t), id="help-panel")

    def action_close(self) -> None:
        # Unpause main app if it was paused via ?.
        from .app import PacManApp
        a = cast("PacManApp", self.app)
        a.pop_screen()
        if a.paused:
            a.paused = False
            if a.status_panel:
                a.status_panel.refresh_panel()


class PausedScreen(ModalScreen):
    BINDINGS = [
        Binding("space", "resume", "resume"),
        Binding("escape", "resume", "resume"),
        Binding("q", "app.quit", "quit"),
    ]

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("‖ PAUSED ‖\n\n", style="bold rgb(255,220,80)")
        t.append("space — resume\n", style="rgb(220,220,235)")
        t.append("q — quit", style="rgb(220,220,235)")
        yield Vertical(Static(t), id="paused-panel")

    def action_resume(self) -> None:
        from .app import PacManApp
        a = cast("PacManApp", self.app)
        a.pop_screen()
        a.paused = False
        if a.status_panel:
            a.status_panel.refresh_panel()


class WinScreen(ModalScreen):
    BINDINGS = [
        Binding("n", "next", "next level"),
        Binding("r", "retry", "retry"),
        Binding("escape", "close", "close"),
    ]

    def __init__(self, score: int, level: int) -> None:
        super().__init__()
        self.score = score
        self.level = level

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("★ LEVEL CLEAR ★\n\n", style="bold rgb(255,220,80)")
        t.append(f"level {self.level}    score {self.score}\n\n",
                 style="bold rgb(230,230,240)")
        t.append("n next · r retry · esc close",
                 style="rgb(180,200,240)")
        yield Vertical(Static(t), id="win-panel")

    def _pm_app(self) -> "PacManApp":
        from .app import PacManApp
        return cast("PacManApp", self.app)

    def action_next(self) -> None:
        a = self._pm_app()
        a.pop_screen()
        a.action_next_level()

    def action_retry(self) -> None:
        a = self._pm_app()
        a.pop_screen()
        a.action_restart()

    def action_close(self) -> None:
        self.app.pop_screen()


class GameOverScreen(ModalScreen):
    BINDINGS = [
        Binding("r", "retry", "retry"),
        Binding("escape", "close", "close"),
        Binding("q", "app.quit", "quit"),
    ]

    def __init__(self, score: int) -> None:
        super().__init__()
        self.score = score

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("✗ GAME OVER ✗\n\n", style="bold rgb(255,120,120)")
        t.append(f"final score   {self.score}\n\n",
                 style="bold rgb(230,230,240)")
        t.append("r retry · q quit", style="rgb(180,200,240)")
        yield Vertical(Static(t), id="gameover-panel")

    def _pm_app(self) -> "PacManApp":
        from .app import PacManApp
        return cast("PacManApp", self.app)

    def action_retry(self) -> None:
        a = self._pm_app()
        a.pop_screen()
        a.action_restart()

    def action_close(self) -> None:
        self.app.pop_screen()
