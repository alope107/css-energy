// touch.js (harness only): two-finger CDP touches on touch.html's resize grips; logs every inline-size write
// (a MutationObserver: one record per Resize call), per finger move, and frames.
// node experiments/resize-look/touch.js [variant]   variant: '' | pan | two | slider
const B = require('../../../shared/js/browser.js').profile('physics');
const V = process.argv[2] || '';
(async () => {
  const b = await B.launch({ignoreDefaultArgs: ['--hide-scrollbars']});
  const ctx = await b.newContext({viewport: {width: 800, height: 400}, hasTouch: true, isMobile: true, deviceScaleFactor: 2});
  const p = await ctx.newPage();
  await p.goto('file://' + __dirname + '/touch.html' + (V ? '#' + V : ''));
  const cdp = await ctx.newCDPSession(p);
  await p.evaluate(() => {
    window.log = []; const t0 = performance.now();
    const mo = new MutationObserver(rs => { const now = Math.round(performance.now() - t0); for (let i = 0; i < rs.length; i++) { const nx = i + 1 < rs.length && rs[i+1].target === rs[i].target ? rs[i+1].oldValue : rs[i].target.getAttribute('style'); log.push([now, rs[i].target.id, nx]); } });
    for (const g of document.querySelectorAll('.g')) mo.observe(g, {attributes: true, attributeOldValue: true, attributeFilter: ['style']});
    // synchronous view of each write: a resize writes inline style then lays out; MutationObserver batches per task,
    // so also count writes in the same task via a microtask-free check of offsetWidth at record time is not possible: records keep order
    document.getElementById('pad').addEventListener('input', e => log.push([Math.round(performance.now() - t0), 'pad', e.target.value]));
    for (const t of ['pointermove','pointerdown','pointerup','pointercancel','touchstart','touchend']) document.addEventListener(t, e => log.push([Math.round(performance.now() - t0), t, e.pointerId ?? [...e.changedTouches].map(x => x.identifier).join(','), e.target.id || e.target.nodeName]), {passive: true});
    window.frames_ = 0; (function f() { frames_++; requestAnimationFrame(f); })();
  });
  const pts = {};
  const send = (type, list) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: list.map(id => ({x: pts[id][0], y: pts[id][1], id, radiusX: 5, radiusY: 5, force: 1}))});
  const down = async (id, x, y) => { pts[id] = [x, y]; await send('touchStart', [id]); };
  const up = async (id) => { await send('touchEnd', [id]); delete pts[id]; };
  const move = async (moves) => { for (const [id, dx, dy] of moves) { pts[id][0] += dx; pts[id][1] += dy; } await send('touchMove', Object.keys(pts).map(Number)); };
  const dump = async (label) => { const l = await p.evaluate(() => log.splice(0)); console.log('--', label, l.length, 'writes'); for (const r of l) console.log('  ', r.join(' ')); };
  const wait = ms => p.waitForTimeout(ms);

  // 1: one finger (A, left half) drags right 10 x 10 px, one move per 16 ms
  await down(1, 200, 250); await wait(50);
  for (let i = 0; i < 10; i++) { await move([[1, 10, 0]]); await wait(16); }
  await wait(100); await dump('A alone: 10 moves of +10x');
  // 2: B (right half) lands while A is down; moves A only, then B only, then both in one event
  await down(2, 600, 250); await wait(50); await dump('B down');
  for (let i = 0; i < 3; i++) { await move([[1, 0, 10]]); await wait(16); } await wait(50); await dump('A moves +10y x3 (B is the last down)');
  for (let i = 0; i < 3; i++) { await move([[2, 0, -10]]); await wait(16); } await wait(50); await dump('B moves -10y x3');
  for (let i = 0; i < 3; i++) { await move([[1, 5, 0], [2, -5, 0]]); await wait(16); } await wait(50); await dump('both move in one event x3 (A +5x, B -5x)');
  // 3: B lifts; A moves on
  await up(2); await wait(50); await dump('B up');
  for (let i = 0; i < 3; i++) { await move([[1, 10, 0]]); await wait(16); } await wait(50); await dump('A moves after B lifted');
  await down(2, 600, 250); await wait(50); await dump('B down again');
  for (let i = 0; i < 2; i++) { await move([[2, 0, 10]]); await wait(16); } await wait(50); await dump('B moves +10y');
  await up(1); await wait(50); await dump('A up (B still down)');
  for (let i = 0; i < 3; i++) { await move([[2, 10, 0]]); await wait(16); } await wait(50); await dump('B moves +10x after A lifted');
  await up(2); await wait(50); await dump('B up');
  // 4: rate: one finger, moves every 8 ms for 600 ms, beyond slop: count writes (throttled = ~1 per 200 ms)
  await down(3, 200, 200); await wait(30);
  const n0 = await p.evaluate(() => frames_);
  for (let i = 0; i < 75; i++) { await move([[3, 2, 1]]); await wait(8); }
  const n1 = await p.evaluate(() => frames_);
  const l = await p.evaluate(() => log.splice(0)); console.log('-- rate: 75 moves over ~600 ms ->', l.length, 'writes,', n1 - n0, 'frames; last', JSON.stringify(l.slice(-1)));
  await up(3);
  await b.close();
})();
