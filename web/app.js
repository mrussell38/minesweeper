/* Minesweeper web app: game, touch controls, solver in a Web Worker. */
{
  'use strict';

  // ── Icons (inline SVG) ─────────────────────────────────────────────
  const ICON = {
    flag: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3v18" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><path d="M8 3.5l10 4.2-10 4.3z" fill="#d6372b"/><path d="M4 21h8" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
    mine: '<svg viewBox="0 0 24 24" aria-hidden="true"><g stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/></g><circle cx="12" cy="12" r="6.2" fill="currentColor"/><circle cx="10" cy="10" r="1.8" fill="#fff" opacity=".85"/></svg>',
    check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="#14532d" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    cross: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="#d6372b" stroke-width="3" stroke-linecap="round"/></svg>',
    clock: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 7.5V12l3 2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    bulb: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z" fill="currentColor"/></svg>',
    pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor"/></svg>',
    chart: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h16M7 16v-5M12 16V6M17 16v-8" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>',
    dig: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.5 3.5l6 6-2 2-6-6zM12.5 7.5L4 16l-.5 4.5L8 20l8.5-8.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
  };
  const FACE = {
    play: '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17" fill="#f2c94c" stroke="#1d1b19" stroke-width="2"/><circle cx="14" cy="16" r="2.3" fill="#1d1b19"/><circle cx="26" cy="16" r="2.3" fill="#1d1b19"/><path d="M12.5 24c4.5 5 10.5 5 15 0" fill="none" stroke="#1d1b19" stroke-width="2.4" stroke-linecap="round"/></svg>',
    think: '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17" fill="#f2c94c" stroke="#1d1b19" stroke-width="2"/><circle cx="14" cy="16" r="2.3" fill="#1d1b19"/><circle cx="26" cy="16" r="2.3" fill="#1d1b19"/><circle cx="20" cy="26" r="3.4" fill="none" stroke="#1d1b19" stroke-width="2.4"/></svg>',
    win: '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17" fill="#f2c94c" stroke="#1d1b19" stroke-width="2"/><path d="M8 14h24l-1.5 5h-7.5l-1.5-3h-3l-1.5 3H9.5z" fill="#1d1b19"/><path d="M13 26c4 4 10 4 14 0" fill="none" stroke="#1d1b19" stroke-width="2.4" stroke-linecap="round"/></svg>',
    lose: '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17" fill="#f2c94c" stroke="#1d1b19" stroke-width="2"/><path d="M11 13l6 6M17 13l-6 6M23 13l6 6M29 13l-6 6" stroke="#1d1b19" stroke-width="2.2" stroke-linecap="round"/><path d="M13 29c4-4 10-4 14 0" fill="none" stroke="#1d1b19" stroke-width="2.4" stroke-linecap="round"/></svg>',
  };

  const LEVELS = [
    { id: 'easy', name: 'Easy', rows: 9, cols: 9, mines: 10 },
    { id: 'medium', name: 'Medium', rows: 16, cols: 16, mines: 40 },
    { id: 'hard', name: 'Hard', rows: 16, cols: 30, mines: 99 },
    { id: 'opus', name: 'Opus', rows: 16, cols: 16, mines: 50 },
    { id: 'custom', name: 'Custom', rows: 20, cols: 20, mines: 70 },
  ];

  // ── Storage (may be missing in some viewers) ──────────────────────
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* not available */ } },
  };
  const settings = store.get('ms-settings-v1', { level: 'opus', custom: { rows: 20, cols: 20, mines: 70 }, odds: false });
  let best = store.get('ms-best-v1', {});

  // ── DOM ───────────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);
  const boardEl = $('board'), wrapEl = $('wrap'), msgEl = $('msg'), nextEl = $('nextmove');
  const minesEl = $('mines'), timeEl = $('time'), faceEl = $('face');
  const digBtn = $('mdig'), flagBtn = $('mflag'), hintBtn = $('hint'), autoBtn = $('auto'), anaBtn = $('analysis');
  const oddsBox = $('showodds'), dlg = $('dlg'), dlgBody = $('dlgbody');
  hintBtn.innerHTML = ICON.bulb + 'Hint';
  anaBtn.innerHTML = ICON.chart + 'Analysis';

  // ── Game state ────────────────────────────────────────────────────
  let G = null;            // current game
  let cells = [];          // button elements
  let nbrs = [];
  let tapMode = 'dig';
  let cursor = 0;
  let timerId = null;

  function levelDef(id) {
    const L = LEVELS.find((l) => l.id === id) || LEVELS[3];
    if (L.id === 'custom') return { ...L, ...settings.custom };
    return { ...L };
  }

  function buildNeighbors(rows, cols) {
    const out = new Array(rows * cols);
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const l = [];
      for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
        if (!dr && !dc) continue;
        const nr = r + dr, nc = c + dc;
        if (nr >= 0 && nr < rows && nc >= 0 && nc < cols) l.push(nr * cols + nc);
      }
      out[r * cols + c] = l;
    }
    return out;
  }

  function newGame(levelId) {
    if (levelId) { settings.level = levelId; store.set('ms-settings-v1', settings); }
    settings.odds = false; oddsBox.checked = false;   // odds start off in every game
    const L = levelDef(settings.level);
    let rows = L.rows, cols = L.cols;
    // On a tall, narrow screen, stand wide boards on end so cells stay big.
    const avail = Math.min(wrapEl.parentElement.clientWidth, window.innerWidth - 32);
    if (cols > rows && window.innerHeight > window.innerWidth && avail / cols < 26) { [rows, cols] = [cols, rows]; }
    stopTimer();
    if (G) G.gen++;
    const n = rows * cols;
    G = {
      level: L.id, name: L.name, rows, cols, mines: L.mines, n,
      mine: new Uint8Array(n), num: new Int8Array(n), revealed: new Uint8Array(n), flagged: new Uint8Array(n),
      first: true, over: false, won: false, boom: -1,
      start: 0, elapsed: 0, gen: (G ? G.gen : 0) + 1,
      analysis: null, waiting: [], busy: false,
      hint: -1, hintType: null, auto: false, autoUsed: false, hintUsed: false, oddsUsed: false,
      moves: [], guesses: 0, forced: 0, unrated: 0, chords: 0,
    };
    nbrs = buildNeighbors(rows, cols);
    cursor = Math.floor(rows / 2) * cols + Math.floor(cols / 2);
    buildBoard();
    renderLevels();
    renderAll();
    setMsg('Tap or click any cell to start. The first click is always safe.');
    nextEl.textContent = 'Next move: —'; nextEl.className = '';
    updateAutoBtn();
    renderBest();
  }

  function buildBoard() {
    boardEl.style.setProperty('--cols', G.cols);
    boardEl.setAttribute('aria-rowcount', G.rows);
    boardEl.setAttribute('aria-colcount', G.cols);
    const html = [];
    for (let i = 0; i < G.n; i++) html.push(`<button class="c" data-i="${i}" tabindex="${i === cursor ? 0 : -1}"></button>`);
    boardEl.innerHTML = html.join('');
    cells = Array.from(boardEl.children);
    for (const el of cells) el._sig = '';
    sizeBoard();
  }

  function sizeBoard() {
    if (!G) return;
    const avail = Math.min(wrapEl.parentElement.clientWidth, document.documentElement.clientWidth - 32) - 6;
    const cs = Math.max(24, Math.min(38, Math.floor(avail / G.cols)));
    document.documentElement.style.setProperty('--cs', cs + 'px');
  }

  function placeMines(safeIdx) {
    const zone = new Set([safeIdx, ...nbrs[safeIdx]]);
    let pool = [];
    for (let i = 0; i < G.n; i++) if (!zone.has(i)) pool.push(i);
    if (pool.length < G.mines) { pool = []; for (let i = 0; i < G.n; i++) if (i !== safeIdx) pool.push(i); }
    const rnd = new Uint32Array(pool.length);
    crypto.getRandomValues(rnd);
    for (let i = pool.length - 1; i > 0; i--) { const j = rnd[i] % (i + 1); [pool[i], pool[j]] = [pool[j], pool[i]]; }
    for (let k = 0; k < G.mines; k++) G.mine[pool[k]] = 1;
    for (let i = 0; i < G.n; i++) {
      if (G.mine[i]) { G.num[i] = -1; continue; }
      let k = 0; for (const j of nbrs[i]) k += G.mine[j]; G.num[i] = k;
    }
  }

  // ── Moves ─────────────────────────────────────────────────────────
  function currentAnalysis() {
    const a = G.analysis;
    return a && a.gen === G.gen ? a : null;
  }

  function reveal(i) {
    clearHint();
    if (G.over || G.flagged[i] || G.revealed[i]) return;
    let a = null;
    if (G.first) {
      placeMines(i);
      G.first = false;
      startTimer();
    } else {
      a = currentAnalysis();
    }
    const mv = { type: 'reveal', pos: i, t: G.elapsed };
    if (a) {
      mv.p = a.probs[i] >= 0 ? a.probs[i] : 0;
      if (a.safe[i]) { G.forced++; mv.guess = false; } else { G.guesses++; mv.guess = true; }
    } else if (G.moves.some((m) => m.type === 'reveal')) {
      G.unrated++;
    }
    G.moves.push(mv);
    if (G.mine[i]) { lose(i); return; }
    flood(i);
    afterChange();
  }

  function flood(start) {
    const stack = [start];
    while (stack.length) {
      const i = stack.pop();
      if (G.revealed[i] || G.flagged[i]) continue;
      G.revealed[i] = 1;
      if (G.num[i] === 0) for (const j of nbrs[i]) if (!G.revealed[j] && !G.flagged[j]) stack.push(j);
    }
  }

  function toggleFlag(i) {
    clearHint();
    if (G.over || G.revealed[i] || G.first) return;
    G.flagged[i] = G.flagged[i] ? 0 : 1;
    G.moves.push({ type: G.flagged[i] ? 'flag' : 'unflag', pos: i, t: G.elapsed });
    buzz(12);
    G.gen++;
    renderAll();
    requestAnalysis();
  }

  // Clicking a revealed number whose flags are all placed opens the rest.
  function chord(i) {
    clearHint();
    if (G.over || !G.revealed[i] || G.num[i] <= 0) return;
    let f = 0; const targets = [];
    for (const j of nbrs[i]) { if (G.flagged[j]) f++; else if (!G.revealed[j]) targets.push(j); }
    if (f !== G.num[i] || !targets.length) {
      if (targets.length) setMsg(`This ${G.num[i]} needs ${G.num[i]} flags around it before it can clear its neighbours (it has ${f}).`);
      return;
    }
    const a = currentAnalysis();
    G.chords++;
    const mv = { type: 'chord', pos: i, t: G.elapsed };
    if (a) {
      if (targets.every((j) => a.safe[j])) { G.forced++; mv.guess = false; } else { G.guesses++; mv.guess = true; }
    } else G.unrated++;
    G.moves.push(mv);
    const hit = targets.find((j) => G.mine[j]);
    if (hit !== undefined) { for (const j of targets) if (!G.mine[j]) flood(j); lose(hit); return; }
    for (const j of targets) flood(j);
    afterChange();
  }

  function afterChange() {
    G.gen++;
    if (checkWin()) return;
    renderAll();
    requestAnalysis();
  }

  function checkWin() {
    let open = 0;
    for (let i = 0; i < G.n; i++) open += G.revealed[i];
    if (open !== G.n - G.mines) return false;
    G.over = true; G.won = true;
    stopTimer();
    G.elapsed = (performance.now() - G.start) / 1000;
    for (let i = 0; i < G.n; i++) if (G.mine[i]) G.flagged[i] = 1;
    stopAuto();
    renderAll();
    let record = '';
    const eligible = !G.autoUsed && !G.hintUsed && !G.oddsUsed && G.level !== 'custom';
    if (eligible) {
      const prev = best[G.level];
      if (!prev || G.elapsed < prev.t) {
        best[G.level] = { t: G.elapsed, d: new Date().toLocaleDateString() };
        store.set('ms-best-v1', best);
        record = prev ? ' New best time.' : ' First best time for this level.';
        renderBest();
      }
    }
    const t = G.elapsed.toFixed(1);
    nextEl.textContent = 'Cleared!'; nextEl.className = 'good';
    setMsg(`<b>Cleared in ${t} s.</b>${record}${G.autoUsed ? ' Auto-Solve finished this one.' : G.hintUsed ? ' Hints used, so it doesn’t count for best times.' : G.oddsUsed ? ' Odds were shown, so it doesn’t count for best times.' : ''}`);
    buzz([20, 40, 20]);
    return true;
  }

  function lose(i) {
    G.over = true; G.boom = i;
    stopTimer();
    stopAuto();
    G.gen++;
    renderAll();
    nextEl.textContent = 'Boom'; nextEl.className = 'bad';
    const m = G.moves[G.moves.length - 1];
    let why = '';
    if (m && m.p !== undefined && m.type === 'reveal') why = ` That cell had a ${(m.p * 100).toFixed(1)}% chance of a mine.`;
    setMsg(`<b>Boom.</b>${why} Press the face or N for a new game.`);
    buzz([60, 30, 120]);
  }

  // ── Timer ─────────────────────────────────────────────────────────
  function startTimer() {
    G.start = performance.now();
    stopTimer();
    timerId = setInterval(() => {
      if (!G || G.over) return stopTimer();
      G.elapsed = (performance.now() - G.start) / 1000;
      renderCounters();
    }, 250);
  }
  function stopTimer() { if (timerId) { clearInterval(timerId); timerId = null; } }

  // ── Analysis in a worker ──────────────────────────────────────────
  let worker = null, workerOk = false;
  try {
    worker = new Worker('worker.js');
    workerOk = true;
    worker.onmessage = (e) => onResult(e.data);
    worker.onerror = (e) => { e.preventDefault && e.preventDefault(); workerOk = false; worker = null; if (G) { G.busy = false; requestAnalysis(); } };
  } catch (e) { worker = null; workerOk = false; }
  let inline = null;

  function requestAnalysis(cb) {
    if (!G || G.over || G.first) return;
    if (cb) G.waiting.push(cb);
    const cur = currentAnalysis();
    if (cur) { flushWaiting(cur); return; }
    if (G.busy) return;
    startWork();
  }

  function startWork() {
    G.busy = true;
    const msg = { gen: G.gen, rows: G.rows, cols: G.cols, mines: G.mines,
      revealed: G.revealed.slice(), flagged: G.flagged.slice(),
      num: G.num.map((v, i) => (G.revealed[i] ? v : 0)) };
    if ((settings.odds || G.waiting.length) && !currentAnalysis()) { nextEl.textContent = 'Next move: thinking…'; nextEl.className = ''; }
    if (worker && workerOk) { worker.postMessage(msg); return; }
    // No worker available: run on the page, after the screen updates.
    setTimeout(() => {
      try {
        if (!inline || inline.key !== msg.rows + 'x' + msg.cols + 'x' + msg.mines) {
          inline = new MinesweeperEngine.ProbabilityEngine(msg.rows, msg.cols, msg.mines);
          inline.key = msg.rows + 'x' + msg.cols + 'x' + msg.mines;
        }
        const a = inline.analyze(msg);
        a.move = inline.findNextMove(msg, a);
        a.gen = msg.gen;
        onResult(a);
      } catch (err) { onResult({ gen: msg.gen, error: String(err) }); }
    }, 0);
  }

  function onResult(a) {
    if (!G) return;
    G.busy = false;
    if (a.error) { nextEl.textContent = 'Analysis error'; nextEl.className = 'bad'; console.error(a.error); G.waiting = []; return; }
    if (a.gen === G.gen && !G.over) {
      G.analysis = a;
      applyAnalysis(a);
      flushWaiting(a);
    } else if (!G.over && !G.first) {
      startWork();   // the board changed while we were thinking
    }
  }

  function flushWaiting(a) {
    const w = G.waiting; G.waiting = [];
    for (const cb of w) cb(a);
  }

  function applyAnalysis(a) {
    let text, cls;
    if (a.nextSafe >= 1) { text = 'Next move: 100% safe'; cls = 'good'; }
    else {
      const ns = a.nextSafe * 100;
      text = `Next move: ${ns.toFixed(1)}% safe (guess)`;
      cls = ns > 80 ? 'good' : ns > 60 ? 'mid' : 'bad';
    }
    if (a.flagsConflict) { text += ' · flags don’t fit'; cls = 'mid'; }
    else if (!a.exact) text += ' · estimated';
    nextEl.textContent = text; nextEl.className = cls;
    if (settings.odds) renderAll();
  }

  // ── Hint, auto-solve, analysis ────────────────────────────────────
  function rc(i) { return `row ${Math.floor(i / G.cols) + 1}, column ${(i % G.cols) + 1}`; }

  function hint() {
    if (G.over) return;
    if (G.first) { setMsg('Click any cell to start. The first one is always safe.'); return; }
    clearHint();
    G.hintUsed = true;
    requestAnalysis((a) => {
      if (G.over) return;
      const m = a.move;
      if (!m) { setMsg('No moves available.'); return; }
      G.hint = m.position; G.hintType = m.type;
      renderCell(m.position);
      try { cells[m.position].scrollIntoView({ block: 'nearest', inline: 'nearest' }); } catch (e) { /* old browsers */ }
      const act = m.type === 'flag' ? 'Flag' : 'Reveal';
      const conf = m.certain ? 'certain' : `${(m.confidence * 100).toFixed(1)}% safe`;
      setMsg(`<b>${act} ${rc(m.position)}</b> (${conf}). ${m.reason}`);
    });
  }

  function clearHint() {
    if (G && G.hint >= 0) { const i = G.hint; G.hint = -1; renderCell(i); }
  }

  function toggleAuto() {
    if (G.over) return;
    if (G.auto) { stopAuto(); return; }
    G.auto = true; G.autoUsed = true;
    updateAutoBtn();
    if (G.first) reveal(Math.floor(G.rows / 2) * G.cols + Math.floor(G.cols / 2));
    autoStep();
  }
  function stopAuto() { if (G) { G.auto = false; updateAutoBtn(); } }
  function updateAutoBtn() {
    const on = G && G.auto;
    autoBtn.innerHTML = on ? ICON.pause + 'Stop' : ICON.play + 'Auto-Solve';
    autoBtn.classList.toggle('stop', !!on);
  }
  function autoStep() {
    if (!G.auto || G.over) { stopAuto(); return; }
    const gen0 = G;
    requestAnalysis((a) => {
      if (G !== gen0 || !G.auto || G.over) { stopAuto(); return; }
      const m = a.move;
      if (!m) { stopAuto(); setMsg('Auto-Solve: no more moves.'); return; }
      if (m.type === 'flag') toggleFlag(m.position); else reveal(m.position);
      setTimeout(autoStep, m.certain ? 60 : 320);
    });
  }

  function showAnalysis() {
    if (!G.moves.length) { openDialog('<h2>Analysis</h2><p>No moves yet. Play a few first.</p><div class="acts"><button class="btn" data-close>Close</button></div>'); return; }
    const reveals = G.moves.filter((m) => m.type === 'reveal').length;
    const flags = G.moves.filter((m) => m.type === 'flag').length;
    let open = 0; for (let i = 0; i < G.n; i++) open += G.revealed[i];
    const totalSafe = G.n - G.mines;
    const g = G.moves.filter((m) => m.guess && m.p !== undefined);
    const avgRisk = g.length ? g.reduce((s, m) => s + m.p, 0) / g.length * 100 : 0;
    const survive = g.reduce((s, m) => s * (1 - m.p), 1);
    const status = G.won ? 'Won' : G.over ? 'Lost' : 'In progress';
    const rows = [
      ['h', 'Game'], ['Status', status], ['Board', `${G.rows} × ${G.cols}, ${G.mines} mines`],
      ['Time', `${G.elapsed.toFixed(1)} s`], ['Progress', `${(open / totalSafe * 100).toFixed(1)}% (${open} of ${totalSafe} safe cells)`],
      ['h', 'Moves'], ['Total moves', G.moves.length], ['Reveals', reveals], ['Chords', G.chords], ['Flags placed', flags],
      ['Certain moves', G.forced], ['Guesses', G.guesses],
    ];
    if (G.unrated) rows.push(['Unrated clicks', `${G.unrated} (before the odds caught up)`]);
    rows.push(['h', 'Risk'], ['Average guess risk', `${avgRisk.toFixed(1)}%`],
      ['Chance of surviving your guesses', `${(survive * 100).toFixed(1)}%`],
      ['Certain share of moves', `${Math.round(G.forced / Math.max(1, reveals + G.chords) * 100)}%`]);
    let extra = '';
    if (G.won && G.guesses === 0) extra = '<p>No guesses at all. Every move was certain.</p>';
    else if (G.won && G.guesses <= 3) extra = '<p>Only a few guesses. Solid play.</p>';
    const body = rows.map(([k, v]) => (k === 'h' ? `<span class="h">${v}</span>` : `<span>${k}</span><span>${v}</span>`)).join('');
    openDialog(`<h2>Game analysis</h2><div class="rows">${body}</div>${extra}<p class="note">Guess risk counts single reveals made while the odds were up to date.</p><div class="acts"><button class="btn" data-close>Close</button></div>`);
  }

  // ── Rendering ─────────────────────────────────────────────────────
  function oddsClass(p) { return p < 0.2 ? 'p0' : p < 0.35 ? 'p1' : p < 0.5 ? 'p2' : p < 0.7 ? 'p3' : 'p4'; }

  function renderCell(i) {
    const el = cells[i];
    if (!el) return;
    let cls = 'c', html = '', label;
    const rev = G.revealed[i], flag = G.flagged[i];
    if (G.over && G.mine[i] && !rev) {
      if (i === G.boom) { cls += ' o boom'; html = ICON.mine; label = 'mine, exploded'; }
      else if (flag) { cls += G.won ? '' : ' o'; html = ICON.flag; label = 'flagged mine'; }
      else { cls += ' o'; html = ICON.mine; label = 'mine'; }
    } else if (G.over && flag && !G.mine[i]) {
      cls += ' o wrong'; html = ICON.cross; label = 'wrong flag';
    } else if (rev) {
      const v = G.num[i];
      cls += ' o';
      if (v > 0) { cls += ` n v${v}`; html = String(v); label = String(v); } else label = 'empty';
    } else if (flag) {
      html = ICON.flag; label = 'flagged';
    } else {
      label = 'covered';
      const a = settings.odds && !G.over ? currentAnalysis() : null;
      if (a && a.probs[i] >= 0) {
        if (a.safe[i]) { cls += ' p psafe'; html = ICON.check; label = 'covered, safe'; }
        else if (a.mines[i]) { cls += ' p pmine'; html = ICON.mine; label = 'covered, certain mine'; }
        else {
          const pct = a.probs[i] * 100;
          html = pct < 1 ? '&lt;1' : pct > 99 ? '&gt;99' : String(Math.round(pct));
          cls += ' p ' + oddsClass(a.probs[i]);
          label = `covered, ${pct.toFixed(1)}% mine`;
        }
      } else if (settings.odds && !G.over && !G.first) {
        html = '<span style="opacity:.45">·</span>';
      }
    }
    if (i === G.hint) cls += ' hint' + (G.hintType === 'flag' ? ' hintflag' : '');
    const sig = cls + '|' + html;
    if (el._sig !== sig) {
      el._sig = sig;
      el.className = cls;
      el.innerHTML = html;
      el.setAttribute('aria-label', `${rc(i)}: ${label}`);
    }
  }

  function renderAll() {
    for (let i = 0; i < G.n; i++) renderCell(i);
    renderCounters();
  }

  function renderCounters() {
    let f = 0; for (let i = 0; i < G.n; i++) f += G.flagged[i];
    minesEl.innerHTML = ICON.flag + String(G.mines - f);
    const t = G.first ? 0 : Math.floor(G.elapsed);
    timeEl.innerHTML = ICON.clock + String(Math.min(t, 9999));
    const face = G.won ? 'win' : G.over ? 'lose' : 'play';
    if (faceEl._f !== face) { faceEl._f = face; faceEl.innerHTML = FACE[face]; }
    digBtn.setAttribute('aria-pressed', tapMode === 'dig');
    flagBtn.setAttribute('aria-pressed', tapMode === 'flag');
  }

  function renderLevels() {
    $('levels').innerHTML = LEVELS.map((l) => {
      const d = l.id === 'custom' ? settings.custom : l;
      return `<button data-level="${l.id}" aria-pressed="${settings.level === l.id}">${l.name}<small>${d.rows}×${d.cols} · ${d.mines}</small></button>`;
    }).join('');
  }

  function fmt(t) { return t >= 60 ? `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, '0')}` : `${t.toFixed(1)} s`; }
  function renderBest() {
    $('best').innerHTML = LEVELS.filter((l) => l.id !== 'custom').map((l) => {
      const b = best[l.id];
      return `<span>${l.name}</span><span>${b ? `<b>${fmt(b.t)}</b> · ${escapeHtml(String(b.d || ''))}` : '<span style="opacity:.6">no win yet</span>'}</span>`;
    }).join('');
  }
  function escapeHtml(s) { return s.replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch])); }

  function setMsg(html) { msgEl.innerHTML = html; }

  function buzz(p) { try { if (navigator.vibrate) navigator.vibrate(p); } catch (e) { /* not allowed */ } }

  // ── Dialogs ───────────────────────────────────────────────────────
  function openDialog(html) {
    dlgBody.innerHTML = html;
    try { dlg.showModal(); } catch (e) { dlg.setAttribute('open', ''); }
  }
  function closeDialog() { try { dlg.close(); } catch (e) { dlg.removeAttribute('open'); } }
  dlg.addEventListener('click', (e) => {
    if (e.target === dlg || e.target.closest('[data-close]')) closeDialog();
  });

  function customDialog() {
    const c = settings.custom;
    openDialog(`<h2>Custom board</h2>
      <form id="cform" class="dlg" style="padding:0">
        <div class="fields">
          <label>Rows<input type="number" id="crows" min="5" max="30" value="${c.rows}" inputmode="numeric"></label>
          <label>Columns<input type="number" id="ccols" min="5" max="40" value="${c.cols}" inputmode="numeric"></label>
          <label>Mines<input type="number" id="cmines" min="1" value="${c.mines}" inputmode="numeric"></label>
        </div>
        <p class="note" id="cnote">Rows 5 to 30, columns 5 to 40. Mines must leave room for a safe first click.</p>
        <div class="acts"><button type="button" class="btn" data-close>Cancel</button><button type="submit" class="btn primary">Start</button></div>
      </form>`);
    $('cform').addEventListener('submit', (e) => {
      e.preventDefault();
      const r = Math.round(+$('crows').value), co = Math.round(+$('ccols').value), m = Math.round(+$('cmines').value);
      const maxM = r * co - 9;
      if (!(r >= 5 && r <= 30 && co >= 5 && co <= 40 && m >= 1 && m <= maxM)) {
        $('cnote').textContent = `Use rows 5 to 30, columns 5 to 40, and 1 to ${Math.max(1, maxM)} mines for that size.`;
        return;
      }
      settings.custom = { rows: r, cols: co, mines: m };
      closeDialog();
      newGame('custom');
    });
  }

  // ── Input: mouse, touch, keyboard ─────────────────────────────────
  let press = null;   // {i, id, timer, long, type}
  const LONG_MS = 380;

  function primary(i) {        // tap / left click
    if (G.revealed[i]) { chord(i); return; }
    if (tapMode === 'flag') toggleFlag(i); else reveal(i);
  }
  function secondary(i) {      // long press / right click
    if (G.revealed[i]) { chord(i); return; }
    if (tapMode === 'flag') reveal(i); else toggleFlag(i);
  }

  boardEl.addEventListener('pointerdown', (e) => {
    const el = e.target.closest('.c');
    if (!el || !G) return;
    const i = +el.dataset.i;
    focusCell(i, false);
    if (e.pointerType === 'mouse') {
      if (e.button === 2) { e.preventDefault(); if (G.revealed[i]) chord(i); else toggleFlag(i); }
      else if (e.button === 1) { e.preventDefault(); chord(i); }
      else if (e.button === 0) { press = { i, id: e.pointerId, type: 'mouse' }; if (!G.over) faceFace('think'); }
      return;
    }
    // touch or pen
    press = { i, id: e.pointerId, long: false, type: 'touch', x: e.clientX, y: e.clientY };
    press.timer = setTimeout(() => {
      if (!press || press.i !== i) return;
      press.long = true;
      buzz(25);
      secondary(i);
    }, LONG_MS);
  });

  boardEl.addEventListener('pointermove', (e) => {
    if (!press || press.type !== 'touch' || e.pointerId !== press.id) return;
    if (Math.abs(e.clientX - press.x) > 10 || Math.abs(e.clientY - press.y) > 10) { clearTimeout(press.timer); press = null; }
  });

  boardEl.addEventListener('pointerup', (e) => {
    if (!press || e.pointerId !== press.id) return;
    const p = press; press = null;
    clearTimeout(p.timer);
    faceFace(null);
    const el = e.target.closest ? e.target.closest('.c') : null;
    if (p.type === 'mouse') {
      if (el && +el.dataset.i === p.i) primary(p.i);
      return;
    }
    if (!p.long) primary(p.i);
  });
  boardEl.addEventListener('pointercancel', () => { if (press) { clearTimeout(press.timer); press = null; faceFace(null); } });
  boardEl.addEventListener('contextmenu', (e) => e.preventDefault());

  function faceFace(f) {
    const face = f || (G.won ? 'win' : G.over ? 'lose' : 'play');
    if (faceEl._f !== face) { faceEl._f = face; faceEl.innerHTML = FACE[face]; }
  }

  function focusCell(i, move = true) {
    if (cells[cursor]) cells[cursor].tabIndex = -1;
    cursor = i;
    cells[i].tabIndex = 0;
    if (move) cells[i].focus();
  }

  boardEl.addEventListener('keydown', (e) => {
    const el = e.target.closest('.c');
    if (!el) return;
    const i = +el.dataset.i, r = Math.floor(i / G.cols), c = i % G.cols;
    const go = (nr, nc) => { if (nr >= 0 && nr < G.rows && nc >= 0 && nc < G.cols) focusCell(nr * G.cols + nc); };
    switch (e.key) {
      case 'ArrowUp': go(r - 1, c); break;
      case 'ArrowDown': go(r + 1, c); break;
      case 'ArrowLeft': go(r, c - 1); break;
      case 'ArrowRight': go(r, c + 1); break;
      case ' ': case 'Enter': if (G.revealed[i]) chord(i); else reveal(i); break;
      case 'x': case 'X': if (G.revealed[i]) chord(i); else toggleFlag(i); break;
      default: return;
    }
    e.preventDefault();
    e.stopPropagation();
  });

  document.addEventListener('keydown', (e) => {
    if (dlg.open || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target && e.target.closest ? e.target : null;
    if (t && t.closest('input,select,textarea')) return;
    const k = (e.key || '').toLowerCase();
    if (k === 'n' || (k === 'enter' && !(t && t.closest('button')))) newGame();
    else if (k === 'p') { oddsBox.checked = !oddsBox.checked; setOdds(oddsBox.checked); }
    else if (k === 'h') hint();
    else if (k === 'a') toggleAuto();
    else if (k === 'f') setMode(tapMode === 'dig' ? 'flag' : 'dig');
    else return;
    e.preventDefault();
  });

  // Odds are a practice aid: they start off in every new game, and a game
  // where they were shown doesn't count for best times.
  function setOdds(on) {
    settings.odds = on; oddsBox.checked = on;
    if (on && G && !G.over && !G.oddsUsed) {
      G.oddsUsed = true;
      setMsg('Odds are on for practice, so this game won’t count for best times.');
    }
    if (on) { if (currentAnalysis()) renderAll(); else { renderAll(); requestAnalysis(); } }
    else renderAll();
  }
  function setMode(m) { tapMode = m; renderCounters(); }

  settings.odds = false; oddsBox.checked = false;
  oddsBox.addEventListener('change', () => setOdds(oddsBox.checked));
  faceEl.addEventListener('click', () => newGame());
  digBtn.addEventListener('click', () => setMode('dig'));
  flagBtn.addEventListener('click', () => setMode('flag'));
  hintBtn.addEventListener('click', hint);
  autoBtn.addEventListener('click', toggleAuto);
  anaBtn.addEventListener('click', showAnalysis);
  $('levels').addEventListener('click', (e) => {
    const b = e.target.closest('[data-level]');
    if (!b) return;
    if (b.dataset.level === 'custom') customDialog(); else newGame(b.dataset.level);
  });

  let rsz = null;
  const ro = new ResizeObserver(() => { clearTimeout(rsz); rsz = setTimeout(sizeBoard, 60); });
  ro.observe(document.body);

  // Offline play and install, where the page is served on its own (not
  // inside a viewer frame, which doesn't allow service workers).
  try {
    if ('serviceWorker' in navigator && window.isSecureContext && window.top === window.self) {
      navigator.serviceWorker.register('sw.js').catch(() => {});
    }
  } catch (e) { /* not allowed here */ }

  // Expose a tiny hook for automated tests.
  window.__ms = { get game() { return G; }, newGame, reveal, toggleFlag, chord, hint, toggleAuto, setOdds };

  newGame();
}
