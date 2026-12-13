"""
Headless tests for the Minesweeper probability engine (no window needed).

Run:  python3 tests/test_engine.py            (quick: ~1-2 minutes)
      python3 tests/test_engine.py --games 300 (bigger auto-solve batch)

1. Exactness: random small boards, compared against brute force over every
   possible mine layout (probabilities to 1e-9, and the safe/mine sets).
2. Old vs new: how often the original engine called a cell 0% / 100% when it
   wasn't, and its largest probability error, on the same positions.
3. Auto-solve batch on 16x16 / 50 mines: win rate, guesses, timing, and a
   check that a "certain" move never hits a mine.
"""

import argparse
import importlib.util
import itertools
import os
import random
import statistics
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _stub_tkinter():
    """The engine doesn't need Tk; stub it so the game file imports anywhere."""
    if 'tkinter' in sys.modules:
        return
    tkm = types.ModuleType('tkinter')
    tkm.messagebox = types.ModuleType('tkinter.messagebox')
    tkm.font = types.ModuleType('tkinter.font')
    sys.modules['tkinter'] = tkm
    sys.modules['tkinter.messagebox'] = tkm.messagebox
    sys.modules['tkinter.font'] = tkm.font


def _load(name, path):
    _stub_tkinter()
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NEW = _load('ms_new', os.path.join(ROOT, 'minesweeper.py'))
OLD_PATH = os.path.join(ROOT, 'original', 'minesweeper.py')
OLD = _load('ms_old', OLD_PATH) if os.path.exists(OLD_PATH) else None


# ── Board helpers ───────────────────────────────────────────────

def neighbors(rows, cols, r, c):
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr or dc:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols:
                    yield nr, nc


def make_board(rows, cols, mines, safe_r, safe_c, rng):
    safe = {(safe_r + dr, safe_c + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
    cand = [(r, c) for r in range(rows) for c in range(cols) if (r, c) not in safe]
    if len(cand) < mines:  # tiny boards: only protect the clicked cell
        cand = [(r, c) for r in range(rows) for c in range(cols) if (r, c) != (safe_r, safe_c)]
    board = [[0] * cols for _ in range(rows)]
    for r, c in rng.sample(cand, mines):
        board[r][c] = -1
    for r in range(rows):
        for c in range(cols):
            if board[r][c] != -1:
                board[r][c] = sum(1 for nr, nc in neighbors(rows, cols, r, c) if board[nr][nc] == -1)
    return board


def reveal(board, revealed, flagged, r, c):
    rows, cols = len(board), len(board[0])
    stack = [(r, c)]
    while stack:
        r, c = stack.pop()
        if revealed[r][c] or flagged[r][c]:
            continue
        revealed[r][c] = True
        if board[r][c] == 0:
            stack.extend(neighbors(rows, cols, r, c))


def brute_force(board, revealed, flagged, total_mines):
    """Exact probabilities by trying every layout of the remaining mines."""
    rows, cols = len(board), len(board[0])
    unknown = [(r, c) for r in range(rows) for c in range(cols)
               if not revealed[r][c] and not flagged[r][c]]
    flags = {(r, c) for r in range(rows) for c in range(cols) if flagged[r][c]}
    rem = total_mines - len(flags)
    numbered = [(r, c) for r in range(rows) for c in range(cols) if revealed[r][c]]
    counts = {u: 0 for u in unknown}
    n_valid = 0
    for combo in itertools.combinations(unknown, rem):
        mines = flags | set(combo)
        ok = True
        for r, c in numbered:
            if sum(1 for n in neighbors(rows, cols, r, c) if n in mines) != board[r][c]:
                ok = False
                break
        if ok:
            n_valid += 1
            for u in combo:
                counts[u] += 1
    if n_valid == 0:
        return None
    return {u: counts[u] / n_valid for u in unknown}


# ── 1. Exactness ────────────────────────────────────────────────

def test_exact(n_positions=150, seed=1):
    rng = random.Random(seed)
    checked = 0
    max_err = 0.0
    old_false_certain = 0
    old_max_err = 0.0
    old_checked = 0
    configs = [(5, 5, 5), (6, 6, 6), (5, 7, 6), (6, 6, 8), (4, 8, 7)]
    while checked < n_positions:
        rows, cols, mines = rng.choice(configs)
        r0, c0 = rng.randrange(rows), rng.randrange(cols)
        board = make_board(rows, cols, mines, r0, c0, rng)
        revealed = [[False] * cols for _ in range(rows)]
        flagged = [[False] * cols for _ in range(rows)]
        reveal(board, revealed, flagged, r0, c0)
        # play a few random safe reveals and maybe some correct flags
        for _ in range(rng.randrange(0, 4)):
            safe_cov = [(r, c) for r in range(rows) for c in range(cols)
                        if not revealed[r][c] and board[r][c] != -1]
            if not safe_cov:
                break
            reveal(board, revealed, flagged, *rng.choice(safe_cov))
        for r in range(rows):
            for c in range(cols):
                if board[r][c] == -1 and rng.random() < 0.15:
                    flagged[r][c] = True
        unknown = sum(1 for r in range(rows) for c in range(cols)
                      if not revealed[r][c] and not flagged[r][c])
        rem = mines - sum(map(sum, flagged))
        if unknown == 0 or rem == 0:
            continue
        from math import comb
        if comb(unknown, rem) > 60000:
            continue
        truth = brute_force(board, revealed, flagged, mines)
        eng = NEW.ProbabilityEngine(rows, cols, mines)
        res = eng.analyze(board, revealed, flagged)
        assert not res['flags_conflict'], "correct flags reported as conflicting"
        assert res['exact']
        assert set(res['probs']) == set(truth), "engine must give a probability for every covered cell"
        for cell, p in truth.items():
            err = abs(res['probs'][cell] - p)
            max_err = max(max_err, err)
            assert err < 1e-9, (cell, res['probs'][cell], p)
            assert (cell in res['safe']) == (p == 0.0), ("safe set wrong", cell, p)
            assert (cell in res['mines']) == (p == 1.0), ("mine set wrong", cell, p)
        checked += 1

        if OLD is not None:
            old_probs, _ = OLD.ProbabilityEngine(rows, cols, mines).analyze(board, revealed, flagged)
            old_checked += 1
            for cell, p in truth.items():
                op = old_probs.get(cell, 0.0)
                old_max_err = max(old_max_err, abs(op - p))
                if (op <= 0.001 and p > 0) or (op >= 0.999 and p < 1):
                    old_false_certain += 1
    print(f"[exact]   {checked} small positions match brute force; max error {max_err:.1e}")
    if OLD is not None:
        print(f"[old]     on the same positions the original engine had {old_false_certain} "
              f"false 0%/100% calls; largest error {old_max_err*100:.1f} points")
    return checked


def test_clamp_regression():
    """A hand-built position: two isolated 1s whose mines can only be placed
    in a way that leaves many mines for the interior. The old engine averaged
    regions without the mine total; check the new one against brute force."""
    rows, cols, mines = 5, 5, 6
    # Mines: corner block + interior; reveal a strip on the top row.
    layout = ["....*",
              ".....",
              "..*..",
              "*..*.",
              "*...*"]
    board = [[-1 if ch == '*' else 0 for ch in row] for row in layout]
    for r in range(rows):
        for c in range(cols):
            if board[r][c] != -1:
                board[r][c] = sum(1 for nr, nc in neighbors(rows, cols, r, c) if board[nr][nc] == -1)
    revealed = [[False] * cols for _ in range(rows)]
    flagged = [[False] * cols for _ in range(rows)]
    reveal(board, revealed, flagged, 0, 0)
    truth = brute_force(board, revealed, flagged, mines)
    res = NEW.ProbabilityEngine(rows, cols, mines).analyze(board, revealed, flagged)
    for cell, p in truth.items():
        assert abs(res['probs'][cell] - p) < 1e-9
    print(f"[regress] hand-built position matches brute force "
          f"({len(truth)} covered cells)")


def test_wrong_flag():
    """A wrong flag must be reported, and the odds must fall back to the
    numbers alone (which always describe the real board)."""
    rng = random.Random(7)
    rows, cols, mines = 6, 6, 6
    board = make_board(rows, cols, mines, 0, 0, rng)
    revealed = [[False] * cols for _ in range(rows)]
    flagged = [[False] * cols for _ in range(rows)]
    reveal(board, revealed, flagged, 0, 0)
    # flag a covered safe cell next to a revealed number (a wrong flag)
    target = None
    for r in range(rows):
        for c in range(cols):
            if not revealed[r][c] and board[r][c] != -1 and any(
                    revealed[nr][nc] and board[nr][nc] > 0 for nr, nc in neighbors(rows, cols, r, c)):
                target = (r, c)
                break
        if target:
            break
    if target is None:
        print("[flags]   skipped (no suitable cell in this layout)")
        return
    flagged[target[0]][target[1]] = True
    res = NEW.ProbabilityEngine(rows, cols, mines).analyze(board, revealed, flagged)
    no_flags = [[False] * cols for _ in range(rows)]
    truth = brute_force(board, revealed, no_flags, mines)
    if res['flags_conflict']:
        for cell, p in truth.items():
            assert abs(res['probs'][cell] - p) < 1e-9
        print("[flags]   wrong flag detected; odds fall back to the numbers alone")
    else:
        # The wrong flag happened to be consistent with the numbers: odds must
        # then match brute force with that flag treated as a mine.
        t2 = brute_force(board, revealed, flagged, mines)
        for cell, p in t2.items():
            assert abs(res['probs'][cell] - p) < 1e-9
        print("[flags]   wrong flag was still consistent with the numbers; odds exact")


# ── 3. Auto-solve batch ─────────────────────────────────────────

def play_game(engine_mod, seed, rows=16, cols=16, mines=50, use_old=False):
    rng = random.Random(seed)
    r0, c0 = rows // 2, cols // 2      # same first click as the game's Auto-Solve
    board = make_board(rows, cols, mines, r0, c0, rng)
    revealed = [[False] * cols for _ in range(rows)]
    flagged = [[False] * cols for _ in range(rows)]
    reveal(board, revealed, flagged, r0, c0)
    eng = engine_mod.ProbabilityEngine(rows, cols, mines)
    times, guesses, certain_hits, inexact = [], 0, 0, 0
    total_safe = rows * cols - mines
    for _ in range(rows * cols * 2):
        if sum(map(sum, revealed)) == total_safe:
            return {'won': True, 'times': times, 'guesses': guesses,
                    'certain_hits': certain_hits, 'inexact': inexact}
        t = time.perf_counter()
        if use_old:
            move = eng.find_next_move(board, revealed, flagged)
            certain = move['confidence'] >= 1.0
        else:
            a = eng.analyze(board, revealed, flagged)
            if not a['exact']:
                inexact += 1
            move = eng.find_next_move(board, revealed, flagged, analysis=a)
            certain = move['certain']
        times.append(time.perf_counter() - t)
        r, c = move['position']
        if move['type'] == 'flag':
            flagged[r][c] = not flagged[r][c]
            continue
        if not certain:
            guesses += 1
        if board[r][c] == -1:
            if certain:
                certain_hits += 1
            return {'won': False, 'times': times, 'guesses': guesses,
                    'certain_hits': certain_hits, 'inexact': inexact}
        reveal(board, revealed, flagged, r, c)
    raise AssertionError("game did not finish")


def batch(engine_mod, n_games, use_old=False, label='new'):
    t0 = time.time()
    res = [play_game(engine_mod, 1000 + i, use_old=use_old) for i in range(n_games)]
    wins = sum(r['won'] for r in res)
    all_t = [t for r in res for t in r['times']]
    hits = sum(r['certain_hits'] for r in res)
    inexact = sum(r['inexact'] for r in res)
    print(f"[{label:5s}]   {n_games} games 16x16/50: won {wins} ({wins/n_games*100:.1f}%), "
          f"'certain' moves that hit a mine: {hits}, "
          f"avg guesses {statistics.mean(r['guesses'] for r in res):.2f}")
    print(f"          move analysis time: mean {statistics.mean(all_t)*1000:.1f} ms, "
          f"95th pct {sorted(all_t)[int(len(all_t)*0.95)]*1000:.1f} ms, "
          f"max {max(all_t)*1000:.0f} ms over {len(all_t)} analyses"
          + (f"; estimated (not exact) analyses: {inexact}" if not use_old else "")
          + f"  [{time.time()-t0:.0f}s]")
    return res, hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--games', type=int, default=100)
    ap.add_argument('--positions', type=int, default=150)
    ap.add_argument('--no-old', action='store_true', help="skip the original-engine comparison")
    args = ap.parse_args()

    test_exact(args.positions)
    test_clamp_regression()
    test_wrong_flag()
    _, hits = batch(NEW, args.games)
    assert hits == 0, "the new engine made a 'certain' move onto a mine"
    if OLD is not None and not args.no_old:
        batch(OLD, args.games, use_old=True, label='old')
    print("All engine tests passed.")


if __name__ == '__main__':
    main()
