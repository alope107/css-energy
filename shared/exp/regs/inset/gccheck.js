// gccheck.js page.html — does a forced GC (gc() with --expose-gc) bring the per-frame cost back down? Measures the
// main-thread busy time per frame (trace) after 1 s, after 8 s, then right after window.gc(), and the JS heap.
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const { record } = require('/workspaces/css-energy/shared/js/trace.js');
(async () => {
  const b = await B.launch({ extraArgs: ['--js-flags=--expose-gc'] }); const p = await b.newPage({ viewport: { width: 400, height: 300 } });
  await p.goto(B.fileUrl ? B.fileUrl(process.argv[2]) : 'file://' + require('path').resolve(process.argv[2]));
  const cdp = await p.context().newCDPSession(p);
  const meas = async label => {
    const { events, result: n } = await record(p, { categories: 'toplevel' }, () => p.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now(); (function f() { if (performance.now() - t0 < 1000) { n++; requestAnimationFrame(f); } else r(n); })(); })));
    const M = events.filter(e => e.ph === 'X' && e.name === 'ThreadControllerImpl::RunTask');
    const tids = {}; for (const e of M) tids[e.tid] = (tids[e.tid] || 0) + e.dur; const tid = Object.entries(tids).sort((a, b) => b[1] - a[1])[0][0];
    const busy = M.filter(e => e.tid == tid).reduce((s, e) => s + e.dur, 0) / 1000 / n;
    const h = await cdp.send('Runtime.getHeapUsage');
    console.log(JSON.stringify({ label, frames: n, busyMsPerFrame: +busy.toFixed(2), jsHeapMB: +(h.usedSize / 1e6).toFixed(1), embedderHeapMB: h.embedderHeapUsedSize !== undefined ? +(h.embedderHeapUsedSize / 1e6).toFixed(1) : undefined }));
  };
  await p.waitForTimeout(1000); await meas('after 1 s');
  await p.waitForTimeout(7000); await meas('after 8 s');
  await p.evaluate(() => { gc(); gc(); }); await p.waitForTimeout(200); await meas('after gc()');
  await p.waitForTimeout(5000); await meas('5 s after gc()');
  await b.close();
})();
