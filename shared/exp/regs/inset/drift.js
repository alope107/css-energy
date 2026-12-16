// drift.js page.html [secs=60] [every=6] — per-frame main-thread busy ms (1 s trace) and the embedder (Oilpan) heap
// every `every` s while the page runs: does the cost grow between garbage collections? No script beyond the probes.
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const { record } = require('/workspaces/css-energy/shared/js/trace.js');
(async () => {
  const [pg, secs = '60', every = '6'] = process.argv.slice(2);
  const b = await B.launch(); const p = await b.newPage({ viewport: { width: 400, height: 300 } });
  await p.goto('file://' + require('path').resolve(pg));
  const cdp = await p.context().newCDPSession(p);
  const out = []; const t0 = Date.now();
  while ((Date.now() - t0) / 1000 < +secs) {
    await p.waitForTimeout(+every * 1000 - 1000);
    const { events, result: n } = await record(p, { categories: 'toplevel,devtools.timeline' }, () => p.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now(); (function f() { if (performance.now() - t0 < 1000) { n++; requestAnimationFrame(f); } else r(n); })(); })));
    const X = events.filter(e => e.ph === 'X' && e.dur); const tt = {};
    for (const e of X) if (e.name === 'UpdateLayoutTree') tt[e.tid] = (tt[e.tid] || 0) + 1;
    const tid = +Object.entries(tt).sort((a, b) => b[1] - a[1])[0][0];
    const busy = X.filter(e => e.tid === tid && e.name === 'ThreadControllerImpl::RunTask').reduce((s, e) => s + e.dur, 0) / 1000 / n;
    const h = await cdp.send('Runtime.getHeapUsage');
    out.push(`${((Date.now() - t0) / 1000).toFixed(0)}s ${busy.toFixed(1)}ms ${(h.embedderHeapUsedSize / 1e6).toFixed(0)}MB`);
  }
  console.log(require('path').basename(pg) + ': ' + out.join(' | '));
  await b.close();
})();
