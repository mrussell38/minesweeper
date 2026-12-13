/*
 * Minesweeper probability engine (JavaScript port of the fixed Python engine,
 * minesweeper.py, Dec 2026).
 *
 * Exact constraint counting:
 *   1. propagation of the obvious cases,
 *   2. each connected frontier region counted exactly by mine total
 *      (dynamic programming over cells; state = partial sums of the
 *      constraints that are open at that point),
 *   3. regions combined with the untouched "interior" cells using the number
 *      of mines left, so every layout of the whole board counts equally.
 *
 * Counts are doubles. A cell is called safe / a mine only from exact zero
 * tests: every "can this happen" question is answered from sums of positive
 * terms (never from a subtraction) and from boolean support arrays, so a
 * rounding error can never turn a 0.1% cell into a "certain" one.
 *
 * Works in a browser page, a Web Worker and Node.
 *
 * Board state passed to analyze(): flat arrays indexed r * cols + c
 *   revealed  Uint8Array / Array   1 if revealed
 *   flagged   Uint8Array / Array   1 if flagged
 *   num       Int8Array / Array    the number on revealed cells (others ignored)
 *
 * analyze() returns:
 *   probs   Float64Array, mine probability per cell, -1 where not covered
 *   safe    Uint8Array, 1 = safe in every consistent layout
 *   mines   Uint8Array, 1 = mine in every consistent layout
 *   exact, flagsConflict, nextSafe, remaining, ms
 */
(function (root) {
  'use strict';

  const MAX_STATES = 250000;      // same limit as the Python engine
  const MAX_FLOATS = 16000000;    // memory guard for the browser (~128 MB)

  function now() {
    return (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
  }

  // ── small polynomial helpers (index = number of mines) ─────────────

  function conv(a, b) {
    const out = new Float64Array(a.length + b.length - 1);
    for (let i = 0; i < a.length; i++) {
      const x = a[i];
      if (x === 0) continue;
      for (let j = 0; j < b.length; j++) {
        const y = b[j];
        if (y !== 0) out[i + j] += x * y;
      }
    }
    return out;
  }

  function convBool(a, b) {   // support of a product
    const out = new Uint8Array(a.length + b.length - 1);
    for (let i = 0; i < a.length; i++) {
      if (!a[i]) continue;
      for (let j = 0; j < b.length; j++) if (b[j]) out[i + j] = 1;
    }
    return out;
  }

  function support(p) {
    const s = new Uint8Array(p.length);
    for (let i = 0; i < p.length; i++) s[i] = p[i] > 0 ? 1 : 0;
    return s;
  }

  function any(p) {
    for (let i = 0; i < p.length; i++) if (p[i] > 0) return true;
    return false;
  }

  // ln(n!) table, grown on demand
  const LF = [0];
  function lnFact(n) {
    while (LF.length <= n) LF.push(LF[LF.length - 1] + Math.log(LF.length));
    return LF[n];
  }
  function lnComb(n, k) {
    if (k < 0 || k > n) return -Infinity;
    return lnFact(n) - lnFact(k) - lnFact(n - k);
  }

  class ProbabilityEngine {
    constructor(rows, cols, totalMines) {
      this.rows = rows;
      this.cols = cols;
      this.totalMines = totalMines;
      const n = rows * cols;
      this.nbrs = new Array(n);
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const list = [];
          for (let dr = -1; dr <= 1; dr++) {
            for (let dc = -1; dc <= 1; dc++) {
              if (!dr && !dc) continue;
              const nr = r + dr, nc = c + dc;
              if (nr >= 0 && nr < rows && nc >= 0 && nc < cols) list.push(nr * cols + nc);
            }
          }
          this.nbrs[r * cols + c] = list;
        }
      }
    }

    // ── Public API ────────────────────────────────────────────────

    analyze(state) {
      const t0 = now();
      const n = this.rows * this.cols;
      let res = this._solve(state, true);
      let conflict = false;
      if (res === null) {
        // A flag is wrong. The revealed numbers alone always fit the real board.
        conflict = true;
        res = this._solve(state, false);
        if (res === null) {           // cannot happen with a real board
          const probs = new Float64Array(n).fill(-1);
          let unknown = 0;
          for (let i = 0; i < n; i++) if (!state.revealed[i]) unknown++;
          const p = unknown ? this.totalMines / unknown : 0;
          for (let i = 0; i < n; i++) if (!state.revealed[i]) probs[i] = p;
          res = { probs, safe: new Uint8Array(n), mines: new Uint8Array(n), exact: false };
        }
      }
      res.flagsConflict = conflict;
      let nFlags = 0;
      for (let i = 0; i < n; i++) if (state.flagged[i]) nFlags++;
      res.remaining = this.totalMines - nFlags;

      let haveCand = false, anySafe = false, minP = Infinity;
      for (let i = 0; i < n; i++) {
        if (res.probs[i] < 0 || state.flagged[i]) continue;
        haveCand = true;
        if (res.safe[i]) anySafe = true;
        if (res.probs[i] < minP) minP = res.probs[i];
      }
      res.nextSafe = (!haveCand || anySafe) ? 1.0 : 1.0 - minP;
      res.ms = now() - t0;
      return res;
    }

    /* Best next move: flag a certain mine, else reveal a certain safe cell,
       else the safest guess (ties: fewest covered neighbours, then position). */
    findNextMove(state, analysis) {
      const a = analysis || this.analyze(state);
      const n = this.rows * this.cols;
      const cands = [];
      for (let i = 0; i < n; i++) if (a.probs[i] >= 0 && !state.flagged[i]) cands.push(i);
      if (!cands.length) return null;
      const note = a.flagsConflict
        ? " Some of your flags don't fit the numbers, so this ignores flags." : '';

      for (const i of cands) {
        if (a.mines[i]) {
          return { position: i, type: 'flag', certain: true, confidence: 1.0,
            reason: 'Every mine layout that fits the numbers puts a mine here (100% mine).' + note };
        }
      }
      for (const i of cands) {
        if (a.safe[i]) {
          return { position: i, type: 'reveal', certain: true, confidence: 1.0,
            reason: 'Every mine layout that fits the numbers leaves this cell safe (0% mine).' + note };
        }
      }
      let best = -1, bestKey = null;
      for (const i of cands) {
        let covered = 0;
        for (const j of this.nbrs[i]) if (!state.revealed[j]) covered++;
        const key = [Math.round(a.probs[i] * 1e9), covered, i];
        if (best < 0 || key[0] < bestKey[0] || (key[0] === bestKey[0] &&
            (key[1] < bestKey[1] || (key[1] === bestKey[1] && key[2] < bestKey[2])))) {
          best = i; bestKey = key;
        }
      }
      const p = a.probs[best];
      const approx = a.exact ? '' : ' (estimated: the board is too complex to count exactly)';
      return { position: best, type: 'reveal', certain: false, confidence: 1.0 - p,
        reason: 'No certain moves. This is the safest cell: ' + (p * 100).toFixed(1) +
                '% mine' + approx + '.' + note };
    }

    // ── Core solver ───────────────────────────────────────────────

    _solve(state, useFlags) {
      const n = this.rows * this.cols;
      const nbrs = this.nbrs;
      const revealed = state.revealed, num = state.num;
      const isFlag = useFlags ? (i) => !!state.flagged[i] : () => false;

      const unknown = [];
      let nFlags = 0;
      for (let i = 0; i < n; i++) {
        if (revealed[i]) continue;
        if (isFlag(i)) nFlags++; else unknown.push(i);
      }
      const remaining = this.totalMines - nFlags;
      if (remaining < 0 || remaining > unknown.length) return null;

      // Constraints from every revealed number (0s included), merged.
      const seen = new Map();   // key "a,b,c" -> need
      let constraints = [];
      for (let i = 0; i < n; i++) {
        if (!revealed[i]) continue;
        const adj = [];
        let f = 0;
        for (const j of nbrs[i]) {
          if (revealed[j]) continue;
          if (isFlag(j)) f++; else adj.push(j);
        }
        const need = num[i] - f;
        if (need < 0 || need > adj.length) return null;
        if (adj.length) {
          adj.sort((x, y) => x - y);
          const key = adj.join(',');
          if (seen.has(key)) {
            if (seen.get(key) !== need) return null;
          } else {
            seen.set(key, need);
            constraints.push([adj, need]);
          }
        }
      }

      // Phase 1: propagation of the obvious cases.
      const state1 = new Int8Array(n);   // 0 open, 1 known mine, 2 known safe
      let changed = true;
      while (changed) {
        changed = false;
        const next = [];
        for (const [cells, need] of constraints) {
          const rest = [];
          let m = 0;
          for (const x of cells) {
            if (state1[x] === 1) m++;
            else if (state1[x] === 0) rest.push(x);
          }
          const adjNeed = need - m;
          if (adjNeed < 0 || adjNeed > rest.length) return null;
          if (!rest.length) continue;
          if (adjNeed === rest.length) { for (const x of rest) state1[x] = 1; changed = true; continue; }
          if (adjNeed === 0) { for (const x of rest) state1[x] = 2; changed = true; continue; }
          next.push([rest, adjNeed]);
        }
        constraints = next;
      }

      let knownMines = 0;
      for (let i = 0; i < n; i++) if (state1[i] === 1) knownMines++;
      const rem2 = remaining - knownMines;
      const inFrontier = new Uint8Array(n);
      for (const [cells] of constraints) for (const x of cells) inFrontier[x] = 1;
      let nOpen = 0;
      const interior = [];
      for (const u of unknown) {
        if (state1[u] !== 0) continue;
        nOpen++;
        if (!inFrontier[u]) interior.push(u);
      }
      if (rem2 < 0 || rem2 > nOpen) return null;
      const nInt = interior.length;

      // Phase 2: count each region exactly by mine total.
      const regions = this._findRegions(constraints, n);
      let exact = true;
      for (const reg of regions) {
        const out = this._countRegion(reg.cells, reg.constraints);
        if (out === null) {
          exact = false;
          reg.exact = false;
          const est = new Map();
          let sum = 0;
          for (const cell of reg.cells) {
            let s = 0, k = 0;
            for (const [cs, need] of reg.constraints) {
              if (cs.indexOf(cell) >= 0) { s += need / cs.length; k++; }
            }
            est.set(cell, s / k);
            sum += s / k;
          }
          reg.est = est;
          let k = Math.round(sum);
          k = Math.max(0, Math.min(reg.cells.length, k));
          reg.total = new Float64Array(k + 1); reg.total[k] = 1;
          reg.sup = support(reg.total);
        } else {
          reg.exact = true;
          reg.total = out.total;
          reg.minePolys = out.minePolys;
          reg.safePolys = out.safePolys;
          reg.sup = support(reg.total);
          if (!any(reg.sup)) return null;
          // Scale so the largest count is 1 (keeps products in range; a
          // per-region factor cancels out of every probability).
          let mx = 0;
          for (const v of reg.total) if (v > mx) mx = v;
          const s = 1 / mx;
          reg.total = reg.total.map((v) => v * s);
          reg.minePolys = reg.minePolys.map((p) => p.map((v) => v * s));
          reg.safePolys = reg.safePolys.map((p) => p.map((v) => v * s));
        }
      }

      // Phase 3: combine regions with the interior.
      // intW[k] = C(nInt, rem2 - k), on a common log scale; intOk[k] exact.
      let maxK = 0;
      for (const reg of regions) maxK += reg.total.length - 1;
      const L = lnComb(nInt, Math.min(nInt, Math.max(0, rem2)));
      const intOk = (k) => { const m = rem2 - k; return m >= 0 && m <= nInt; };
      const intW = new Float64Array(maxK + 2);
      for (let k = 0; k < intW.length; k++) intW[k] = intOk(k) ? Math.exp(lnComb(nInt, rem2 - k) - L) : 0;
      const iw = (k) => (k < intW.length ? intW[k] : 0);

      const totals = regions.map((r) => r.total);
      const sups = regions.map((r) => r.sup);
      let allConv = new Float64Array([1]);
      let allSup = new Uint8Array([1]);
      for (let i = 0; i < regions.length; i++) {
        allConv = conv(allConv, totals[i]);
        allSup = convBool(allSup, sups[i]);
      }
      let feasible = false;
      for (let k = 0; k < allSup.length; k++) if (allSup[k] && intOk(k)) { feasible = true; break; }
      if (!feasible) return null;

      const probs = new Float64Array(n).fill(-1);
      const safe = new Uint8Array(n), mines = new Uint8Array(n);
      for (let i = 0; i < n; i++) {
        if (state1[i] === 1) { probs[i] = 1.0; mines[i] = 1; }
        else if (state1[i] === 2) { probs[i] = 0.0; safe[i] = 1; }
      }

      const R = regions.length;
      const pre = [new Float64Array([1])], preS = [new Uint8Array([1])];
      for (let i = 0; i < R; i++) { pre.push(conv(pre[i], totals[i])); preS.push(convBool(preS[i], sups[i])); }
      const suf = new Array(R + 1), sufS = new Array(R + 1);
      suf[R] = new Float64Array([1]); sufS[R] = new Uint8Array([1]);
      for (let i = R - 1; i >= 0; i--) { suf[i] = conv(suf[i + 1], totals[i]); sufS[i] = convBool(sufS[i + 1], sups[i]); }

      const localOnly = !exact;
      for (let i = 0; i < R; i++) {
        const reg = regions[i];
        if (!reg.exact) {
          for (const [cell, p] of reg.est) probs[cell] = p;
          continue;
        }
        const others = conv(pre[i], suf[i + 1]);
        const othersS = convBool(preS[i], sufS[i + 1]);
        const nReg = reg.cells.length;
        const weight = new Float64Array(nReg + 1);
        const wOk = new Uint8Array(nReg + 1);
        for (let m = 0; m <= nReg; m++) {
          let w = 0, ok = 0;
          for (let j = 0; j < others.length; j++) {
            if (others[j] !== 0) w += others[j] * iw(m + j);
            if (othersS[j] && intOk(m + j)) ok = 1;
          }
          weight[m] = w; wOk[m] = ok;
        }
        for (let ci = 0; ci < nReg; ci++) {
          const cell = reg.cells[ci];
          const mp = reg.minePolys[ci], sp = reg.safePolys[ci];
          let mineW = 0, safeW = 0, mineOk = false, safeOk = false, mineAny = false, safeAny = false;
          for (let m = 0; m <= nReg; m++) {
            if (mp[m] > 0) { mineW += mp[m] * weight[m]; mineAny = true; if (wOk[m]) mineOk = true; }
            if (sp[m] > 0) { safeW += sp[m] * weight[m]; safeAny = true; if (wOk[m]) safeOk = true; }
          }
          const denom = mineW + safeW;
          probs[cell] = denom > 0 ? mineW / denom : (mineOk && !safeOk ? 1 : 0);
          if (localOnly) {
            if (!mineAny) safe[cell] = 1;
            else if (!safeAny) mines[cell] = 1;
          } else {
            if (!mineOk) { safe[cell] = 1; probs[cell] = 0; }
            else if (!safeOk) { mines[cell] = 1; probs[cell] = 1; }
          }
        }
      }

      if (nInt) {
        let mineW = 0, safeW = 0, mineOk = false, safeOk = false;
        // C(nInt-1, rem2-k-1) and C(nInt-1, rem2-k), same log scale L.
        for (let k = 0; k < allConv.length; k++) {
          const a = rem2 - k - 1, b = rem2 - k;
          if (a >= 0 && a <= nInt - 1) {
            if (allConv[k] !== 0) mineW += allConv[k] * Math.exp(lnComb(nInt - 1, a) - L);
            if (allSup[k]) mineOk = true;
          }
          if (b >= 0 && b <= nInt - 1) {
            if (allConv[k] !== 0) safeW += allConv[k] * Math.exp(lnComb(nInt - 1, b) - L);
            if (allSup[k]) safeOk = true;
          }
        }
        let pInt = (mineW + safeW) > 0 ? mineW / (mineW + safeW) : (mineOk && !safeOk ? 1 : 0);
        if (exact && !mineOk) pInt = 0;
        else if (exact && !safeOk) pInt = 1;
        for (const cell of interior) {
          probs[cell] = pInt;
          if (exact) {
            if (!mineOk) safe[cell] = 1;
            else if (!safeOk) mines[cell] = 1;
          }
        }
      }

      return { probs, safe, mines, exact };
    }

    _findRegions(constraints, n) {
      const parent = new Int32Array(n).fill(-1);
      const find = (x) => {
        while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; }
        return x;
      };
      for (const [cells] of constraints) {
        for (const c of cells) if (parent[c] < 0) parent[c] = c;
        const root = find(cells[0]);
        for (let k = 1; k < cells.length; k++) {
          const rc = find(cells[k]);
          if (rc !== root) parent[rc] = root;
        }
      }
      const groups = new Map();
      for (const con of constraints) {
        const r = find(con[0][0]);
        if (!groups.has(r)) groups.set(r, []);
        groups.get(r).push(con);
      }
      const regions = [];
      for (const cons of groups.values()) {
        const set = new Set();
        for (const [cs] of cons) for (const c of cs) set.add(c);
        const cells = Array.from(set).sort((a, b) => a - b);
        regions.push({ cells: this._orderCells(cells, cons), constraints: cons });
      }
      return regions;
    }

    /* BFS along the frontier from an end, so constraints open and close
       quickly and the DP stays small. */
    _orderCells(cells, cons) {
      const nb = new Map();
      for (const c of cells) nb.set(c, new Set());
      for (const [cs] of cons) for (const a of cs) for (const b of cs) if (a !== b) nb.get(a).add(b);
      const sortedNb = new Map();
      for (const c of cells) sortedNb.set(c, Array.from(nb.get(c)).sort((a, b) => a - b));
      const order = [], seen = new Set(), remaining = new Set(cells);
      while (remaining.size) {
        let start = -1;
        for (const x of remaining) {   // min by (degree, index)
          if (start < 0 || nb.get(x).size < nb.get(start).size ||
              (nb.get(x).size === nb.get(start).size && x < start)) start = x;
        }
        const dq = [start];
        let head = 0;
        seen.add(start);
        while (head < dq.length) {
          const x = dq[head++];
          order.push(x);
          remaining.delete(x);
          for (const y of sortedNb.get(x)) {
            if (!seen.has(y)) { seen.add(y); dq.push(y); }
          }
        }
      }
      return order;
    }

    /* Exact count of every valid layout in one region, by mine total.
       Returns { total, minePolys, safePolys } where total[m] = layouts with
       m mines, minePolys[i][m] = those with a mine on cells[i], and
       safePolys[i][m] = those with cells[i] safe. null if too complex. */
    _countRegion(cells, cons) {
      const n = cells.length;
      const pos = new Map();
      cells.forEach((c, i) => pos.set(c, i));
      const consPos = cons.map(([cs, need]) => [cs.map((c) => pos.get(c)).sort((a, b) => a - b), need]);
      const K = consPos.length;
      const first = consPos.map(([p]) => p[0]);
      const last = consPos.map(([p]) => p[p.length - 1]);
      const consAt = Array.from({ length: n }, () => []);
      consPos.forEach(([p], k) => { for (const i of p) consAt[i].push(k); });
      const active = Array.from({ length: n + 1 }, () => []);
      for (let k = 0; k < K; k++) for (let b = first[k] + 1; b <= last[k]; b++) active[b].push(k);

      const steps = [];
      for (let i = 0; i < n; i++) {
        const starting = consAt[i].filter((k) => first[k] === i);
        const combined = active[i].concat(starting);
        const where = new Map();
        combined.forEach((k, j) => where.set(k, j));
        const touched = consAt[i].map((k) => {
          const [p, need] = consPos[k];
          let after = 0;
          for (const q of p) if (q > i) after++;
          return [where.get(k), need, after];
        });
        const proj = active[i + 1].map((k) => where.get(k));
        steps.push([starting.length, touched, proj, combined.length]);
      }

      // layers[i]: Map key -> { s: state array, p: Float64Array(i + 1) }
      const layers = [new Map([['', { s: [], p: new Float64Array([1]) }]])];
      const trans = [];
      let nStates = 0, nFloats = 0;
      for (let i = 0; i < n; i++) {
        const [nStart, touched, proj, width] = steps[i];
        const nxt = new Map(), tr = new Map();
        for (const [key, ent] of layers[i]) {
          const t = [null, null];
          for (let x = 0; x <= 1; x++) {
            const v = new Array(width);
            for (let j = 0; j < ent.s.length; j++) v[j] = ent.s[j];
            for (let j = ent.s.length; j < width; j++) v[j] = 0;
            let ok = true;
            for (const [j, need, after] of touched) {
              const val = v[j] + x;
              if (val > need || val + after < need) { ok = false; break; }
              v[j] = val;
            }
            if (!ok) continue;
            const ns = proj.map((j) => v[j]);
            const nk = ns.join(',');
            let e = nxt.get(nk);
            if (!e) { e = { s: ns, p: new Float64Array(i + 2) }; nxt.set(nk, e); }
            const src = ent.p, dst = e.p;
            if (x) for (let m = 0; m < src.length; m++) dst[m + 1] += src[m];
            else for (let m = 0; m < src.length; m++) dst[m] += src[m];
            t[x] = nk;
          }
          tr.set(key, t);
        }
        nStates += nxt.size;
        nFloats += nxt.size * (i + 2);
        if (nStates > MAX_STATES || nFloats > MAX_FLOATS) return null;
        layers.push(nxt);
        trans.push(tr);
      }

      const total = new Float64Array(n + 1);
      const fin = layers[n].get('');
      if (fin) total.set(fin.p);
      const minePolys = new Array(n), safePolys = new Array(n);
      if (!fin) {
        for (let i = 0; i < n; i++) { minePolys[i] = new Float64Array(n + 1); safePolys[i] = new Float64Array(n + 1); }
        return { total, minePolys, safePolys };
      }

      // Backward pass: back[key] = poly of mines among cells after this point.
      let back = new Map([['', new Float64Array([1])]]);
      for (let i = n - 1; i >= 0; i--) {
        const cur = new Map();
        const mine = new Float64Array(n + 1), safeP = new Float64Array(n + 1);
        const layer = layers[i];
        const blen = n - i;   // length of polys in back (cells i+1..n-1 -> n-i-1 cells)
        for (const [key, [t0, t1]] of trans[i]) {
          const b0 = t0 !== null ? back.get(t0) : undefined;
          const b1 = t1 !== null ? back.get(t1) : undefined;
          if (!b0 && !b1) continue;
          const c = new Float64Array(blen + 1);
          if (b0) for (let m = 0; m < b0.length; m++) c[m] += b0[m];
          if (b1) for (let m = 0; m < b1.length; m++) c[m + 1] += b1[m];
          cur.set(key, c);
          const f = layer.get(key).p;
          if (b1) {
            const pr = conv(f, b1);
            for (let m = 0; m < pr.length; m++) if (pr[m]) mine[m + 1] += pr[m];
          }
          if (b0) {
            const pr = conv(f, b0);
            for (let m = 0; m < pr.length; m++) if (pr[m]) safeP[m] += pr[m];
          }
        }
        minePolys[i] = mine;
        safePolys[i] = safeP;
        back = cur;
      }
      return { total, minePolys, safePolys };
    }
  }

  ProbabilityEngine.MAX_STATES = MAX_STATES;
  const api = { ProbabilityEngine };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.MinesweeperEngine = api;
})(typeof self !== 'undefined' ? self : this);
