// shotframe.js [ROUNDS=4] page[+css text] ...: the frame a portal's shot lands on (harness only), pages in turn.
// A pair is open and A is shot to a new place; thread ms, medians over the shots:
//   restyle  the shot's own whole-view style recalc (the 2nd large one: the press makes one, the release, and the click's
//            end 0.6 s later)       task  the main-thread task it is in
//   total    the main thread from the press to 1 s after
// and each one's ratio to the first page's, the median of the rounds' (give a page twice for the noise).
//   node experiments/shotframe.js out/a.html out/a.html 'out/b.html+.fill{animation:none!important}'
const fs = require('fs'), path = require('path'), L = require('../tools/lib.js'), T = require('../../shared/js/trace.js');
const med = v => { v = [...v].sort((a, b) => a - b); return (v[v.length - 1 >> 1] + v[v.length >> 1]) / 2; };
const INI = {iPBs: 5, iPBx: 300, iPBy: -80, iPBz: -560, iPAs: 5, iPAx: 40, iPAy: -80, iPAz: -560, ix0: 220, iz0: 60}, F = ['restyle', 'task', 'total'];
const run = async arg => { const i = arg.indexOf('+'), src = i < 0 ? arg : arg.slice(0, i); let page = src;
  if (i >= 0) fs.writeFileSync(page = path.join(path.dirname(src), `_sf${process.pid}.html`), fs.readFileSync(src, 'utf8').replace('</head>', `<style>${arg.slice(i + 1)}</style></head>`));
  const t = await L.openAt(page, INI, {viewport: {width: 640, height: 360}}); if (i >= 0) fs.unlinkSync(page);
  await L.ready(t); await L.gun(t, 1); const out = [];
  for (let k = 0; k < 6; k++) {
    const [x, y] = await L.aim(t, [k % 2 ? 40 : 140, -80, -560]); await t.p.mouse.move(x, y); await t.p.waitForTimeout(400);
    const {events} = await T.record(t.p, {browser: true, categories: 'devtools.timeline,toplevel'}, async () => { await t.p.mouse.down(); await t.p.waitForTimeout(120); await t.p.mouse.up(); await t.p.waitForTimeout(900); });
    if (!k) continue;     // (the first: the JIT, the images decoded)
    const big = events.filter(e => e.name === 'UpdateLayoutTree' && e.ph === 'X' && e.args.elementCount > 500).sort((a, b) => a.ts - b.ts), s = big[1];
    const tk = events.filter(e => e.ph === 'X' && e.tdur && e.pid === s.pid && e.tid === s.tid && e.name === 'ThreadControllerImpl::RunTask');
    out.push({restyle: s.tdur / 1000, task: tk.find(e => e.ts <= s.ts && e.ts + e.dur >= s.ts).tdur / 1000, total: tk.reduce((p, e) => p + e.tdur, 0) / 1000});
  }
  await t.b.close(); return Object.fromEntries(F.map(f => [f, med(out.map(o => o[f]))])); };
(async () => { const V = process.argv.slice(2), R = V.map(() => []);
  for (let r = 0; r < +(process.env.ROUNDS || 4); r++) for (let k = 0; k < V.length; k++) { const v = (k + r) % V.length; R[v].push(await run(V[v])); }
  V.forEach((v, i) => console.log(F.map(f => `${f} ${med(R[i].map(o => o[f])).toFixed(1).padStart(6)} (x${med(R[i].map((o, r) => o[f] / R[0][r][f])).toFixed(2)})`).join('  '), ' ', v.slice(0, 90)));
})().catch(e => { console.error(e); process.exit(1); });
