// bench.js — interleaved per-frame cost of register microbenchmark pages (gen.py) in one Chromium.
//   NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 0,1 node bench.js [-r rounds=6] [-d durMs=1500] [-w warmMs=1200] [--json out.json] a.html b.html ...
// Each round opens every page in turn (order rotates each round), checks the registers advance correctly, then traces
// `dur` ms. Per frame: style = UpdateLayoutTree, layout = Layout, paint = RunPaintLifecyclePhase (paint + post-paint
// animation update), bmf = ProxyMain::BeginMainFrame (the whole main-thread frame), passes = style passes > 0.05 ms.
// Prints medians over rounds and the median per-round ratio of bmf (and style) to the first page.
const B = require('/workspaces/css-energy/shared/js/browser.js').profile(process.env.PROFILE || 'physics');
const T = require('/workspaces/css-energy/shared/js/trace.js');
const { countFrames } = require('/workspaces/css-energy/shared/js/page.js');
const path = require('path');
const args = process.argv.slice(2); let R = 6, D = 1500, W = 1200, J = null; const pages = [];
for (let i = 0; i < args.length; i++) {
  if (args[i] === '-r') R = +args[++i]; else if (args[i] === '-d') D = +args[++i]; else if (args[i] === '-w') W = +args[++i];
  else if (args[i] === '--json') J = args[++i]; else pages.push(path.resolve(args[i]));
}
const sum = a => a.reduce((x, y) => x + y, 0);
// registers' values at two consecutive frames: delta per frame of the clock and of every --X<r>, checked against the stride
async function check(p) {
  return p.evaluate(() => new Promise(res => {
    
    const an = [...document.styleSheets[0].cssRules].filter(r => r.type === 1 && /^#LS\d*$/.test(r.selectorText))
      .flatMap(r => r.style.getPropertyValue('animation-name').split(',').map(s => s.trim()));
    const regs = an.filter(a => a !== 'qc').map(a => +a.slice(1));
    const chg = /CHG=1/.test(document.querySelector('style').textContent.slice(0, 1200));
    const where = (document.querySelector('style').textContent.slice(0, 1200).match(/WHERE=(\w+)/) || [])[1];
    const chgk = +(document.querySelector('style').textContent.slice(0, 1200).match(/CHGK=(\d+)/) || [0, 1])[1];
    const mod = +(document.querySelector('style').textContent.slice(0, 1200).match(/MOD=(\d+)/) || [0, 1000])[1];
    const read = () => { const c = getComputedStyle(document.getElementById('LT')); return [+c.getPropertyValue('--C'), ...regs.map(r => +c.getPropertyValue('--X' + r))]; };
    requestAnimationFrame(() => { const a = read(); requestAnimationFrame(() => { const b = read();
      const dC = Math.round(b[0] - a[0] + mod) % mod; let ok = 0, bad = 0;
      regs.forEach((r, i) => { const s = where === 'out' ? 0 : (chg && r % chgk === 0 ? (r % 7) + 1 : 0); const d = Math.round(b[i + 1] - a[i + 1] + 10 * mod) % mod;
        if (d === (s * dC) % mod && Math.abs(b[i + 1] - Math.round(b[i + 1])) < 0.02) ok++; else bad++; });
      res({ dC, ok, bad });
    }); });
  }));
}
(async () => {
  const b = await B.launch();
  const res = pages.map(() => []);
  for (let r = 0; r < R; r++) {
    for (let j = 0; j < pages.length; j++) {
      const k = (r + j) % pages.length;
      const p = await b.newPage({ viewport: { width: 800, height: 600 } });
      await p.goto('file://' + pages[k]); await p.waitForTimeout(W);
      const ck = await check(p).catch(() => ({ dC: '-', ok: 0, bad: 0 }));
      const { events: ev, result: fr } = await T.record(p, { categories: 'devtools.timeline,benchmark' }, () => countFrames(p, D));
      const st = T.durations(ev, 'UpdateLayoutTree');
      const m = { frames: fr, fps: fr / D * 1000,
        style: sum(st) / fr, layout: sum(T.durations(ev, 'Layout')) / fr,
        paint: sum(T.durations(ev, 'LocalFrameView::RunPaintLifecyclePhase')) / fr,
        bmf: sum(T.durations(ev, 'ProxyMain::BeginMainFrame')) / fr,
        passes: st.filter(x => x > 0.05).length / fr, ...ck };
      m.other = m.bmf - m.style - m.layout - m.paint;
      res[k].push(m);
      await p.close();
    }
  }
  await b.close();
  const keys = ['bmf', 'style', 'layout', 'paint', 'other', 'passes', 'fps'];
  const w = Math.max(...pages.map(p => path.basename(p).length));
  console.log('page'.padEnd(w), keys.map(k => k.padStart(7)).join(''), '  bmf/A  style/A  check(dC ok/bad)');
  const out = [];
  pages.forEach((pg, k) => {
    const med = Object.fromEntries(keys.map(x => [x, T.median(res[k].map(m => m[x]))]));
    const rb = T.median(res[k].map((m, i) => m.bmf / res[0][i].bmf)), rs = T.median(res[k].map((m, i) => m.style / res[0][i].style));
    const cks = res[k].map(m => `${m.dC} ${m.ok}/${m.bad}`);
    console.log(path.basename(pg).padEnd(w), keys.map(x => med[x].toFixed(x === 'fps' ? 1 : 2).padStart(7)).join(''), rb.toFixed(3).padStart(7), rs.toFixed(3).padStart(8), ' ', cks[0], cks.some(c => !/ 0$| \d+\/0$/.test(c)) ? '(BAD in some round: ' + cks.join(', ') + ')' : '');
    out.push({ page: path.basename(pg), med, ratio_bmf: rb, ratio_style: rs, rounds: res[k] });
  });
  if (J) require('fs').writeFileSync(J, JSON.stringify(out, null, 1));
})();
