# chompmaze-tui

> Inspired by Pac-Man (1980, Namco). Trademarks belong to their respective owners. Unaffiliated fan project.

Eat the dots. Flee the ghosts.

![Hero](screenshots/hero.svg)
![Gameplay](screenshots/gameplay.svg)
![End screen](screenshots/endscreen.svg)

## About
The maze is dark. The dots are yellow. The ghosts have personalities — and yes, Pinky's legendary UP-direction overflow bug is intact, so she still targets four tiles above and four tiles left of you. Power pellets, fruit, scatter/chase cycle, cornering. Clean-room terminal Pac-Man. WAKA WAKA.

## Screenshots
![Hero](screenshots/hero.svg)
![Gameplay](screenshots/gameplay.svg)
![End screen](screenshots/endscreen.svg)

## Install & Run
```bash
git clone https://github.com/akakabrian/chompmaze-tui
cd chompmaze-tui
make
make run
```

## Controls
<Add controls info from code or existing README>

## Testing
```bash
make test       # QA harness
make playtest   # scripted critical-path run
make perf       # performance baseline
```

## License
MIT

## Built with
- [Textual](https://textual.textualize.io/) — the TUI framework
- [tui-game-build](https://github.com/akakabrian/tui-foundry) — shared build process
