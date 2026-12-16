// bench.js [-r rounds] [-s secs] page.html… — per-frame style+layout cost of each page, interleaved in one browser.
// Each round visits every page (order rotated per round), lets it run 0.4 s, traces `secs` (default 1.2), and takes the
// median over frames (a frame = the events between two PrePaints) of the top-level UpdateLayoutTree + Layout time on
// the renderer main thread. Prints per page: median over rounds (ms/frame), min, and the median per-round ratio to the
// first page (give the baseline first, and twice for an A-vs-A floor). --json prints the raw numbers too.
//   NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 6,7 node bench.js -r 5 pages/none-512-32.html …
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const T = require('/workspaces/css-energy/shared/js/trace.js');
const path = require('path');

function perFrame(events) {
  const ev = events.filter(e => e.ph === 'X' && (e.name === 'UpdateLayoutTree' || e.name === 'Layout' || e.name === 'PrePaint'));
  const cnt = {}; for (const e of ev) if (e.name !== 'PrePaint') cnt[e.tid] = (cnt[e.tid] || 0) + e.dur;
  const tid = +Object.entries(cnt).sort((a, b) => b[1] - a[1])[0][0];
  const es = ev.filter(e => e.tid === tid).sort((a, b) => a.ts - b.ts);
  const frames = []; let acc = 0, end = -1;
  for (const e of es) {
    if (e.name === 'PrePaint') { frames.push(acc / 1000); acc = 0; continue; }
    if (e.ts < end) continue;            // nested in a counted event (style recalc inside layout)
    acc += e.dur; end = e.ts + e.dur;
  }
  frames.shift();                          // partial first frame
  return { med: T.median(frames), n: frames.length };
}

(async () => {
  const a = process.argv.slice(2); let rounds = 5, secs = 1.2, json = false; const pages = [];
  for (let i = 0; i < a.length; i++) { if (a[i] === '-r') rounds = +a[++i]; else if (a[i] === '-s') secs = +a[++i]; else if (a[i] === '--json') json = true; else pages.push(a[i]); }
  const b = await B.launch(); const p = await b.newPage();
  const vals = pages.map(() => []), ratios = pages.map(() => []), nfr = pages.map(() => []);
  for (let r = 0; r < rounds; r++) {
    const got = [];
    for (let j = 0; j < pages.length; j++) {
      const k = (r + j) % pages.length;
      await p.goto('file://' + path.resolve(pages[k])); await p.waitForTimeout(400);
      const { events } = await T.record(p, { categories: 'devtools.timeline' }, () => p.waitForTimeout(secs * 1000));
      const { med, n } = perFrame(events); got[k] = med; vals[k].push(med); nfr[k].push(n);
    }
    for (let k = 0; k < pages.length; k++) ratios[k].push(got[k] / got[0]);
  }
  await b.close();
  const w = Math.max(...pages.map(s => path.basename(s).length));
  console.log(`${'page'.padEnd(w)}  ms/frame (median of ${rounds}, min)   ratio to first (median, IQR)  frames/s`);
  pages.forEach((s, k) => console.log(`${path.basename(s).padEnd(w)}  ${T.median(vals[k]).toFixed(3).padStart(8)} ${Math.min(...vals[k]).toFixed(3).padStart(8)}` +
    `   ${T.median(ratios[k]).toFixed(3)} (${T.quantile(ratios[k], 0.25).toFixed(3)}-${T.quantile(ratios[k], 0.75).toFixed(3)})   ${(T.median(nfr[k]) / secs).toFixed(0)}`));
  if (json) console.log(JSON.stringify({ pages: pages.map(s => path.basename(s)), vals, ratios }));
})();
