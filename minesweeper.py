"""
Advanced Minesweeper with Real-Time Probability Analysis
16x16 grid, 50 mines, constraint satisfaction analysis
Hint, Auto-Solve, and Gameplay Analysis
Built with Tkinter - Opus 4.6 Edition (engine fixes, Dec 2026)

Engine notes (what changed in Dec 2026):
  * Exact probabilities. Every frontier region is counted by mine total, and
    the regions plus the untouched "interior" cells are combined using the
    number of mines left on the board, so each layout of the whole board
    counts equally. Interior cells are no longer clamped to 0%.
  * A cell is only called safe (or a mine) when no layout that fits the
    numbers says otherwise. Hints and Auto-Solve never treat a 0.1% cell as
    certain any more.
  * The old "Win %" multiplied odds as if cells were independent. It is
    replaced by an honest "Next move" figure: 100% when a certain move
    exists, otherwise the chance that the safest guess is safe.
  * The engine runs on a background thread, so the window never freezes.
"""

import tkinter as tk
from tkinter import messagebox, font as tkfont
import random
import time
import threading
import queue
from math import comb
from collections import deque


class ProbabilityEngine:
    """
    Exact constraint-satisfaction mine probability calculator.

    analyze() returns a dict:
        probs          {cell: probability the cell is a mine}, every covered,
                       unflagged cell (flagged cells too if flags conflict)
        safe           set of cells that are safe in every consistent layout
        mines          set of cells that are mines in every consistent layout
        exact          True unless a region was too large to count exactly
        flags_conflict True if the player's flags can't all be right; the
                       analysis then ignores flags
        next_safe      chance the best next reveal is safe (1.0 if certain)
        remaining      mines not yet flagged
        ms             time taken in milliseconds
    """

    # Above this many DP states in one region we fall back to an estimate.
    MAX_STATES = 250000

    def __init__(self, rows, cols, total_mines):
        self.rows = rows
        self.cols = cols
        self.total_mines = total_mines

    def get_neighbors(self, r, c):
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols:
                    yield nr, nc

    # ── Public API ──────────────────────────────────────────────

    def analyze(self, board, revealed, flagged):
        t0 = time.perf_counter()
        res = self._solve(board, revealed, flagged, use_flags=True)
        conflict = False
        if res is None:
            # Some flag is wrong (the numbers can't be satisfied with it).
            # The revealed numbers alone always describe the real board.
            conflict = True
            res = self._solve(board, revealed, flagged, use_flags=False)
            if res is None:  # cannot happen with a real board; stay safe
                unknown = [(r, c) for r in range(self.rows) for c in range(self.cols)
                           if not revealed[r][c]]
                p = self.total_mines / len(unknown) if unknown else 0.0
                res = {'probs': {cell: p for cell in unknown}, 'safe': set(),
                       'mines': set(), 'exact': False}
        res['flags_conflict'] = conflict
        n_flags = sum(1 for r in range(self.rows) for c in range(self.cols) if flagged[r][c])
        res['remaining'] = self.total_mines - n_flags

        cands = [cell for cell in res['probs'] if not flagged[cell[0]][cell[1]]]
        if not cands:
            res['next_safe'] = 1.0
        elif any(cell in res['safe'] for cell in cands):
            res['next_safe'] = 1.0
        else:
            res['next_safe'] = 1.0 - min(res['probs'][cell] for cell in cands)
        res['ms'] = (time.perf_counter() - t0) * 1000.0
        return res

    def find_next_move(self, board, revealed, flagged, analysis=None):
        """Best next move: flag a certain mine, else reveal a certain safe
        cell, else the safest guess (same order as the original game)."""
        if analysis is None:
            analysis = self.analyze(board, revealed, flagged)
        probs = analysis['probs']
        cands = [cell for cell in probs if not flagged[cell[0]][cell[1]]]
        if not cands:
            return None
        note = ("\n\nSome of your flags don't fit the numbers, so this ignores flags."
                if analysis.get('flags_conflict') else "")

        to_flag = sorted(cell for cell in cands if cell in analysis['mines'])
        if to_flag:
            return {
                'position': to_flag[0], 'type': 'flag', 'certain': True,
                'reason': 'Every mine layout that fits the numbers puts a mine '
                          'here (100% mine probability).' + note,
                'confidence': 1.0
            }

        safe = sorted(cell for cell in cands if cell in analysis['safe'])
        if safe:
            return {
                'position': safe[0], 'type': 'reveal', 'certain': True,
                'reason': 'Every mine layout that fits the numbers leaves this cell '
                          'safe (0% mine probability).' + note,
                'confidence': 1.0
            }

        # Best guess: lowest mine probability; on a tie prefer the cell with the
        # fewest covered neighbours (corners and edges open up more often).
        def covered_neighbors(cell):
            return sum(1 for nr, nc in self.get_neighbors(*cell) if not revealed[nr][nc])

        safest = min(cands, key=lambda cell: (round(probs[cell], 9),
                                              covered_neighbors(cell), cell))
        prob = probs[safest]
        approx = '' if analysis.get('exact', True) else ' (estimated, board too complex to count exactly)'
        return {
            'position': safest, 'type': 'reveal', 'certain': False,
            'reason': f'No certain moves. This is the safest cell: '
                      f'{prob*100:.1f}% mine probability{approx}.' + note,
            'confidence': 1.0 - prob
        }

    # ── Core solver ─────────────────────────────────────────────

    def _solve(self, board, revealed, flagged, use_flags):
        rows, cols = self.rows, self.cols
        is_flag = (lambda r, c: flagged[r][c]) if use_flags else (lambda r, c: False)

        unknown = [(r, c) for r in range(rows) for c in range(cols)
                   if not revealed[r][c] and not is_flag(r, c)]
        n_flags = sum(1 for r in range(rows) for c in range(cols) if is_flag(r, c))
        remaining = self.total_mines - n_flags
        if remaining < 0 or remaining > len(unknown):
            return None

        # Constraints from every revealed number (0s included, so a flag next
        # to a 0 is caught as a conflict). Duplicates are merged.
        seen = {}
        for r in range(rows):
            for c in range(cols):
                if not revealed[r][c]:
                    continue
                adj = []
                f = 0
                for nr, nc in self.get_neighbors(r, c):
                    if revealed[nr][nc]:
                        continue
                    if is_flag(nr, nc):
                        f += 1
                    else:
                        adj.append((nr, nc))
                need = board[r][c] - f
                if need < 0 or need > len(adj):
                    return None
                if adj:
                    key = frozenset(adj)
                    if key in seen and seen[key] != need:
                        return None
                    seen[key] = need
        constraints = [(list(k), v) for k, v in seen.items()]

        # Phase 1: cheap propagation of the obvious cases.
        known_mines, known_safe = set(), set()
        changed = True
        while changed:
            changed = False
            new_constraints = []
            for cells, need in constraints:
                rest = [x for x in cells if x not in known_mines and x not in known_safe]
                adj_need = need - sum(1 for x in cells if x in known_mines)
                if adj_need < 0 or adj_need > len(rest):
                    return None
                if not rest:
                    continue
                if adj_need == len(rest):
                    known_mines.update(rest)
                    changed = True
                    continue
                if adj_need == 0:
                    known_safe.update(rest)
                    changed = True
                    continue
                new_constraints.append((rest, adj_need))
            constraints = new_constraints

        rem2 = remaining - len(known_mines)
        open_cells = [u for u in unknown if u not in known_mines and u not in known_safe]
        if rem2 < 0 or rem2 > len(open_cells):
            return None
        frontier = set()
        for cells, _ in constraints:
            frontier.update(cells)
        interior = [u for u in open_cells if u not in frontier]
        n_int = len(interior)

        # Phase 2: count each connected frontier region exactly, by mine total.
        regions = self._find_regions(constraints)
        exact = True
        for reg in regions:
            out = self._count_region(reg['cells'], reg['constraints'])
            if out is None:
                exact = False
                reg['exact'] = False
                # Estimate: local density, and a point-mass mine total.
                est = {}
                for cell in reg['cells']:
                    dens = [need / len(cs) for cs, need in reg['constraints'] if cell in cs]
                    est[cell] = sum(dens) / len(dens)
                reg['est'] = est
                k = int(round(sum(est.values())))
                k = max(0, min(len(reg['cells']), k))
                reg['total'] = [0] * k + [1]
            else:
                reg['exact'] = True
                reg['total'], reg['mine_polys'] = out
                if not any(reg['total']):
                    return None  # numbers can't all be satisfied

        # Phase 3: combine regions with the interior using the mines left.
        def int_ways(k):  # ways to put the other mines in the interior
            m = rem2 - k
            return comb(n_int, m) if 0 <= m <= n_int else 0

        totals = [reg['total'] for reg in regions]
        all_conv = self._conv_all(totals)
        z = sum(cnt * int_ways(k) for k, cnt in enumerate(all_conv))
        if z == 0:
            return None  # e.g. not enough room for the remaining mines

        probs, safe, mines = {}, set(known_safe), set(known_mines)
        for cell in known_mines:
            probs[cell] = 1.0
        for cell in known_safe:
            probs[cell] = 0.0

        prefix = [[1]]
        for t in totals:
            prefix.append(self._conv(prefix[-1], t))
        suffix = [[1]]
        for t in reversed(totals):
            suffix.append(self._conv(suffix[-1], t))
        suffix.reverse()

        for i, reg in enumerate(regions):
            others = self._conv(prefix[i], suffix[i + 1])
            n_reg = len(reg['cells'])
            weight = [sum(cnt * int_ways(m + j) for j, cnt in enumerate(others))
                      for m in range(n_reg + 1)]
            if not reg['exact']:
                for cell, p in reg['est'].items():
                    probs[cell] = p
                continue
            local_only = not exact  # global weighting is approximate; certainty from local counts only
            for cell, poly in zip(reg['cells'], reg['mine_polys']):
                tot = reg['total']
                mine_w = sum(a * w for a, w in zip(poly, weight))
                safe_w = sum((t - a) * w for a, t, w in zip(poly, tot, weight))
                denom = mine_w + safe_w
                probs[cell] = mine_w / denom if denom else 0.0
                if local_only:
                    if not any(poly):
                        safe.add(cell)
                    elif all(a == t for a, t in zip(poly, tot)):
                        mines.add(cell)
                else:
                    if mine_w == 0:
                        safe.add(cell)
                    elif safe_w == 0:
                        mines.add(cell)

        if n_int:
            mine_w = sum(cnt * (comb(n_int - 1, rem2 - k - 1) if 0 <= rem2 - k - 1 <= n_int - 1 else 0)
                         for k, cnt in enumerate(all_conv))
            safe_w = sum(cnt * (comb(n_int - 1, rem2 - k) if 0 <= rem2 - k <= n_int - 1 else 0)
                         for k, cnt in enumerate(all_conv))
            p_int = mine_w / (mine_w + safe_w)
            for cell in interior:
                probs[cell] = p_int
            if exact:
                if mine_w == 0:
                    safe.update(interior)
                elif safe_w == 0:
                    mines.update(interior)

        return {'probs': probs, 'safe': safe, 'mines': mines, 'exact': exact}

    def _find_regions(self, constraints):
        """Split constraints into groups that share no cells."""
        parent = {}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for cells, _ in constraints:
            for cell in cells:
                parent.setdefault(cell, cell)
            root = find(cells[0])
            for cell in cells[1:]:
                rc = find(cell)
                if rc != root:
                    parent[rc] = root
        groups = {}
        for cells, need in constraints:
            groups.setdefault(find(cells[0]), []).append((cells, need))
        regions = []
        for cons in groups.values():
            cells = sorted({cell for cs, _ in cons for cell in cs})
            regions.append({'cells': self._order_cells(cells, cons), 'constraints': cons})
        return regions

    def _order_cells(self, cells, cons):
        """Order cells so constraints open and close quickly (BFS along the
        frontier, starting from an end), which keeps the DP small."""
        nbrs = {cell: set() for cell in cells}
        for cs, _ in cons:
            for a in cs:
                nbrs[a].update(cs)
        for cell in cells:
            nbrs[cell].discard(cell)
        order, seen = [], set()
        remaining = set(cells)
        while remaining:
            start = min(remaining, key=lambda x: (len(nbrs[x]), x))
            dq = deque([start])
            seen.add(start)
            while dq:
                x = dq.popleft()
                order.append(x)
                remaining.discard(x)
                for y in sorted(nbrs[x]):
                    if y not in seen:
                        seen.add(y)
                        dq.append(y)
        return order

    def _count_region(self, cells, cons):
        """
        Exact count of every valid mine layout in one region, split by how
        many mines the layout uses. Returns (total, mine_polys) where
        total[m] is the number of layouts with m mines and mine_polys[i][m]
        is how many of those have a mine on cells[i]. Returns None if the
        region is too complex.

        Dynamic programming over the cells in order; the state is the running
        sum of each constraint that is partly assigned. Polynomials in the
        mine count are packed into Python big integers (B bits per term), so
        adding and shifting them is fast.
        """
        n = len(cells)
        pos = {cell: i for i, cell in enumerate(cells)}
        cons_pos = [(sorted(pos[c] for c in cs), need) for cs, need in cons]
        first = [p[0] for p, _ in cons_pos]
        last = [p[-1] for p, _ in cons_pos]
        cons_at = [[] for _ in range(n)]
        for k, (p, _) in enumerate(cons_pos):
            for i in p:
                cons_at[i].append(k)
        active = [[] for _ in range(n + 1)]
        for k in range(len(cons_pos)):
            for b in range(first[k] + 1, last[k] + 1):
                active[b].append(k)

        steps = []
        for i in range(n):
            starting = [k for k in cons_at[i] if first[k] == i]
            combined = active[i] + starting
            where = {k: j for j, k in enumerate(combined)}
            touched = []
            for k in cons_at[i]:
                p, need = cons_pos[k]
                after = sum(1 for q in p if q > i)
                touched.append((where[k], need, after))
            proj = [where[k] for k in active[i + 1]]
            steps.append((len(starting), touched, proj))

        bits = n + 2
        layers = [{(): 1}]
        trans = []
        n_states = 0
        for i in range(n):
            n_start, touched, proj = steps[i]
            pad = [0] * n_start
            nxt, tr = {}, {}
            for s, poly in layers[i].items():
                t0 = t1 = None
                for x in (0, 1):
                    v = list(s) + pad
                    ok = True
                    for j, need, after in touched:
                        val = v[j] + x
                        if val > need or val + after < need:
                            ok = False
                            break
                        v[j] = val
                    if not ok:
                        continue
                    ns = tuple([v[j] for j in proj])
                    nxt[ns] = nxt.get(ns, 0) + (poly << bits if x else poly)
                    if x:
                        t1 = ns
                    else:
                        t0 = ns
                tr[s] = (t0, t1)
            n_states += len(nxt)
            if n_states > self.MAX_STATES:
                return None
            layers.append(nxt)
            trans.append(tr)

        mask = (1 << bits) - 1

        def unpack(x):
            return [(x >> (m * bits)) & mask for m in range(n + 1)]

        total_packed = layers[n].get((), 0)
        total = unpack(total_packed)
        if not total_packed:
            return total, [[0] * (n + 1) for _ in range(n)]

        mine_polys = [None] * n
        back = {(): 1}
        for i in range(n - 1, -1, -1):
            cur = {}
            mine_packed = 0
            layer = layers[i]
            for s, (t0, t1) in trans[i].items():
                b0 = back.get(t0, 0) if t0 is not None else 0
                b1 = back.get(t1, 0) if t1 is not None else 0
                if b0 or b1:
                    cur[s] = b0 + (b1 << bits)
                if b1:
                    mine_packed += layer[s] * b1
            mine_polys[i] = unpack(mine_packed << bits)
            back = cur
        return total, mine_polys

    @staticmethod
    def _conv(a, b):
        out = [0] * (len(a) + len(b) - 1)
        for i, x in enumerate(a):
            if x:
                for j, y in enumerate(b):
                    if y:
                        out[i + j] += x * y
        return out

    def _conv_all(self, polys):
        out = [1]
        for p in polys:
            out = self._conv(out, p)
        return out


class Minesweeper:
    NUM_COLORS = {
        1: '#0000FF', 2: '#008200', 3: '#FF0000', 4: '#00007B',
        5: '#800000', 6: '#008080', 7: '#000000', 8: '#808080',
    }

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Minesweeper — Opus 4.6 Edition")
        self.root.resizable(False, False)
        self.root.configure(bg='#2b2b2b')

        self.rows = 16
        self.cols = 16
        self.total_mines = 50

        self.board = []
        self.revealed = []
        self.flagged = []
        self.game_over = False
        self.game_won = False
        self.first_click = True
        self.start_time = None
        self.elapsed = 0
        self.timer_id = None

        self.move_history = []
        self.guess_count = 0
        self.forced_moves = 0
        self.unrated_moves = 0
        self.auto_solving = False

        self.prob_engine = ProbabilityEngine(self.rows, self.cols, self.total_mines)
        self.analysis = None          # latest finished analysis (dict) or None
        self.show_probs = False
        self.hint_highlight = None

        # Background analysis: one worker at a time, results polled with after().
        self._gen = 0                 # bumps on every board change / new game
        self._worker = None
        self._results = queue.Queue()
        self._waiting = []            # callbacks wanting the current analysis
        self._poll_id = None

        self.root.bind('<Return>', lambda e: self.new_game())
        self.root.bind('<p>', lambda e: self.toggle_probabilities())

        self._build_ui()
        self.new_game()

    def _build_ui(self):
        # --- Header ---
        header = tk.Frame(self.root, bg='#1e1e1e', padx=10, pady=8)
        header.pack(fill=tk.X)

        self.mine_label = tk.Label(
            header, text="💣 50", font=('Consolas', 15, 'bold'),
            fg='#ff4444', bg='#1e1e1e', width=7, anchor='w'
        )
        self.mine_label.pack(side=tk.LEFT)

        self.status_label = tk.Label(
            header, text="😊", font=('Segoe UI Emoji', 22),
            bg='#1e1e1e', cursor='hand2'
        )
        self.status_label.pack(side=tk.LEFT, expand=True)
        self.status_label.bind('<Button-1>', lambda e: self.new_game())

        self.timer_label = tk.Label(
            header, text="⏱ 0", font=('Consolas', 15, 'bold'),
            fg='#44aaff', bg='#1e1e1e', width=7, anchor='e'
        )
        self.timer_label.pack(side=tk.RIGHT)

        # --- Prob bar ---
        prob_bar = tk.Frame(self.root, bg='#1e1e1e', padx=10, pady=3)
        prob_bar.pack(fill=tk.X)

        self.prob_label = tk.Label(
            prob_bar, text="Next move: —", font=('Consolas', 12, 'bold'),
            fg='#aaaaaa', bg='#1e1e1e', anchor='w'
        )
        self.prob_label.pack(side=tk.LEFT)

        self.prob_toggle_label = tk.Label(
            prob_bar, text="[P] Show cell probs", font=('Consolas', 9),
            fg='#666666', bg='#1e1e1e', anchor='e', cursor='hand2'
        )
        self.prob_toggle_label.pack(side=tk.RIGHT)
        self.prob_toggle_label.bind('<Button-1>', lambda e: self.toggle_probabilities())

        # --- AI Controls ---
        ai_frame = tk.Frame(self.root, bg='#2b2b2b', padx=6, pady=5)
        ai_frame.pack(fill=tk.X)

        self.hint_button = tk.Button(
            ai_frame, text="💡 Hint", font=('Consolas', 11, 'bold'),
            command=self.give_hint, bg='#3a7bd5', fg='white',
            activebackground='#2a6bc5', relief='flat', padx=14, pady=4, cursor='hand2'
        )
        self.hint_button.pack(side=tk.LEFT, padx=4)

        self.auto_button = tk.Button(
            ai_frame, text="🤖 Auto-Solve", font=('Consolas', 11, 'bold'),
            command=self.toggle_auto_solve, bg='#27ae60', fg='white',
            activebackground='#1e9050', relief='flat', padx=14, pady=4, cursor='hand2'
        )
        self.auto_button.pack(side=tk.LEFT, padx=4)

        self.analysis_button = tk.Button(
            ai_frame, text="📊 Analysis", font=('Consolas', 11, 'bold'),
            command=self.show_analysis, bg='#e67e22', fg='white',
            activebackground='#d06a18', relief='flat', padx=14, pady=4, cursor='hand2'
        )
        self.analysis_button.pack(side=tk.LEFT, padx=4)

        # --- Game Grid (BIGGER CELLS) ---
        self.grid_frame = tk.Frame(self.root, bg='#444444', padx=3, pady=3)
        self.grid_frame.pack(padx=8, pady=(3, 6))

        self.buttons = []
        self.btn_font = tkfont.Font(family='Consolas', size=13, weight='bold')

        for r in range(self.rows):
            row_btns = []
            for c in range(self.cols):
                btn = tk.Label(
                    self.grid_frame, text='', font=self.btn_font,
                    width=3, height=1, relief='raised', borderwidth=2,
                    bg='#c0c0c0', fg='#000000', anchor='center',
                    padx=2, pady=2
                )
                btn.grid(row=r, column=c, padx=1, pady=1)
                btn.bind('<Button-1>', lambda e, rr=r, cc=c: self.on_left_click(rr, cc))
                btn.bind('<Button-3>', lambda e, rr=r, cc=c: self.on_right_click(rr, cc))
                btn.bind('<Button-2>', lambda e, rr=r, cc=c: self.on_right_click(rr, cc))
                btn.bind('<Control-Button-1>', lambda e, rr=r, cc=c: self.on_right_click(rr, cc))
                row_btns.append(btn)
            self.buttons.append(row_btns)

        # --- Footer ---
        footer = tk.Frame(self.root, bg='#1e1e1e', padx=8, pady=5)
        footer.pack(fill=tk.X)
        tk.Label(
            footer, text="Left-click: Reveal  |  Right-click: Flag  |  Enter: New Game  |  P: Probabilities",
            font=('Consolas', 9), fg='#555555', bg='#1e1e1e'
        ).pack()

    # ── Game Logic ──────────────────────────────────────────────

    def new_game(self):
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None

        self.board = [[0] * self.cols for _ in range(self.rows)]
        self.revealed = [[False] * self.cols for _ in range(self.rows)]
        self.flagged = [[False] * self.cols for _ in range(self.rows)]
        self.game_over = False
        self.game_won = False
        self.first_click = True
        self.start_time = None
        self.elapsed = 0
        self.analysis = None
        self._gen += 1                # any analysis still running is now stale
        self._waiting = []
        self.show_probs = False
        self.move_history = []
        self.guess_count = 0
        self.forced_moves = 0
        self.unrated_moves = 0
        self.auto_solving = False
        self.hint_highlight = None

        self.mine_label.config(text=f"💣 {self.total_mines}")
        self.timer_label.config(text="⏱ 0")
        self.status_label.config(text="😊")
        self.prob_label.config(text="Next move: —", fg='#aaaaaa')
        self.prob_toggle_label.config(text="[P] Show cell probs")
        self.auto_button.config(text="🤖 Auto-Solve", bg='#27ae60')

        for r in range(self.rows):
            for c in range(self.cols):
                self.buttons[r][c].config(
                    text='', bg='#c0c0c0', fg='#000000',
                    relief='raised', borderwidth=2
                )

    def _place_mines(self, safe_r, safe_c):
        safe_zone = set()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nr, nc = safe_r + dr, safe_c + dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols:
                    safe_zone.add((nr, nc))
        candidates = [
            (r, c) for r in range(self.rows) for c in range(self.cols)
            if (r, c) not in safe_zone
        ]
        mines = random.sample(candidates, self.total_mines)
        for r, c in mines:
            self.board[r][c] = -1
        for r in range(self.rows):
            for c in range(self.cols):
                if self.board[r][c] == -1:
                    continue
                self.board[r][c] = sum(
                    1 for nr, nc in self.prob_engine.get_neighbors(r, c)
                    if self.board[nr][nc] == -1
                )

    def _current_analysis(self):
        """The analysis for the board as it is right now, or None if it is
        still being worked out."""
        a = self.analysis
        return a if a is not None and a.get('gen') == self._gen else None

    def on_left_click(self, r, c):
        self._clear_hint_highlight()
        if self.game_over or self.flagged[r][c] or self.revealed[r][c]:
            return

        a = None
        if self.first_click:
            self._place_mines(r, c)
            self.first_click = False
            self.start_time = time.time()
            self._tick()
        else:
            a = self._current_analysis()

        move_info = {'position': (r, c), 'type': 'reveal', 'time': self.elapsed}
        if a is not None:
            prob = a['probs'].get((r, c), 0.0)
            move_info['mine_prob'] = prob
            if (r, c) in a['safe']:
                self.forced_moves += 1
                move_info['was_guess'] = False
            else:
                self.guess_count += 1
                move_info['was_guess'] = True
        elif not self._is_first_move():
            # Clicked before the analysis of the last move finished.
            self.unrated_moves += 1
        self.move_history.append(move_info)

        if self.board[r][c] == -1:
            self._game_lost(r, c)
            return

        self._reveal(r, c)
        self._check_win()
        self._board_changed()

    def _is_first_move(self):
        return not any(m['type'] == 'reveal' for m in self.move_history)

    def on_right_click(self, r, c):
        self._clear_hint_highlight()
        if self.game_over or self.revealed[r][c]:
            return

        self.flagged[r][c] = not self.flagged[r][c]
        btn = self.buttons[r][c]

        if self.flagged[r][c]:
            btn.config(text='🚩', bg='#e8d44d', fg='#cc0000')
            self.move_history.append({'position': (r, c), 'type': 'flag', 'time': self.elapsed})
        else:
            btn.config(text='', bg='#c0c0c0', fg='#000000')
            self.move_history.append({'position': (r, c), 'type': 'unflag', 'time': self.elapsed})

        flags = sum(1 for rr in range(self.rows) for cc in range(self.cols) if self.flagged[rr][cc])
        self.mine_label.config(text=f"💣 {self.total_mines - flags}")
        self._board_changed()

    def _reveal(self, r, c):
        # Iterative flood fill (the recursive one could hit Python's recursion
        # limit on big empty areas).
        stack = [(r, c)]
        while stack:
            r, c = stack.pop()
            if self.revealed[r][c] or self.flagged[r][c]:
                continue
            self.revealed[r][c] = True
            btn = self.buttons[r][c]
            val = self.board[r][c]
            btn.config(relief='flat', borderwidth=1, bg='#e8e8e8')
            if val > 0:
                btn.config(text=str(val), fg=self.NUM_COLORS.get(val, '#000'))
            elif val == 0:
                btn.config(text='')
                for nr, nc in self.prob_engine.get_neighbors(r, c):
                    if not self.revealed[nr][nc] and not self.flagged[nr][nc]:
                        stack.append((nr, nc))

    def _check_win(self):
        for r in range(self.rows):
            for c in range(self.cols):
                if self.board[r][c] != -1 and not self.revealed[r][c]:
                    return
        self.game_over = True
        self.game_won = True
        self._stop_timer()
        self.status_label.config(text="😎")
        self.prob_label.config(text="Cleared! 🏆", fg='#44ff44')
        for r in range(self.rows):
            for c in range(self.cols):
                if self.board[r][c] == -1 and not self.flagged[r][c]:
                    self.flagged[r][c] = True
                    self.buttons[r][c].config(text='🚩', bg='#66cc66', fg='#006600')
        self.mine_label.config(text="💣 0")

    def _game_lost(self, hit_r, hit_c):
        self.game_over = True
        self._stop_timer()
        self.status_label.config(text="💀")
        self.prob_label.config(text="Boom 💥", fg='#ff4444')
        for r in range(self.rows):
            for c in range(self.cols):
                if self.board[r][c] == -1:
                    btn = self.buttons[r][c]
                    if r == hit_r and c == hit_c:
                        btn.config(text='💥', bg='#ff3333', relief='flat')
                    elif self.flagged[r][c]:
                        btn.config(text='🚩', bg='#66cc66', relief='flat')
                    else:
                        btn.config(text='💣', bg='#ffaaaa', relief='flat')
                elif self.flagged[r][c]:
                    self.buttons[r][c].config(text='✖', bg='#ffcc00', fg='#cc0000', relief='flat')

    # ── Timer ───────────────────────────────────────────────────

    def _tick(self):
        if self.game_over or self.start_time is None:
            return
        self.elapsed = int(time.time() - self.start_time)
        self.timer_label.config(text=f"⏱ {self.elapsed}")
        self.timer_id = self.root.after(1000, self._tick)

    def _stop_timer(self):
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None

    # ── Background analysis ─────────────────────────────────────

    def _board_changed(self):
        """Call after any reveal or flag change."""
        self._gen += 1
        if self.game_over:
            return
        self._request_analysis()

    def _request_analysis(self, callback=None):
        """Make sure an analysis of the current board is (or will be)
        available; run callback(analysis) on the main thread when it is."""
        if self.game_over or self.first_click:
            return
        if callback is not None:
            self._waiting.append(callback)
        current = self._current_analysis()
        if current is not None:
            self._flush_waiting(current)
            return
        if self._worker is not None:
            return  # when it finishes, _poll starts a fresh one if needed
        self._start_worker()

    def _start_worker(self):
        gen = self._gen
        board = [row[:] for row in self.board]
        revealed = [row[:] for row in self.revealed]
        flagged = [row[:] for row in self.flagged]
        engine = self.prob_engine
        results = self._results

        def work():
            try:
                res = engine.analyze(board, revealed, flagged)
                res['move'] = engine.find_next_move(board, revealed, flagged, analysis=res)
            except Exception as exc:  # never let the worker die silently
                res = {'error': repr(exc)}
            res['gen'] = gen
            results.put(res)

        self._worker = threading.Thread(target=work, daemon=True)
        self._worker.start()
        if self.show_probs or self._waiting:
            self.prob_label.config(text="Next move: thinking…", fg='#aaaaaa')
        if self._poll_id is None:
            self._poll_id = self.root.after(15, self._poll)

    def _poll(self):
        self._poll_id = None
        try:
            res = self._results.get_nowait()
        except queue.Empty:
            self._poll_id = self.root.after(15, self._poll)
            return
        self._worker = None
        if 'error' in res:
            self.prob_label.config(text="Analysis error", fg='#ff6644')
            print("Probability engine error:", res['error'])
            self._waiting = []
            return
        if res['gen'] == self._gen and not self.game_over:
            self.analysis = res
            self._apply_analysis(res)
            self._flush_waiting(res)
        elif not self.game_over and not self.first_click:
            self._start_worker()  # board changed while we were thinking

    def _flush_waiting(self, analysis):
        waiting, self._waiting = self._waiting, []
        for cb in waiting:
            cb(analysis)

    def _apply_analysis(self, a):
        ns = a['next_safe'] * 100
        if a['next_safe'] >= 1.0:
            text, color = "Next move: 100% safe", '#44ff44'
        else:
            text = f"Next move: {ns:.1f}% safe (guess)"
            color = '#44ff44' if ns > 80 else '#ffcc00' if ns > 60 else '#ff6644'
        if a.get('flags_conflict'):
            text += "  ⚠ flags don't fit"
            color = '#ffaa44'
        elif not a.get('exact', True):
            text += "  ~est."
        self.prob_label.config(text=text, fg=color)
        if self.show_probs:
            self._render_prob_overlay()

    # ── AI Features ─────────────────────────────────────────────

    def give_hint(self):
        if self.game_over:
            return
        if self.first_click:
            messagebox.showinfo("Hint", "Click any cell to start first!")
            return
        self._clear_hint_highlight()
        self._request_analysis(callback=self._show_hint)

    def _show_hint(self, analysis):
        if self.game_over:
            return
        move = analysis.get('move')
        if move:
            r, c = move['position']
            action = "🚩 Flag" if move['type'] == 'flag' else "👆 Click"
            self.buttons[r][c].config(bg='#ff66ff' if move['type'] == 'flag' else '#00ffff')
            self.hint_highlight = (r, c)

            conf = "100%" if move['certain'] else f"{move['confidence']*100:.1f}%"
            messagebox.showinfo(
                "💡 Hint",
                f"{action} cell at row {r+1}, col {c+1}\n\n"
                f"Confidence: {conf}\n\n{move['reason']}"
            )
        else:
            messagebox.showinfo("💡 Hint", "No moves available!")

    def _clear_hint_highlight(self):
        if self.hint_highlight:
            r, c = self.hint_highlight
            self.hint_highlight = None
            if not self.revealed[r][c]:
                self._restore_cell(r, c)

    def _restore_cell(self, r, c):
        """Redraw a covered cell the way it should look right now."""
        if self.flagged[r][c]:
            self.buttons[r][c].config(text='🚩', bg='#e8d44d', fg='#cc0000')
        elif self.show_probs and self._current_analysis() is not None:
            self._render_prob_cell(r, c, self.analysis)
        else:
            self.buttons[r][c].config(text='', bg='#c0c0c0', fg='#000000')

    def toggle_auto_solve(self):
        if self.game_over:
            return
        if not self.auto_solving:
            if self.first_click:
                self.on_left_click(self.rows // 2, self.cols // 2)
            self.auto_solving = True
            self.auto_button.config(text="⏸ Stop", bg='#c0392b')
            self._auto_solve_step()
        else:
            self._stop_auto_solve()

    def _stop_auto_solve(self):
        self.auto_solving = False
        self.auto_button.config(text="🤖 Auto-Solve", bg='#27ae60')

    def _auto_solve_step(self):
        if not self.auto_solving or self.game_over or self.game_won:
            self._stop_auto_solve()
            return
        self._request_analysis(callback=self._auto_solve_act)

    def _auto_solve_act(self, analysis):
        if not self.auto_solving or self.game_over:
            self._stop_auto_solve()
            return
        move = analysis.get('move')
        if move:
            r, c = move['position']
            if move['type'] == 'flag':
                self.on_right_click(r, c)
            else:
                self.on_left_click(r, c)
            delay = 80 if move['certain'] else 350
            self.root.after(delay, self._auto_solve_step)
        else:
            self._stop_auto_solve()
            messagebox.showinfo("🤖 Auto-Solver", "No more moves available!")

    def show_analysis(self):
        if not self.move_history:
            messagebox.showinfo("📊 Analysis", "No moves yet! Play some first.")
            return

        win = tk.Toplevel(self.root)
        win.title("📊 Gameplay Analysis")
        win.configure(bg='#1e1e1e')
        win.resizable(False, False)

        total_reveals = sum(1 for m in self.move_history if m['type'] == 'reveal')
        total_flags = sum(1 for m in self.move_history if m['type'] == 'flag')
        cells_revealed = sum(1 for r in range(self.rows) for c in range(self.cols) if self.revealed[r][c])
        total_safe = self.rows * self.cols - self.total_mines
        progress = cells_revealed / total_safe * 100 if total_safe > 0 else 0

        guesses_with_prob = [m for m in self.move_history if m.get('was_guess') and 'mine_prob' in m]
        avg_risk = (sum(m['mine_prob'] for m in guesses_with_prob) / len(guesses_with_prob) * 100
                    if guesses_with_prob else 0)
        survive = 1.0
        for m in guesses_with_prob:
            survive *= (1.0 - m['mine_prob'])

        lines = [
            ("═══ GAME SUMMARY ═══", '#ffcc00'),
            ("", None),
            (f"  Status:           {'🏆 WON' if self.game_won else '💀 LOST' if self.game_over else '🔄 In Progress'}", '#ffffff'),
            (f"  Time:             {self.elapsed}s", '#ffffff'),
            (f"  Progress:         {progress:.1f}% ({cells_revealed}/{total_safe} safe cells)", '#ffffff'),
            ("", None),
            ("═══ MOVE STATS ═══", '#ffcc00'),
            ("", None),
            (f"  Total moves:      {len(self.move_history)}", '#ffffff'),
            (f"  Reveals:          {total_reveals}", '#44aaff'),
            (f"  Flags placed:     {total_flags}", '#ff4444'),
            (f"  Forced moves:     {self.forced_moves}", '#44ff44'),
            (f"  Guesses:          {self.guess_count}", '#ffaa44'),
        ]
        if self.unrated_moves:
            lines.append((f"  Unrated clicks:   {self.unrated_moves} (clicked before odds updated)", '#888888'))
        lines += [
            ("", None),
            ("═══ RISK ANALYSIS ═══", '#ffcc00'),
            ("", None),
            (f"  Avg guess risk:   {avg_risk:.1f}%", '#ffaa44' if avg_risk > 30 else '#44ff44'),
            (f"  Guess survival:   {survive*100:.1f}% (chance of surviving all your guesses)", '#ffffff'),
            (f"  Efficiency:       {self.forced_moves / max(1, total_reveals) * 100:.0f}% deterministic", '#ffffff'),
        ]

        if self.game_won:
            lines += [("", None), ("  🎉 Great job completing the board!", '#44ff44')]
            if self.guess_count == 0:
                lines.append(("  🧠 Perfect play — zero guesses!", '#ffcc00'))
            elif self.guess_count <= 3:
                lines.append(("  👍 Minimal guessing — solid play!", '#44aaff'))

        text_frame = tk.Frame(win, bg='#1e1e1e', padx=25, pady=18)
        text_frame.pack()

        for text, color in lines:
            if not text:
                tk.Label(text_frame, text='', bg='#1e1e1e', height=0).pack()
                continue
            tk.Label(
                text_frame, text=text, font=('Consolas', 12),
                fg=color or '#ffffff', bg='#1e1e1e', anchor='w', justify='left'
            ).pack(fill=tk.X)

        tk.Button(
            win, text="Close", font=('Consolas', 11, 'bold'),
            command=win.destroy, bg='#555555', fg='white',
            relief='flat', padx=20, pady=6, cursor='hand2'
        ).pack(pady=12)

    # ── Probability Display ─────────────────────────────────────

    def toggle_probabilities(self):
        self.show_probs = not self.show_probs
        if self.show_probs:
            self.prob_toggle_label.config(text="[P] Hide cell probs")
            if self._current_analysis() is not None:
                self._render_prob_overlay()
            else:
                self._request_analysis()
        else:
            self.prob_toggle_label.config(text="[P] Show cell probs")
            self._clear_prob_display()

    def _render_prob_overlay(self):
        a = self._current_analysis()
        for r in range(self.rows):
            for c in range(self.cols):
                if self.revealed[r][c] or self.flagged[r][c]:
                    continue
                if self.hint_highlight and self.hint_highlight == (r, c):
                    continue
                if a is None:
                    self.buttons[r][c].config(text='…', bg='#c0c0c0', fg='#777777')
                else:
                    self._render_prob_cell(r, c, a)

    def _render_prob_cell(self, r, c, a):
        btn = self.buttons[r][c]
        cell = (r, c)
        prob = a['probs'].get(cell)
        if cell in a['safe']:
            bg, fg, txt = '#88ff88', '#005500', '✓'
        elif cell in a['mines']:
            bg, fg, txt = '#ff4444', '#ffffff', '💣'
        elif prob is None:
            bg, fg, txt = '#c0c0c0', '#000000', ''
        else:
            pct = prob * 100
            txt = '<1' if pct < 1 else '>99' if pct > 99 else f'{int(round(pct))}'
            if prob < 0.2:
                bg, fg = '#aaffaa', '#004400'
            elif prob < 0.35:
                bg, fg = '#ddff88', '#333300'
            elif prob < 0.5:
                bg, fg = '#ffee66', '#443300'
            elif prob < 0.7:
                bg, fg = '#ffaa44', '#442200'
            else:
                bg, fg = '#ff6644', '#ffffff'
        btn.config(text=txt, bg=bg, fg=fg)

    def _clear_prob_display(self):
        for r in range(self.rows):
            for c in range(self.cols):
                if self.revealed[r][c] or self.flagged[r][c]:
                    continue
                if self.hint_highlight and self.hint_highlight == (r, c):
                    continue
                self.buttons[r][c].config(text='', bg='#c0c0c0', fg='#000000')

    def run(self):
        self.root.mainloop()


if __name__ == '__main__':
    game = Minesweeper()
    game.run()
