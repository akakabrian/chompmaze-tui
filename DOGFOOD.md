# DOGFOOD — pacman

_Session: 2026-04-23T14:45:19, driver: pty, duration: 1.5 min_

**PASS** — ran for 1.0m, captured 15 snap(s), 1 milestone(s), 0 blocker(s), 0 major(s).

## Summary

Ran a rule-based exploratory session via `pty` driver. Found no findings worth flagging. Game reached 70 unique state snapshots. Captured 1 milestone shot(s); top candidates promoted to `screenshots/candidates/`. 1 coverage note(s) — see Coverage section.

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

_None._

## Coverage

- Driver backend: `pty`
- Keys pressed: 490 (unique: 29)
- State samples: 79 (unique: 70)
- Score samples: 0
- Milestones captured: 1
- Phase durations (s): A=41.0, B=12.2, C=9.0
- Snapshots: `/home/brian/AI/projects/tui-dogfood/reports/snaps/pacman-20260423-144414`

Unique keys exercised: /, 3, 5, :, ?, H, R, ], c, down, enter, escape, f2, h, k, left, m, n, p, question_mark, r, right, shift+slash, shift+tab, space, up, v, w, z

### Coverage notes

- **[CN1] Phase B exited early due to saturation**
  - State hash unchanged for 10 consecutive samples during the stress probe; remaining keys skipped.

## Milestones

| Event | t (s) | Interest | File | Note |
|---|---|---|---|---|
| first_input | 0.5 | 0.0 | `pacman-20260423-144414/milestones/first_input.txt` | key=right |
