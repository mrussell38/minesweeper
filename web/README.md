# Minesweeper web version

Open `index.html` from a web server (not by double-clicking: browsers block the
solver's Web Worker on file:// pages). Quick local test:

    cd web && python3 -m http.server 8000      # then open http://localhost:8000

## Files
- `index.html`, `app.js` — the game page (layout, input, timer, best times, dialogs)
- `engine.js` — the exact probability solver, a line-for-line port of the fixed
  Python engine in `../minesweeper.py`; runs in the page, a worker or Node
- `worker.js` — runs the solver off the main thread so the page never freezes
- `manifest.webmanifest`, `sw.js`, `icons/` — install as an app and play offline
  (only when the folder is served on its own, see below)
- `tests/` — `export_python.py` + `compare.js` (JS vs Python and brute force),
  `page_test.js` (clicks through the page in jsdom)

## What's new compared with the Tkinter game
- Difficulty levels: Easy 9x9/10, Medium 16x16/40, Hard 16x30/99, Opus 16x16/50
  (your original), Custom (up to 30x40). Wide boards stand on end on a phone held upright.
- Chording: click or tap a number whose flags are placed to open the rest.
- Best time per level (kept in this browser). Games where the odds were shown, or Hint or Auto-Solve was used, don't count. The odds start off in each new game.
- Touch: tap to reveal, hold to flag, or press the Flag button so every tap flags (Dig switches back).
- Keys: N new game, P odds, H hint, A auto-solve, F dig/flag switch; arrows + Space / X on cells.

## Hosting it on GitHub Pages
`.github/workflows/pages.yml` publishes this folder to GitHub Pages on every push
that changes `web/`. One-time setup: Settings > Pages > Source: "GitHub Actions"
(on a free GitHub account the repository must be public for Pages). Then run the
workflow once from the Actions tab ("Deploy web version to GitHub Pages" > Run
workflow). The site appears at https://<user>.github.io/minesweeper/.

## Installing it as an app on a phone
Open the Pages address on the phone and use "Add to Home Screen" (iPhone: Share
menu; Android Chrome: Install app). It then opens full screen and works offline.
Service workers don't run inside the claude.ai artifact viewer, so the installed,
offline version only works from a normal web address like Pages.

## Test results (Dec 13 2026)
- 600 positions from real games (9x9, 16x16, 16x30, wrong flags included):
  every probability matches the Python engine (max difference 3e-14), same
  safe/mine sets, same next move in 600/600.
- 300 small boards: every probability matches brute force over all layouts.
- The Python test batch (500 games, 16x16/50, same boards): JS played the
  identical game in 500/500, won 331 (66.2%), 0 "certain" moves onto a mine.
- Other levels, auto-solve: Easy 96.7%, Medium 83.3%, Hard 45.0% won,
  0 "certain" moves onto a mine. Analysis time: mean 0.16 ms, max about 25 ms.
