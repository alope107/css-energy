// scan.js page.html...: for a page from mkscan.py.
//  START 0 (sweeping forever): passes per frame, ms per pass and per frame over 2 s (only two forced style reads, at
//    the ends); then 40 samples of the rows' sentinels against the column the counter names (the clock's check); with
//    LATCH, every cell's held width against the text after the sweeps.
//  START > 0 (one sweep): the sweep's time and frames (a timer polls the counter every 4 ms: each poll forces a style
//    update, so the times are rough), then every cell against the text: the latch's check, from one sweep alone.
const { path, FIZZ, launch, fileUrl, code } = require('./common.js');
const cellsWrong = got => { let bad = 0; const cols = {};
  for (let k = 0; k < FIZZ.length; k++) for (let j = 0; j < 64; j++) if (got[k * 64 + j] !== code(FIZZ[k], j)) { bad++; cols[j] = (cols[j] || 0) + 1; }
  return `cells wrong ${bad}/${FIZZ.length * 64}` + (bad ? ` (by column ${JSON.stringify(cols)})` : ''); };
const readCells = p => p.evaluate(() => { const a = []; document.querySelectorAll('.c').forEach(e => { a[+e.dataset.k * 64 + +e.dataset.j] = Math.round(e.getBoundingClientRect().width); }); return a; });
(async () => {
  const b = await launch();
  for (const f of process.argv.slice(2)) {
    const p = await b.newPage(); await p.goto(fileUrl(f)); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(300);
    const end = +(await p.evaluate(() => document.getElementById('top').dataset.end)), latch = await p.evaluate(() => !!document.querySelector('.c'));
    if (!end) {
      const r = await p.evaluate(() => new Promise(res => {
        const n = () => +getComputedStyle(document.getElementById('top')).getPropertyValue('--n');
        const n0 = n(); let fr = 0; const t0 = performance.now();
        const tick = () => { fr++; if (performance.now() - t0 < 2000) requestAnimationFrame(tick); else { const dt = performance.now() - t0, n1 = n();
          res({ passesPerFrame: +((n1 - n0) / fr).toFixed(1), msPerFrame: +(dt / fr).toFixed(1), msPerPass: +(dt / (n1 - n0)).toFixed(2) }); } };
        requestAnimationFrame(tick); }));
      let ok = 0, lagged = 0, other = 0;
      for (let i = 0; i < 40; i++) {
        await p.waitForTimeout(37);
        const s = await p.evaluate(() => ({ col: +getComputedStyle(document.getElementById('top')).getPropertyValue('--col'), w: [...document.querySelectorAll('.s')].map(e => e.offsetWidth) }));
        const eq = c => FIZZ.every((l, k) => code(l, ((c % 64) + 64) % 64) === s.w[k]);
        if (eq(s.col)) ok++; else if (eq(s.col - 1)) lagged++; else other++;
      }
      console.log(path.basename(f).padEnd(22), JSON.stringify(r), `rows read the counter's column: ${ok}/40 (a column late ${lagged}, other ${other})` + (latch ? '; ' + cellsWrong(await readCells(p)) : ''));
    } else {
      const t = await p.evaluate(end => new Promise(res => {
        const n = () => +getComputedStyle(document.getElementById('top')).getPropertyValue('--n'), start = end - 64 * 0;   // (start found below)
        let tA = null; const t0 = performance.now(); let frames = 0, lastF = 0;
        const fcount = () => { frames++; requestAnimationFrame(fcount); }; requestAnimationFrame(fcount);
        const poll = () => { const v = n(), now = performance.now(), s = +document.getElementById('top').dataset.start;
          if (tA === null && v >= s) { tA = now; lastF = frames; }
          if (tA !== null && v >= end) res({ ms: +(now - tA).toFixed(0), frames: frames - lastF });
          else if (now - t0 > 30000) res({ timeout: true }); else setTimeout(poll, 4); };
        poll(); }), end);
      await p.waitForTimeout(300);
      console.log(path.basename(f).padEnd(22), `one sweep: ~${t.ms} ms, ${t.frames} frames; ` + cellsWrong(await readCells(p)));
    }
    await p.close();
  }
  await b.close();
})();
