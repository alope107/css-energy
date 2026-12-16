// bench.js — interleaved per-pass cost of register pages (gen_bench.py), plus a correctness check.
//   NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 4,5 node bench.js [-r rounds] a.html b.html …
// Each round opens every page in turn (order rotates per round) in one browser, waits 1 s, traces 2 s, and reads:
// style (UpdateLayoutTree) and Layout ms per frame, passes (UpdateLayoutTree count) per frame. Ratios are per round to
// the first page. Correctness: on #L0, every field k must equal stride_k * field0 (mod 250) and field 0 must advance
// by ~2 per frame (two passes per frame).
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const { record, aggregate, median } = require('/workspaces/css-energy/shared/js/trace.js');
const path = require('path');
const args = process.argv.slice(2); let rounds = 5;
if (args[0] === '-r') { rounds = +args[1]; args.splice(0, 2); }
const pages = args; const dur = +(process.env.DUR || 2000);
async function measure(b, f) {
  const p = await b.newPage({ viewport: { width: 800, height: 600 } });
  await p.goto('file://' + path.resolve(f));
  await p.waitForTimeout(1000);
  const { events, result: frames } = await record(p, { categories: 'devtools.timeline,disabled-by-default-devtools.timeline' }, () => p.evaluate(d => new Promise(r => {
    let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < d) requestAnimationFrame(f); else r(n); }; requestAnimationFrame(f);
  }), dur));
  const agg = aggregate(events);
  if (process.env.V) console.error(f, Object.entries(agg).sort((a, b) => b[1].t - a[1].t).slice(0, 12).map(([k, v]) => `${k} ${v.n} ${(v.t / frames).toFixed(2)}`).join(' | '));
  const st = agg.UpdateLayoutTree || { n: 0, t: 0 }, la = agg.Layout || { n: 0, t: 0 };
  // main: all top-level tasks on the renderer main thread (the thread doing the style passes): paint-phase animation work too
  const mt = (events.find(e => e.name === 'UpdateLayoutTree') || {}).tid;
  const main = events.filter(e => e.ph === 'X' && e.name === 'RunTask' && e.tid === mt).reduce((a, e) => a + e.dur / 1000, 0);
  // correctness: all fields at a frame and 10 frames later; field k must advance by stride_k × field 0's advance (mod 250)
  const chk = await p.evaluate(() => new Promise(r => {
    const rd = () => { const m = document.getElementById('L0').computedStyleMap(); const v = []; for (let k = 0; ; k++) { const x = m.get('--f' + k); if (!x) break; v.push(x.value); } return v; };
    requestAnimationFrame(() => { const a = rd(); let n = 0; const go = () => { if (++n < 10) return requestAnimationFrame(go); r({ a, b: rd() }); }; requestAnimationFrame(go); });
  }));
  const F = chk.a.length, title = await p.title(); const all = / all$/.test(title), none = / none$/.test(title);
  const md = x => ((Math.round(x) % 250) + 250) % 250;
  const adv = md(chk.b[0] - chk.a[0]);
  let bad = 0; chk.a.forEach((x, k) => { const s = all ? 1 + k % 3 : (k === 0 && !none ? 1 : 0); if (md(chk.b[k] - x) !== md(s * adv)) bad++; });
  await p.close();
  return { style: st.t / frames, layout: la.t / frames, main: main / frames, passes: st.n / frames, fps: frames / dur * 1000, bad, F, adv };
}
(async () => {
  const b = await B.launch();
  const res = pages.map(() => []);
  for (let r = 0; r < rounds; r++) {
    for (let j = 0; j < pages.length; j++) { const k = (r + j) % pages.length; res[k].push(await measure(b, pages[k])); }
  }
  await b.close();
  const keys = ['style', 'layout'];
  console.log('page'.padEnd(28), 'style ms/fr  layout ms/fr  main ms/fr  main ratio [IQR]   style ratio [IQR]   passes/fr  fps   wrong fields  f0 adv/9fr');
  const rq = (k, f) => { const r = res[k].map((x, i) => f(x) / f(res[0][i])).sort((a, b) => a - b); return `${median(r).toFixed(3)} [${r[Math.floor(r.length / 4)].toFixed(3)}-${r[Math.floor(r.length * 3 / 4)].toFixed(3)}]`; };
  for (const [k, f] of pages.entries()) {
    const R = res[k], tot = R.map(x => x.style + x.layout);
    const ratios = R.map((x, i) => (x.style + x.layout) / (res[0][i].style + res[0][i].layout)).sort((a, b) => a - b);
    console.log(path.basename(f).padEnd(28), median(R.map(x => x.style)).toFixed(2).padStart(8), median(R.map(x => x.layout)).toFixed(2).padStart(12),
      median(R.map(x => x.main)).toFixed(2).padStart(10), rq(k, x => x.main).padStart(20), rq(k, x => x.style).padStart(20),
      median(R.map(x => x.passes)).toFixed(2).padStart(9), median(R.map(x => x.fps)).toFixed(1).padStart(6),
      R.map(x => x.bad).join(',').padStart(12), R.map(x => x.adv).join(','));
    if (process.env.JSON) console.log(JSON.stringify({ page: f, runs: R }));
  }
})();
