// ballcost.js page.html [ms]: the lab's two balls close in front of the player, traced while strafing right (the eye
// moves: the discs restyle every frame) and while the balls roll across the view (the player still). Per mode: style
// per pass (median, ms), and per second of the run the main thread's style and paint, the raster workers' time
// (RasterTask), the compositor's draw (DrawAndSwap), all ms, and the frame rate (rAF). For ab.js, one field at a time:
//   node ../shared/js/ab.js -p rollraster 'node experiments/ballcost.js {}' a.html b.html
// CSS=x.css appends that CSS to the page (a variant). (harness only; bodies 5 and 6 are the lab's balls)
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  let src = process.argv[2];
  const ms = +(process.argv[3] || 1500), css = process.env.CSS;
  if (css) {
    const tmp = path.join(path.dirname(src), `_bc${process.pid}.html`);
    fs.writeFileSync(tmp, fs.readFileSync(src, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`));
    src = tmp;
  }
  const out = [];
  for (const [mode, ini, during] of [
    ['strafe', {ix5: -35, iy5: -22, iz5: 230, ix6: 35, iy6: -18, iz6: 250},
     t => L.hold(t, 'ArrowRight', ms, {delay: 0})],
    ['roll', {ix5: -170, iy5: -22, iz5: 230, ivx5: 220, isc5: 0, ix6: 170, iy6: -18, iz6: 270, ivx6: -220, isc6: 0},
     t => t.p.waitForTimeout(ms)]]) {
    const t = await L.openAt(src, ini, {viewport: {width: 1280, height: 720}});
    await t.p.mouse.move(640, 360);
    await t.p.waitForTimeout(mode === 'roll' ? 150 : 2500);
    const frames = () => t.p.evaluate(ms => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < ms) requestAnimationFrame(f); else r(n / ms * 1000); }; requestAnimationFrame(f); }), ms);
    const {events, result} = await T.record(t.p, {browser: true, categories: 'cc,viz,devtools.timeline,toplevel,disabled-by-default-devtools.timeline'},
                                            () => Promise.all([frames(), during(t)]).then(r => r[0]));
    const tot = n => events.filter(e => e.ph === 'X' && e.name === n).reduce((a, e) => a + e.dur / 1000, 0) / ms * 1000;
    const st = T.durations(events, 'UpdateLayoutTree');
    out.push(`${mode}pass ${T.median(st).toFixed(3)} ${mode}style ${tot('UpdateLayoutTree').toFixed(0)} ${mode}paint ${tot('Paint').toFixed(0)} ` +
             `${mode}raster ${tot('RasterTask').toFixed(0)} ${mode}draw ${tot('Display::DrawAndSwap').toFixed(0)} ${mode}fps ${result.toFixed(1)}`);
    await t.b.close();
  }
  console.log(out.join('\n'));
  if (css) fs.unlinkSync(src);
})();
