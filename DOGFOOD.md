# DOGFOOD — pacman-tui

_Session: 2026-04-23T09:02:10, driver: pilot, duration: 4.0 min_

## Summary

Ran a rule-based exploratory session via `pilot` driver. Found 2 UX note(s). Game reached 88 unique state snapshots.

## Findings

### Blockers

_None._

### Majors

_None._

### Minors

_None._

### Nits

_None._

### UX (feel-better-ifs)
- **[U1] game-over happens but rule-based explorer can only recover via r/enter/escape probes**
  - 35 state samples were dead=True. Explorer auto-tried restart keys; if recovery was flaky, that's a real UX point for a human tester to chase.
- **[U2] coverage self-report: 640 key presses across 56 unique keys**
  - Unique keys exercised: +, ,, -, ., /, 0, 1, 2, 3, 4, 5, :, ;, =, ?, R, [, ], a, b, backspace, c, ctrl+l, d, delete, down, end, enter, escape, f1, f2, h, home, j, k, l, left, m, n, p ...

## Coverage notes

- Driver backend: `pilot`
- Keys pressed: 640 (unique: 56)
- State samples: 120 (unique: 88)
- Score samples: 120
- Phase durations (s): A=108.9, B=62.0, C=24.0
- Snapshots: `/home/brian/AI/projects/tui-dogfood/reports/snaps/pacman-tui-20260423-085855`
