// e2e.js — end-to-end test of the paint site with real mouse input, in headless Chromium (~40 s; most of it four loads).
//
//   node tools/e2e.js [seed] [site]          (site defaults to paint/site)
//
// Starts serve.js, opens a fresh persistent profile, and checks the canvas the user sees (each cell's .px: the
// colour painted in this page, else the colour read, else blank) after: clicks, drags, fast strokes that jump cells
// between frames (each must paint the whole line), a turning stroke streamed like a real mouse (the "hunks" of
// 2026-10-23: chords and fans from a stale previous point), changes of one cell past what one writer document holds, a
// palette change, reload, repainting cells read back, a reload, and a browser restart. Before
// each reload it waits until every painted cell's writer has finished its current write (what the spinner shows).
// Prints `PASS check: detail` or `FAIL check: detail` per check, then `PASS n/n` or `FAIL k of n: checks`
// (../../shared/js/verdict.js); exit 1 on a failure, 2 if the harness crashed.
const path = require('path');
const V = require('../../shared/js/verdict.js')();
const { PAINT, serveH2, profileDir, sleep, writerOf, waitWrites, readsOver } = require('./lib.js');
const { stream, frames, latched } = require('./strokes.js');

// The canvas's size, read from the page; the strokes below are written for 24x20 and scaled to it (at()). `where`: the centres of
// the cells and of the palette's colours, the same in every load.
let N, W, H, cellPx, where;
const CELL = 22;                                                // a cell's px before the page's scale: the writers' size
const at = ([r, c]) => [Math.round(r * (H - 1) / 19), Math.round(c * (W - 1) / 23)];
async function size(pg) {
  [N, W, cellPx] = await pg.evaluate(() => [document.querySelectorAll('.c').length, document.querySelectorAll('.c.y0').length,
    document.querySelector('.c').getBoundingClientRect().width]);
  H = N / W;
  where = await pg.evaluate(() => ['.c', '.pal label'].map(s => [...document.querySelectorAll(s)].map(e => { const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; })));
}
const seed = +(process.argv[2] || 7);
const site = process.argv[3] || path.join(PAINT, 'site');
let rnd = seed >>> 0 || 1;                                      // xorshift32: reproducible cells and colours
const rand = n => { rnd ^= rnd << 13; rnd >>>= 0; rnd ^= rnd >>> 17; rnd ^= rnd << 5; rnd >>>= 0; return rnd % n; };

// The colour index each cell shows (-1: blank, the checkerboard).
const PALETTE_INDEX = `(sel) => {
  const pal = [...Array(16)].map((_, v) => { const d = document.createElement('div'); d.style.background = 'var(--p' + v + ')';
    document.body.append(d); const c = getComputedStyle(d).backgroundColor; d.remove(); return c; });
  return [...document.querySelectorAll(sel)].map(e => { const bg = getComputedStyle(e).backgroundColor;
    const i = pal.indexOf(bg); return i >= 0 ? i : bg === 'rgba(0, 0, 0, 0)' ? -1 : -8; });
}`;
const state = pg => pg.evaluate(`(${PALETTE_INDEX})('.c .px')`);

async function check(pg, want, label, tmax = 90) {
  const t0 = Date.now();
  for (;;) {
    const got = await state(pg);
    const bad = [...Array(N).keys()].filter(k => got[k] !== want[k]);
    if (!bad.length || Date.now() - t0 > tmax * 1000) {
      V.ok(label, !bad.length, `mismatches ${bad.length}` + (bad.length ? ` (cell ${bad[0]}: got ${got[bad[0]]}, want ${want[bad[0]]})` : ''));
      return;
    }
    await sleep(250);
  }
}

const centre = (pg, k) => where[0][k];
const pick = (pg, col) => pg.mouse.click(...where[1][col]);

async function paint(pg, k, col) {
  await pick(pg, col);
  const [x, y] = await centre(pg, k);
  await pg.mouse.click(x, y);
}

// One stroke through the centres of cells ks, in order, with the button held.
async function drag(pg, ks, col) {
  await pick(pg, col);
  const [x, y] = await centre(pg, ks[0]);
  await pg.mouse.move(x, y); await pg.mouse.down();
  for (const k of ks.slice(1)) { const [a, b] = await centre(pg, k); await pg.mouse.move(a, b, { steps: 3 }); }
  await pg.mouse.up(); await pg.mouse.move(2, 2);
}

// A fast stroke: the button held through samples (row, column), each once the page has taken in the last (latched), so
// the pointer jumps cells between frames. Returns the cells the page should paint: the line between consecutive samples, one cell per step
// along the major axis, the nearest (rounding half up, as CSS round() does).
async function fastStroke(pg, pts, col) {
  await pick(pg, col);
  const P = []; for (const [r, q] of pts) P.push(await centre(pg, r * W + q));
  await pg.mouse.move(...P[0]); await pg.mouse.down(); await frames(pg, 2, 40);
  for (const p of P.slice(1)) { await pg.mouse.move(...p); await latched(pg, 40); }
  await pg.mouse.up(); await pg.mouse.move(2, 2);
  const cells = new Set([pts[0][0] * W + pts[0][1]]);
  for (let i = 1; i < pts.length; i++) {
    const [sy, sx] = pts[i - 1], [qy, qx] = pts[i], dx = qx - sx, dy = qy - sy;
    if (Math.abs(dx) >= Math.abs(dy)) for (let c = Math.min(sx, qx); c <= Math.max(sx, qx); c++) cells.add(Math.round(sy + (c - sx) * dy / (dx || 1)) * W + c);
    else for (let r = Math.min(sy, qy); r <= Math.max(sy, qy); r++) cells.add(r * W + Math.round(sx + (r - sy) * dx / dy));
  }
  return cells;
}

// A stroke through (row, column) points, streamed like a real mouse at up to 1.1 cells per 60 Hz frame and never more
// than a cell past what the page has drawn (strokes.js). Returns how many frames saw it move.
async function streamStroke(pg, pts, col) {
  await pick(pg, col);
  const P = []; for (const [r, q] of pts) P.push(await centre(pg, r * W + q));
  const cdp = await pg.context().newCDPSession(pg), n = await stream(cdp, P, { speed: 1.1 * cellPx / 16.7, lead: cellPx });
  await cdp.detach(); await pg.mouse.move(2, 2); await frames(pg, 2, 300);
  return n;
}
// Distance in cells from cell k's centre to the polyline through (row, column) points.
function distToPath(k, pts) {
  const y = (k / W) | 0, x = k % W; let best = Infinity;
  for (let i = 1; i < pts.length; i++) {
    const [ay, ax] = pts[i - 1], [by, bx] = pts[i], dy = by - ay, dx = bx - ax;
    const t = dy || dx ? Math.max(0, Math.min(1, ((y - ay) * dy + (x - ax) * dx) / (dy * dy + dx * dx))) : 0;
    best = Math.min(best, Math.hypot(y - ay - t * dy, x - ax - t * dx));
  }
  return best;
}

// A pending write: the cell's latch and slot in the page, and each of its writers' size and loads.
async function explain(pg, k) {
  const u = await pg.evaluate(k => { const s = getComputedStyle(document.querySelectorAll('.u')[k]);
    return ['L', 'W', 'g', 'ws', 'wj'].map(n => `${n}=${s.getPropertyValue('--' + n)}`).join(' '); }, k);
  console.log(`     cell ${k}: ${u}`);
  const f = await writerOf(pg, k);
  if (!f) return console.log('     no writer shown');
  const r = await f.evaluate(() => [innerWidth, innerHeight, performance.getEntriesByType('resource')
    .map(e => `${e.name.replace(/.*\/d\//, '')}:${e.responseEnd ? Math.round(e.responseEnd) : 'open'}`).join(' '),
    getComputedStyle(document.querySelector('.w')).content.replace(/.*\/d\//, '').replace(/"?\)$/, '')]);
  console.log(`     writer ${r[0]}x${r[1]}: ${r[2] || 'no loads'}; its style asks for ${r[3]}`);
}
// Waits until every cell in `cells` has finished its write, then 500 ms more: a reload ~50 ms after the last write
// finished once read two of three repainted cells' old colours (1 run in ~12; the browser restart after read the new
// ones), so a dictionary seems to become readable a little after its response is complete.
async function saved(pg, cells, label) {
  const { pending, s } = await waitWrites(pg, cells);
  V.ok(label, !pending.length, `${cells.size} writes done in ${s.toFixed(1)} s` + (pending.length ? `, ${pending.length} pending (cell ${pending[0]})` : ''));
  for (const k of pending.slice(0, 3)) await explain(pg, k);
  await sleep(500);
}

(async () => {
  const srv = await serveH2(site);
  const prof = await profileDir();
  const opts = { viewport: { width: 700, height: 760 }, extraArgs: srv.args };
  try {
    let c = await prof.ctx(opts), pg = c.pages()[0] || await c.newPage();
    const U = srv.base + '/';
    // (the reads over before the first write, which would wait behind them)
    let t = Date.now(); const over = readsOver(pg); await pg.goto(U, { timeout: 300000 }); await over();
    console.log(`page loaded in ${((Date.now() - t) / 1000).toFixed(1)} s, ${pg.mainFrame().childFrames().length} frames`);
    await size(pg); console.log(`canvas ${W}x${H}, cells ${cellPx.toFixed(1)} px on screen`);
    const want = Array(N).fill(-1);
    await check(pg, want, 'fresh profile: every cell blank');
    // (until 2026-12-23 an invisible sentinel lay over the last column's right 8 px, and a press there did nothing. 2 px in: a scaled
    // canvas starts at a fraction of a px, and Chrome's hit test is up to one off there)
    const covered = await pg.evaluate(() => [...document.querySelectorAll('.c')].flatMap((e, k) => { const b = e.getBoundingClientRect();
      return [[b.left + 2, b.top + 2], [b.right - 2, b.bottom - 2]].some(([x, y]) => document.elementFromPoint(x, y)?.closest('.c') !== e) ? [k] : []; }));
    V.ok('every cell takes the pointer up to its edges', !covered.length, `${N - covered.length} of ${N}` + (covered.length ? ` (cell ${covered[0]} doesn't)` : ''));

    let painted = new Set();
    const cells = new Set(); while (cells.size < 40) cells.add(rand(N));
    for (const k of cells) { const col = rand(16); await paint(pg, k, col); want[k] = col; painted.add(k); }
    // Past the first writer's 64 slots, and 5 more. A change takes 1.25 slots or more, the longer the frames the more, and
    // a cell has 192 a page load: 60 changes at 250 ms a frame took 202, and the last was never written.
    const writer = () => pg.evaluate(() => +getComputedStyle(document.querySelectorAll('.u')[123]).getPropertyValue('--wj'));
    let changes = 0;
    for (let more = 5; more > 0 && changes < 100; changes++) {
      const col = (changes * 7) % 16; await paint(pg, 123, col); want[123] = col;
      if (await writer() >= 1) more--;
    }
    painted.add(123);
    const line = (a, b) => { const [[r, c], [y, x]] = [at(a), at(b)], n = Math.max(y - r, x - c);    // along a row or column
      return [...Array(n + 1).keys()].map(i => (r + Math.sign(y - r) * i) * W + c + Math.sign(x - c) * i); };
    const row = line([5, 3], [5, 15]), col = line([8, 20], [15, 20]);
    await drag(pg, row, 12); for (const k of row) { want[k] = 12; painted.add(k); }
    await drag(pg, col.slice().reverse(), 2); for (const k of col) { want[k] = 2; painted.add(k); }
    for (const [pts, col] of [[[[0, 1], [0, 7], [0, 13], [0, 19]], 6],                     // 6 cells per frame
      [[[17, 0], [12, 5], [7, 10]], 9],                                                        // diagonal
      [[[1, 22], [4, 16], [7, 22], [10, 16]], 13]])                                             // slope 1/2 zigzag
      for (const k of await fastStroke(pg, pts.map(at), col)) { want[k] = col; painted.add(k); }
    await pg.mouse.move(2, 2); await sleep(500);
    await check(pg, want, `40 clicks, cell 123 changed ${changes} times, two drags, three fast strokes (shown at once)`, 5);
    // A stroke that turns, streamed like a real mouse, a cell a frame at most however long the frames are. The line must
    // stay near the path and reach its corners (a stale previous point drew chords and fans from the stroke's start:
    // "hunks", every time). It is drawn from points 1-2 frames apart, so a corner may be cut by a cell or so.
    await saved(pg, painted, 'writes before the streamed stroke');
    {
      const pts = [[12, 1], [12, 14], [19, 14], [13, 1]].map(at), col = 14, before = await state(pg);
      const n = await streamStroke(pg, pts, col);
      const after = await state(pg), near = (k, d = 1.5) => distToPath(k, pts) <= d;
      const newCells = [...Array(N).keys()].filter(k => after[k] === col && before[k] !== col);
      const far = newCells.filter(k => !near(k));
      const corners = pts.filter(([r, c]) => ![...Array(N).keys()].some(k => after[k] === col
        && Math.max(Math.abs(((k / W) | 0) - r), Math.abs(k % W - c)) <= 2));
      const ok = !far.length && !corners.length && newCells.length >= 25 * W / 24;
      for (const k of newCells) { want[k] = col; painted.add(k); }
      V.ok('stroke with turns (streamed)', ok, `${newCells.length} cells, ${far.length} off the path` +
        (far.length ? ` (cell ${far[0]})` : '') + `, ${corners.length} corners missed, in ${n} frames`);
      if (!ok) for (let r = at([11, 0])[0]; r < H; r++) console.log(`     ${String(r).padStart(2)} ` + [...Array(W).keys()].map(c => {
        const k = r * W + c; return newCells.includes(k) ? (near(k) ? 'o' : 'X') : distToPath(k, pts) < 0.5 ? '-' : '.'; }).join(''));
    }
    const wj = await writer();
    V.ok('cell 123 moved on to another writer', wj >= 1, `writer ${wj}`);
    await pick(pg, 3); await frames(pg, 3); await check(pg, want, 'palette change repaints nothing', 5);
    await saved(pg, painted, 'every painted cell written');
    await pg.reload({ timeout: 300000 }); await check(pg, want, 'reload: read back from the dictionaries');

    // Cells that were read back, repainted (one with the colour it already holds) and one changed twice.
    painted = new Set();
    const [a, b, c1] = [...Array(N).keys()].filter(k => want[k] >= 0);
    const ca = want[a] !== 11 ? 11 : 10;
    await paint(pg, a, ca); want[a] = ca;
    await paint(pg, b, want[b]);
    const u = want[c1] !== 3 ? 3 : 5, w = u !== 4 ? 4 : 6;
    await paint(pg, c1, u); await paint(pg, c1, w); want[c1] = w;
    // and a blank cell changed twice in a row, the last before the reload, which comes as soon as the writes are done
    const fast = [...Array(N).keys()].find(k => want[k] === -1);
    await paint(pg, fast, 9); await paint(pg, fast, 2); want[fast] = 2;
    for (const k of [a, b, c1, fast]) painted.add(k);
    await check(pg, want, 'repaint three cells read back and a new one twice', 5);
    await saved(pg, painted, 'repaints written');
    await pg.reload({ timeout: 300000 }); await check(pg, want, 'repaints persisted: reload');

    await c.close(); c = await prof.ctx(opts); pg = c.pages()[0] || await c.newPage();
    await pg.goto(U, { timeout: 300000 }); await check(pg, want, 'browser restart');
    await c.close();
  } finally { srv.stop(); prof.remove(); }
})().then(V.done, V.crash);
