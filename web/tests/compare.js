/*
 * Checks the JavaScript engine against the Python engine and against brute
 * force, then replays the Python auto-solve batch on the same boards.
 *
 *   python3 web/tests/export_python.py      (writes python_reference.json)
 *   node web/tests/compare.js [--games 500] [--extra 1000]
 */
'use strict';
const fs = require('fs');
const path = require('path');
const { ProbabilityEngine } = require('../engine.js');

const args = process.argv.slice(2);
const opt = (name, def) => { const i = args.indexOf(name); return i >= 0 ? Number(args[i + 1]) : def; };
const ref = JSON.parse(fs.readFileSync(path.join(__dirname, 'python_reference.json'), 'utf8'));
let failures = 0;
const fail = (msg) => { failures++; if (failures <= 20) console.log('  FAIL', msg); };

// ── deterministic RNG for the JS-only tests ─────────────────────────
function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function neighbors(rows, cols, i) {
  const r = Math.floor(i / cols), c = i % cols, out = [];
  for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
    if (!dr && !dc) continue;
    const nr = r + dr, nc = c + dc;
    if (nr >= 0 && nr < rows && nc >= 0 && nc < cols) out.push(nr * cols + nc);
  }
  return out;
}

function makeBoard(rows, cols, mineList) {
  const n = rows * cols, mine = new Uint8Array(n), num = new Int8Array(n);
  for (const m of mineList) mine[m] = 1;
  for (let i = 0; i < n; i++) {
    if (mine[i]) { num[i] = -1; continue; }
    let k = 0; for (const j of neighbors(rows, cols, i)) k += mine[j]; num[i] = k;
  }
  return { mine, num };
}

function reveal(rows, cols, b, revealed, flagged, start) {
  const stack = [start];
  while (stack.length) {
    const i = stack.pop();
    if (revealed[i] || flagged[i]) continue;
    revealed[i] = 1;
    if (b.num[i] === 0) for (const j of neighbors(rows, cols, i)) stack.push(j);
  }
}

// ── 1. Same probabilities as Python ─────────────────────────────────
let maxErr = 0, nCells = 0, moveSame = 0, conflicts = 0, inexact = 0;
for (const [pi, p] of ref.positions.entries()) {
  const eng = new ProbabilityEngine(p.rows, p.cols, p.mines);
  const st = { revealed: p.revealed, flagged: p.flagged, num: p.num };
  const a = eng.analyze(st);
  if (a.flagsConflict !== p.flagsConflict) fail(`pos ${pi}: flagsConflict ${a.flagsConflict} vs ${p.flagsConflict}`);
  if (a.exact !== p.exact) fail(`pos ${pi}: exact ${a.exact} vs ${p.exact}`);
  if (p.flagsConflict) conflicts++;
  if (!p.exact) inexact++;
  const safeSet = new Set(p.safe), mineSet = new Set(p.minesSet);
  for (let i = 0; i < p.probs.length; i++) {
    const py = p.probs[i], js = a.probs[i];
    if ((py < 0) !== (js < 0)) { fail(`pos ${pi} cell ${i}: covered mismatch ${js} vs ${py}`); continue; }
    if (py < 0) continue;
    nCells++;
    const err = Math.abs(py - js);
    if (err > maxErr) maxErr = err;
    if (err > 1e-9) fail(`pos ${pi} cell ${i}: ${js} vs ${py}`);
    if (!!a.safe[i] !== safeSet.has(i)) fail(`pos ${pi} cell ${i}: safe set differs`);
    if (!!a.mines[i] !== mineSet.has(i)) fail(`pos ${pi} cell ${i}: mine set differs`);
  }
  if (Math.abs(a.nextSafe - p.nextSafe) > 1e-9) fail(`pos ${pi}: nextSafe ${a.nextSafe} vs ${p.nextSafe}`);
  const m = eng.findNextMove(st, a);
  if (!p.move && !m) moveSame++;
  else if (p.move && m && m.position === p.move.position && m.type === p.move.type && m.certain === p.move.certain) moveSame++;
  else fail(`pos ${pi}: move ${JSON.stringify(m && [m.position, m.type])} vs ${JSON.stringify(p.move)}`);
}
console.log(`[python]  ${ref.positions.length} positions (${conflicts} with wrong flags, ${inexact} estimated), ` +
  `${nCells} cell probabilities: max difference ${maxErr.toExponential(1)}; ` +
  `same next move in ${moveSame}/${ref.positions.length}`);

// ── 2. Brute force on small boards (independent of Python) ──────────
function bruteForce(rows, cols, mines, revealed, flagged, num) {
  const n = rows * cols, unknown = [], numbered = [];
  let nf = 0;
  for (let i = 0; i < n; i++) {
    if (revealed[i]) numbered.push(i); else if (flagged[i]) nf++; else unknown.push(i);
  }
  const rem = mines - nf, counts = new Float64Array(n), isMine = new Uint8Array(n);
  for (let i = 0; i < n; i++) if (flagged[i] && !revealed[i]) isMine[i] = 1;
  let valid = 0;
  const combo = [];
  (function rec(start, left) {
    if (left === 0) {
      for (const i of numbered) {
        let k = 0; for (const j of neighbors(rows, cols, i)) k += isMine[j];
        if (k !== num[i]) return;
      }
      valid++; for (const u of combo) counts[u]++;
      return;
    }
    for (let x = start; x <= unknown.length - left; x++) {
      const u = unknown[x]; isMine[u] = 1; combo.push(u);
      rec(x + 1, left - 1);
      combo.pop(); isMine[u] = 0;
    }
  })(0, rem);
  if (!valid) return null;
  const out = new Float64Array(n).fill(-1);
  for (const u of unknown) out[u] = counts[u] / valid;
  return out;
}
function comb(n, k) { let r = 1; for (let i = 1; i <= k; i++) r = r * (n - k + i) / i; return r; }

{
  const rnd = mulberry32(99);
  const configs = [[5, 5, 5], [6, 6, 6], [5, 7, 6], [6, 6, 8], [4, 8, 7]];
  let checked = 0, err = 0;
  const target = opt('--extra', 300);
  while (checked < target) {
    const [rows, cols, mines] = configs[Math.floor(rnd() * configs.length)];
    const n = rows * cols, start = Math.floor(rnd() * n);
    const pool = []; for (let i = 0; i < n; i++) if (i !== start && !neighbors(rows, cols, start).includes(i)) pool.push(i);
    for (let i = pool.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [pool[i], pool[j]] = [pool[j], pool[i]]; }
    const b = makeBoard(rows, cols, pool.slice(0, mines));
    const revealed = new Uint8Array(n), flagged = new Uint8Array(n);
    reveal(rows, cols, b, revealed, flagged, start);
    for (let s = Math.floor(rnd() * 4); s > 0; s--) {
      const cov = []; for (let i = 0; i < n; i++) if (!revealed[i] && !b.mine[i]) cov.push(i);
      if (!cov.length) break;
      reveal(rows, cols, b, revealed, flagged, cov[Math.floor(rnd() * cov.length)]);
    }
    for (let i = 0; i < n; i++) if (b.mine[i] && rnd() < 0.15) flagged[i] = 1;
    let unk = 0, nf = 0; for (let i = 0; i < n; i++) { if (flagged[i]) nf++; else if (!revealed[i]) unk++; }
    const rem = mines - nf;
    if (!unk || !rem || comb(unk, rem) > 60000) continue;
    const truth = bruteForce(rows, cols, mines, revealed, flagged, b.num);
    const a = new ProbabilityEngine(rows, cols, mines).analyze({ revealed, flagged, num: b.num });
    for (let i = 0; i < n; i++) {
      if (truth[i] < 0) continue;
      const e = Math.abs(a.probs[i] - truth[i]); if (e > err) err = e;
      if (e > 1e-9) fail(`brute ${checked} cell ${i}: ${a.probs[i]} vs ${truth[i]}`);
      if (!!a.safe[i] !== (truth[i] === 0)) fail(`brute ${checked} cell ${i}: safe set`);
      if (!!a.mines[i] !== (truth[i] === 1)) fail(`brute ${checked} cell ${i}: mine set`);
    }
    checked++;
  }
  console.log(`[brute]   ${checked} small positions match brute force over every layout; max error ${err.toExponential(1)}`);
}

// ── 3. Replay the Python auto-solve batch on the same boards ────────
function playGame(rows, cols, mines, mineList, firstClick) {
  const n = rows * cols, b = makeBoard(rows, cols, mineList);
  const revealed = new Uint8Array(n), flagged = new Uint8Array(n);
  reveal(rows, cols, b, revealed, flagged, firstClick);
  const eng = new ProbabilityEngine(rows, cols, mines);
  let guesses = 0, certainHits = 0, moves = 0, maxMs = 0, inexactN = 0;
  const times = [];
  for (let s = 0; s < n * 2; s++) {
    let open = 0; for (let i = 0; i < n; i++) open += revealed[i];
    if (open === n - mines) return { won: true, guesses, certainHits, moves, times, inexactN };
    const st = { revealed, flagged, num: b.num };
    const t0 = process.hrtime.bigint();
    const a = eng.analyze(st);
    if (!a.exact) inexactN++;
    const m = eng.findNextMove(st, a);
    times.push(Number(process.hrtime.bigint() - t0) / 1e6);
    moves++;
    if (m.type === 'flag') { flagged[m.position] = flagged[m.position] ? 0 : 1; continue; }
    if (!m.certain) guesses++;
    if (b.mine[m.position]) { if (m.certain) certainHits++; return { won: false, guesses, certainHits, moves, times, inexactN }; }
    reveal(rows, cols, b, revealed, flagged, m.position);
  }
  throw new Error('game did not finish');
}

{
  const games = ref.games.slice(0, opt('--games', ref.games.length));
  let wins = 0, pyWins = 0, same = 0, hits = 0, inexactN = 0;
  const all = [];
  for (const g of games) {
    const r = playGame(16, 16, 50, g.mines, 8 * 16 + 8);
    wins += r.won; pyWins += g.won; hits += r.certainHits; inexactN += r.inexactN;
    all.push(...r.times);
    if (r.won === g.won && r.guesses === g.guesses && r.moves === g.moves) same++;
    else fail(`game seed ${g.seed}: JS won=${r.won} guesses=${r.guesses} moves=${r.moves}, ` +
              `Python won=${g.won} guesses=${g.guesses} moves=${g.moves}`);
  }
  all.sort((x, y) => x - y);
  const mean = all.reduce((s, x) => s + x, 0) / all.length;
  console.log(`[games]   ${games.length} games 16x16/50 on the Python test boards: JS won ${wins} ` +
    `(${(wins / games.length * 100).toFixed(1)}%), Python won ${pyWins}; identical game in ${same}/${games.length}; ` +
    `'certain' moves onto a mine: ${hits}; estimated analyses: ${inexactN}`);
  console.log(`          analysis time: mean ${mean.toFixed(2)} ms, 95th pct ${all[Math.floor(all.length * 0.95)].toFixed(2)} ms, ` +
    `max ${all[all.length - 1].toFixed(1)} ms over ${all.length} analyses`);
  if (hits) fail('a certain move hit a mine');
}

// ── 4. Other difficulty levels (fresh random boards) ────────────────
{
  const rnd = mulberry32(7);
  for (const [label, rows, cols, mines, count] of [['easy 9x9/10', 9, 9, 10, 300],
    ['medium 16x16/40', 16, 16, 40, 300], ['hard 16x30/99', 16, 30, 99, 200]]) {
    let wins = 0, hits = 0, maxMs = 0;
    for (let g = 0; g < count; g++) {
      const n = rows * cols, first = Math.floor(rows / 2) * cols + Math.floor(cols / 2);
      const safe = new Set([first, ...neighbors(rows, cols, first)]);
      const pool = []; for (let i = 0; i < n; i++) if (!safe.has(i)) pool.push(i);
      for (let i = pool.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [pool[i], pool[j]] = [pool[j], pool[i]]; }
      const r = playGame(rows, cols, mines, pool.slice(0, mines), first);
      wins += r.won; hits += r.certainHits;
      for (const t of r.times) if (t > maxMs) maxMs = t;
    }
    console.log(`[${label}] ${count} games: won ${(wins / count * 100).toFixed(1)}%, ` +
      `'certain' moves onto a mine: ${hits}, max analysis ${maxMs.toFixed(1)} ms`);
    if (hits) fail(`${label}: a certain move hit a mine`);
  }
}

console.log(failures ? `${failures} FAILURES` : 'All checks passed.');
process.exit(failures ? 1 : 0);
