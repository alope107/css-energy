// touch.js — painting with a finger on a phone-sized touch screen, in headless Chromium (~25 s).
//
//   node tools/touch.js [site]               (site defaults to paint/site)
//
// Real touch gestures (CDP Input.dispatchTouchEvent goes through Chromium's gesture recognizer: touch slop, scroll
// latching, flings), as tools/touchcheck.js does in css-physics. Each stroke must paint a continuous line (8-connected)
// from the cell it started on, of about the path's length, within a cell of the path, and leave every handle back at
// rest and the page unscrolled:
//   drag    touch, rest 150 ms (show-press), drag 6 cells right, hold, lift
//   quick   touch and drag 5 cells down at once, lift while moving (no :hover ever arrives; may fling)
//   back    drag 4 cells right and back again
//   fast    a diagonal in jumps of 4 cells, each once the page has taken in the last (strokes.js),
//           then rest 300 ms, lift: that must draw nothing
//   rapid   five strokes 100 ms apart, each above the last: every one is painted
//   tap     one cell
// then reloads and reads the strokes back. A stroke trails the finger by the touch slop (here ~15 px, about a cell),
// so it may end a cell short, or sit a cell off the path, in the stroke's first direction. Prints `PASS check: …` or
// `FAIL check: …` per check, then `PASS n/n` or `FAIL k of n: checks` (../../shared/js/verdict.js); exit 1 on a
// failure, 2 if the harness crashed.
const path = require('path');
const { PAINT, serveH2, profileDir, sleep, waitWrites } = require('./lib.js');
const { frames, latched } = require('./strokes.js');

let N, W;                                   // the canvas's size, read from the page
const site = process.argv[2] || path.join(PAINT, 'site');
const { PHONE: VIEW, fingers } = require('../../shared/js/touch.js');
const PALETTE_INDEX = `(() => {
  const pal = [...Array(16)].map((_, v) => { const d = document.createElement('div'); d.style.background = 'var(--p' + v + ')';
    document.body.append(d); const c = getComputedStyle(d).backgroundColor; d.remove(); return c; });
  return [...document.querySelectorAll('.c .px')].map(e => { const bg = getComputedStyle(e).backgroundColor;
    const i = pal.indexOf(bg); return i >= 0 ? i : bg === 'rgba(0, 0, 0, 0)' ? -1 : -8; }); })()`;

const V = require('../../shared/js/verdict.js')();
const note = (ok, name, detail) => V.ok(name, ok, detail);

(async () => {
  const srv = await serveH2(site);
  const prof = await profileDir();
  try {
    let c = await prof.ctx({ ...VIEW, extraArgs: srv.args }), pg = c.pages()[0] || await c.newPage();
    // (the page's width in every frame until it has loaded: the box around the canvas is widest before the first reads are back, build.py GATES)
    await pg.addInitScript(() => { window.widest = 0; const f = () => { if (document.querySelector('.wrap')) window.widest = Math.max(window.widest, innerWidth);
      if (document.readyState !== 'complete') requestAnimationFrame(f); }; f(); });
    await pg.goto(srv.base + '/', { timeout: 300000 });
    const wide = await pg.evaluate(() => [window.widest, screen.width]);
    note(wide[0] === wide[1], 'the page is never wider than the screen', wide.join(' px on ') + ' px');
    [N, W] = await pg.evaluate(() => [document.querySelectorAll('.c').length, document.querySelectorAll('.c.y0').length]);
    const cdp = await c.newCDPSession(pg);
    const T = fingers(cdp).one;
    const box = k => pg.evaluate(k => { const b = document.querySelectorAll('.c')[k].getBoundingClientRect();
      return [b.x + b.width / 2, b.y + b.height / 2, b.width]; }, k);
    const [, , cw] = await box(0);
    note(await pg.evaluate(() => getComputedStyle(document.querySelector('.hd')).display === 'block'),
      'touch handles on a coarse pointer', `cells ${cw.toFixed(1)} px on screen`);

    let shown = await pg.evaluate(PALETTE_INDEX);
    const want = shown.slice();
    // touch cell k, rest `pre` ms, then visit the cells `pts` ([row, column] offsets from k), `gap` ms apart, or
    // with `jumps` each once the page has taken in the last; rest, lift
    async function gesture(label, k, col, pts, pre, post, gap = 16, jumps = false) {
      await pg.locator(`label[for=pc${col}]`).tap(); await sleep(200);
      const [x, y] = await box(k);
      const s0 = await pg.evaluate(() => scrollY);
      await T('touchStart', x, y); await sleep(pre);
      for (const [r, q] of pts) { await T('touchMove', x + q * cw, y + r * cw); await (jumps ? latched(pg, gap) : sleep(gap)); }
      await sleep(post);
      // a jumping stroke is judged with the finger down, then the lift
      const held = jumps && await pg.evaluate(PALETTE_INDEX);
      await T('touchEnd'); await frames(pg, 2, 600);
      const end = await pg.evaluate(PALETTE_INDEX), now = held || end;
      const changed = new Set([...Array(N).keys()].filter(i => now[i] !== shown[i]));
      // the path: the cells on the lines between the samples, from the start cell
      const ideal = new Set([k]); let [pr, pq] = [0, 0];
      for (const [r, q] of pts.map(([r, q]) => [Math.round(r), Math.round(q)])) {
        const n = Math.max(Math.abs(r - pr), Math.abs(q - pq));
        for (let i = 1; i <= n; i++) ideal.add(k + Math.round(pr + (r - pr) * i / n) * W + Math.round(pq + (q - pq) * i / n));
        [pr, pq] = [r, q];
      }
      const near = i => [...ideal].some(j => Math.abs(((i / W) | 0) - ((j / W) | 0)) <= 1 && Math.abs(i % W - j % W) <= 1);
      const seen = new Set([k]), todo = [k];                      // the 8-connected component of the start cell
      while (todo.length) { const i = todo.pop();
        for (const j of changed) if (!seen.has(j) && Math.abs(((i / W) | 0) - ((j / W) | 0)) <= 1 && Math.abs(i % W - j % W) <= 1) { seen.add(j); todo.push(j); } }
      const far = [...changed].filter(i => !near(i)), apart = [...changed].filter(i => !seen.has(i));
      const ok = now[k] === col && [...changed].every(i => now[i] === col) && !far.length && !apart.length && changed.size >= ideal.size - 1;
      note(ok, label, `${changed.size} cells painted for a path of ${ideal.size}, start ${now[k] === col ? 'painted' : 'NOT painted'}, ` +
        `${far.length} off the path, ${apart.length} not connected` + (far.length ? ` (cell ${far[0]})` : apart.length ? ` (cell ${apart[0]})` : ''));
      const rest = await pg.evaluate(() => [[...document.querySelectorAll('.hd')].filter(h => h.scrollLeft !== 3000 || h.scrollTop !== 3000).length,
        getComputedStyle(document.querySelector('.grid')).getPropertyValue('--held'), scrollY]);
      note(rest[0] === 0 && rest[1] === '0' && rest[2] === s0, `${label}: at rest after`, `handles off rest ${rest[0]}, held ${rest[1]}, page scroll ${s0} -> ${rest[2]}`);
      for (let i = 0; i < N; i++) if (end[i] !== shown[i]) want[i] = end[i];
      // a handle once glided back to rest when a finger lifted after a pause, and drew a line to the stroke's start: a
      // straight stroke hides it
      const more = [...Array(N).keys()].filter(i => end[i] !== now[i]);
      if (jumps) note(!more.length, `${label}: lifting draws nothing`, `${more.length} more cells after ${post} ms at rest` + (more.length ? ` (cell ${more[0]})` : ''));
      shown = end;
    }
    const line = (r, q, n) => [...Array(n).keys()].map(i => [r * (i + 1) / n, q * (i + 1) / n]);
    await gesture('drag', 3 * W + 2, 5, line(0, 6, 14), 150, 300);
    await gesture('quick', 8 * W + 4, 9, line(5, 0, 10), 0, 0);
    await gesture('back', 12 * W + 10, 11, [...line(0, 4, 10), ...line(0, 4, 10).reverse().slice(1), [0, 0]], 100, 100);
    await gesture('fast', (W < 23 ? 3 * W + 5 : 5 * W + 14), 3, [[4, 4], [8, 8], [12, 8]], 120, 300, 34, true);
    // strokes in quick succession, each above the last: the last one's handle, still off rest and later in the document,
    // once kept the drag, and a stroke painted only the cell the finger came down on
    {
      const col = 7, rows = [18, 16, 14, 12, 10].map(r => r - (W < 23 ? 4 : 0)), q0 = 3, len = 12;
      await pg.locator(`label[for=pc${col}]`).tap(); await sleep(200);
      const at = []; for (const r of rows) at.push(await box(r * W + q0));
      for (const [x, y] of at) {
        await T('touchStart', x, y); await sleep(30);
        for (let i = 1; i <= 25; i++) { await T('touchMove', x + len * cw * i / 25, y); await frames(pg, 1); }      // (a move a frame, however long)
        await T('touchEnd'); await sleep(100);
      }
      await frames(pg, 3, 800);
      const now = await pg.evaluate(PALETTE_INDEX), changed = [...Array(N).keys()].filter(i => now[i] !== shown[i]);
      const per = rows.map(r => changed.filter(i => (i / W | 0) === r).length), far = changed.filter(i => !rows.includes(i / W | 0));
      note(per.every(n => n >= len) && !far.length, 'rapid: strokes 100 ms apart', `${per.join(', ')} cells of ${len + 1}, ${far.length} elsewhere`);
      for (const i of changed) want[i] = now[i];
      shown = now;
    }
    await pg.locator('label[for=pc14]').tap(); await sleep(200);
    const tk = W < 23 ? 14 * W + 2 : 16 * W + 20, [tx, ty] = await box(tk); await pg.touchscreen.tap(tx, ty); await sleep(600);
    const now = await pg.evaluate(PALETTE_INDEX);
    const changed = [...Array(N).keys()].filter(i => now[i] !== shown[i]);
    note(changed.length === 1 && now[tk] === 14, 'tap', `${changed.length} cell(s) changed` + (now[tk] === 14 ? '' : `, tapped cell shows ${now[tk]}`));
    want[tk] = now[tk];

    const painted = [...Array(N).keys()].filter(i => want[i] >= 0), { pending, s } = await waitWrites(pg, painted);
    note(!pending.length, 'writes done', `${painted.length} writes done in ${s.toFixed(1)} s` + (pending.length ? `, ${pending.length} pending (cell ${pending[0]})` : ''));
    await pg.reload({ timeout: 300000 });
    const t0 = Date.now(); let got;
    do { await sleep(250); got = await pg.evaluate(PALETTE_INDEX); } while (got.some((v, i) => v !== want[i]) && Date.now() - t0 < 90000);
    const bad = [...Array(N).keys()].filter(i => got[i] !== want[i]);
    note(!bad.length, 'reload: the strokes read back', `${want.filter(v => v >= 0).length} cells, mismatches ${bad.length}`);
    await c.close();
  } finally { srv.stop(); prof.remove(); }
})().then(V.done, V.crash);
