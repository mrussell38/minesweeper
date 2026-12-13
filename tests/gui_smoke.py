"""
GUI smoke test: runs the real Tk game (needs a display; on a server use
xvfb-run). Plays Auto-Solve games, toggles the probability overlay, asks for
hints and places flags, and fails on any Tk callback error.
Run:  python3 tests/gui_smoke.py
"""
import importlib.util, os, sys, time, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('ms', os.path.join(ROOT, 'minesweeper.py'))
ms = importlib.util.module_from_spec(spec); spec.loader.exec_module(ms)

errors, dialogs = [], []
ms.messagebox.showinfo = lambda title, msg: dialogs.append((title, msg))
game = ms.Minesweeper()
game.root.report_callback_exception = lambda *exc: errors.append(exc)

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        game.root.update()
        time.sleep(0.005)

def wait_for(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        game.root.update()
        if cond():
            return True
        time.sleep(0.005)
    return False

results = []
for g in range(5):
    random.seed(100 + g)
    game.new_game()
    if g % 2 == 0:
        game.toggle_probabilities()           # overlay on during play
    game.toggle_auto_solve()
    assert wait_for(lambda: game.game_over or not game.auto_solving, 120), "auto-solve stalled"
    results.append('won' if game.game_won else 'lost')

# Manual play: click, hint, flags, overlay on/off, unflag
random.seed(7)
game.new_game()
game.on_left_click(8, 8)
assert wait_for(lambda: game._current_analysis() is not None, 10)
game.toggle_probabilities()
game.give_hint()
assert wait_for(lambda: dialogs and 'Hint' in dialogs[-1][0], 10)
hint_cell = game.hint_highlight
covered = [(r, c) for r in range(16) for c in range(16) if not game.revealed[r][c]]
for r, c in covered[:3]:
    game.on_right_click(r, c)
pump(0.3)
game.toggle_probabilities()
game.on_right_click(*covered[0])            # unflag
pump(0.3)
label = game.prob_label.cget('text')
# Responsiveness: time to process a burst of window events while analysis runs
t = time.perf_counter(); game.on_left_click(*covered[5]) if not game.game_over else None
game.root.update(); ui_ms = (time.perf_counter() - t) * 1000

print("auto-solve games:", results)
print("hint dialog:", dialogs[-1][1].splitlines()[0] if dialogs else None)
print("status bar:", label)
print(f"click handled on the UI thread in {ui_ms:.1f} ms")
if errors:
    for e in errors: print("ERROR:", e[1])
    sys.exit(1)
print("GUI smoke test passed.")
game.root.destroy()
