// lowend.js page.html[+extra.css] ...: what a slow device sees, per variant: frames per second, physics speed (the
// distance 1.5 s of ↑ walks against real time: below 30 fps the engine runs in slow motion), and where each second
// goes (main thread: style, layout, paint, pre-paint/commit; compositor: raster, draw). Harness only.
//   Q=min|lo|med|hi   the quality preset (default min)
//   CPU=4             CDP CPU throttling of the renderer's main thread (a slower device; default 1)
//   ROUNDS=n          variants interleaved round by round (default 1); medians printed
//   VW=1280 VH=720    the viewport
// Field names for ab.js: -p fps, -p speed, -p style, ...; -p pergame: main-thread CPU ms per second of game time (what a
// device needs for real time; load-proof: thread time)
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
const vs = process.argv.slice(2);
const Q = process.env.Q || 'min', CPU = +(process.env.CPU || 1), ROUNDS = +(process.env.ROUNDS || 1);
const VW = +(process.env.VW || 1280), VH = +(process.env.VH || 720), MS = 1500;
const pages = vs.map((v, k) => {
  const [p, css] = v.split('+');
  if (!css) return p;
  const out = path.join(path.dirname(p), `_le${process.pid}_${k}.html`);
  fs.writeFileSync(out, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`));
  return out;
});
const NAMES = {style: 'UpdateLayoutTree', layout: 'Layout', paint: 'Paint', prepaint: 'PrePaint', commit: 'Commit',
               raster: 'RasterTask', draw: 'Display::DrawAndSwap', cc: 'LayerTreeHostImpl::PrepareToDraw'};
async function one(page) {
  const t = await L.open(page, {viewport: {width: VW, height: VH}});
  if (Q !== 'hi') await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, Q);
  await t.p.mouse.move(VW / 2, VH / 2);
  await t.p.waitForTimeout(2500);
  if (CPU > 1) await t.cdp.send('Emulation.setCPUThrottlingRate', {rate: CPU});
  await t.p.waitForTimeout(500);
  const a = await L.state(t.p, ['Z0']);
  const frames = () => t.p.evaluate(ms => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < ms) requestAnimationFrame(f); else r(n / ms * 1000); }; requestAnimationFrame(f); }), MS);
  const {events, result} = await T.record(t.p, {browser: true, categories: 'cc,viz,devtools.timeline,toplevel,disabled-by-default-devtools.timeline'},
    () => Promise.all([frames(), L.hold(t, 'ArrowUp', MS, {delay: 0})]).then(r => r[0]));
  await t.p.waitForTimeout(300);
  const b = await L.state(t.p, ['Z0']);
  const r = {fps: result, speed: (a.Z0 - b.Z0) / (380 * MS / 1000)};
  for (const [k, n] of Object.entries(NAMES)) r[k] = events.filter(e => e.ph === 'X' && e.name === n).reduce((s, e) => s + e.dur / 1000, 0) / MS * 1000;
  const dr = events.filter(e => e.ph === 'X' && e.name === 'Display::DrawAndSwap');
  r.drawcpu = dr.reduce((s, e) => s + (e.tdur || 0) / 1000, 0) / MS * 1000;     // (thread time: the draw's own work, no waiting)
  r.drawn = dr.length / MS * 1000;     // (compositor frames drawn per s)
  // the renderer's main thread (the one that styles): its tasks' thread time, and that per second of game time (the
  // walk's distance at 380 units/s): what a device needs to run the game in real time, as CPU ms per s
  const mt = events.find(e => e.name === 'UpdateLayoutTree');
  r.main = mt ? events.filter(e => e.ph === 'X' && e.tid === mt.tid && e.pid === mt.pid && e.name === 'ThreadControllerImpl::RunTask')
    .reduce((s, e) => s + (e.tdur || 0) / 1000, 0) / MS * 1000 : 0;
  r.pergame = r.main / Math.max(r.speed, 0.01);
  r.passes = events.filter(e => e.ph === 'X' && e.name === 'UpdateLayoutTree').length / MS * 1000;
  await t.b.close();
  return r;
}
(async () => {
  const res = vs.map(() => []);
  for (let i = 0; i < ROUNDS; i++) for (let k = 0; k < vs.length; k++) res[k].push(await one(pages[k]));
  const med = a => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
  console.log(`Q=${Q} CPU=${CPU} ${VW}x${VH}, walking, ms per s (medians of ${ROUNDS})`);
  for (let k = 0; k < vs.length; k++) {
    const m = {}; for (const f of Object.keys(res[k][0])) m[f] = med(res[k].map(r => r[f]));
    console.log(vs[k].padEnd(36), Object.entries(m).map(([f, v]) => `${f} ${f === 'speed' ? v.toFixed(2) : v.toFixed(0)}`).join(' '));
  }
  pages.forEach((p, k) => { if (p !== vs[k]) fs.unlinkSync(p); });
})();
