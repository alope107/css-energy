// cost.js page.html [ms]: trace while idle and while walking; style recalc, layout, paint per frame (ms, medians)
const L = require('./lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2]);
  const ms = +(process.argv[3] || 1500);
  await t.p.waitForTimeout(2500);      // the stack settles and sleeps
  const frames = () => t.p.evaluate(ms => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < ms) requestAnimationFrame(f); else r(n / ms * 1000); }; requestAnimationFrame(f); }), ms);
  for (const [what, during] of [['idle', () => frames()], ['walking', () => Promise.all([frames(), L.hold(t, 'ArrowUp', ms)]).then(r => r[0])],
                                ['strafing', () => Promise.all([frames(), L.hold(t, 'ArrowRight', ms)]).then(r => r[0])]]) {
    const {events, result} = await T.record(t.p, {categories: T.CATS.timeline}, during);
    const s = n => T.durations(events, n);
    const sum = a => a.reduce((x, y) => x + y, 0);
    const st = s('UpdateLayoutTree'), ly = s('Layout'), pt = s('Paint');
    console.log(`${what.padEnd(8)} rAF ${result.toFixed(0)} fps | style ${st.length} passes, median ${T.median(st).toFixed(2)} ms, big ${T.bigmed(st, 1).toFixed(2)} ms, ${(sum(st) / ms * 1000 / result).toFixed(1)} ms/frame | layout ${(sum(ly) / ms * 1000 / result).toFixed(1)} ms/frame | paint ${(sum(pt) / ms * 1000 / result).toFixed(1)} ms/frame`);
  }
  await t.b.close();
})();
