// cost.js [-r rounds=4] [-w warmMs=1200] [-t traceMs=1500] [-s] a.html b.html … — interleaved per-frame cost of gen.py
// pages in one browser: each round opens every page in turn (order rotated each round), lets it run warmMs, traces
// traceMs (rAF loop counting frames, no style reads), closes it. Per page: medians over rounds of
//   busy   main-thread ms per frame (top-level tasks: everything, GC included)
//   style  UpdateLayoutTree ms per frame, layout: Layout ms per frame, anim: animation/timeline events (self) per frame
//   ppf    clock passes per frame (--kc advance / frames: 2 = every pass stepped)
// and the per-round ratio of busy to the first page. -s prints the top self-time events of the last round per page.
// Pin it: taskset -c <cpus> node cost.js …
const path = require('path');
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const { record, selfTime, median, quantile } = require('/workspaces/css-energy/shared/js/trace.js');
const args = process.argv.slice(2); let rounds = 4, warm = 1200, tms = 1500, showSelf = false; const pages = [];
for (let i = 0; i < args.length; i++) {
  if (args[i] === '-r') rounds = +args[++i]; else if (args[i] === '-w') warm = +args[++i]; else if (args[i] === '-t') tms = +args[++i];
  else if (args[i] === '-s') showSelf = true; else pages.push(args[i]);
}
const CATS = 'toplevel,blink,devtools.timeline,disabled-by-default-devtools.timeline,blink.animations,blink_gc,v8,cc';
const ANIM = /Animation|Timeline|ScrollSnapshot|UpdateAnimations|ServiceAnimations/;
async function measure(b, pg) {
  const p = await b.newPage({ viewport: { width: 400, height: 300 } });
  await p.goto(B.fileUrl ? B.fileUrl(pg) : require('url').pathToFileURL(path.resolve(pg)).href);
  await p.waitForTimeout(warm);
  // frames counted by a rAF loop; the clock (--kc) read in its first and last callbacks only
  const { events, result: [frames, k0, k1] } = await record(p, { categories: CATS }, () =>
    p.evaluate(d => new Promise(r => { const kc = () => +getComputedStyle(document.getElementById('LK')).getPropertyValue('--kc');
      let n = 0, k0, t0; requestAnimationFrame(function f() { if (!n) { t0 = performance.now(); k0 = kc(); }
        if (performance.now() - t0 < d) { n++; requestAnimationFrame(f); } else r([n, k0, kc()]); }); }), tms));
  await p.close();
  const rows = selfTime(events);
  const X = events.filter(e => e.ph === 'X' && e.dur);
  // the renderer main thread: the one with the most UpdateLayoutTree + RunTask time
  const tt = {}; for (const e of X) if (e.name === 'UpdateLayoutTree' || e.name === 'ThreadControllerImpl::RunTask') tt[e.tid] = (tt[e.tid] || 0) + (e.name === 'UpdateLayoutTree' ? 1e9 : e.dur);
  const tid = +Object.entries(tt).sort((a, b) => b[1] - a[1])[0][0];
  const M = X.filter(e => e.tid === tid);
  const sum = n => M.filter(e => e.name === n).reduce((s, e) => s + e.dur / 1000, 0);
  // busy: top-level tasks on the main thread, nested ones not double counted
  const tasks = M.filter(e => e.name === 'ThreadControllerImpl::RunTask').sort((a, b) => a.ts - b.ts);
  let busy = 0, end = -1; for (const e of tasks) { const s = Math.max(e.ts, end), t = e.ts + e.dur; if (t > s) busy += (t - s) / 1000; end = Math.max(end, t); }
  const anim = rows.filter(r => ANIM.test(r[0])).reduce((s, r) => s + r[2], 0);
  const gc = rows.filter(r => /GC|Sweep|Mark/.test(r[0])).reduce((s, r) => s + r[2], 0);
  const n = Math.max(1, frames - 1);   // the trace window is a little longer than the rAF window; close enough for ratios
  return { frames, busy: busy / n, style: sum('UpdateLayoutTree') / n, layout: sum('Layout') / n, anim: anim / n, gc: gc / n,
           layouts: M.filter(e => e.name === 'Layout').length / n, ppf: (k1 - k0) / Math.max(1, frames),
           self: rows.sort((a, b) => b[2] - a[2]).slice(0, 12).map(r => `${r[0]} ${(r[2] / n).toFixed(2)}`) };
}
(async () => {
  const b = await B.launch();
  const res = pages.map(() => []), ratio = pages.map(() => []);
  for (let r = 0; r < rounds; r++) {
    const got = [];
    for (let j = 0; j < pages.length; j++) { const k = (r + j) % pages.length; got[k] = await measure(b, pages[k]); res[k].push(got[k]); }
    for (let k = 0; k < pages.length; k++) ratio[k].push(got[k].busy / got[0].busy);
    process.stderr.write(`round ${r + 1}/${rounds}\n`);
  }
  await b.close();
  const f = (a, key) => +median(a.map(x => x[key])).toFixed(3);
  for (let k = 0; k < pages.length; k++) {
    const a = res[k];
    console.log(JSON.stringify({ page: path.basename(pages[k]), busy: f(a, 'busy'), style: f(a, 'style'), layout: f(a, 'layout'), anim: f(a, 'anim'), gc: f(a, 'gc'),
      layoutsPerFrame: f(a, 'layouts'), ppf: f(a, 'ppf'), fps: +(median(a.map(x => x.frames)) / tms * 1000).toFixed(1),
      ratio: +median(ratio[k]).toFixed(3), q25: +quantile(ratio[k], 0.25).toFixed(3), q75: +quantile(ratio[k], 0.75).toFixed(3) }));
    if (showSelf) console.log('   ' + a[a.length - 1].self.join(' | '));
  }
})();
