# Minesweeper (Opus 4.6 Edition) — engine fixes, Dec 2026

- `minesweeper.py` — the fixed game. Same window, controls and 16x16 / 50 mines.
- `original/minesweeper.py` — your February 7 version, unchanged.
- `tests/test_engine.py` — headless engine tests (no window). `python tests/test_engine.py`
- `tests/gui_smoke.py` — plays the real window with Auto-Solve. `python tests/gui_smoke.py`

## What changed
1. Exact odds: regions are counted by mine total and combined with the untouched cells
   using the mines left, so cells away from the numbers are never clamped to 0%.
2. A cell shows ✓ / 💣 (and Hint/Auto-Solve treat it as certain) only when every layout
   that fits the numbers agrees. A 0.1% cell is now shown as "<1", not ✓.
3. "Win %" is replaced by "Next move: X% safe": 100% when a certain move exists, otherwise
   the chance the safest guess is safe. The Analysis window adds "Guess survival".
4. The engine runs on a background thread; the window never freezes.
5. Small fixes: hint highlight restores the right colour, guesses are counted from the exact
   safe set, wrong flags are detected ("⚠ flags don't fit"), flood fill no longer recursive.

## Test results (this run)
- 300 small boards: every probability identical to brute force over all mine layouts.
- 500 auto-solved 16x16 / 50-mine games, same boards for both engines:
  - fixed: 66.2% won, 0 "certain" moves onto a mine, max analysis 5 ms
  - original: 54.6% won, 7 "certain" moves onto a mine, max analysis 494 ms (on the UI thread)
- Denser boards (16x30 / 99, 16x16 / 70 and 90): always exact, max 5 ms.
