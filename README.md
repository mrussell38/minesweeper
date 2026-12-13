# Minesweeper with an exact probability solver

Two versions of the same game, sharing one solver design:

- **`minesweeper.py`** — the desktop game (Python / Tkinter). 16x16, 50 mines,
  live mine odds on every cell, Hint, Auto-Solve and a game analysis window.
  Run `python minesweeper.py`.
- **`web/`** — the browser version (HTML / CSS / JavaScript, no build step).
  Adds difficulty levels, chording, best times and touch controls, and can be
  installed as an app. See [`web/README.md`](web/README.md).
- `original/minesweeper.py` — the February 2026 version, before the solver fixes.
- `tests/` — Python engine tests: `python tests/test_engine.py`.
- [`PYTHON_FIXES.md`](PYTHON_FIXES.md) — what changed in the December 2026 solver fixes.

## The solver
Every covered cell gets the exact chance that it holds a mine, counted over every
mine layout that fits the revealed numbers and the mines left. Frontier regions
are counted exactly by mine total (dynamic programming), then combined with the
untouched cells using the remaining mine count. A cell is only called safe or a
mine when every layout agrees.

Results (500 auto-solved 16x16 / 50-mine games): 66.2% won, no "certain" move
ever hit a mine, under 5 ms per analysis. The JavaScript port gives the same
probabilities as the Python engine and plays the same 500 games move for move.

## Play the web version
Serve the `web/` folder over HTTP, for example:

    cd web && python -m http.server 8000

then open http://localhost:8000. To host it for phones, publish the `web/`
folder with GitHub Pages: the workflow in `.github/workflows/pages.yml` does it once
Pages is switched on (see `web/README.md`).
