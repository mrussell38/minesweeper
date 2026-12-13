"""
Export test data from the Python engine (../../minesweeper.py) so the
JavaScript port can be checked against it.

  python3 web/tests/export_python.py [--games 500] [--positions 600]

Writes web/tests/python_reference.json:
  positions: board states with the Python engine's probabilities, safe/mine
             sets, flags_conflict, exact and next move
  games:     the 500 auto-solve boards used by tests/test_engine.py (seeds
             1000..1499, 16x16 / 50, first click in the middle) with the
             Python result for each (won, guesses, moves)
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))          # minesweeper/
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import test_engine as T                                 # noqa: E402  (stubs tkinter)

NEW = T.NEW


def flat(grid):
    return [int(v) for row in grid for v in row]


def snapshot(board, revealed, flagged, rows, cols, mines):
    eng = NEW.ProbabilityEngine(rows, cols, mines)
    a = eng.analyze(board, revealed, flagged)
    move = eng.find_next_move(board, revealed, flagged, analysis=a)
    probs = [-1.0] * (rows * cols)
    for (r, c), p in a['probs'].items():
        probs[r * cols + c] = p
    return {
        'rows': rows, 'cols': cols, 'mines': mines,
        'revealed': flat(revealed), 'flagged': flat(flagged),
        'num': [board[r][c] if revealed[r][c] else 0 for r in range(rows) for c in range(cols)],
        'probs': probs,
        'safe': sorted(r * cols + c for r, c in a['safe']),
        'minesSet': sorted(r * cols + c for r, c in a['mines']),
        'exact': a['exact'], 'flagsConflict': a['flags_conflict'],
        'nextSafe': a['next_safe'],
        'move': None if move is None else {
            'position': move['position'][0] * cols + move['position'][1],
            'type': move['type'], 'certain': move['certain']},
    }


def positions_from_play(rng, rows, cols, mines, count, out, wrong_flags=False):
    """Play random games with the engine's own moves, sampling positions."""
    while count > 0:
        r0, c0 = rng.randrange(rows), rng.randrange(cols)
        board = T.make_board(rows, cols, mines, r0, c0, rng)
        revealed = [[False] * cols for _ in range(rows)]
        flagged = [[False] * cols for _ in range(rows)]
        T.reveal(board, revealed, flagged, r0, c0)
        eng = NEW.ProbabilityEngine(rows, cols, mines)
        for step in range(rows * cols):
            if sum(map(sum, revealed)) == rows * cols - mines:
                break
            if rng.random() < 0.35:
                f2 = [row[:] for row in flagged]
                if wrong_flags and rng.random() < 0.5:
                    cov = [(r, c) for r in range(rows) for c in range(cols)
                           if not revealed[r][c] and not f2[r][c]]
                    if cov:
                        r, c = rng.choice(cov)
                        f2[r][c] = True
                out.append(snapshot(board, revealed, f2, rows, cols, mines))
                count -= 1
                if count <= 0:
                    return
            move = eng.find_next_move(board, revealed, flagged)
            if move is None:
                break
            r, c = move['position']
            if move['type'] == 'flag':
                flagged[r][c] = True
                continue
            if board[r][c] == -1:
                break
            T.reveal(board, revealed, flagged, r, c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--games', type=int, default=500)
    ap.add_argument('--positions', type=int, default=600)
    args = ap.parse_args()
    rng = random.Random(2026)
    positions = []
    per = args.positions // 6
    positions_from_play(rng, 9, 9, 10, per, positions)
    positions_from_play(rng, 16, 16, 40, per, positions)
    positions_from_play(rng, 16, 16, 50, per, positions)
    positions_from_play(rng, 16, 30, 99, per, positions)
    positions_from_play(rng, 6, 6, 8, per, positions, wrong_flags=True)
    positions_from_play(rng, 16, 16, 50, per, positions, wrong_flags=True)

    games = []
    for i in range(args.games):
        seed = 1000 + i
        rng_g = random.Random(seed)
        rows, cols, mines = 16, 16, 50
        board = T.make_board(rows, cols, mines, rows // 2, cols // 2, rng_g)
        res = T.play_game(NEW, seed)
        games.append({'seed': seed, 'mines': [r * cols + c for r in range(rows)
                                              for c in range(cols) if board[r][c] == -1],
                      'won': res['won'], 'guesses': res['guesses'],
                      'moves': len(res['times']), 'certainHits': res['certain_hits']})
        if (i + 1) % 100 == 0:
            print(f'  {i + 1} games', flush=True)

    out = {'positions': positions, 'games': games}
    path = os.path.join(HERE, 'python_reference.json')
    with open(path, 'w') as f:
        json.dump(out, f)
    wins = sum(g['won'] for g in games)
    print(f'wrote {path}: {len(positions)} positions, {len(games)} games, '
          f'Python won {wins} ({wins / len(games) * 100:.1f}%)')


if __name__ == '__main__':
    main()
