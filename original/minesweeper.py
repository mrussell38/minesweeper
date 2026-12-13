"""
Advanced Minesweeper with Real-Time Win Probability Calculator
16x16 grid, 50 mines, constraint satisfaction analysis
Hint, Auto-Solve, and Gameplay Analysis
Built with Tkinter - Opus 4.6 Edition
"""

import tkinter as tk
from tkinter import messagebox, font as tkfont
import random
import time
from collections import deque


class ProbabilityEngine:
    """
    Constraint-satisfaction based mine probability calculator.
    Analyzes revealed numbers, flags, and unknown cells to compute
    per-cell mine probabilities and overall win probability.
    """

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

    def analyze(self, board, revealed, flagged):
        constraints = []
        all_unknowns = set()
        frontier_unknowns = set()

        for r in range(self.rows):
            for c in range(self.cols):
                if not revealed[r][c] or board[r][c] < 1:
                    continue
                num = board[r][c]
                adj_flags = 0
                adj_unknowns = []
                for nr, nc in self.get_neighbors(r, c):
                    if flagged[nr][nc]:
                        adj_flags += 1
                    elif not revealed[nr][nc]:
                        adj_unknowns.append((nr, nc))
                remaining = num - adj_flags
                if adj_unknowns and 0 <= remaining <= len(adj_unknowns):
                    constraints.append((adj_unknowns, remaining))
                    frontier_unknowns.update(adj_unknowns)

        for r in range(self.rows):
            for c in range(self.cols):
                if not revealed[r][c] and not flagged[r][c]:
                    all_unknowns.add((r, c))

        total_flags = sum(1 for r in range(self.rows)
                         for c in range(self.cols) if flagged[r][c])
        remaining_mines = self.total_mines - total_flags
        interior_unknowns = all_unknowns - frontier_unknowns

        if not all_unknowns:
            return {}, 1.0 if remaining_mines == 0 else 0.0

        if not constraints:
            if len(all_unknowns) == 0:
                return {}, 1.0
            p = remaining_mines / len(all_unknowns)
            probs = {cell: p for cell in all_unknowns}
            return probs, self._estimate_win_prob(probs, remaining_mines, len(all_unknowns))

        # Phase 1: Constraint propagation — resolve obvious cells first
        # This handles the cases your brain solves instantly:
        # "this 1 has one unknown → must be a mine"
        # "this 2 has both mines flagged → remaining unknowns are safe"
        cell_probs = {}
        known_mines = set()
        known_safe = set()

        changed = True
        while changed:
            changed = False
            new_constraints = []
            for cells, mine_count in constraints:
                # Remove already-known cells from this constraint
                remaining_cells = [c for c in cells
                                   if c not in known_mines and c not in known_safe]
                adjusted_count = mine_count - sum(1 for c in cells if c in known_mines)

                if not remaining_cells:
                    continue  # Fully resolved

                # All remaining cells must be mines
                if adjusted_count == len(remaining_cells):
                    for c in remaining_cells:
                        if c not in known_mines:
                            known_mines.add(c)
                            cell_probs[c] = 1.0
                            changed = True
                    continue

                # No remaining mines → all cells are safe
                if adjusted_count == 0:
                    for c in remaining_cells:
                        if c not in known_safe:
                            known_safe.add(c)
                            cell_probs[c] = 0.0
                            changed = True
                    continue

                # Constraint still has unknowns
                new_constraints.append((remaining_cells, adjusted_count))

            constraints = new_constraints

        # Remove resolved cells from frontier
        frontier_unknowns -= known_mines
        frontier_unknowns -= known_safe

        # Phase 2: Enumerate remaining regions
        if constraints:
            regions = self._find_regions(constraints, frontier_unknowns)
        else:
            regions = []

        non_enumerable_frontier = set()

        for region in regions:
            unknowns = region['unknowns']
            region_constraints = region['constraints']

            if len(unknowns) <= 24:
                configs = self._enumerate_region(unknowns, region_constraints)
                if configs is not None and configs:
                    cell_mine_count = {cell: 0 for cell in unknowns}
                    total_configs = len(configs)
                    for config in configs:
                        for i, cell in enumerate(unknowns):
                            cell_mine_count[cell] += config[i]
                    for cell in unknowns:
                        cell_probs[cell] = cell_mine_count[cell] / total_configs
                    continue

            non_enumerable_frontier.update(unknowns)

        if non_enumerable_frontier:
            for cell in non_enumerable_frontier:
                if cell not in cell_probs:
                    cell_probs[cell] = self._heuristic_probability(
                        cell, constraints, remaining_mines, len(all_unknowns)
                    )

        # Phase 3: Interior cells (not touching any revealed number)
        interior_unknowns = all_unknowns - frontier_unknowns - known_mines - known_safe
        if interior_unknowns:
            known_mine_count = len(known_mines)
            expected_frontier_mines = sum(
                cell_probs.get(cell, 0) for cell in frontier_unknowns
                if cell not in known_mines and cell not in known_safe
            )
            interior_remaining = max(0, remaining_mines - known_mine_count - expected_frontier_mines)
            n_interior = len(interior_unknowns)
            interior_prob = interior_remaining / n_interior if n_interior > 0 else 0
            interior_prob = max(0, min(1, interior_prob))
            for cell in interior_unknowns:
                cell_probs[cell] = interior_prob

        win_prob = self._estimate_win_prob(cell_probs, remaining_mines, len(all_unknowns))
        return cell_probs, win_prob

    def find_next_move(self, board, revealed, flagged):
        """Find the best next move using constraint analysis."""
        # Phase 1: Deterministic moves from simple constraint analysis
        for r in range(self.rows):
            for c in range(self.cols):
                if not revealed[r][c] or board[r][c] < 1:
                    continue
                num = board[r][c]
                adj_flags = 0
                adj_unknowns = []
                for nr, nc in self.get_neighbors(r, c):
                    if flagged[nr][nc]:
                        adj_flags += 1
                    elif not revealed[nr][nc]:
                        adj_unknowns.append((nr, nc))

                remaining = num - adj_flags

                if remaining == len(adj_unknowns) and adj_unknowns:
                    for ur, uc in adj_unknowns:
                        if not flagged[ur][uc]:
                            return {
                                'position': (ur, uc), 'type': 'flag',
                                'reason': f'Cell ({r+1},{c+1}) needs {remaining} more mines '
                                          f'with {len(adj_unknowns)} unknowns — all must be mines',
                                'confidence': 1.0
                            }

                if remaining == 0 and adj_unknowns:
                    for ur, uc in adj_unknowns:
                        return {
                            'position': (ur, uc), 'type': 'reveal',
                            'reason': f'Cell ({r+1},{c+1}) has all mines flagged — neighbors are safe',
                            'confidence': 1.0
                        }

        # Phase 2: Full probability analysis for forced moves
        cell_probs, _ = self.analyze(board, revealed, flagged)

        for cell, prob in cell_probs.items():
            if prob <= 0.001:
                return {
                    'position': cell, 'type': 'reveal',
                    'reason': 'Constraint analysis confirms this cell is safe (0% mine probability)',
                    'confidence': 1.0
                }
            elif prob >= 0.999:
                return {
                    'position': cell, 'type': 'flag',
                    'reason': 'Constraint analysis confirms this is a mine (100% mine probability)',
                    'confidence': 1.0
                }

        # Phase 3: Best guess
        if cell_probs:
            safest = min(cell_probs, key=cell_probs.get)
            prob = cell_probs[safest]
            return {
                'position': safest, 'type': 'reveal',
                'reason': f'No certain moves — safest cell has {prob*100:.1f}% mine probability',
                'confidence': 1.0 - prob
            }

        return None

    def _find_regions(self, constraints, frontier_unknowns):
        n = len(constraints)
        adj = [[] for _ in range(n)]
        constraint_cells = [set(c[0]) for c in constraints]
        for i in range(n):
            for j in range(i + 1, n):
                if constraint_cells[i] & constraint_cells[j]:
                    adj[i].append(j)
                    adj[j].append(i)
        visited = [False] * n
        regions = []
        for start in range(n):
            if visited[start]:
                continue
            component_constraints = []
            component_unknowns = set()
            queue = deque([start])
            visited[start] = True
            while queue:
                idx = queue.popleft()
                component_constraints.append(constraints[idx])
                component_unknowns.update(constraints[idx][0])
                for neighbor in adj[idx]:
                    if not visited[neighbor]:
                        visited[neighbor] = True
                        queue.append(neighbor)
            regions.append({'constraints': component_constraints, 'unknowns': list(component_unknowns)})
        return regions

    def _enumerate_region(self, unknowns, constraints):
        n = len(unknowns)
        if n > 24:
            return None
        unknown_idx = {cell: i for i, cell in enumerate(unknowns)}
        constraint_list = []
        for cells, mine_count in constraints:
            indices = [unknown_idx[c] for c in cells if c in unknown_idx]
            constraint_list.append((indices, mine_count))
        valid = []
        config = [0] * n

        def backtrack(pos):
            if pos == n:
                for indices, target in constraint_list:
                    if sum(config[i] for i in indices) != target:
                        return
                valid.append(tuple(config))
                return
            for val in (0, 1):
                config[pos] = val
                feasible = True
                for indices, target in constraint_list:
                    assigned = [i for i in indices if i <= pos]
                    unassigned = [i for i in indices if i > pos]
                    current_sum = sum(config[i] for i in assigned)
                    if current_sum > target:
                        feasible = False
                        break
                    if current_sum + len(unassigned) < target:
                        feasible = False
                        break
                if feasible:
                    backtrack(pos + 1)
            config[pos] = 0

        backtrack(0)
        return valid if valid else None

    def _heuristic_probability(self, cell, constraints, remaining_mines, total_unknowns):
        relevant = [c for c in constraints if cell in c[0]]
        if not relevant:
            return remaining_mines / total_unknowns if total_unknowns > 0 else 0
        probs = [mc / len(cells) for cells, mc in relevant if cells]
        return sum(probs) / len(probs) if probs else remaining_mines / total_unknowns

    def _estimate_win_prob(self, cell_probs, remaining_mines, total_unknowns):
        if remaining_mines <= 0:
            return 1.0
        if remaining_mines >= total_unknowns:
            return 0.0
        safe_cells = total_unknowns - remaining_mines
        if safe_cells <= 0:
            return 0.0
        sorted_probs = sorted(cell_probs.values())
        win_p = 1.0
        for i in range(min(safe_cells, len(sorted_probs))):
            win_p *= (1.0 - sorted_probs[i])
            if win_p < 1e-15:
                return 0.0
        return max(0.0, min(1.0, win_p))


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
        self.auto_solving = False

        self.prob_engine = ProbabilityEngine(self.rows, self.cols, self.total_mines)
        self.cell_probs = {}
        self.win_prob = 0.0
        self.show_probs = False
        self.hint_highlight = None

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
            prob_bar, text="Win: —", font=('Consolas', 12, 'bold'),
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
        self.cell_probs = {}
        self.win_prob = 0.0
        self.show_probs = False
        self.move_history = []
        self.guess_count = 0
        self.forced_moves = 0
        self.auto_solving = False
        self.hint_highlight = None

        self.mine_label.config(text=f"💣 {self.total_mines}")
        self.timer_label.config(text="⏱ 0")
        self.status_label.config(text="😊")
        self.prob_label.config(text="Win: —", fg='#aaaaaa')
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

    def on_left_click(self, r, c):
        self._clear_hint_highlight()
        if self.game_over or self.flagged[r][c] or self.revealed[r][c]:
            return

        if self.first_click:
            self._place_mines(r, c)
            self.first_click = False
            self.start_time = time.time()
            self._tick()

        move_info = {'position': (r, c), 'type': 'reveal', 'time': self.elapsed}
        if self.cell_probs:
            prob = self.cell_probs.get((r, c), 0)
            move_info['mine_prob'] = prob
            if 0.01 < prob < 0.99:
                self.guess_count += 1
                move_info['was_guess'] = True
            else:
                self.forced_moves += 1
                move_info['was_guess'] = False
        self.move_history.append(move_info)

        if self.board[r][c] == -1:
            self._game_lost(r, c)
            return

        self._reveal(r, c)
        self._check_win()
        self._update_probabilities()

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
        self._update_probabilities()

    def _reveal(self, r, c):
        if self.revealed[r][c] or self.flagged[r][c]:
            return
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
                    self._reveal(nr, nc)

    def _check_win(self):
        for r in range(self.rows):
            for c in range(self.cols):
                if self.board[r][c] != -1 and not self.revealed[r][c]:
                    return
        self.game_over = True
        self.game_won = True
        self._stop_timer()
        self.status_label.config(text="😎")
        self.prob_label.config(text="Win: 100%", fg='#44ff44')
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
        self.prob_label.config(text="Win: 0%", fg='#ff4444')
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

    # ── AI Features ─────────────────────────────────────────────

    def give_hint(self):
        if self.game_over:
            return
        if self.first_click:
            messagebox.showinfo("Hint", "Click any cell to start first!")
            return

        self._clear_hint_highlight()
        move = self.prob_engine.find_next_move(self.board, self.revealed, self.flagged)
        if move:
            r, c = move['position']
            action = "🚩 Flag" if move['type'] == 'flag' else "👆 Click"
            btn = self.buttons[r][c]
            original_bg = btn.cget('bg')
            btn.config(bg='#ff66ff' if move['type'] == 'flag' else '#00ffff')
            self.hint_highlight = (r, c, original_bg)

            conf = f"{move['confidence']*100:.0f}%" if move['confidence'] < 1.0 else "100%"
            messagebox.showinfo(
                "💡 Hint",
                f"{action} cell at row {r+1}, col {c+1}\n\n"
                f"Confidence: {conf}\n\n{move['reason']}"
            )
        else:
            messagebox.showinfo("💡 Hint", "No moves available!")

    def _clear_hint_highlight(self):
        if self.hint_highlight:
            r, c, orig_bg = self.hint_highlight
            if not self.revealed[r][c]:
                if self.flagged[r][c]:
                    self.buttons[r][c].config(bg='#e8d44d')
                else:
                    self.buttons[r][c].config(bg=orig_bg)
            self.hint_highlight = None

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
            self.auto_solving = False
            self.auto_button.config(text="🤖 Auto-Solve", bg='#27ae60')

    def _auto_solve_step(self):
        if not self.auto_solving or self.game_over or self.game_won:
            self.auto_solving = False
            self.auto_button.config(text="🤖 Auto-Solve", bg='#27ae60')
            return

        move = self.prob_engine.find_next_move(self.board, self.revealed, self.flagged)
        if move:
            r, c = move['position']
            if move['type'] == 'flag':
                self.on_right_click(r, c)
            else:
                self.on_left_click(r, c)
            delay = 80 if move['confidence'] >= 0.99 else 350
            self.root.after(delay, self._auto_solve_step)
        else:
            self.auto_solving = False
            self.auto_button.config(text="🤖 Auto-Solve", bg='#27ae60')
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
            ("", None),
            ("═══ RISK ANALYSIS ═══", '#ffcc00'),
            ("", None),
            (f"  Avg guess risk:   {avg_risk:.1f}%", '#ffaa44' if avg_risk > 30 else '#44ff44'),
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
            self._update_probabilities()
        else:
            self.prob_toggle_label.config(text="[P] Show cell probs")
            self._clear_prob_display()

    def _update_probabilities(self):
        if self.game_over or self.first_click:
            return
        self.cell_probs, self.win_prob = self.prob_engine.analyze(
            self.board, self.revealed, self.flagged
        )
        wp = self.win_prob * 100
        color = '#44ff44' if wp > 50 else '#ffcc00' if wp > 20 else '#ff6644'
        self.prob_label.config(text=f"Win: {wp:.1f}%", fg=color)
        if self.show_probs:
            self._render_prob_overlay()

    def _render_prob_overlay(self):
        for r in range(self.rows):
            for c in range(self.cols):
                if self.revealed[r][c] or self.flagged[r][c]:
                    continue
                btn = self.buttons[r][c]
                prob = self.cell_probs.get((r, c), 0)
                if prob <= 0.01:
                    bg, fg, txt = '#88ff88', '#005500', '✓'
                elif prob >= 0.99:
                    bg, fg, txt = '#ff4444', '#ffffff', '💣'
                else:
                    txt = f'{int(prob * 100)}'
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
                self.buttons[r][c].config(text='', bg='#c0c0c0', fg='#000000')

    def run(self):
        self.root.mainloop()


if __name__ == '__main__':
    game = Minesweeper()
    game.run()
