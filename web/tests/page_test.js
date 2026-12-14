// Functional test of the page in jsdom (no real browser).
//   npm install jsdom@24 && node web/tests/page_test.js
// Run from a folder where jsdom is installed, or set NODE_PATH to it.
const { JSDOM } = require('jsdom');
const fs = require('fs');
const W = '/mnt/project-files/minesweeper/web/';
const html = fs.readFileSync(W + 'index.html', 'utf8').replace(/<script src="[^"]+"><\/script>/g, '');
const errors = [];
const dom = new JSDOM(html, { runScripts: 'outside-only', pretendToBeVisual: true, url: 'https://example.test/' });
const w = dom.window;
w.addEventListener('error', (e) => errors.push(e.message));
w.ResizeObserver = class { observe() {} };
w.console.error = (...a) => errors.push(a.join(' '));
w.eval(fs.readFileSync(W + 'engine.js', 'utf8'));
w.eval(fs.readFileSync(W + 'app.js', 'utf8'));
const d = w.document, ms = w.__ms;
const sleep = (t) => new Promise((r) => setTimeout(r, t));
function ptr(el, type, opts) {
  const e = new w.MouseEvent(type, { bubbles: true, button: opts.button || 0, clientX: 5, clientY: 5 });
  Object.defineProperty(e, 'pointerType', { value: opts.pt || 'mouse' });
  Object.defineProperty(e, 'pointerId', { value: 1 });
  el.dispatchEvent(e);
}
const cell = (i) => d.querySelector(`.c[data-i="${i}"]`);
const check = (c, m) => { if (!c) { errors.push('CHECK FAILED: ' + m); console.log('FAIL', m); } else console.log('ok  ', m); };
(async () => {
  let G = ms.game;
  check(G.rows === 16 && G.cols === 16 && G.mines === 50 && d.querySelectorAll('.c').length === 256, 'default Opus board 16x16/50 drawn');
  // touch tap on centre
  const c0 = 8 * 16 + 8;
  ptr(cell(c0), 'pointerdown', { pt: 'touch' }); ptr(cell(c0), 'pointerup', { pt: 'touch' });
  G = ms.game;
  check(G.revealed[c0] && !G.first && G.revealed.reduce((a, b) => a + b, 0) >= 9, 'tap reveals and first click opens an area');
  await sleep(50);
  check(/Next move/.test(d.getElementById('nextmove').textContent) && !/—/.test(d.getElementById('nextmove').textContent), 'odds line updated: ' + d.getElementById('nextmove').textContent);
  // long press flags a covered cell
  const cov = [...Array(G.n).keys()].find((i) => !G.revealed[i]);
  ptr(cell(cov), 'pointerdown', { pt: 'touch' }); await sleep(450); ptr(cell(cov), 'pointerup', { pt: 'touch' });
  check(G.flagged[cov] === 1 && !G.revealed[cov], 'hold to flag works on touch');
  ptr(cell(cov), 'pointerdown', { button: 2 });
  check(G.flagged[cov] === 0, 'right-click removes the flag');
  // flag mode switch
  d.getElementById('mflag').click();
  check(d.getElementById('mflag').getAttribute('aria-pressed') === 'true' && d.getElementById('mdig').getAttribute('aria-pressed') === 'false', 'Flag button shows as active');
  ptr(cell(cov), 'pointerdown', { pt: 'touch' }); ptr(cell(cov), 'pointerup', { pt: 'touch' });
  check(G.flagged[cov] === 1, 'Flag button: tap flags');
  ptr(cell(cov), 'pointerdown', { pt: 'touch' }); await sleep(450); ptr(cell(cov), 'pointerup', { pt: 'touch' });
  check(G.flagged[cov] === 1, 'Flag mode: hold does not reveal a flagged cell');
  d.getElementById('mflag').click();
  check(d.getElementById('mflag').getAttribute('aria-pressed') === 'true', 'pressing Flag again keeps flag mode');
  d.getElementById('mdig').click();
  check(d.getElementById('mdig').getAttribute('aria-pressed') === 'true' && d.getElementById('mflag').getAttribute('aria-pressed') === 'false', 'Dig button shows as active');
  ptr(cell(cov), 'pointerdown', { button: 2 });
  // odds overlay
  d.getElementById('showodds').click(); await sleep(30);
  check(d.querySelectorAll('.c.p').length > 0, 'odds overlay shows ' + d.querySelectorAll('.c.p').length + ' cells');
  check(G.oddsUsed === true && /won.t count/.test(d.getElementById('msg').textContent), 'turning odds on marks the game as practice');
  // hint
  d.getElementById('hint').click(); await sleep(30);
  check(G.hint >= 0 && d.querySelector('.c.hint') && /row/.test(d.getElementById('msg').textContent), 'hint highlights a cell: ' + d.getElementById('msg').textContent.slice(0, 80));
  // chord: find a revealed number whose mines are all flagged-able
  const a = ms.game;
  let chordDone = false;
  for (let i = 0; i < a.n && !chordDone; i++) {
    if (!a.revealed[i] || a.num[i] <= 0) continue;
    const nb = []; const r = Math.floor(i / 16), c = i % 16;
    for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) { const nr = r + dr, nc = c + dc; if ((dr || dc) && nr >= 0 && nr < 16 && nc >= 0 && nc < 16) nb.push(nr * 16 + nc); }
    const covered = nb.filter((j) => !a.revealed[j]);
    if (!covered.some((j) => !a.mine[j])) continue;
    for (const j of nb) if (a.mine[j] && !a.flagged[j]) ms.toggleFlag(j);
    const before = a.revealed.reduce((s, v) => s + v, 0);
    ptr(cell(i), 'pointerdown', {}); ptr(cell(i), 'pointerup', {});
    check(a.revealed.reduce((s, v) => s + v, 0) > before && !a.over, 'chording on a satisfied number opens its neighbours');
    chordDone = true;
  }
  // play perfectly to a win without hint -> hint was used, so play a new game for best time
  d.getElementById('face').click(); G = ms.game;
  check(G.first && G.moves.length === 0, 'face starts a new game');
  check(!d.getElementById('showodds').checked && !G.oddsUsed, 'odds switch back off in a new game');
  ms.reveal(0); G = ms.game;
  for (let i = 0; i < G.n; i++) if (!G.mine[i] && !G.revealed[i]) ms.reveal(i);
  check(G.won && /Cleared/.test(d.getElementById('msg').textContent), 'clearing the board wins: ' + d.getElementById('msg').textContent);
  const best = JSON.parse(w.localStorage.getItem('ms-best-v1') || '{}');
  check(best.opus && best.opus.t >= 0, 'best time saved for Opus level');
  check(/no win yet/.test(d.getElementById('best').textContent) && d.getElementById('best').querySelector('b'), 'best times panel shows the time');
  // a win with odds on doesn't set a best time
  const before = JSON.stringify(best);
  d.getElementById('face').click(); G = ms.game;
  ms.reveal(0); G = ms.game;
  d.getElementById('showodds').click(); await sleep(20);
  for (let i = 0; i < G.n; i++) if (!G.mine[i] && !G.revealed[i]) ms.reveal(i);
  check(G.won && /Odds were shown/.test(d.getElementById('msg').textContent) && w.localStorage.getItem('ms-best-v1') === before, 'win with odds on: no best time, says why');
  // difficulty levels
  for (const [id, r, c, m] of [['easy', 9, 9, 10], ['medium', 16, 16, 40], ['hard', 16, 30, 99]]) {
    d.querySelector(`[data-level="${id}"]`).click(); G = ms.game;
    check(G.rows * G.cols === r * c && G.mines === m && d.querySelectorAll('.c').length === r * c, `${id} level ${r}x${c}/${m}`);
  }
  // auto-solve on hard
  d.getElementById('auto').click();
  for (let t = 0; t < 2400 && !ms.game.over; t++) await sleep(50);
  G = ms.game;
  check(G.over, 'auto-solve plays a Hard game to the end: ' + (G.won ? 'won' : 'lost') + ' in ' + G.moves.length + ' moves');
  // analysis dialog
  d.getElementById('analysis').click();
  check(/Game analysis/.test(d.getElementById('dlgbody').textContent) && /Certain moves/.test(d.getElementById('dlgbody').textContent), 'analysis dialog opens');
  d.querySelector('[data-close]').click();
  // custom
  d.querySelector('[data-level="custom"]').click();
  d.getElementById('crows').value = '12'; d.getElementById('ccols').value = '20'; d.getElementById('cmines').value = '300';
  d.getElementById('cform').dispatchEvent(new w.Event('submit', { cancelable: true }));
  check(/1 to 231/.test(d.getElementById('cnote').textContent), 'custom board rejects too many mines');
  d.getElementById('cmines').value = '45';
  d.getElementById('cform').dispatchEvent(new w.Event('submit', { cancelable: true }));
  G = ms.game;
  check(G.rows === 12 && G.cols === 20 && G.mines === 45, 'custom 12x20/45 starts');
  // lose path
  ms.reveal(0); G = ms.game; const mine = G.mine.indexOf(1); ms.reveal(mine);
  check(G.over && !G.won && d.querySelector('.c.boom'), 'hitting a mine ends the game and shows it');
  // keyboard
  d.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'n', bubbles: true }));
  check(ms.game.first && !ms.game.over, 'N starts a new game');
  console.log(errors.length ? 'ERRORS:\n' + errors.join('\n') : 'no page errors');
  process.exit(errors.length ? 1 : 0);
})();
