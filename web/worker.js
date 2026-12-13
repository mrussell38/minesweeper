/* Runs the probability engine off the page's main thread. */
importScripts('engine.js');

let engine = null, key = '';

self.onmessage = (e) => {
  const d = e.data;
  try {
    const k = d.rows + 'x' + d.cols + 'x' + d.mines;
    if (k !== key) { engine = new self.MinesweeperEngine.ProbabilityEngine(d.rows, d.cols, d.mines); key = k; }
    const st = { revealed: d.revealed, flagged: d.flagged, num: d.num };
    const a = engine.analyze(st);
    a.move = engine.findNextMove(st, a);
    a.gen = d.gen;
    self.postMessage(a, [a.probs.buffer, a.safe.buffer, a.mines.buffer]);
  } catch (err) {
    self.postMessage({ gen: d.gen, error: String(err && err.stack || err) });
  }
};
